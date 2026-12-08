"""健康检查响应模型（G10-B2）。

``/api/health`` 有 14 个顶层字段，历史上一律 ``dict[str, Any]``：任何一处拼错键名
（如 ``school_line`` vs ``school_lines``）都要靠人肉发现。本模型把**顶层**钉住；
``database`` / ``school_lines`` / ``observability`` 仍是开放字典——它们内部字段多且
随作业演进，本轮不收紧，避免"文档好看、维护变贵"。
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class HealthOut(BaseModel):
    """完整健康快照（向后兼容；探针用 /api/health/live|ready）。"""

    status: str
    version: str
    data_date: str
    admission_data_source: str
    official_provinces: list[str] = []
    active_year: int | None = None
    majors: int = 0
    resources: int = 0
    cors_origins: list[str] = []
    database: dict[str, Any] = {}
    school_lines: dict[str, Any] = {}
    pending_views: Any = None
    security: dict[str, Any] = {}
    observability: dict[str, Any] = {}
    admin_console: str | None = None
