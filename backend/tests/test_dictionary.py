"""数据字典模块契约（施工图批次 1）。

原型 dict 页 6 类 26 项落地为 GET /dictionary 只读聚合视图。
铁律：值从权威源/源码常量实时读取，不臆造；代码级配置只读，
不留假编辑按钮；可编辑项复用 ground-rules 写入并记 data_changes 审计。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient

import main
from routers.admin import _build_dictionary
from tests.helpers import ready_headers

c = TestClient(main.app)


def test_dictionary_is_six_groups_26_items():
    groups = _build_dictionary()
    assert len(groups) == 6
    assert sum(g["count"] for g in groups) == 26
    assert [g["group"] for g in groups] == [
        "region",
        "edu",
        "exam",
        "biz",
        "content",
        "sys",
    ]


def test_dictionary_thresholds_are_real_source_constants():
    from services import admission as A

    biz = {i["key"]: i for g in _build_dictionary() if g["group"] == "biz" for i in g["items"]}
    assert biz["tier.safety"]["value"] == str(A.SAFETY_RATIO)
    assert biz["tier.match"]["value"] == f"{A.MATCH_HI:.2f}"
    assert biz["tier.reach"]["value"] == f"{A.REACH_HI:.2f}"
    # 阈值是代码常量：只读，且注明需发版
    for k in ("tier.safety", "tier.match", "tier.reach"):
        assert biz[k]["editable"] is False
        assert "代码常量" in biz[k]["source"]


def test_editable_items_map_to_ground_rules_namespace():
    groups = _build_dictionary()
    editable = [i for g in groups for i in g["items"] if i["editable"]]
    # 可编辑项必须有 namespace；只读项必须没有（不留假按钮）
    assert editable, "应有可编辑项（映射已有 ground-rules namespace）"
    for i in editable:
        assert i["namespace"] in {
            "provinces",  # 行政区划行表权威源，走 /api/admin/provinces
            "batch_taxonomy",
            "volunteer_limits",
            "police_registry",
        }
    for g in groups:
        for i in g["items"]:
            if not i["editable"]:
                assert i["namespace"] == "", f"只读项 {i['key']} 不应带 namespace"


def test_roles_enum_reflects_permissions_constants():
    from services import permissions as PERM

    sys_group = next(g for g in _build_dictionary() if g["group"] == "sys")
    role_item = next(i for i in sys_group["items"] if i["key"] == "sys.role")
    for role in PERM.ROLES:
        assert role in role_item["value"]


def test_dictionary_endpoint_requires_auth():
    assert c.get("/api/admin/dictionary").status_code == 401


def test_dictionary_endpoint_returns_payload():
    r = c.get("/api/admin/dictionary", headers=ready_headers(c))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True
    assert body["total_groups"] == 6
    assert body["total_items"] == 26
    assert len(body["groups"]) == 6
