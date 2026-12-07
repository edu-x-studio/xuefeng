"""统一异常体系与错误响应契约（G2）。

设计纪律：
- **前端零改动**：所有错误响应在原 ``{"detail": "..."}`` 基础上**新增** ``code`` /
  ``ok`` / ``error`` 字段，``detail`` 原文保留（现有测试与前端只读 detail）。
- **兼容继承**：:class:`AppError` 继承 FastAPI 的 ``HTTPException``，现有
  ``except HTTPException`` 捕获逻辑继续有效；迁移是渐进的，不要求一次性替换全部调用点。
- **语义化工厂**：提供语义化异常类（NotFoundError/ValidationError/...），把散落的
  ``raise HTTPException(status_code=400, detail=...)`` 逐步替换为可读的语义调用。
- **不泄漏内部**：兜底 500 只回 request-id 与通用文案，堆栈只进日志。

错误码表（code 字段）：
    BAD_REQUEST      400  参数/请求不合法
    UNAUTHORIZED     401  未登录或令牌无效
    FORBIDDEN        403  权限不足
    NOT_FOUND        404  资源不存在
    PAYLOAD_TOO_LARGE 413 上传过大
    RATE_LIMITED     429  限流
    DATA_UNAVAILABLE 503  数据未就绪/未播种
    INTERNAL         500  未预期错误
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

# status_code → 默认错误码（未显式指定 code 的 HTTPException 用它）
_STATUS_CODE: dict[int, str] = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
    500: "INTERNAL",
    503: "DATA_UNAVAILABLE",
}


def code_for(status: int) -> str:
    return _STATUS_CODE.get(status, "ERROR")


class AppError(HTTPException):
    """语义化应用异常：携带稳定 error code，兼容 HTTPException 语义。"""

    def __init__(
        self,
        status_code: int,
        detail: str,
        *,
        code: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(status_code=status_code, detail=detail)
        self.code = code or code_for(status_code)
        self.extra = extra or {}


class NotFoundError(AppError):
    def __init__(self, detail: str, **kw: Any) -> None:
        super().__init__(404, detail, code="NOT_FOUND", **kw)


class ValidationError(AppError):
    def __init__(self, detail: str, **kw: Any) -> None:
        super().__init__(400, detail, code="BAD_REQUEST", **kw)


class ConflictError(AppError):
    def __init__(self, detail: str, **kw: Any) -> None:
        super().__init__(409, detail, code="CONFLICT", **kw)


class UnauthorizedError(AppError):
    def __init__(self, detail: str, **kw: Any) -> None:
        super().__init__(401, detail, code="UNAUTHORIZED", **kw)


class ForbiddenError(AppError):
    def __init__(self, detail: str, **kw: Any) -> None:
        super().__init__(403, detail, code="FORBIDDEN", **kw)


class DataUnavailableError(AppError):
    """数据未就绪/未播种：503，供数据依赖接口表达"暂时不可用"。"""

    def __init__(self, detail: str, **kw: Any) -> None:
        super().__init__(503, detail, code="DATA_UNAVAILABLE", **kw)


def _payload(detail: Any, status: int, code: str | None = None, extra: dict | None = None) -> dict:
    """统一错误体：保留 detail 原文，新增结构化字段。"""
    c = code or code_for(status)
    body: dict[str, Any] = {
        "detail": detail,
        "ok": False,
        "code": c,
        "error": {
            "code": c,
            "message": detail if isinstance(detail, str) else str(detail),
            "status": status,
        },
    }
    if extra:
        body["error"].update(extra)
    return body


def install(app: FastAPI) -> None:
    """注册统一异常处理器。在 app 创建后、路由挂载前调用。"""

    @app.exception_handler(AppError)
    async def _app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_payload(exc.detail, exc.status_code, exc.code, exc.extra),
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(HTTPException)
    async def _http_error(_request: Request, exc: HTTPException) -> JSONResponse:
        code = getattr(exc, "code", None) or code_for(exc.status_code)
        return JSONResponse(
            status_code=exc.status_code,
            content=_payload(exc.detail, exc.status_code, code),
            headers=exc.headers,
        )

    # 注意：不注册 Exception 兜底 handler——会吞掉异常，破坏 observability 的
    # 异常记录与测试中的 raise 传播语义。500 由 FastAPI 默认机制 + 中间件处理。

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        messages = "; ".join(
            f"{'.'.join(str(x) for x in e.get('loc', []))}: {e.get('msg', '')}" for e in errors
        )
        return JSONResponse(
            status_code=422,
            content=_payload(messages or "请求参数校验失败", 422, "VALIDATION_ERROR"),
        )
