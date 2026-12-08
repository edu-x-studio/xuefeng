"""写路径与事务/缓存语义（G10-B4）。

锁四件事：
1. 写路径已下沉 service——路由模块里不再有"直接 s.add(ORM) + 拼审计"的长分支；
2. 审计走唯一出口 ``audit.record_change``，截断口径统一；
3. 缓存失效只在**提交成功后**执行（失败/回滚时绝不失效，避免用未提交数据回填）；
4. 仓储缓存（30s TTL）已纳入统一失效，后台改完公开接口立即生效。
"""

from __future__ import annotations

import pathlib

import pytest

from db.database import run_after_commit, session_scope


def test_after_commit_runs_only_on_success():
    calls: list[str] = []

    with session_scope() as s:
        run_after_commit(s, lambda: calls.append("committed"))
    assert calls == ["committed"], "提交后回调未执行"

    calls.clear()
    with pytest.raises(RuntimeError), session_scope() as s:
        run_after_commit(s, lambda: calls.append("must_not_run"))
        raise RuntimeError("synthetic rollback")
    assert calls == [], "回滚后仍执行了缓存失效（会把未提交数据当成新值）"


def test_router_layer_no_longer_holds_write_branches():
    """路由层不应再出现按实体类型逐个 setattr 的写分支。"""
    backend = pathlib.Path(__file__).resolve().parents[1]
    common = (backend / "routers/admin_routes/_common.py").read_text(encoding="utf-8")
    assert "setattr(row" not in common, "写分支又回到路由层了（应放 services/entity_write.py）"
    assert "entity_write" in common, "路由层未委托给 entity_write"

    entity_write = (backend / "services/entity_write.py").read_text(encoding="utf-8")
    assert "audit.record_change" in entity_write
    assert "run_after_commit" in entity_write, "缓存失效必须挂在提交后"


def test_audit_truncates_consistently():
    from services.audit import MAX_FIELD_CHARS, record_change

    with session_scope() as s:
        row = record_change(
            s,
            dataset="majors",
            action="patch",
            entity=1,
            field="view",
            new_value="x" * (MAX_FIELD_CHARS + 50),
            reason="r",
            operator="tester",
        )
        assert len(row.new_value) == MAX_FIELD_CHARS
        assert row.entity == "1", "entity 必须 str 归一（历史混用 int/str）"


def test_repository_cache_registered():
    """db.repository 的 TTL 缓存必须能被统一失效发现。"""
    from db import repository as repo
    from services import cache

    cleared = cache.invalidate_all()
    assert cleared["ok"], cleared.get("errors")
    assert "db.repository" in cleared["cleared"]
    assert callable(repo.invalidate)


def test_dispatch_covers_all_entity_kinds():
    """补全写路径的各分支（含拒绝路径），避免只测到 opinion 一条线。"""
    from services import entity_write as EW

    # 不支持在线写的实体：明确拒绝
    assert EW.dispatch("university", "x", {}, operator="t", reason="r", mode="edit")["ok"] is False
    # 行不存在：返回 ok=False 而不是抛异常（前端按 error 提示）
    for key in ("opinion", "diagnose", "resource"):
        out = EW.dispatch(key, "no-such-row", {}, operator="t", reason="r", mode="edit")
        assert out["ok"] is False, key
    # content_source：不存在则新建（首写合法）
    out = EW.dispatch(
        "content_source", "demo_field", {"value": "v1"}, operator="t", reason="r", mode="edit"
    )
    assert out["ok"] is True
    # 再写一次走更新分支（old_value 非空）
    out = EW.dispatch(
        "content_source", "demo_field", {"value": "v2"}, operator="t", reason="r", mode="edit"
    )
    assert out["ok"] is True
