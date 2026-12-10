"""步骤 013：治理字段补全（来源档位 + 口径年 + 时效四件套）。

背景（B0/B1/B4，2026-12-10）：实测「时效四件套」只剩 ``updated_at`` 一件——
``observed_at`` / ``ingested_at`` 在 33 张表里**一列都没有**；``data_source``
只有 6 张表有，导致院校主数据与专业图谱无法输出来源占比、也无法纳入覆盖矩阵。
同时 ``school_lines`` / ``admission_baselines`` / ``employment_paths`` 的
``data_source`` 还是 ``VARCHAR(16)``，装不下 ``third_party_transcribed``（23 字符）：
SQLite 不校验长度，只有切 PG/MySQL 时才整批回滚（同 m011 的教训）。

本步骤做三件事（全部幂等）：
1. 列宽扩容 16 → 32（school_lines / admission_baselines / employment_paths）；
2. 新增 ``university_identities.data_source`` / ``source_year``、
   ``majors.data_source``；
3. 六张核心数据表新增 ``observed_at``（可空，未知即 NULL，不臆造）与
   ``ingested_at``（落库日）。

设计纪律：只加列不改语义；``observed_at`` 一律可空——只有官方原件能给出观测日，
估算行无从得知，填一个假时间等于伪造时效。
"""

from __future__ import annotations

from sqlalchemy import inspect, text

from ._common import column_names, table_exists

VERSION = "013"
NAME = "治理字段补全（来源档位 / 口径年 / 时效四件套）"
RESEED_HINTS: list[str] = ["university_identities", "majors"]

WIDEN: dict[str, dict[str, int]] = {
    "school_lines": {"data_source": 32},
    "admission_baselines": {"data_source": 32},
    "employment_paths": {"data_source": 32},
}

# 表 -> 新增列 (列名, DDL 片段)
ADD_COLUMNS: dict[str, tuple[tuple[str, str], ...]] = {
    "university_identities": (
        ("data_source", "VARCHAR(32) NOT NULL DEFAULT ''"),
        ("source_year", "INTEGER NOT NULL DEFAULT 0"),
    ),
    "majors": (
        ("data_source", "VARCHAR(32) NOT NULL DEFAULT ''"),
        ("observed_at", "DATETIME"),
        ("ingested_at", "DATETIME"),
    ),
    "rank_segments": (
        ("observed_at", "DATETIME"),
        ("ingested_at", "DATETIME"),
    ),
    "school_lines": (
        ("observed_at", "DATETIME"),
        ("ingested_at", "DATETIME"),
    ),
    "admission_baselines": (
        ("observed_at", "DATETIME"),
        ("ingested_at", "DATETIME"),
    ),
    "employment_paths": (
        ("observed_at", "DATETIME"),
        ("ingested_at", "DATETIME"),
    ),
    "civil_service_stats": (
        ("observed_at", "DATETIME"),
        ("ingested_at", "DATETIME"),
    ),
}

# 时间列在各方言下的类型：MySQL 的 DATETIME 不接受 tz，用 DATETIME(6) 保精度
_TIME_TYPE = {
    "sqlite": "DATETIME",
    "postgresql": "TIMESTAMP WITH TIME ZONE",
    "mysql": "DATETIME(6)",
    "mariadb": "DATETIME(6)",
    "mssql": "DATETIME2",
}


def _alter_sql(dialect: str, table: str, column: str, width: int) -> str | None:
    if dialect == "postgresql":
        return f"ALTER TABLE {table} ALTER COLUMN {column} TYPE VARCHAR({width})"
    if dialect in ("mysql", "mariadb"):
        # MODIFY 是整体替换列定义，漏写 NOT NULL 会把约束悄悄丢掉
        return f"ALTER TABLE {table} MODIFY {column} VARCHAR({width}) NOT NULL"
    if dialect == "mssql":
        return f"ALTER TABLE {table} ALTER COLUMN {column} VARCHAR({width}) NOT NULL"
    return None  # sqlite：不校验长度


def _current_lengths(engine, table: str) -> dict[str, int]:
    return {
        col["name"]: int(getattr(col["type"], "length", 0) or 0)
        for col in inspect(engine).get_columns(table)
    }


def _widen(engine, actions: list[str]) -> None:
    tables = set(inspect(engine).get_table_names())
    for table, columns in WIDEN.items():
        if table not in tables:
            continue
        current = _current_lengths(engine, table)
        for column, width in columns.items():
            have = current.get(column, 0)
            if not have or have >= width:
                continue
            sql = _alter_sql(engine.dialect.name, table, column, width)
            if sql is None:
                actions.append(f"{table}.{column} 宽度 {have}→{width}（SQLite 不校验长度，跳过）")
                continue
            with engine.begin() as conn:
                conn.execute(text(sql))
            actions.append(f"{table}.{column} 宽度 {have}→{width}")


def _add_columns(engine, actions: list[str]) -> None:
    dialect = engine.dialect.name
    time_type = _TIME_TYPE.get(dialect, "DATETIME")
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    for table, columns in ADD_COLUMNS.items():
        if not columns or table not in tables:
            continue
        have = column_names(insp, table)
        for column, ddl in columns:
            if column in have:
                continue
            # 时间列按方言取类型；其余列按声明 DDL
            clause = time_type if ddl == "DATETIME" else ddl
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {clause}"))
            actions.append(f"{table} 新增列 {column}")


def apply(engine, actions: list[str], reseed: list[str]) -> None:
    insp = inspect(engine)
    if not table_exists(insp, "universities"):
        return
    before = len(actions)
    _widen(engine, actions)
    _add_columns(engine, actions)
    if len(actions) > before:
        reseed.extend(RESEED_HINTS)
