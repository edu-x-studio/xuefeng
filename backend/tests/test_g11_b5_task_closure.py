"""G11-B5 门禁：待办任务化闭环（真请求）。

待办从「只读聚合」升级为可认领/完成/退回/备注，状态与计算项解耦，
每次变更加审计。本测试用一个真实存在的计算项 id 走完整闭环。
"""

import os

os.environ.setdefault("XUEFENG_DB_PATH", "/tmp/xf_test.db")

from fastapi.testclient import TestClient
from sqlalchemy import select

from db.database import session_scope
from db.models import DataChange, TodoTask
from main import app
from services import admin_todos as TODOS
from tests.g11_helpers import role_headers

client = TestClient(app)


def _pick_key() -> str:
    items = TODOS.overview()["items"]
    assert items, "前置：待办应有计算项"
    return items[0]["id"]


def _clean(key: str) -> None:
    with session_scope() as s:
        row = s.scalar(select(TodoTask).where(TodoTask.todo_key == key))
        if row is not None:
            s.delete(row)


def test_claim_complete_reopen_closure():
    key = _pick_key()
    _clean(key)
    admin = role_headers("admin")
    try:
        claim = client.post(
            f"/api/admin/todos/{key}/claim", json={"assignee": "g11_op"}, headers=admin
        )
        assert claim.status_code == 200, claim.text
        assert claim.json()["status"] == "claimed"

        done = client.post(
            f"/api/admin/todos/{key}/complete", json={"result": "已补来源"}, headers=admin
        )
        assert done.status_code == 200, done.text
        assert done.json()["status"] == "done"

        # 完成状态合并进 overview
        board = client.get("/api/admin/todos", headers=admin).json()
        item = next((i for i in board["items"] if i["id"] == key), None)
        assert item and item.get("task_state", {}).get("status") == "done", item

        # 重复认领已完成被拒
        again = client.post(f"/api/admin/todos/{key}/claim", json={"assignee": "x"}, headers=admin)
        assert again.status_code == 409, again.text

        reopen = client.post(
            f"/api/admin/todos/{key}/reopen", json={"reason": "复核未过"}, headers=admin
        )
        assert reopen.status_code == 200, reopen.text
        assert reopen.json()["status"] == "reopened"
    finally:
        _clean(key)


def test_task_changes_are_audited():
    key = _pick_key()
    _clean(key)
    admin = role_headers("admin")
    try:
        client.post(f"/api/admin/todos/{key}/claim", json={"assignee": "g11"}, headers=admin)
        with session_scope() as s:
            rows = s.scalars(
                select(DataChange).where(
                    DataChange.dataset == "todo_tasks", DataChange.entity == key
                )
            ).all()
            assert any(r.action == "claim" for r in rows), "认领必须留审计"
    finally:
        _clean(key)


def test_auditor_cannot_mutate_tasks():
    auditor = role_headers("auditor")
    resp = client.post(
        f"/api/admin/todos/{_pick_key()}/claim", json={"assignee": "x"}, headers=auditor
    )
    assert resp.status_code == 403, f"auditor 认领应 403，实际 {resp.status_code}"
