"""有序数据库迁移脚本（G8 路径 A：保留手写迁移，结构化为有序脚本）。

设计：
- STEPS 是有序 (version, name, apply) 三元组，按 version 升序执行；
- 每个 step 自带幂等守卫（列/表探测），与是否记录 meta 无关 —— 保证全新库、
  老库、meta 缺失库的行为与拆分前逐字节一致；
- apply_reseed 把 step 声明的 seed 失效集中处理（seed/migrate 职责解耦）：
  迁移只改结构 + 声明「哪些数据集需重播种」，编排层统一删 seed_sig 键。
"""

from __future__ import annotations

from sqlalchemy import column, inspect, table

from . import (
    m001_admission_rebuild,
    m002_admission_columns,
    m003_admin_users,
    m004_source_artifacts,
    m005_school_lines,
    m006_employment_reports,
    m007_majors,
    m008_admin_active,
    m009_todo_tasks,
    m010_approvals,
    m011_string_widths,
    m012_artifact_dedupe_key,
    m013_governance_columns,
    m014_normalize_source_tier,
    m015_provinces,
)
from ._common import (
    META_TABLE,
    applied_versions,
    create_all,
    ensure_meta_table,
    record,
)

# 有序迁移步骤（version 升序即执行顺序）
STEPS = [
    (m001_admission_rebuild.VERSION, m001_admission_rebuild.NAME, m001_admission_rebuild.apply),
    (m002_admission_columns.VERSION, m002_admission_columns.NAME, m002_admission_columns.apply),
    (m003_admin_users.VERSION, m003_admin_users.NAME, m003_admin_users.apply),
    (m004_source_artifacts.VERSION, m004_source_artifacts.NAME, m004_source_artifacts.apply),
    (m005_school_lines.VERSION, m005_school_lines.NAME, m005_school_lines.apply),
    (m006_employment_reports.VERSION, m006_employment_reports.NAME, m006_employment_reports.apply),
    (m007_majors.VERSION, m007_majors.NAME, m007_majors.apply),
    (m008_admin_active.VERSION, m008_admin_active.NAME, m008_admin_active.apply),
    (m009_todo_tasks.VERSION, m009_todo_tasks.NAME, m009_todo_tasks.apply),
    (m010_approvals.VERSION, m010_approvals.NAME, m010_approvals.apply),
    (m011_string_widths.VERSION, m011_string_widths.NAME, m011_string_widths.apply),
    (
        m012_artifact_dedupe_key.VERSION,
        m012_artifact_dedupe_key.NAME,
        m012_artifact_dedupe_key.apply,
    ),
    (
        m013_governance_columns.VERSION,
        m013_governance_columns.NAME,
        m013_governance_columns.apply,
    ),
    (
        m014_normalize_source_tier.VERSION,
        m014_normalize_source_tier.NAME,
        m014_normalize_source_tier.apply,
    ),
    (
        m015_provinces.VERSION,
        m015_provinces.NAME,
        m015_provinces.apply,
    ),
]


def apply_reseed(engine, reseed: list[str]) -> None:
    """集中处理 seed 签名失效（迁移不直接写 seed 域的表键）。

    历史实现是 ``DELETE FROM settings WHERE key IN (...)``：``key`` 在 MySQL 里是
    保留字，未加引号直接语法错误（SQLite/PG 恰好都允许）。改用 Core 表构造，
    标识符按方言加引号，值走绑定参数。
    """
    targets = sorted(set(reseed))
    if not targets:
        return
    if "settings" not in inspect(engine).get_table_names():
        return
    settings = table("settings", column("key"))
    with engine.begin() as conn:
        conn.execute(
            settings.delete().where(settings.c.key.in_([f"seed_sig:{t}" for t in targets]))
        )


def run_steps(engine) -> dict:
    """执行全部有序步骤，返回聚合结果（供 migrate.py 编排）。"""
    ensure_meta_table(engine)
    actions: list[str] = []
    reseed: list[str] = []

    # 原 migrate() 在重建分支后无条件 create_all 一次；此处等价保留。
    create_all(engine)

    for version, name, apply in STEPS:
        apply(engine, actions, reseed)
        record(engine, version, name, actions, reseed)

    apply_reseed(engine, reseed)

    return {
        "ok": True,
        "actions": actions,
        "migrated": bool(actions),
        "versions": sorted(applied_versions(engine)),
        "reseed": sorted(set(reseed)),
    }


__all__ = [
    "STEPS",
    "META_TABLE",
    "run_steps",
    "ensure_meta_table",
    "applied_versions",
]
