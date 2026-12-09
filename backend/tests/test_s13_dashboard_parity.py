"""S13-B2 门禁：看板与健康检查必须同源。

背景：`system.py:164` 曾写 `counts["total"] == 2868`，而下一项 `elite` 检查
用的是统一院校表的 39，同一个界面里两个检查项来自两个事实源。

本测试锁定：看板 KPI、院校检查项、健康接口三处数字都来自 `university_stats`，
且不再出现 2868 这类硬编码阈值。
"""

import os
import sys

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import main
from services import university_stats as US
from tests.helpers import ready_headers

c = TestClient(main.app)


def _overview() -> dict:
    resp = c.get("/api/admin/overview", headers=ready_headers(c))
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_dashboard_kpis_match_summary():
    data = _overview()
    stats = US.summary()
    kpis = data["kpis"]
    assert kpis["universities"] == stats["total"]
    assert kpis["benke"] == stats["benke"]
    assert kpis["zhuanke"] == stats["zhuanke"]
    assert kpis["elite_985"] == stats["is_985"]
    assert kpis["elite_211"] == stats["is_211"]


def test_university_check_has_no_magic_threshold():
    data = _overview()
    check = next(item for item in data["checks"] if item["key"] == "universities")
    assert check["status"] == "ok", check
    assert "2893" in check["detail"]
    assert "2868" in check["detail"], "检查项应说明教育部名单口径，否则用户无法解释差额"


def test_elite_check_uses_same_source_as_kpi():
    data = _overview()
    stats = US.summary()
    check = next(item for item in data["checks"] if item["key"] == "elite")
    assert check["status"] == "ok", check
    assert f"985 {stats['is_985']} 所" in check["detail"]
    assert f"211 {stats['is_211']} 所" in check["detail"]


def test_level_dist_sums_to_total():
    data = _overview()
    total = sum(item["value"] for item in data["level_dist"])
    assert total == US.summary()["total"]


def test_tier_dist_sums_to_total():
    data = _overview()
    total = sum(item["value"] for item in data["tier_dist"])
    assert total == US.summary()["total"], "档位分布不可加和到总数，说明混用了两套口径"


def test_province_dist_covers_unknown_bucket():
    data = _overview()
    dist = data["province_dist"]
    stats = US.summary()
    assert sum(item["value"] for item in dist) == stats["total"]
    assert any("未标注" in item["name"] for item in dist)


def test_health_reports_same_numbers():
    payload = c.get("/api/health").json()
    db = payload["database"]
    stats = US.summary()
    assert db["universities"] == stats["total"]
    assert db["count_985"] == stats["is_985"]
    assert db["count_211"] == stats["is_211"]
    assert db["national_count"] == stats["national_count"]
