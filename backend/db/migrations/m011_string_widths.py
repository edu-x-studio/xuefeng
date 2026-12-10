"""步骤 011：标签类列宽扩容（跨方言可移植性）。

背景：SQLite 不校验 ``VARCHAR(n)`` 长度，PostgreSQL/MySQL 校验。历史上有三列
写窄了，SQLite 上跑了一年都没暴露，直到「管理端切到 PostgreSQL」时才以
``StringDataRightTruncation`` 整批回滚（播种全失败 → 空库）。

- ``civil_service_stats.data_source`` 16 → 32（``third_party_transcribed`` 23）
- ``military_sources.source_tier``   16 → 32（``official_transcribed`` 20）
- ``glossary_edges.relation``        32 → 128（该列既放短标签也放整句说明）

设计纪律：
- 幂等守卫看 ``inspect().get_columns()[].type.length``，已达标就跳过；
- SQLite 不执行 ALTER（它本就不校验长度，改类型没有语义），只记录动作便于观测；
- 新建库由 ``create_all`` 直接按模型宽度建表，本步骤 no-op。
"""

from __future__ import annotations

from sqlalchemy import inspect, text

VERSION = "011"
NAME = "标签类列宽扩容（data_source / source_tier / relation）"
RESEED_HINTS: list[str] = []

# 表 → {列: 目标宽度}；目标值必须与 db/models.py 的声明一致
WIDEN: dict[str, dict[str, int]] = {
    "civil_service_stats": {"data_source": 32},
    "military_sources": {"source_tier": 32},
    "glossary_edges": {"relation": 128},
}


def _current_lengths(engine, table: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for col in inspect(engine).get_columns(table):
        out[col["name"]] = int(getattr(col["type"], "length", 0) or 0)
    return out


def _alter_sql(dialect: str, table: str, column: str, width: int) -> str | None:
    if dialect == "postgresql":
        return f"ALTER TABLE {table} ALTER COLUMN {column} TYPE VARCHAR({width})"
    # MySQL 的 MODIFY 是**整体替换列定义**：不写 NOT NULL 就等于把列改成可空
    # （列的 NOT NULL 会悄悄消失，模型与库从此不一致）。MSSQL 的 ALTER COLUMN 同理。
    if dialect in ("mysql", "mariadb"):
        return f"ALTER TABLE {table} MODIFY {column} VARCHAR({width}) NOT NULL"
    if dialect == "mssql":
        return f"ALTER TABLE {table} ALTER COLUMN {column} VARCHAR({width}) NOT NULL"
    return None  # sqlite：不校验长度，无需 ALTER


def apply(engine, actions: list[str], reseed: list[str]) -> None:
    insp = inspect(engine)
    tables = set(insp.get_table_names())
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
                actions.append(
                    f"{table}.{column} 宽度 {have}→{width}（SQLite 不校验长度，跳过 ALTER）"
                )
                continue
            with engine.begin() as conn:
                conn.execute(text(sql))
            actions.append(f"{table}.{column} 宽度 {have}→{width}")
