"""步骤 008：admin_users 账号启停列（G11-B2）。

账号生命周期需要「停用即时失效」：require_admin 每请求查库，active=0 时
拒绝鉴权（存量令牌立即作废），而不是删账号丢审计。

幂等守卫：列已存在则跳过。老库升级由 test_schema_parity 回退 + 重跑验证。
"""

from __future__ import annotations

from sqlalchemy import inspect, text

from ._common import column_names, table_exists

VERSION = "008"
NAME = "admin_users 账号启停列"
RESEED_HINTS: list[str] = []


def apply(engine, actions: list[str], reseed: list[str]) -> None:
    insp = inspect(engine)
    if not table_exists(insp, "admin_users"):
        return
    cols = column_names(insp, "admin_users")
    if "active" not in cols:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE admin_users ADD COLUMN active BOOLEAN DEFAULT 1"))
        actions.append("admin_users 增加 active 列（默认启用）")
