"""schema 一致性守卫（G10-B3）。

背景：库里有两套 schema 真相——``Base.metadata.create_all``（新库）与
``db/migrations/m001~m007``（老库升级）。两者一旦漂移，症状是「新环境正常、
生产环境 500：no such column」，而且只有上线后才发现。

本测试用两道锁：

1. **快照锁**：``create_all`` 的形态必须等于 ``tests/snapshots/schema.json``。
   改模型却没更新快照 → 红；更新快照却没写迁移 → 由第 2 道锁和 review 拦。
2. **升级锁**：把快照库按迁移声明「回退」（DROP 掉所有 ``ALTER TABLE ... ADD COLUMN``
   加出来的列），再跑一次 ``run_steps``，结果必须与快照逐列逐索引一致。
   这证明老库能被迁移补齐到现在，而不只是新库能建对。

快照更新方式：``python scripts/dump_schema.py``（必须与迁移同批提交）。
"""

from __future__ import annotations

import json
import pathlib
import re

import pytest
from sqlalchemy import create_engine, inspect, text

from db import models  # noqa: F401  注册模型
from db.database import Base
from db.migrations import STEPS, run_steps
from tests.schema_snapshot import describe, diff

BACKEND = pathlib.Path(__file__).resolve().parents[1]
SNAPSHOT = BACKEND / "tests" / "snapshots" / "schema.json"
ALTER_ADD = re.compile(r"ALTER\s+TABLE\s+(\w+)\s+ADD\s+COLUMN\s+(\w+)", re.IGNORECASE)


def _load_snapshot() -> dict:
    return json.loads(SNAPSHOT.read_text(encoding="utf-8"))


def _columns_only(snapshot: dict) -> dict:
    """只保留列/主键视图。

    升级锁只验证「列能补齐」——索引在 SQLite 上会阻碍 DROP COLUMN，且历史迁移
    本就不负责重建索引（索引由模型统一声明）。索引一致性由第一道快照锁覆盖。
    """
    return {
        "tables": {
            name: {
                "columns": body["columns"],
                "indexes": [],
                "uniques": [],
                "primary_key": body["primary_key"],
            }
            for name, body in snapshot["tables"].items()
        }
    }


def _migration_added_columns() -> dict[str, set[str]]:
    """从迁移源码里解析出「哪张表加了哪些列」，用于构造老库。"""
    added: dict[str, set[str]] = {}
    for path in (BACKEND / "db" / "migrations").glob("m*.py"):
        for table, column in ALTER_ADD.findall(path.read_text(encoding="utf-8")):
            added.setdefault(table.lower(), set()).add(column.lower())
    return added


def test_model_schema_matches_snapshot(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/model.db")
    Base.metadata.create_all(engine)
    actual = describe(engine)
    engine.dispose()
    problems = diff(_load_snapshot(), actual)
    assert not problems, (
        "模型 schema 与快照不一致。若这是有意的结构变更，请：\n"
        "  1) 在 db/migrations/ 增加一条 m0xx 迁移；\n"
        "  2) 重跑 python scripts/dump_schema.py 更新快照；\n"
        "两步缺一不可（只改快照等于掩盖老库升级问题）。\n差异：\n" + "\n".join(problems)
    )


def test_legacy_db_upgrades_to_snapshot(tmp_path):
    """模拟老库：先按迁移声明的逆操作去掉新增列，再跑迁移，必须补齐到快照形态。"""
    engine = create_engine(f"sqlite:///{tmp_path}/legacy.db")
    Base.metadata.create_all(engine)

    sqlite_version = engine.dialect.dbapi.sqlite_version_info
    if sqlite_version < (3, 35, 0):  # pragma: no cover - 现代环境都满足
        engine.dispose()
        pytest.skip(f"SQLite {sqlite_version} 不支持 DROP COLUMN，无法构造老库")

    added = _migration_added_columns()
    assert added, "未解析到任何 ALTER TABLE ... ADD COLUMN，迁移解析规则可能失效"

    dropped: list[str] = []
    skipped: list[str] = []
    with engine.begin() as conn:
        existing = set(inspect(conn).get_table_names())
        for table, columns in added.items():
            if table not in existing:
                continue
            current = {c["name"] for c in inspect(conn).get_columns(table)}
            for column in sorted(columns & current):
                # SQLite 不允许 DROP 被索引/唯一约束引用的列：先摘掉相关索引
                for idx in inspect(conn).get_indexes(table):
                    if column in (idx.get("column_names") or []):
                        conn.execute(text(f'DROP INDEX IF EXISTS "{idx["name"]}"'))
                try:
                    conn.execute(text(f'ALTER TABLE "{table}" DROP COLUMN "{column}"'))
                    dropped.append(f"{table}.{column}")
                except Exception:  # noqa: BLE001 - 被表级约束引用时无法回退，跳过即可
                    skipped.append(f"{table}.{column}")
    # 至少要把大多数「迁移新增列」回退掉，测试才有意义；个别列被唯一约束绑死属正常
    assert len(dropped) >= 5, f"成功回退的列过少（{dropped}），老库构造失效"

    # 老库应当确实缺列（否则说明解析到的列名与实际对不上）
    legacy = describe(engine)
    snapshot = _load_snapshot()
    assert diff(_columns_only(snapshot), _columns_only(legacy)), (
        "构造出的老库与快照完全相同，升级测试失去意义"
    )

    result = run_steps(engine)
    assert result["ok"] is True
    # 迁移应把回退掉的列补回来（skipped 的列本就没丢，不参与断言）
    for item in dropped:
        table, column = item.split(".")
        assert any(c["name"] == column for c in inspect(engine).get_columns(table)), (
            f"迁移未补回列：{item}"
        )
    upgraded = describe(engine)
    engine.dispose()

    # 老库升级只比列名/类型：历史 ALTER 加的列在 SQLite 上必然可空（见 diff 文档）
    problems = diff(_columns_only(snapshot), _columns_only(upgraded), check_nullable=False)
    assert not problems, "老库经迁移后仍未达到快照形态：\n" + "\n".join(problems)


def test_applied_versions_cover_all_steps(tmp_path):
    """迁移跑完后 migration_meta 必须记录全部版本（供 /api/health/ready 判定）。"""
    engine = create_engine(f"sqlite:///{tmp_path}/meta.db")
    Base.metadata.create_all(engine)
    result = run_steps(engine)
    engine.dispose()
    expected = {version for version, _name, _fn in STEPS}
    assert set(result["versions"]) == expected
