"""启动生命周期与就绪校验（G10-B3）。

锁三件事：
1. 数据库初始化只在启动时发生——import ``main`` 不再建库/播种（副作用归零）；
2. 迁移失败默认**拒绝启动**（fail-fast），只有显式 ``XUEFENG_ALLOW_DEGRADED_DB=1`` 才降级；
3. ``/api/health/ready`` 把 schema 版本算进就绪判定（迁移半途失败不能报 ready）。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import main


def test_import_does_not_touch_database(tmp_path, monkeypatch):
    """import main 不应产生数据库文件（初始化已移入 lifespan）。"""
    db = tmp_path / "should_not_exist.db"
    monkeypatch.setenv("XUEFENG_DB_PATH", str(db))
    monkeypatch.delenv("XUEFENG_DATABASE_URL", raising=False)

    from db.database import reset_engine

    reset_engine()
    assert not db.exists(), "import 阶段就建了库，说明初始化又回到了模块级"

    main.bootstrap()
    assert db.exists(), "bootstrap 未建库"
    reset_engine()


def test_migration_failure_refuses_start(tmp_path, monkeypatch):
    """迁移抛错 → 启动失败（不再静默带病运行）。"""
    monkeypatch.setenv("XUEFENG_DB_PATH", str(tmp_path / "fail.db"))
    monkeypatch.delenv("XUEFENG_DATABASE_URL", raising=False)
    monkeypatch.delenv("XUEFENG_ALLOW_DEGRADED_DB", raising=False)

    from db.database import init_db, reset_engine

    reset_engine()

    def boom() -> dict:
        raise RuntimeError("synthetic migration failure")

    monkeypatch.setattr("db.migrate.migrate", boom)
    with pytest.raises(RuntimeError, match="数据库迁移失败"):
        init_db(seed=False)
    reset_engine()


def test_degraded_mode_is_explicit(tmp_path, monkeypatch):
    """显式开启降级后，迁移失败只记录不阻断（排障用）。"""
    monkeypatch.setenv("XUEFENG_DB_PATH", str(tmp_path / "deg.db"))
    monkeypatch.setenv("XUEFENG_ALLOW_DEGRADED_DB", "1")
    monkeypatch.delenv("XUEFENG_DATABASE_URL", raising=False)

    from db.database import init_db, reset_engine

    reset_engine()

    def boom() -> dict:
        raise RuntimeError("synthetic migration failure")

    monkeypatch.setattr("db.migrate.migrate", boom)
    result = init_db(seed=False)
    assert result["migration"]["ok"] is False
    reset_engine()


def test_ready_reports_schema_versions():
    """/api/health/ready 必须带上 schema 版本与缺失清单。"""
    client = TestClient(main.app)
    payload = client.get("/api/health/ready").json()
    assert payload["checks"]["schema"]["ok"] is True
    assert payload["checks"]["schema"]["missing"] == []
    assert payload["checks"]["schema"]["applied"], "未读到 migration_meta 版本"
