"""G9 分层健康探针与指标测试。"""

import re

from fastapi.testclient import TestClient

import main

c = TestClient(main.app)


def test_liveness_probe_does_not_touch_db():
    r = c.get("/api/health/live")
    assert r.status_code == 200
    j = r.json()
    assert j["status"] == "live" and j["ok"] is True
    assert "db" not in j  # 存活探针不暴露 DB 状态


def test_readiness_probe_ok_in_seeded_test_db():
    # conftest 会话夹具已 init_db(seed=True)，universities/majors 均就绪
    r = c.get("/api/health/ready")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["status"] == "ready" and j["ok"] is True
    assert j["checks"]["db"]["universities"] > 0
    assert j["checks"]["seed"]["majors"] > 0


def test_readiness_probe_returns_503_when_db_unavailable(monkeypatch):
    """DB 探测抛异常时必须是 503，不能 500 或抛出。"""
    import routers.public.health as H

    def boom(*a, **k):
        raise RuntimeError("db down")

    # monkeypatch repository.university_counts 让探针内部导入后拿到失败实现
    from db import repository as repo

    monkeypatch.setattr(repo, "university_counts", boom)
    try:
        r = c.get("/api/health/ready")
        assert r.status_code == 503, r.text
        j = r.json()
        assert j["status"] == "not_ready" and j["ok"] is False
        assert j["checks"]["db"]["ok"] is False
    finally:
        monkeypatch.undo()


def test_metrics_prometheus_format():
    c.get("/api/majors")  # 制造一次请求，确保计数 > 0
    r = c.get("/metrics")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/plain")
    body = r.text
    for name in (
        "xuefeng_up",
        "xuefeng_requests_total",
        "xuefeng_errors_total",
        "xuefeng_slow_requests_total",
        "xuefeng_uptime_seconds",
    ):
        assert re.search(rf"^{name} \d+", body, re.M), f"缺少指标 {name}"
    assert "xuefeng_up 1" in body


def test_request_id_propagates_to_probes():
    r = c.get("/api/health/live", headers={"X-Request-ID": "probe-123"})
    assert r.headers.get("X-Request-ID") == "probe-123"
