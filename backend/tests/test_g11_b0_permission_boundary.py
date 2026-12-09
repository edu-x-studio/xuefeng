"""G11-B0-2 门禁：高风险端点必须挂角色校验（真请求）。

背景：permissions.py 定义 4 角色，但只有统一实体写接了 require_perm；
sync/publish/rollback 等高风险端点只挂 require_admin_ready，auditor（只读）
真机实测能进入业务层。本测试用真实 auditor/operator 账号打这些端点，断言 403。
"""

import os

os.environ.setdefault("XUEFENG_DB_PATH", "/tmp/xf_test.db")

from fastapi.testclient import TestClient

from main import app
from tests.g11_helpers import role_headers

client = TestClient(app)

# (方法, 路径, body) —— 只读角色绝不允许触发的写/作业端点
PROTECTED = [
    ("POST", "/api/admin/sync", {"targets": []}),
    ("POST", "/api/admin/versions/9999/publish", {}),
    ("POST", "/api/admin/versions/9999/rollback", {}),
    ("POST", "/api/admin/versions/9999/publish-direct", {}),
    ("POST", "/api/admin/majors/__none__/code", {"codes": []}),
]


def test_auditor_cannot_reach_write_endpoints():
    headers = role_headers("auditor")
    for method, path, body in PROTECTED:
        resp = client.request(method, path, json=body, headers=headers)
        assert resp.status_code == 403, (
            f"auditor 打 {method} {path} 应 403，实际 {resp.status_code}：{resp.text[:120]}"
        )


def test_operator_cannot_reach_system_jobs():
    headers = role_headers("operator")
    for method, path, body in PROTECTED[:3]:  # sync/publish/rollback 属系统作业
        resp = client.request(method, path, json=body, headers=headers)
        assert resp.status_code == 403, (
            f"operator 打 {method} {path} 应 403，实际 {resp.status_code}：{resp.text[:120]}"
        )


def test_data_officer_cannot_use_superadmin_direct_publish():
    """数据员有 publish 权限点，但直发确认入口只允许 admin。"""
    headers = role_headers("data_officer")
    resp = client.post("/api/admin/versions/9999/publish-direct", json={}, headers=headers)
    assert resp.status_code == 403, resp.text


def test_auditor_can_still_read():
    headers = role_headers("auditor")
    resp = client.get("/api/admin/entities/control_line?page=1", headers=headers)
    assert resp.status_code == 200, resp.text
