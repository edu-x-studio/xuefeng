"""今日待办聚合端点与后台接线（S1）。"""
from __future__ import annotations

import pathlib

from fastapi.testclient import TestClient
from main import app

from tests.helpers import ready_headers

ROOT = pathlib.Path(__file__).resolve().parents[1]
c = TestClient(app)


def _h():
    return ready_headers(c)


def test_todos_requires_auth():
    assert c.get("/api/admin/todos").status_code == 401


def test_todos_contract():
    r = c.get("/api/admin/todos", headers=_h())
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["ok"] is True
    assert {"generated_at", "summary", "groups", "items", "errors"} <= set(j)
    assert {"total", "critical", "warning", "info"} <= set(j["summary"])
    for item in j["items"]:
        assert {"id", "group", "level", "title", "detail", "count", "action"} <= set(item)
        assert item["level"] in {"error", "warning", "info"}
        assert item["action"]["page"]


def test_todos_single_source_failure_degrades():
    from services import foundation as FD

    def boom():
        raise RuntimeError("boom")

    original = FD.overview
    FD.overview = boom
    try:
        j = c.get("/api/admin/todos", headers=_h()).json()
        assert j["ok"] is True
        assert any(e["source"] == "foundation" for e in j["errors"])
    finally:
        FD.overview = original


def test_todos_ui_wired():
    admin = ROOT / "admin"
    js = (admin / "src/pages/todos.js").read_text()
    assert "/api/admin/todos" in js
    assert "useTodos" in js
    html = (admin / "index.html").read_text()
    assert "page === 'todos'" in html
    assert "@click=\"goTodo(t)\"" in html
    main = (admin / "src/main.js").read_text()
    assert "useTodos" in main
    assert "key: \"todos\"" in main
