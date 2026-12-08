"""G11 门禁测试共用：按角色造真实账号 + 令牌。

G10-B7 后角色以库为准（令牌只标识身份），所以要测角色边界必须造真实的
AdminUser 记录，再用密码戳签令牌；直接改令牌里的 role 字段无效。
"""

from __future__ import annotations

from sqlalchemy import select

from db.database import session_scope
from db.models import AdminUser
from db.seed import hash_password
from services import admin_auth as AUTH

ROLE_PWD = "g11-role-pass-123"


def role_headers(role: str) -> dict:
    """幂等造一个真实存在的指定角色账号（已改初始密码），返回 Authorization 头。"""
    username = f"g11_{role}"
    with session_scope() as s:
        u = s.scalar(select(AdminUser).where(AdminUser.username == username))
        if u is None:
            pw_hash, salt = hash_password(ROLE_PWD)
            u = AdminUser(
                username=username,
                password_hash=pw_hash,
                salt=salt,
                role=role,
                must_change_password=False,
                failed_attempts=0,
                locked_until=None,
            )
            s.add(u)
            s.flush()
        else:
            u.role = role
            u.must_change_password = False
            u.failed_attempts = 0
            u.locked_until = None
        stamp = AUTH.password_stamp(u)
    token = AUTH.create_token(username, role, pwd=stamp)["token"]
    return {"Authorization": f"Bearer {token}"}
