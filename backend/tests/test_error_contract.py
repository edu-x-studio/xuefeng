"""G2 验收：统一错误响应契约。

纪律：detail 原文保留（前端/存量测试只读 detail），新增 code/ok/error 结构化字段。
"""

from fastapi.testclient import TestClient

import main


def _client() -> TestClient:
    return TestClient(main.app)


def test_http_error_keeps_detail_and_adds_code():
    """401 业务错误：detail 原文 + 结构化字段俱全。"""
    c = _client()
    r = c.get("/api/admin/overview")  # require_admin 未登录 → 401
    assert r.status_code == 401
    body = r.json()
    assert "detail" in body and body["detail"], "detail 原文必须保留"
    assert body["ok"] is False
    assert body["code"] == "UNAUTHORIZED"
    assert body["error"]["code"] == "UNAUTHORIZED"
    assert body["error"]["status"] == 401


def test_validation_error_is_structured():
    """422 参数校验错误也走统一契约。"""
    c = _client()
    r = c.post("/api/verify", json={})
    assert r.status_code == 422
    body = r.json()
    assert body["ok"] is False
    assert body["code"] == "VALIDATION_ERROR"
    assert "detail" in body and body["detail"]


def test_app_error_hierarchy():
    """语义化异常类继承 HTTPException 且携带稳定 code。"""
    from fastapi import HTTPException

    from services.errors import (
        AppError,
        ConflictError,
        DataUnavailableError,
        ForbiddenError,
        NotFoundError,
        UnauthorizedError,
        ValidationError,
    )

    cases = [
        (NotFoundError("x"), 404, "NOT_FOUND"),
        (ValidationError("x"), 400, "BAD_REQUEST"),
        (ConflictError("x"), 409, "CONFLICT"),
        (UnauthorizedError("x"), 401, "UNAUTHORIZED"),
        (ForbiddenError("x"), 403, "FORBIDDEN"),
        (DataUnavailableError("x"), 503, "DATA_UNAVAILABLE"),
    ]
    for exc, status, code in cases:
        assert isinstance(exc, HTTPException), "AppError 必须兼容 HTTPException"
        assert isinstance(exc, AppError)
        assert exc.status_code == status
        assert exc.code == code
