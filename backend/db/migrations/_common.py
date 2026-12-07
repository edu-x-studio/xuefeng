"""迁移步骤共享底座：轻量探测助手 + migration_meta 审计台账。

设计纪律（G8 路径 A）：
- 每个迁移步骤**自带幂等守卫**（列/表/索引探测），不依赖 migration_meta 决定是否执行。
  这样全新库、老库、meta 表缺失/不全的库，行为都与改造前逐字节一致。
- migration_meta 只做「已执行版本审计」（何时、产生了哪些动作），是观测面，不是开关。
- seed 签名失效从 migrate 主流程解耦到 step 显式声明的 reseed_hints，由编排层统一处理。
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import inspect, text

from ..database import Base

META_TABLE = "migration_meta"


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
    """幂等创建版本审计表（轻量 DDL，通用 SQLite/PostgreSQL 语法）。"""
    with engine.begin() as conn:
        conn.execute(
            text(
                f"CREATE TABLE IF NOT EXISTS {META_TABLE} ("
                "version VARCHAR(32) PRIMARY KEY, "
                "name TEXT NOT NULL DEFAULT '', "
                "applied_at TEXT NOT NULL, "
                "created_at TEXT NOT NULL)"
            )
        )


def record(engine, version: str, name: str, actions: list[str], reseed: list[str]) -> None:
    """记录一次版本执行（upsert：重复执行只更新 applied_at/动作数）。"""
    now = datetime.now(UTC).isoformat()
    summary = "; ".join(actions) if actions else "(no-op)"
    with engine.begin() as conn:
        conn.execute(
            text(
                f"INSERT INTO {META_TABLE} (version, name, applied_at, created_at) "
                "VALUES (:v, :n, :t, :t) "
                "ON CONFLICT(version) DO UPDATE SET "
                "name=excluded.name, applied_at=excluded.applied_at"
            ),
            {"v": version, "n": f"{name} | reseed={','.join(reseed)} | {summary}", "t": now},
        )


def applied_versions(engine) -> set[str]:
    """返回已记录版本集合（供管理端/测试观测，不用于跳过步骤）。"""
    if not table_exists(inspect(engine), META_TABLE):
        return set()
    with engine.begin() as conn:
        rows = conn.execute(text(f"SELECT version FROM {META_TABLE}")).all()
    return {r[0] for r in rows}


def create_all(engine) -> None:
    """确保 ORM 模型全部建表（迁移重建表后复用）。"""
    from .. import models  # noqa: F401

    Base.metadata.create_all(engine)
