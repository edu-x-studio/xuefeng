"""步骤 002：admission_baselines 治理列（carried / source_year / year）。

原 migrate() 第 145-167 行原样抽取。幂等守卫：列已存在则跳过。
"""

from __future__ import annotations

from sqlalchemy import inspect, text

from ._common import column_names, default_year, table_exists

VERSION = "002"
NAME = "admission_baselines 治理列"


def apply(engine, actions: list[str], reseed: list[str]) -> None:
    insp = inspect(engine)
    if not table_exists(insp, "admission_baselines"):
        return
    cols = column_names(insp, "admission_baselines")
    for col, ddl, label in (
        (
            "carried",
            "ALTER TABLE admission_baselines ADD COLUMN carried BOOLEAN DEFAULT 0",
            "carried",
        ),
        (
            "source_year",
            f"ALTER TABLE admission_baselines ADD COLUMN source_year INTEGER DEFAULT {default_year()}",
            "source_year",
        ),
        (
            "year",
            f"ALTER TABLE admission_baselines ADD COLUMN year INTEGER DEFAULT {default_year()}",
            "year",
        ),
    ):
        if col not in cols:
            with engine.begin() as conn:
                conn.execute(text(ddl))
            actions.append(f"admission_baselines 增加 {label} 列")
