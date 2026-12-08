"""步骤 010：高风险操作双人复核表（G11-B6）。

approvals 承载 publish/rollback/restore 的提议与第二人确认，自确认被禁止。
新库由 create_all 建表，老库升级靠本迁移。幂等守卫：表已存在则跳过。
"""

from __future__ import annotations

from sqlalchemy import inspect, text

from ._common import table_exists

VERSION = "010"
NAME = "approvals 双人复核表"
RESEED_HINTS: list[str] = []

DDL = """
CREATE TABLE IF NOT EXISTS approvals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action VARCHAR(32) NOT NULL,
    payload TEXT NOT NULL DEFAULT '{}',
    summary TEXT NOT NULL DEFAULT '',
    proposed_by VARCHAR(64) NOT NULL DEFAULT '',
    confirmed_by VARCHAR(64) NOT NULL DEFAULT '',
    status VARCHAR(16) NOT NULL DEFAULT 'pending',
    result TEXT NOT NULL DEFAULT '',
    created_at DATETIME NOT NULL,
    confirmed_at DATETIME
)
"""


def apply(engine, actions: list[str], reseed: list[str]) -> None:
    insp = inspect(engine)
    if table_exists(insp, "approvals"):
        return
    with engine.begin() as conn:
        conn.execute(text(DDL))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_approvals_status ON approvals(status)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_approvals_action ON approvals(action)"))
    actions.append("创建 approvals 表（双人复核）")
