"""管理端账号生命周期（G11-B2）。

历史缺口：只有账号列表（只读）、本人改密、CLI 重置；没有新增/停用/改角色/
管理员重置他人密码，且停用没有任何即时生效手段。本模块把这些动作收口到
单一服务层，每次写都落 data_changes 审计（复用 services.audit）。

安全约束：
- 不能停用/降级自己（否则管理员把自己锁在系统外）；
- 停用后 require_admin 每请求查库会拒绝，存量令牌立即失效；
- 重置他人密码更新 password_changed_at，旧令牌因 pwd 戳失配而失效；
- 重置后 must_change_password=1，强制首次登录改密。
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select

from db.database import session_scope
from db.models import AdminUser
from db.seed import hash_password
from services import audit
from services import permissions as PERM


def _now() -> datetime:
    return datetime.now(UTC)


def _valid_roles() -> set[str]:
    return set(PERM.ROLES)


def list_accounts() -> list[dict[str, Any]]:
    with session_scope() as s:
        rows = s.scalars(select(AdminUser).order_by(AdminUser.id)).all()
        return [
            {
                "id": u.id,
                "username": u.username,
                "role": u.role,
                "active": bool(u.active),
                "must_change_password": u.must_change_password,
                "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
                "created_at": u.created_at.isoformat() if u.created_at else None,
            }
            for u in rows
        ]


def create_account(username: str, password: str, role: str, operator: str) -> dict[str, Any]:
    username = (username or "").strip()
    if not username or len(username) > 64:
        raise HTTPException(status_code=400, detail="账号须为 1-64 字符")
    if len(password or "") < 8:
        raise HTTPException(status_code=400, detail="密码至少 8 位")
    if role not in _valid_roles():
        raise HTTPException(status_code=400, detail=f"非法角色：{role}")
    with session_scope() as s:
        exists = s.scalar(select(AdminUser).where(AdminUser.username == username))
        if exists is not None:
            raise HTTPException(status_code=409, detail="账号已存在")
        pwd_hash, salt = hash_password(password)
        u = AdminUser(
            username=username,
            password_hash=pwd_hash,
            salt=salt,
            role=role,
            active=True,
            must_change_password=True,  # 强制首次登录改密
        )
        s.add(u)
        s.flush()
        audit.record_change(
            s,
            dataset="accounts",
            action="create",
            entity=username,
            field="role",
            new_value=role,
            reason="管理员新建账号",
            operator=operator,
        )
        return {"id": u.id, "username": u.username, "role": u.role, "active": True}


def update_account(
    account_id: int, payload: dict[str, Any], operator: str, current_username: str
) -> dict[str, Any]:
    with session_scope() as s:
        u = s.get(AdminUser, account_id)
        if u is None:
            raise HTTPException(status_code=404, detail="账号不存在")
        changes: list[tuple[str, Any, Any]] = []

        if "active" in payload:
            new_active = bool(payload["active"])
            if not new_active and u.username == current_username:
                raise HTTPException(status_code=400, detail="不能停用当前登录账号")
            if new_active != bool(u.active):
                changes.append(("active", bool(u.active), new_active))
                u.active = new_active

        if "role" in payload:
            role = str(payload["role"])
            if role not in _valid_roles():
                raise HTTPException(status_code=400, detail=f"非法角色：{role}")
            if role != u.role and u.username == current_username:
                raise HTTPException(status_code=400, detail="不能修改自己的角色")
            if role != u.role:
                changes.append(("role", u.role, role))
                u.role = role

        for field, old, new in changes:
            audit.record_change(
                s,
                dataset="accounts",
                action="patch",
                entity=u.username,
                field=field,
                old_value=old,
                new_value=new,
                reason="管理员修改账号",
                operator=operator,
            )
        return {
            "id": u.id,
            "username": u.username,
            "role": u.role,
            "active": bool(u.active),
            "changed": [c[0] for c in changes],
        }


def reset_password(account_id: int, password: str, operator: str) -> dict[str, Any]:
    if len(password or "") < 8:
        raise HTTPException(status_code=400, detail="密码至少 8 位")
    with session_scope() as s:
        u = s.get(AdminUser, account_id)
        if u is None:
            raise HTTPException(status_code=404, detail="账号不存在")
        pwd_hash, salt = hash_password(password)
        u.password_hash = pwd_hash
        u.salt = salt
        u.must_change_password = True
        u.password_changed_at = _now()
        u.failed_attempts = 0
        u.locked_until = None
        audit.record_change(
            s,
            dataset="accounts",
            action="reset_password",
            entity=u.username,
            field="password",
            new_value="(已重置)",
            reason="管理员重置密码",
            operator=operator,
        )
        return {"ok": True, "username": u.username, "must_change_password": True}
