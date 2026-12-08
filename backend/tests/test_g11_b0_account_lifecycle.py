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
    assert created.status_code in (200, 201), f"创建账号失败：{created.status_code} {created.text[:160]}"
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
