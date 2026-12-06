"""批1：统一实体注册表 + 统一 API 测试。

覆盖：
- 注册表是静态配置（不建表、零迁移）
- 5 试点实体可加载、可分页、结构统一
- 血统硬约束：无有效来源时 cannot verify（专业补码路径）
- 统一 API 鉴权 / health 端点
"""
import os

os.environ.setdefault("XUEFENG_DB_PATH", "/tmp/xf_test.db")

import pytest
from fastapi.testclient import TestClient

from main import app
from services import entity_registry as ER

client = TestClient(app)


def _admin_headers():
    from tests.helpers import ready_headers
    return ready_headers(client)


# ---------------------------------------------------------------- 注册表结构

def test_registry_is_static_config_no_db_table():
    """注册表是代码内 dict，实体清单非空且字段齐全。"""
    entities = ER.list_entities()
    assert entities
    keys = {e["key"] for e in entities}
    assert {"university", "major", "school_line", "control_line", "military_claim"} <= keys
    for e in entities:
        assert {"key", "label", "domain", "pk", "actions"} <= set(e)
        assert isinstance(e["actions"], list)


def test_registry_unknown_entity_returns_error():
    r = ER.load("__not_exist__")
    assert r["ok"] is False
    assert "未知实体" in r["error"]
    assert ER.get("__not_exist__") is None


def test_load_unified_shape():
    """每个实体 load 返回统一契约。"""
    for key in ("university", "major", "control_line", "military_claim"):
        r = ER.load(key, page=1, page_size=5)
        assert r["ok"] is True, (key, r)
        assert {"items", "total", "page", "pages", "provenance", "actions", "pk"} <= set(r)
        assert len(r["items"]) <= 5
        assert isinstance(r["total"], int)


def test_load_pagination():
    r1 = ER.load("university", page=1, page_size=3)
    r2 = ER.load("university", page=2, page_size=3)
    assert r1["ok"] and r2["ok"]
    assert len(r1["items"]) == 3
    assert r1["items"][0] != r2["items"][0]


def test_load_keyword_filter():
    r = ER.load("university", q="北京大学", page=1, page_size=20)
    assert r["ok"]
    assert r["total"] >= 1
    assert any("北京大学" in str(row.get("name", "")) for row in r["items"])


def test_detail_provenance_shape():
    r = ER.detail("major", "中医学")
    assert r["ok"] is True
    assert r["entity"] == "major"
    assert "provenance" in r
    assert {"tier", "source_url", "sha256", "can_verify"} <= set(r["provenance"])


def test_detail_missing_entity():
    r = ER.detail("major", "__none__")
    assert r["ok"] is False


# ---------------------------------------------------------------- 血统硬约束

def test_major_verify_rejects_empty_codes():
    """无有效官方代码却要清除待核标记 → 被原 service 硬拒绝（不臆造）。"""
    from services import major_catalog as MC
    result = MC.set_codes("中医学", codes=[""], needs_verification=False,
                          operator="tester")
    assert result["ok"] is False
    assert "不能清除待核" in result["error"]


# ---------------------------------------------------------------- 统一 API

def test_entities_endpoint_requires_auth():
    assert client.get("/api/admin/entities").status_code == 401


def test_entities_endpoint():
    r = client.get("/api/admin/entities", headers=_admin_headers())
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] and data["entities"]
    assert "domains" in data


def test_entity_list_endpoint():
    r = client.get("/api/admin/entities/major?page=1&page_size=5",
                   headers=_admin_headers())
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] and len(data["items"]) <= 5


def test_entity_detail_endpoint():
    r = client.get("/api/admin/entities/major/%E4%B8%AD%E5%8C%BB%E5%AD%A6",
                   headers=_admin_headers())
    assert r.status_code == 200
    assert r.json()["ok"] is True


def test_entity_unknown_endpoint_404():
    r = client.get("/api/admin/entities/__none__", headers=_admin_headers())
    assert r.status_code in (200, 404)
    # loader 未知实体时返回 ok:false（不抛 500）
    assert r.status_code == 200 and r.json()["ok"] is False


def test_health_endpoint():
    r = client.get("/api/admin/health", headers=_admin_headers())
    assert r.status_code == 200
    data = r.json()
    assert data["ok"]
    assert {"uptime_seconds", "requests", "errors", "slow"} <= set(data["health"])


def test_write_unsupported_entity_rejected():
    """只读实体（如 university）在线编辑被拒，提示走作业入口。"""
    r = client.post("/api/admin/entities/university/4111010001",
                    json={"payload": {}}, headers=_admin_headers())
    assert r.status_code == 400
    assert "不支持" in r.json()["detail"]
