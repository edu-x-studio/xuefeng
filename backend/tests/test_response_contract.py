"""响应契约守卫（G10-B2）。

锁三件事：
1. **字段集冻结**：4 个高频端点的顶层键集合必须与基线一致——模型改造不允许悄悄
   增删字段（``response_model_exclude_unset`` 就是为此而设）；
2. **OpenAPI 有真契约**：这些 path 的 200 schema 必须有非空 ``properties``，
   而不是历史上的 ``additionalProperties: true``（``dict[str, Any]`` 的样子）；
3. **500 也守契约**：未捕获异常返回同构 JSON（含 code / request_id），不回传堆栈。

新增字段时的正确姿势：改模型 → 同步改这里与 ``EXPECTED_KEYS`` → 明确是一次契约变更。
"""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

import main
from tests.helpers import ready_headers

c = TestClient(main.app, raise_server_exceptions=False)

_AUTH_CACHE: dict[str, str] = {}

# 各端点顶层键基线（按当前真实返回冻结）
EXPECTED_KEYS: dict[str, set[str]] = {
    "/api/health": {
        "status",
        "version",
        "data_date",
        "admission_data_source",
        "official_provinces",
        "active_year",
        "majors",
        "resources",
        "cors_origins",
        "database",
        "school_lines",
        "pending_views",
        "security",
        "observability",
        "admin_console",
    },
    "/api/universities": {
        "ok",
        "count",
        "total_matched",
        "offset",
        "limit",
        "total",
        "count_benke",
        "count_zhuanke",
        "count_985",
        "count_211",
        "universities",
        "data_source",
    },
    "/api/admin/entities/major": {
        "ok",
        "items",
        "total",
        "page",
        "pages",
        "provenance",
        "actions",
        "pk",
    },
    "/api/admin/todos": {"ok", "generated_at", "summary", "groups", "items", "errors"},
}


def _auth() -> dict[str, str]:
    """登录一次并复用（避免每个断言都触发一次登录限流窗口）。"""
    if "h" not in _AUTH_CACHE:
        _AUTH_CACHE.update(ready_headers(c))
    return _AUTH_CACHE


def _get(path: str, authed: bool = False) -> dict[str, Any]:
    resp = c.get(path, headers=_auth() if authed else {})
    assert resp.status_code == 200, f"{path} -> {resp.status_code}: {resp.text[:200]}"
    return resp.json()


def test_top_level_keys_are_frozen():
    """4 个端点的顶层字段集合与基线逐字一致（模型不得增删字段）。"""
    cases = [
        ("/api/health", False),
        ("/api/universities?limit=5", False),
        ("/api/admin/entities/major?page=1&page_size=5", True),
        ("/api/admin/todos", True),
    ]
    problems: list[str] = []
    for path, authed in cases:
        payload = _get(path, authed)
        base_key = path.split("?")[0]
        expected = EXPECTED_KEYS[base_key]
        actual = set(payload)
        if actual != expected:
            missing = sorted(expected - actual)
            extra = sorted(actual - expected)
            problems.append(f"{path}: 缺少={missing} 多出={extra}")
    assert not problems, "响应字段集漂移（改契约请同步 EXPECTED_KEYS）：\n" + "\n".join(problems)


# 调用用具体值（/entities/major），OpenAPI 里是模板（/entities/{key}）
SCHEMA_PATH = {
    "/api/admin/entities/major": "/api/admin/entities/{key}",
}


def test_openapi_has_real_property_schema():
    """这些 path 的 200 schema 必须是「有具名属性」的对象，而非 additionalProperties。"""
    schema = main.app.openapi()
    checked = 0
    for path in EXPECTED_KEYS:
        item = schema["paths"].get(SCHEMA_PATH.get(path, path))
        assert item, f"OpenAPI 缺少 {SCHEMA_PATH.get(path, path)}"
        r200 = item["get"]["responses"]["200"]
        body = r200["content"]["application/json"]["schema"]
        # $ref 指向 components，需要展开
        ref = body.get("$ref")
        if ref:
            name = ref.rsplit("/", 1)[-1]
            body = schema["components"]["schemas"][name]
        props = body.get("properties") or {}
        assert props, f"{path} 的 200 schema 没有 properties（仍是 additionalProperties）"
        assert len(props) >= len(EXPECTED_KEYS[path]) - 1, (
            f"{path} schema 属性过少：{len(props)} < {len(EXPECTED_KEYS[path])}"
        )
        checked += 1
    assert checked == len(EXPECTED_KEYS)


def test_unknown_entity_still_200_with_error():
    """未知实体走同一端点返回 200 + ok=false：模型必须容纳它，不能变成 500。"""
    payload = _get("/api/admin/entities/not_a_real_entity", authed=True)
    assert payload["ok"] is False
    assert "error" in payload


def test_unhandled_exception_keeps_contract(monkeypatch):
    """未捕获异常：500 + 同构 JSON + request_id，且不回传堆栈。"""
    from services import admin_todos as TODOS

    def boom(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("synthetic failure for contract test")

    monkeypatch.setattr(TODOS, "overview", boom)
    resp = c.get("/api/admin/todos", headers=_auth())
    assert resp.status_code == 500
    body = resp.json()
    assert body["ok"] is False
    assert body["code"] == "INTERNAL"
    assert body["error"]["status"] == 500
    assert body["detail"], "detail 必须保留（前端只读它）"
    assert body["error"].get("request_id"), "500 必须带 request_id 便于对日志"
    assert "RuntimeError" not in resp.text and "Traceback" not in resp.text, "不得回传堆栈"
    assert resp.headers.get("X-Request-ID")
