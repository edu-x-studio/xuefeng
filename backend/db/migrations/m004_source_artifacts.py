"""步骤 004：source_artifacts 存证列（source_url/attachment_url/rel_path/reason_detail）。

原 migrate() 第 195-220 行原样抽取。幂等守卫：列已存在则跳过。
"""

from __future__ import annotations

from sqlalchemy import inspect, text

from ._common import column_names, table_exists

VERSION = "004"
NAME = "source_artifacts 存证列"


def apply(engine, actions: list[str], reseed: list[str]) -> None:
    insp = inspect(engine)
    if not table_exists(insp, "source_artifacts"):
        return
    cols = column_names(insp, "source_artifacts")
    for col, ddl in (
        (
            "source_url",
            "ALTER TABLE source_artifacts ADD COLUMN source_url VARCHAR(512) DEFAULT ''",
        ),
        (
            "attachment_url",
            "ALTER TABLE source_artifacts ADD COLUMN attachment_url VARCHAR(512) DEFAULT ''",
        ),
        ("rel_path", "ALTER TABLE source_artifacts ADD COLUMN rel_path VARCHAR(512) DEFAULT ''"),
        ("reason_detail", "ALTER TABLE source_artifacts ADD COLUMN reason_detail TEXT DEFAULT ''"),
    ):
        if col not in cols:
            with engine.begin() as conn:
                conn.execute(text(ddl))
            actions.append(f"source_artifacts 增加 {col} 列")
