"""步骤 006：employment_reports 报告原件留档列（sha256/archive_path）。

原 migrate() 第 235-248 行原样抽取。幂等守卫：列已存在则跳过。
"""

from __future__ import annotations

from sqlalchemy import inspect, text

from ._common import column_names, table_exists

VERSION = "006"
NAME = "employment_reports 留档列"


def apply(engine, actions: list[str], reseed: list[str]) -> None:
    insp = inspect(engine)
    if not table_exists(insp, "employment_reports"):
        return
    cols = column_names(insp, "employment_reports")
    for col, ddl in (
        ("sha256", "ALTER TABLE employment_reports ADD COLUMN sha256 VARCHAR(64) DEFAULT ''"),
        (
            "archive_path",
            "ALTER TABLE employment_reports ADD COLUMN archive_path VARCHAR(512) DEFAULT ''",
        ),
    ):
        if col not in cols:
            with engine.begin() as conn:
                conn.execute(text(ddl))
            actions.append(f"employment_reports 增加 {col} 列")
