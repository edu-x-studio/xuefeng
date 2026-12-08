"""G11-B5 门禁：异步作业提交 + 进度查询（真请求）。

同步版 /sync 保持兼容；新增 /sync/async 立即返回 job_id，后台线程执行，
/jobs/{id} 轮询到终态。无效的作业 id 404，只读角色不能提交。
"""

import os
import time

os.environ.setdefault("XUEFENG_DB_PATH", "/tmp/xf_test.db")

from fastapi.testclient import TestClient

from main import app
from tests.g11_helpers import role_headers

client = TestClient(app)


def test_async_sync_returns_job_id_and_reaches_terminal():
    admin = role_headers("admin")
    submitted = client.post(
        "/api/admin/sync/async",
        json={"targets": ["universities"], "force": False, "refresh": False},
        headers=admin,
    )
    assert submitted.status_code == 200, submitted.text
    body = submitted.json()
    assert body.get("ok") and isinstance(body.get("job_id"), int), body
    assert body.get("status") == "running"

    job_id = body["job_id"]
    terminal = None
    for _ in range(60):
        r = client.get(f"/api/admin/jobs/{job_id}", headers=admin)
        assert r.status_code == 200, r.text
        status = r.json()["status"]
        if status in ("success", "failed"):
            terminal = status
            break
        time.sleep(0.1)
    assert terminal in ("success", "failed"), "作业应在合理时间内到达终态"
    assert client.get(f"/api/admin/jobs/{job_id}", headers=admin).json()["finished_at"]


def test_async_sync_rejects_invalid_targets():
    admin = role_headers("admin")
    resp = client.post(
        "/api/admin/sync/async", json={"targets": ["__no_such_target__"]}, headers=admin
    )
    assert resp.status_code == 400, resp.text


def test_job_detail_404_and_role_guard():
    admin = role_headers("admin")
    assert client.get("/api/admin/jobs/99999999", headers=admin).status_code == 404
    auditor = role_headers("auditor")
    resp = client.post(
        "/api/admin/sync/async", json={"targets": ["universities"]}, headers=auditor
    )
    assert resp.status_code == 403, f"auditor 提交异步作业应 403，实际 {resp.status_code}"
