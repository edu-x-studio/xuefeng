"""G11-B0-3 门禁：账号生命周期端点必须存在（真请求）。

背景：auth.py 只有 /change-password 与只读 /accounts，没有新增/停用/改角色/
重置他人密码的 API。本测试先断言这些端点存在且受 admin 限制（当前应 404 红）。
"""

import os

os.environ.setdefault("XUEFENG_DB_PATH", "/tmp/xf_test.db")

from fastapi.testclient import TestClient

from main import app
from tests.g11_helpers import ROLE_PWD, role_headers

client = TestClient(app)


def _routes() -> set[str]:
    return {r.path for r in app.routes}


def test_account_lifecycle_routes_registered():
    routes = _routes()
    for path in (
        "/api/admin/accounts",
        "/api/admin/accounts/{account_id}",
        "/api/admin/accounts/{account_id}/reset-password",
    ):
        assert path in routes, f"缺少账号生命周期端点 {path}"


def test_admin_can_create_deactivate_and_reset():
    from sqlalchemy import select

    from db.database import session_scope
    from db.models import AdminUser

    # 幂等：清理上次可能残留的同名账号（KEEP_TEST_DB=1 反复跑时）
    with session_scope() as s:
        row = s.scalar(select(AdminUser).where(AdminUser.username == "g11_life_user"))
        if row is not None:
            s.delete(row)
    admin = role_headers("admin")
    created = client.post(
        "/api/admin/accounts",
        json={
            "username": "g11_life_user",
            "password": "Life#Test2026",
            "role": "operator",
        },
        headers=admin,
    )
    assert created.status_code in (200, 201), (
        f"创建账号失败：{created.status_code} {created.text[:160]}"
    )
    body = created.json()
    account_id = body.get("id") or body.get("account", {}).get("id")
    assert account_id is not None, f"创建响应缺少 id：{body}"

    deact = client.patch(f"/api/admin/accounts/{account_id}", json={"active": False}, headers=admin)
    assert deact.status_code == 200, f"停用失败：{deact.status_code} {deact.text[:160]}"

    reset = client.post(
        f"/api/admin/accounts/{account_id}/reset-password",
        json={"password": "New#Test2026"},
        headers=admin,
    )
    assert reset.status_code == 200, f"重置密码失败：{reset.status_code} {reset.text[:160]}"


def test_non_admin_cannot_manage_accounts():
    auditor = role_headers("auditor")
    resp = client.post(
        "/api/admin/accounts",
        json={"username": "g11_should_not_exist", "password": "x", "role": "admin"},
        headers=auditor,
    )
    assert resp.status_code == 403, f"auditor 建账号应 403，实际 {resp.status_code}"


def test_deactivate_invalidates_existing_token_immediately():
    """停用即时生效：先造账号→自己登录拿 token→管理员停用→旧 token 401。"""
    from sqlalchemy import select

    from db.database import session_scope
    from db.models import AdminUser
    from db.seed import hash_password
    from services import admin_auth as AUTH

    name, pwd = "g11_deact_user", "Deact#Test2026"
    admin = role_headers("admin")
    with session_scope() as s:
        old = s.scalar(select(AdminUser).where(AdminUser.username == name))
        if old is not None:
            s.delete(old)
            s.flush()
        h, salt = hash_password(pwd)
        s.add(
            AdminUser(
                username=name,
                password_hash=h,
                salt=salt,
                role="operator",
                active=True,
                must_change_password=False,
            )
        )

    login = client.post("/api/admin/login", json={"username": name, "password": pwd})
    assert login.status_code == 200, login.text
    victim_hdr = {"Authorization": f"Bearer {login.json()['token']}"}
    assert client.get("/api/admin/me", headers=victim_hdr).status_code == 200

    with session_scope() as s:
        u = s.scalar(select(AdminUser).where(AdminUser.username == name))
        uid = u.id
    deact = client.patch(f"/api/admin/accounts/{uid}", json={"active": False}, headers=admin)
    assert deact.status_code == 200, deact.text
    # 关键：存量令牌必须立即失效，而不是等到 12h 后过期
    assert client.get("/api/admin/me", headers=victim_hdr).status_code == 401
    # 再启用后可重新登录
    client.patch(f"/api/admin/accounts/{uid}", json={"active": True}, headers=admin)
    assert (
        client.post("/api/admin/login", json={"username": name, "password": pwd}).status_code == 200
    )


def test_reset_password_invalidates_old_token():
    """管理员重置密码后，旧令牌因 pwd 戳失配而失效，且目标被强制改密。"""
    from sqlalchemy import select

    from db.database import session_scope
    from db.models import AdminUser
    from db.seed import hash_password

    name, pwd = "g11_reset_user", "Reset#Test2026"
    admin = role_headers("admin")
    with session_scope() as s:
        old = s.scalar(select(AdminUser).where(AdminUser.username == name))
        if old is not None:
            s.delete(old)
            s.flush()
        h, salt = hash_password(pwd)
        s.add(
            AdminUser(
                username=name,
                password_hash=h,
                salt=salt,
                role="operator",
                active=True,
                must_change_password=False,
            )
        )
    login = client.post("/api/admin/login", json={"username": name, "password": pwd})
    assert login.status_code == 200, login.text
    old_hdr = {"Authorization": f"Bearer {login.json()['token']}"}
    with session_scope() as s:
        uid = s.scalar(select(AdminUser).where(AdminUser.username == name)).id

    reset = client.post(
        f"/api/admin/accounts/{uid}/reset-password",
        json={"password": "BrandNew#2026"},
        headers=admin,
    )
    assert reset.status_code == 200, reset.text
    assert client.get("/api/admin/me", headers=old_hdr).status_code == 401
    with session_scope() as s:
        u = s.scalar(select(AdminUser).where(AdminUser.username == name))
        assert u.must_change_password is True
