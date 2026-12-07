"""步骤 005：school_lines 统一院校主键 university_code（G2 地基）。

原 migrate() 第 222-233 行原样抽取。幂等守卫：列已存在则跳过。
回填在 service 导入时按需进行，本步骤只负责结构。
"""

from __future__ import annotations

from sqlalchemy import inspect, text

from ._common import column_names, table_exists

VERSION = "005"
NAME = "school_lines 统一院校主键列"


def apply(engine, actions: list[str], reseed: list[str]) -> None:
    insp = inspect(engine)
    if not table_exists(insp, "school_lines"):
        return
    cols = column_names(insp, "school_lines")
    if "university_code" not in cols:
        with engine.begin() as conn:
            conn.execute(
                text("ALTER TABLE school_lines ADD COLUMN university_code VARCHAR(32) DEFAULT ''")
            )
        actions.append("school_lines 增加 university_code 列")
