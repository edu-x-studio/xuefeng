"""schema 快照工具：把数据库结构抽成可比较的规范形（G10-B3）。

不直接比对 DDL 文本：SQLite 对同一模型的建表语句在不同版本会有空白/类型写法差异，
比对结构（表 → 列 → 索引 → 唯一约束）才稳定。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import inspect


def describe(engine) -> dict[str, Any]:
    """返回 ``{"tables": {表名: {...}}}``，全部有序，便于 JSON 落盘与 diff。"""
    insp = inspect(engine)
    tables: dict[str, Any] = {}
    for name in sorted(insp.get_table_names()):
        if name.startswith("sqlite_"):
            continue
        columns = [
            {
                "name": col["name"],
                "type": str(col["type"]).upper(),
                "nullable": bool(col["nullable"]),
            }
            for col in insp.get_columns(name)
        ]
        indexes = [
            {
                "name": idx["name"] or "",
                "columns": list(idx["column_names"]),
                "unique": bool(idx["unique"]),
            }
            for idx in insp.get_indexes(name)
        ]
        uniques = [
            {"name": con["name"] or "", "columns": list(con["column_names"])}
            for con in insp.get_unique_constraints(name)
        ]
        tables[name] = {
            "columns": sorted(columns, key=lambda c: c["name"]),
            "indexes": sorted(indexes, key=lambda i: (i["name"], i["columns"])),
            "uniques": sorted(uniques, key=lambda u: (u["name"], u["columns"])),
            "primary_key": list(insp.get_pk_constraint(name).get("constrained_columns") or []),
        }
    return {"tables": tables}


# 迁移编排自身创建的表，不在 ORM 模型里（属于基础设施，不算漂移）
INFRA_TABLES = {"migration_meta"}


def diff(
    expected: dict[str, Any],
    actual: dict[str, Any],
    *,
    check_nullable: bool = True,
) -> list[str]:
    """输出人类可读差异（只报差异，不抛异常）。

    ``check_nullable=False`` 用于「老库升级」场景：历史迁移用
    ``ALTER TABLE ... ADD COLUMN x TYPE DEFAULT v`` 加的列在 SQLite 上是可空的，
    而模型声明 NOT NULL——这是既有的、已知的轻度漂移（写入路径始终显式赋值），
    结构比对只验列名/类型，可空性由「新库快照锁」保证。
    """
    problems: list[str] = []
    exp_tables = expected["tables"]
    act_tables = actual["tables"]
    for name in sorted(set(exp_tables) - set(act_tables)):
        problems.append(f"缺表：{name}")
    for name in sorted(set(act_tables) - set(exp_tables) - INFRA_TABLES):
        problems.append(f"多表：{name}")
    for name in sorted(INFRA_TABLES & set(exp_tables)):
        problems.append(f"快照不应包含基础设施表：{name}")
    for name in sorted(set(exp_tables) & set(act_tables)):
        e, a = exp_tables[name], act_tables[name]
        e_cols = {c["name"]: c for c in e["columns"]}
        a_cols = {c["name"]: c for c in a["columns"]}
        for col in sorted(set(e_cols) - set(a_cols)):
            problems.append(f"{name}.{col}：缺列")
        for col in sorted(set(a_cols) - set(e_cols)):
            problems.append(f"{name}.{col}：多列（模型有、迁移没加？）")
        for col in sorted(set(e_cols) & set(a_cols)):
            if e_cols[col]["type"] != a_cols[col]["type"]:
                problems.append(
                    f"{name}.{col}：类型 {a_cols[col]['type']} != 快照 {e_cols[col]['type']}"
                )
            if check_nullable and e_cols[col]["nullable"] != a_cols[col]["nullable"]:
                problems.append(f"{name}.{col}：可空性不一致")
        e_idx = {(i["name"], tuple(i["columns"]), i["unique"]) for i in e["indexes"]}
        a_idx = {(i["name"], tuple(i["columns"]), i["unique"]) for i in a["indexes"]}
        for item in sorted(e_idx - a_idx):
            problems.append(f"{name}：缺索引 {item}")
        for item in sorted(a_idx - e_idx):
            problems.append(f"{name}：多索引 {item}")
        e_uni = {(u["name"], tuple(u["columns"])) for u in e["uniques"]}
        a_uni = {(u["name"], tuple(u["columns"])) for u in a["uniques"]}
        for item in sorted(e_uni - a_uni):
            problems.append(f"{name}：缺唯一约束 {item}")
        for item in sorted(a_uni - e_uni):
            problems.append(f"{name}：多唯一约束 {item}")
    return problems
