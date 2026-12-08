"""通用响应模型：错误体与分页元信息（G10-B2）。

错误体字段与 ``services/errors.py::_payload`` 完全一致：
``detail`` 原文保留（前端只读它），``ok`` / ``code`` / ``error`` 为新增结构。
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ErrorBody(BaseModel):
    """错误详情：code 稳定可判等，message 给人看，status 与 HTTP 状态码一致。"""

    code: str
    message: str
    status: int
    # 允许扩展字段（如 retry_after、request_id），不改结构
    model_config = {"extra": "allow"}


class ErrorOut(BaseModel):
    """统一错误响应：detail 保留兼容，其余为结构化新增。"""

    detail: Any
    ok: bool = False
    code: str
    error: ErrorBody


class PageMeta(BaseModel):
    """分页元信息：管理端列表的公共部分。"""

    total: int = 0
    page: int = 1
    pages: int = 1
    page_size: int = Field(default=20, ge=1)
