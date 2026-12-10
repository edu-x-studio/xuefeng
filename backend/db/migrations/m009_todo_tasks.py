"""步骤 009：待办任务化表（G11-B5）。

todo_tasks 承载人对任务的状态（认领/流转/闭环），与动态计算项解耦。

建表交给**模型元数据**（``create_all``），不手写 DDL：历史版本手写的是
``id INTEGER PRIMARY KEY AUTOINCREMENT`` + ``CREATE INDEX IF NOT EXISTS``，
两样都是 SQLite 专有语法，在 MySQL 上必然失败（自增写法不同、MySQL 不支持
``CREATE [UNIQUE] INDEX IF NOT EXISTS``）。索引按探测结果补建，语句通用。
"""

from __future__ import annotations

from sqlalchemy import inspect, text

from ._common import create_all

VERSION = "009"
NAME = "todo_tasks 待办任务化表"
RESEED_HINTS: list[str] = []

INDEXES: tuple[tuple[str, str], ...] = (
    ("ix_todo_tasks_status", "CREATE INDEX ix_todo_tasks_status ON todo_tasks(status)"),
    (
        "ix_todo_tasks_todo_key",
        "CREATE UNIQUE INDEX ix_todo_tasks_todo_key ON todo_tasks(todo_key)",
    ),
)


def apply(engine, actions: list[str], reseed: list[str]) -> None:
    if "todo_tasks" not in inspect(engine).get_table_names():
        create_all(engine)  # 方言自适应：自增/类型/引号交给 SQLAlchemy
        actions.append("创建 todo_tasks 表（待办任务化）")
    have = {i["name"] for i in inspect(engine).get_indexes("todo_tasks")}
    with engine.begin() as conn:
        for name, sql in INDEXES:
            if name not in have:
                conn.execute(text(sql))
