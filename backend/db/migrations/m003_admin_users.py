"""步骤 003：admin_users 安全加固列（D2 登录失败计数/锁定/改密时间）。

原 migrate() 第 169-193 行原样抽取。幂等守卫：列已存在则跳过。
"""

from __future__ import annotations

from sqlalchemy import inspect, text

from ._common import column_names, table_exists

VERSION = "003"
NAME = "admin_users 安全加固列"
RESEED_HINTS: list[str] = []


def apply(engine, actions: list[str], reseed: list[str]) -> None:
    insp = inspect(engine)
    if not table_exists(insp, "admin_users"):
        return
    cols = column_names(insp, "admin_users")
    for col, ddl, label in (
        (
            "failed_attempts",
            "ALTER TABLE admin_users ADD COLUMN failed_attempts INTEGER DEFAULT 0",
            "failed_attempts",
        ),
        (
            "locked_until",
            "ALTER TABLE admin_users ADD COLUMN locked_until DATETIME",
            "locked_until",
        ),
        (
            "password_changed_at",
            "ALTER TABLE admin_users ADD COLUMN password_changed_at DATETIME",
            "password_changed_at",
        ),
    ):
        if col not in cols:
            with engine.begin() as conn:
                conn.execute(text(ddl))
            actions.append(f"admin_users 增加 {label} 列")
