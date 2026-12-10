"""步骤 010：高风险操作双人复核表（G11-B6）。

approvals 承载 publish/rollback/restore 的提议与第二人确认，自确认被禁止。

建表交给**模型元数据**（``create_all``），不手写 DDL：历史版本是
``id INTEGER PRIMARY KEY AUTOINCREMENT`` + ``CREATE INDEX IF NOT EXISTS``，
SQLite 专有语法，MySQL 上必然失败。索引按探测结果补建。
"""

from __future__ import annotations

from sqlalchemy import inspect, text

from ._common import create_all

VERSION = "010"
NAME = "approvals 双人复核表"
RESEED_HINTS: list[str] = []

INDEXES: tuple[tuple[str, str], ...] = (
    ("ix_approvals_status", "CREATE INDEX ix_approvals_status ON approvals(status)"),
    ("ix_approvals_action", "CREATE INDEX ix_approvals_action ON approvals(action)"),
)


def apply(engine, actions: list[str], reseed: list[str]) -> None:
    if "approvals" not in inspect(engine).get_table_names():
        create_all(engine)  # 方言自适应
        actions.append("创建 approvals 表（双人复核）")
    have = {i["name"] for i in inspect(engine).get_indexes("approvals")}
    with engine.begin() as conn:
        for name, sql in INDEXES:
            if name not in have:
                conn.execute(text(sql))
