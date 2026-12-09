"""G8 迁移治理测试：有序脚本 + migration_meta 审计 + 幂等 + 老库升级路径。

用 monkeypatch 隔离到临时库，不污染全局测试库；每条路径自验证。
"""

import os

import pytest
from sqlalchemy import inspect, text

from db import models  # noqa: F401  注册模型
from db.database import Base, get_engine, reset_engine
from db.migrate import migrate
from db.migrations import STEPS, applied_versions


@pytest.fixture
def temp_db(monkeypatch, tmp_path):
    """每个用例独占一个空库，结束释放引擎。"""
    db_path = str(tmp_path / "mig.db")
    monkeypatch.setenv("XUEFENG_DB_PATH", db_path)
    monkeypatch.delenv("XUEFENG_DATABASE_URL", raising=False)
    reset_engine()
    yield db_path
    reset_engine()


def _expected_versions() -> list[str]:
    """期望的版本序列：从 001 起连续、无断号。

    不写死 1..N：每加一条迁移都要改测试的话，这条门禁迟早被"顺手改绿"。
    断号才是真问题（meta 表按版本号判定 schema 是否齐全）。
    """
    return [f"{i:03d}" for i in range(1, len(STEPS) + 1)]


def test_steps_ordered_and_versioned():
    versions = [v for v, _, _ in STEPS]
    assert versions == sorted(versions)
    assert versions == _expected_versions()
    for _, name, apply in STEPS:
        assert name and callable(apply)


def test_fresh_db_migrate_is_idempotent(temp_db):
    engine = get_engine()
    Base.metadata.create_all(engine)
    r1 = migrate()
    r2 = migrate()
    assert r1["ok"] and r2["ok"]
    assert r2["actions"] == [], "第二次迁移应零动作（幂等）"
    assert r2["migrated"] is False
    assert r2["versions"] == _expected_versions()


def test_migration_meta_table_records_versions(temp_db):
    engine = get_engine()
    Base.metadata.create_all(engine)
    migrate()
    assert "migration_meta" in inspect(engine).get_table_names()
    with engine.begin() as conn:
        rows = conn.execute(text("SELECT version, name, applied_at FROM migration_meta")).all()
    assert len(rows) == len(STEPS)
    assert all(r[2] for r in rows), "applied_at 不得为空"
    assert applied_versions(engine) == set(_expected_versions())


def test_legacy_baseline_upgrade(temp_db):
    """老唯一键 (province,subject,tier) → 重建为按年共存，原 year 退化为 source_year。"""
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE admission_baselines ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, year INTEGER DEFAULT 0, "
                "province VARCHAR(32), subject VARCHAR(16), tier VARCHAR(16), "
                "min_score INTEGER DEFAULT 0, min_rank INTEGER DEFAULT 0, "
                "data_source VARCHAR(16) DEFAULT 'estimated', line VARCHAR(64) DEFAULT '', "
                "school VARCHAR(128) DEFAULT '', source_url VARCHAR(512) DEFAULT '', "
                "updated_at DATETIME, UNIQUE (province, subject, tier))"
            )
        )
        conn.execute(
            text(
                "INSERT INTO admission_baselines (year, province, subject, tier, min_score, min_rank) "
                "VALUES (2024, '河南', '理科', '一本', 600, 10000)"
            )
        )
    result = migrate()
    assert any("重建为按年份共存" in a for a in result["actions"])
    assert "admission" in result["reseed"]
    with engine.begin() as conn:
        row = conn.execute(
            text(
                "SELECT year, source_year, province, tier, min_score, min_rank FROM admission_baselines"
            )
        ).one()
    assert list(row) == [2024, 2024, "河南", "一本", 600, 10000]
    # 老表已删、索引无残留
    assert "admission_baselines_legacy" not in inspect(engine).get_table_names()


def test_reseed_invalidation_decoupled(temp_db):
    """老库补列后，seed_sig 键由编排层统一失效（migrate 结果声明 reseed）。"""
    engine = get_engine()
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM settings WHERE key LIKE 'seed_sig:%'"))
        for t in ("content", "major_catalog", "admission"):
            conn.execute(
                text(
                    "INSERT INTO settings(key, value, updated_at) VALUES (:k, 'x', CURRENT_TIMESTAMP)"
                ),
                {"k": f"seed_sig:{t}"},
            )
    # 造缺列 majors：删掉治理列模拟老库
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE majors DROP COLUMN expires_at"))
    result = migrate()
    assert "content" in result["reseed"]
    with engine.begin() as conn:
        remaining = {
            r[0]
            for r in conn.execute(
                text("SELECT key FROM settings WHERE key LIKE 'seed_sig:%'")
            ).all()
        }
    assert "seed_sig:content" not in remaining
