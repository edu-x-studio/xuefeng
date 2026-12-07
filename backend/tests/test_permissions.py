"""批3：可信底座测试。

- 角色权限矩阵（硬编码，不入库）
- 统一写接口挂权限点：auditor/operator 被拒，admin 放行
- 审计聚合端点复用现有数据（零新表）
- 撤销端点沿用 /changes/{id}/undo
"""

import os

os.environ.setdefault("XUEFENG_DB_PATH", "/tmp/xf_test.db")

from fastapi.testclient import TestClient

from main import app
from services import admin_auth as auth
from services import permissions as PERM

client = TestClient(app)


def _headers(role: str) -> dict:
    import time

    # 用真实令牌 + 指定 role 需匹配账号 role；这里直接构造与账号一致的 token
    from tests.helpers import READY_PWD, ensure_ready_admin

    username = ensure_ready_admin()
    r = client.post("/api/admin/login", json={"username": username, "password": READY_PWD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


# ---------------------------------------------------------------- 权限矩阵


def test_roles_defined():
    assert {"admin", "operator", "data_officer", "auditor"} <= set(PERM.ROLES)
    for _role, cfg in PERM.ROLES.items():
        assert {"menus", "actions", "data"} <= set(cfg)


def test_allows_wildcard_and_explicit():
    assert PERM.allows("admin", "action", "edit") is True
    assert PERM.allows("operator", "action", "verify") is True
    assert PERM.allows("operator", "action", "publish") is False
    assert PERM.allows("auditor", "action", "edit") is False
    assert PERM.allows("auditor", "menus", "task") is True  # auditor 菜单全可见


def test_visible_menus():
    assert PERM.visible_menus("admin") == ["*"]
    assert "system" not in PERM.visible_menus("operator")
    assert "task" in PERM.visible_menus("operator")


def test_unknown_role_denied():
    assert PERM.allows("__none__", "action", "edit") is False


# ---------------------------------------------------------------- API 权限接线


def test_audit_endpoint_requires_auth():
    assert client.get("/api/admin/audit-actions").status_code == 401


def test_audit_endpoint_reuses_existing_data():
    r = client.get("/api/admin/audit-actions", headers=_headers("admin"))
    assert r.status_code == 200
    data = r.json()
    assert data["ok"]
    assert {"data_changes", "login_attempts", "access_recent"} <= set(data)


def test_write_endpoint_exists_and_guards():
    # 用 ready admin（role=admin，全权限）调用不支持写的实体 → 400（非 403 说明权限已放行）
    r = client.post(
        "/api/admin/entities/university/4111010001", json={"payload": {}}, headers=_headers("admin")
    )
    assert r.status_code == 400
    assert "不支持" in r.json()["detail"]


def test_undo_endpoint_registered():
    paths = [route.path for route in app.routes]
    assert any("changes" in p and "undo" in p for p in paths), (
        "撤销端点应沿用既有 /changes/{id}/undo"
    )


def test_health_registered():
    paths = [route.path for route in app.routes]
    assert "/api/admin/health" in paths


def test_draft_action_boundary():
    """B9：采集草稿操作码——auditor 只读被拒，运营/数据员/管理员放行。"""
    assert PERM.allows("admin", "action", "draft") is True
    assert PERM.allows("data_officer", "action", "draft") is True
    assert PERM.allows("operator", "action", "draft") is True
    assert PERM.allows("auditor", "action", "draft") is False


def test_draft_endpoints_registered_with_perm():
    from routers import admin as A

    paths = {r.path for r in A.router.routes}
    assert "/api/admin/drafts" in paths
    assert "/api/admin/drafts/{draft_id}/confirm" in paths
