"""迁移步骤共享底座：轻量探测助手 + migration_meta 审计台账。

设计纪律（G8 路径 A）：
- 每个迁移步骤**自带幂等守卫**（列/表/索引探测），不依赖 migration_meta 决定是否执行。
  这样全新库、老库、meta 表缺失/不全的库，行为都与改造前逐字节一致。
- migration_meta 只做「已执行版本审计」（何时、产生了哪些动作），是观测面，不是开关。
- seed 签名失效从 migrate 主流程解耦到 step 显式声明的 reseed_hints，由编排层统一处理。
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    Column,
    MetaData,
    String,
    Table,
    Text,
    inspect,
    select,
)

from ..database import Base

META_TABLE = "migration_meta"

# 台账表用真实 Table 定义，DDL 由方言生成——不再手写建表语句。
# 手写版本是 ``name TEXT NOT NULL DEFAULT ''``，而 **MySQL 不允许 TEXT/BLOB 带默认值**
# （error 1101）:每条迁移都要先建这张表，于是切 MySQL 第一步就整批失败。
# 顺带解决标识符引用（MySQL 里 key/rank/role 等保留字手写 SQL 会语法错误）。
_META = Table(
    META_TABLE,
    MetaData(),
    Column("version", String(32), primary_key=True),
    Column("name", Text, nullable=False),
    Column("applied_at", String(40), nullable=False),
    Column("created_at", String(40), nullable=False),
)


def default_year() -> int:
    return datetime.now(UTC).year


def table_exists(insp, name: str) -> bool:
    return name in insp.get_table_names()


def column_names(insp, table: str) -> set[str]:
    return {c["name"] for c in insp.get_columns(table)}


def baseline_has_year_key(insp) -> bool:
    for con in insp.get_unique_constraints("admission_baselines") or []:
        cols = set(con.get("column_names") or [])
        if cols and "year" in cols:
            return True
    return False


def ensure_meta_table(engine) -> None:
    """幂等创建版本审计表（DDL 由方言生成，MySQL/SQLite/PG 通用）。"""
    _META.create(engine, checkfirst=True)


def record(engine, version: str, name: str, actions: list[str], reseed: list[str]) -> None:
    """记录一次版本执行（upsert：重复执行只更新 applied_at/动作数）。

    历史实现用 ``ON CONFLICT(version) DO UPDATE``：这是 SQLite/PostgreSQL 方言，
    **MySQL 不认（它只有 ON DUPLICATE KEY UPDATE）**，于是每一条迁移在 MySQL 上
    都会在此处报语法错误——切库表现为「建表就没成功」。
    改成「先查后写」，三种方言同一条语句，语义一致。
    """
    now = datetime.now(UTC).isoformat()
    summary = "; ".join(actions) if actions else "(no-op)"
    label = f"{name} | reseed={','.join(reseed)} | {summary}"
    with engine.begin() as conn:
        exists = conn.execute(select(_META.c.version).where(_META.c.version == version)).first()
        if exists:
            conn.execute(
                _META.update().where(_META.c.version == version).values(name=label, applied_at=now)
            )
        else:
            conn.execute(
                _META.insert().values(version=version, name=label, applied_at=now, created_at=now)
            )


def applied_versions(engine) -> set[str]:
    """返回已记录版本集合（供管理端/测试观测，不用于跳过步骤）。"""
    if not table_exists(inspect(engine), META_TABLE):
        return set()
    with engine.begin() as conn:
        rows = conn.execute(select(_META.c.version)).all()
    return {r[0] for r in rows}


def create_all(engine) -> None:
    """确保 ORM 模型全部建表（迁移重建表后复用）。"""
    from .. import models  # noqa: F401

    Base.metadata.create_all(engine)
