"""G11-B7 门禁：元数据单一来源 + 公安导航合并（真请求 + 静态校验）。"""

import os
import re

os.environ.setdefault("XUEFENG_DB_PATH", "/tmp/xf_test.db")

from fastapi.testclient import TestClient

from main import app
from services import entity_registry as ER
from tests.g11_helpers import role_headers

client = TestClient(app)


def test_entities_meta_matches_registry():
    headers = role_headers("admin")
    resp = client.get("/api/admin/entities/_meta", headers=headers)
    assert resp.status_code == 200, resp.text
    entities = resp.json()["entities"]
    assert set(entities) == set(ER.ENTITIES)
    for key, meta in entities.items():
        assert set(meta["actions"]) == set(ER.ENTITIES[key]["actions"]), key
        assert meta["pk"] == ER.ENTITIES[key]["pk"], key


def test_police_not_a_standalone_nav_item():
    """公安院校不再有独立导航项（并入院校管理身份筛选）。"""
    main_js = os.path.join(os.path.dirname(__file__), "..", "admin", "src", "main.js")
    with open(main_js, encoding="utf-8") as f:
        text = f.read()
    assert 'key: "entity:police"' not in text, "公安院校不应再是独立导航项"
    # 零功能丢失：police 仍经 ENTITY_TAB_OWNER 可达
    assert 'ENTITY_TAB_OWNER["police"]' in text


def test_nav_is_six_groups_eighteen_items():
    """导航组数/入口数锁死（重构前后最容易悄悄长出重复入口）。"""
    main_js = os.path.join(os.path.dirname(__file__), "..", "admin", "src", "main.js")
    with open(main_js, encoding="utf-8") as f:
        text = f.read()
    groups = re.findall(r'key: "[^"]+", label: "[^"]+", items: \[', text)
    items = re.findall(r'\{ key: "[^"]+", label: "[^"]+", icon: "[^"]+", title:', text)
    assert len(groups) == 6, f"导航分组应为 6 组，实际 {len(groups)}"
    # G11-B7 时为 17 项；UI-2D 增设「复核审批」入口后为 18 —— 双人复核若无人能点等于没做
    assert len(items) == 18, f"导航入口应为 18 项，实际 {len(items)}"


def test_dead_pages_removed():
    base = os.path.join(os.path.dirname(__file__), "..", "admin", "src", "pages")
    assert not os.path.exists(os.path.join(base, "lines.js")), "死页 lines.js 应已删除"
    assert not os.path.exists(os.path.join(base, "foundation.js")), "死页 foundation.js 应已删除"
