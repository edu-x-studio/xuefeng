"""G3 验收：统一缓存失效 + 请求级会话依赖。"""

import contextlib

from sqlalchemy import text

from services import cache as CACHE


def test_cache_invalidate_all_discovers_and_clears():
    """invalidate_all 发现并调用所有服务的 invalidate_cache，且幂等。"""
    result = CACHE.invalidate_all()
    assert result["ok"] is True, result
    assert any("school_lines" in n for n in result["cleared"]), result["cleared"]
    assert any("major_catalog" in n for n in result["cleared"]), result["cleared"]
    # 再调一次仍 ok（幂等）
    assert CACHE.invalidate_all()["ok"] is True


def test_cache_register_custom_invalidator():
    """显式注册自定义失效函数被纳入。"""
    calls = []
    CACHE.register("test.custom", lambda: calls.append(1))
    try:
        out = CACHE.invalidate_all(include_discovery=False)
        assert "test.custom" in out["cleared"]
        assert calls == [1]
    finally:
        CACHE.unregister("test.custom")


def test_cache_error_isolated():
    """单个失效函数抛错不影响其余，错误被收集。"""

    def boom():
        raise RuntimeError("boom")

    CACHE.register("test.boom", boom)
    CACHE.register("test.ok", lambda: None)
    try:
        out = CACHE.invalidate_all(include_discovery=False)
        assert out["ok"] is False
        assert "test.boom" in out["errors"]
        assert "test.ok" in out["cleared"]
    finally:
        CACHE.unregister("test.boom")
        CACHE.unregister("test.ok")


def test_get_session_yields_reusable_session():
    """get_session 依赖产出可用 Session，同一生成器内是同一实例。"""
    from db.deps import get_session

    gen = get_session()
    s1 = next(gen)
    assert s1 is not None
    assert s1.execute(text("SELECT 1")).scalar() == 1
    with contextlib.suppress(StopIteration):
        next(gen)
