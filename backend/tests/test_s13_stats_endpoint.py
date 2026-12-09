"""S13-B5 门禁：对外院校规模端点。

前端不再硬编码 2868，改为读 `/api/stats/universities`。本测试固定字段集与取值，
防止有人把它改成另一套口径（例如直接返回 total 冒充名单数）。
"""

import os
import sys

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import main
from services import university_stats as US

c = TestClient(main.app)

EXPECTED_KEYS = {
    "ok",
    "total",
    "national_count",
    "military",
    "is_985",
    "is_211",
    "benke",
    "zhuanke",
    "province_count",
    "degraded",
    "source",
}


def test_stats_endpoint_shape():
    resp = c.get("/api/stats/universities")
    assert resp.status_code == 200
    payload = resp.json()
    assert set(payload) == EXPECTED_KEYS, set(payload) ^ EXPECTED_KEYS
    assert payload["ok"] is True
    assert payload["source"] == "unified_universities"


def test_stats_endpoint_matches_summary():
    payload = c.get("/api/stats/universities").json()
    stats = US.summary()
    assert payload["total"] == stats["total"] == 2893
    assert payload["national_count"] == stats["national_count"] == 2868
    assert payload["military"] == 22
    assert payload["is_985"] == stats["is_985"] == 39
    assert payload["is_211"] == stats["is_211"] == 115
    assert payload["benke"] + payload["zhuanke"] == payload["total"]
    assert payload["province_count"] == 31
    assert payload["degraded"] is False


def test_stats_endpoint_is_cacheable():
    resp = c.get("/api/stats/universities")
    assert "max-age=60" in resp.headers.get("cache-control", "")
