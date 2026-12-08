"""可观测性（G10-B6）：指标要有维度，日志要能串起来。

历史状态：/metrics 只有 5 个全局计数器，"平均耗时"一个数——看不出是哪个路由慢、
慢在 4xx 还是 5xx。本测试锁三件事：
1. 有按 route 模板打标的直方图与计数器；
2. 打的是模板不是原始 path（否则 /entities/major 与 /entities/opinion 各占一个标签）；
3. 配置令牌后 /metrics 需授权。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import main


def test_metrics_expose_histogram_with_route_label():
    c = TestClient(main.app)
    c.get("/api/health/live")
    c.get("/api/health/live")
    text = c.get("/metrics").text
    assert "xuefeng_http_request_duration_seconds" in text
    assert (
        'xuefeng_http_request_duration_seconds_bucket{le="0.005",method="GET",route="/api/health/live",status="200"}'
        in text
    )
    assert "xuefeng_http_requests_total{" in text
    # 原有手写指标保持兼容（既有抓取不受影响）
    assert "xuefeng_up 1" in text
    assert "xuefeng_uptime_seconds" in text


def test_metrics_use_route_template_not_raw_path():
    """带路径参数的请求，标签必须是模板。"""
    from services import observability as OBS

    c = TestClient(main.app)
    # 公开端点没有路径参数，用管理端 401 路径也足以覆盖模板机制
    c.get("/api/admin/entities/whatever?page=1")
    text = OBS.prometheus()
    assert 'route="/api/admin/entities/{key}"' in text, "标签用的是原始 path，基数会爆炸"
    assert 'route="/api/admin/entities/whatever"' not in text


def test_metrics_token_guard(monkeypatch):
    monkeypatch.setenv("XUEFENG_METRICS_TOKEN", "s3cret-token")
    c = TestClient(main.app)
    assert c.get("/metrics").status_code == 403
    ok = c.get("/metrics", headers={"Authorization": "Bearer s3cret-token"})
    assert ok.status_code == 200
    assert "xuefeng_up 1" in ok.text
