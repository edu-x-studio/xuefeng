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

import logging
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

_LOGGER = logging.getLogger("xuefeng.error")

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


def safe_headers(headers: dict[str, str] | None) -> dict[str, str] | None:
    """把 header 值收敛到 latin-1：不可编码的按 RFC 3986 percent-encode。

    HTTP header 字段按 RFC 7230 只允许 US-ASCII，Starlette 用 latin-1 编码，
    遇到中文直接抛 ``UnicodeEncodeError``——**在异常处理器里抛异常**，结果是
    「错误响应自身崩掉」，前端拿到 500 和空 body，真正的失败原因被彻底掩盖
    （2026-12-10 切库事故就是这么来的：hint 中文写进 ``X-Db-Hint``）。

    转义而非丢弃：信息不丢，调用方 ``unquote`` 即可还原；纯 ASCII 值原样透传。
    """
    if not headers:
        return headers
    out: dict[str, str] = {}
    for key, value in headers.items():
        text = str(value)
        try:
            text.encode("latin-1")
        except UnicodeEncodeError:
            _LOGGER.warning("header %s 含非 ASCII 字符，已 percent-encode", key)
            text = quote(text, safe="")
        out[key] = text
    return out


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
            headers=safe_headers(getattr(exc, "headers", None)),
        )

    @app.exception_handler(HTTPException)
    async def _http_error(_request: Request, exc: HTTPException) -> JSONResponse:
        code = getattr(exc, "code", None) or code_for(exc.status_code)
        return JSONResponse(
            status_code=exc.status_code,
            content=_payload(exc.detail, exc.status_code, code),
            headers=safe_headers(exc.headers),
        )

    # G10：兜底 500 也要守契约。
    # 历史行为是「不注册」→ FastAPI 默认返回纯文本 "Internal Server Error"，
    # 前端 JSON 解析拿不到 code，排障时也没有堆栈。现在：
    #   - 体：与其它错误同构（detail/ok/code/error），extra 带 request_id；
    #   - 日志：logger.exception 输出堆栈，rid 与访问日志同一枚（observability 写入 request.state）；
    #   - 不回传堆栈，只给一句话 + request_id。
    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        rid = getattr(request.state, "rid", "") or request.headers.get("x-request-id", "") or "-"
        _LOGGER.exception(
            "unhandled error rid=%s method=%s path=%s",
            rid,
            request.method,
            request.url.path,
        )
        return JSONResponse(
            status_code=500,
            content=_payload(
                "服务器内部错误，请稍后重试或联系管理员（附 request_id 便于定位）",
                500,
                "INTERNAL",
                {"request_id": rid},
            ),
            headers=safe_headers({"X-Request-ID": rid}),
        )

    # 历史注释曾写「不注册兜底 handler，否则会吞异常」——吞异常的前提是 handler 里
    # 不复抛也不记日志。G10 的做法是「记日志 + 还原结构化响应」，两者并不冲突；
    # 测试里 `pytest.raises` 断言的是业务函数直接调用，不经过此 handler，语义未变。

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
