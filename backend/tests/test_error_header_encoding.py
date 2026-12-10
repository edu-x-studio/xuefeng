"""错误响应自身不能再失败：HTTP header 只允许 latin-1。

2026-12-10 实测事故：切库失败时 `db_config_apply` 把中文提示写进 `X-Db-Hint`，
Starlette 在 `JSONResponse.init_headers` 里按 latin-1 编码 header 直接抛
`UnicodeEncodeError`，于是「失败的失败」——前端收到 500 与空 body，
真正的失败原因（播种/列宽/连接）全被掩盖。本门禁锁三件事：

1. `safe_headers` 把不可编码的值转成可逆的 percent-encoded ASCII；
2. 任何带中文 header 的 `HTTPException` 仍然返回结构化 400，而不是 500；
3. 源码里 `headers={...}` 直接量不得出现非 ASCII（静态拦，不等运行期）。
"""

from __future__ import annotations

import ast
import os
from urllib.parse import unquote

from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

from services import errors

HINT = "已回滚到切换前的数据库，服务未受影响"  # 18 个汉字，正是事故里的 position 0-17


# ---------------------------------------------------------------- 1. 编码原语


def test_safe_headers_percent_encodes_non_latin1():
    """非 latin-1 值必须转义成 ASCII，且能原样还原（信息不丢）。"""
    out = errors.safe_headers({"X-Db-Hint": HINT, "X-Trace": "abc-123"})
    assert out["X-Trace"] == "abc-123", "纯 ASCII 值不能被改写"
    assert out["X-Db-Hint"].isascii(), (
        "header 值必须是 ASCII，否则 Starlette 会抛 UnicodeEncodeError"
    )
    assert unquote(out["X-Db-Hint"]) == HINT


def test_safe_headers_keeps_none_and_empty():
    """没有 header 时保持 None（不能塞空 dict 改变 JSONResponse 语义）。"""
    assert errors.safe_headers(None) is None
    assert errors.safe_headers({}) == {}


# ---------------------------------------------------------------- 2. 端到端


def _app(build_exc) -> FastAPI:
    app = FastAPI()
    errors.install(app)

    @app.get("/boom")
    def boom() -> dict:
        raise build_exc()

    @app.get("/boom500")
    def boom500(request: Request) -> dict:
        request.state.rid = "中文-rid"  # 兜底 handler 会把它写进 X-Request-ID
        raise RuntimeError("boom")

    return app


def test_chinese_header_in_http_exception_returns_400_not_500():
    """事故复现点：带中文 header 的 400 必须是 400 + 结构化体。"""
    client = TestClient(
        _app(lambda: HTTPException(400, detail="配置失败", headers={"X-Db-Hint": HINT})),
        raise_server_exceptions=False,
    )
    r = client.get("/boom")
    assert r.status_code == 400, f"错误响应自身崩了：{r.status_code} {r.text[:200]}"
    body = r.json()
    assert body["code"] == "BAD_REQUEST"
    assert body["detail"] == "配置失败"
    assert unquote(r.headers["X-Db-Hint"]) == HINT


def test_unhandled_error_with_chinese_request_id_still_returns_json():
    """兜底 500 也走同一个转义：否则一个中文 X-Request-ID 就能让兜底本身崩。"""
    client = TestClient(_app(lambda: RuntimeError("x")), raise_server_exceptions=False)
    r = client.get("/boom500")
    assert r.status_code == 500
    body = r.json()
    assert body["code"] == "INTERNAL"
    assert unquote(r.headers["X-Request-ID"]) == "中文-rid"


def test_db_config_apply_failure_reaches_client_with_reason(monkeypatch):
    """切库失败：前端必须看到失败原因与修复提示，而不是无 body 的 500。"""
    import main
    from services import db_config as DBC
    from tests.helpers import ready_headers

    monkeypatch.setattr(
        DBC,
        "apply_config",
        lambda *a, **kw: {
            "ok": False,
            "stage": "seed",
            "error": "StringDataRightTruncation: value too long",
            "hint": HINT,
        },
    )
    client = TestClient(main.app)
    headers = ready_headers(client)
    r = client.post(
        "/api/admin/db-config/apply",
        headers=headers,
        json={"dialect": "sqlite", "path": "/tmp/x.db"},
    )
    assert r.status_code == 400, f"应回 400 并带原因，实际 {r.status_code}：{r.text[:200]}"
    body = r.json()
    assert "StringDataRightTruncation" in body["detail"], "错误原文不能丢"
    assert HINT in body["detail"], "修复提示要拼进 detail（前端 catch 只读 message）"


def test_missing_driver_reports_install_command_not_500(monkeypatch):
    """缺驱动（最可能的切库失败原因）必须回 400 + 安装命令。

    这条提示原文是中文，正是事故里被打死的那条；守卫若失效，用户只会看到
    「500 空 body」，永远不知道要 pip install。
    """
    import main
    from services import db_config as DBC
    from tests.helpers import ready_headers

    monkeypatch.setattr(DBC, "_module_installed", lambda _module: False)
    client = TestClient(main.app, raise_server_exceptions=False)
    headers = ready_headers(client)
    r = client.post(
        "/api/admin/db-config/apply",
        headers=headers,
        json={
            "dialect": "postgresql",
            "mode": "form",
            "host": "127.0.0.1",
            "port": 5432,
            "database": "x",
            "username": "u",
            "password": "p",
        },
    )
    assert r.status_code == 400, (
        f"缺驱动不该是 500（错误响应自身崩了）：{r.status_code} {r.text[:200]}"
    )
    detail = r.json()["detail"]
    assert "驱动" in detail and "install" in detail.lower(), f"必须给出安装命令：{detail}"


# ---------------------------------------------------------------- 3. 静态门禁

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SCAN_DIRS = ("routers", "services", "db")
_SKIP_DIRS = {"tests", ".venv", "__pycache__"}


def _py_files():
    for base in _SCAN_DIRS:
        for dirpath, dirnames, filenames in os.walk(os.path.join(_ROOT, base)):
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
            for name in filenames:
                if name.endswith(".py"):
                    yield os.path.join(dirpath, name)
    yield os.path.join(_ROOT, "main.py")


def test_no_non_ascii_literal_in_http_headers():
    """静态拦：`headers={...}` 里的字符串直接量必须是 ASCII。

    只在运行期拦是不够的——出问题的那次请求恰好是「失败路径」，
    平时测试根本走不到；等真失败时才发现错误响应自己崩了。
    """
    bad: list[str] = []
    for path in _py_files():
        with open(path, encoding="utf-8") as f:
            src = f.read()
        if "headers" not in src:
            continue
        tree = ast.parse(src, filename=path)
        for node in ast.walk(tree):
            if not isinstance(node, ast.keyword) or node.arg != "headers":
                continue
            for lit in ast.walk(node.value):
                if (
                    isinstance(lit, ast.Constant)
                    and isinstance(lit.value, str)
                    and not lit.value.isascii()
                ):
                    bad.append(f"{os.path.relpath(path, _ROOT)}:{lit.lineno} → {lit.value[:40]!r}")
    assert not bad, "HTTP header 里出现非 ASCII 字面量（会抛 UnicodeEncodeError）：\n" + "\n".join(
        bad
    )
