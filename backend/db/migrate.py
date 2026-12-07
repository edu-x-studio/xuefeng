"""轻量 schema 迁移编排器（不引入 Alembic，保持零配置）。

G8 路径 A：手写迁移结构化为 ``db/migrations/`` 下的有序脚本（001-007），
每个 step 自带幂等守卫；本模块只做编排 + 版本审计 + seed 失效统一处理。

对外契约保持不变：``migrate() -> {"ok", "actions", "migrated"}``，
新增 ``versions`` / ``reseed`` 仅作观测，不破坏既有调用方。
向后兼容导出 ``_default_year`` / ``BASELINE_COLUMNS``（scores seed 依赖前者口径）。
"""

from __future__ import annotations

from .migrations import STEPS, run_steps
from .migrations._common import default_year as _default_year
from .migrations.m001_admission_rebuild import BASELINE_COLUMNS


def migrate() -> dict:
    """执行全部有序迁移，返回动作说明（供启动日志/管理端展示）。"""
    from .database import get_engine

    return run_steps(get_engine())


__all__ = ["migrate", "STEPS", "_default_year", "BASELINE_COLUMNS"]
