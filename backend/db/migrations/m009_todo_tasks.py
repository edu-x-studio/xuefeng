"""步骤 009：待办任务化表（G11-B5）。

todo_tasks 承载人对任务的状态（认领/流转/闭环），与动态计算项解耦。
老库升级需要建表；新库由 Base.metadata.create_all 建。幂等守卫：表已存在则跳过。
"""

from __future__ import annotations

from sqlalchemy import inspect, text

from ._common import table_exists

VERSION = "009"
NAME = "todo_tasks 待办任务化表"
RESEED_HINTS: list[str] = []

DDL = """
CREATE TABLE IF NOT EXISTS todo_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    todo_key VARCHAR(128) NOT NULL UNIQUE,
    assignee VARCHAR(64) NOT NULL DEFAULT '',
    status VARCHAR(16) NOT NULL DEFAULT 'open',
    result TEXT NOT NULL DEFAULT '',
    comment TEXT NOT NULL DEFAULT '',
    due_at DATETIME,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL
)
"""


def apply(engine, actions: list[str], reseed: list[str]) -> None:
    insp = inspect(engine)
    if table_exists(insp, "todo_tasks"):
        return
    with engine.begin() as conn:
        conn.execute(text(DDL))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_todo_tasks_status ON todo_tasks(status)"))
        conn.execute(
            text("CREATE UNIQUE INDEX IF NOT EXISTS ix_todo_tasks_todo_key ON todo_tasks(todo_key)")
        )
    actions.append("创建 todo_tasks 表（待办任务化）")
