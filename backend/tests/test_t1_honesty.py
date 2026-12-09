"""T1 门禁：数据诚实三件套。

A1 管理端「985·211」身份视图与看板 KPI 曾同屏打架：tab 显示 112
（in_elite_list，含 2 个聚合条目、不含 5 所分校），看板显示 211 115
（排除聚合条目、含 5 所分校）。两个数各自都有依据，但同屏不解释就是矛盾。
本测试锁定：tab 过滤与计数都走看板口径 115，官方清单 112 单列为解释项。

A2 对外描述（OpenAPI / 同步目标标签）不得继续写 2868/1308 的旧总量，
否则第三方按文档接入拿到的数与接口实际返回对不上。
"""

import os
import sys

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import main
from services import university_stats as US
from tests.helpers import ready_headers

c = TestClient(main.app)


def test_identity_counts_elite_follows_dashboard():
    j = c.get("/api/admin/universities/identity-counts", headers=ready_headers(c)).json()
    stats = US.summary()
    assert j["elite"] == stats["is_211"] == 115, "身份视图的 985/211 必须与看板同数"
    assert j["elite_official"] == 112, "官方精英清单 112 是另一个口径，单列保留"
    # 差额必须能对上：多出的分校 - 少掉的聚合条目
    assert j["elite_branch_only"] == 5 and j["elite_aggregate_only"] == 2
    assert j["elite"] - j["elite_official"] == (
        j["elite_branch_only"] - j["elite_aggregate_only"]
    ), "口径差额与解释文案必须自洽，不能各写各的"
    assert "聚合条目" in j["note"] and "分校" in j["note"], "差额必须有可解释文案"


def test_elite_identity_filter_matches_tab_count():
    j = c.get(
        "/api/admin/universities",
        params={"identity": "elite", "page_size": 1},
        headers=ready_headers(c),
    ).json()
    counts = c.get("/api/admin/universities/identity-counts", headers=ready_headers(c)).json()
    assert j["total_matched"] == counts["elite"] == 115, "点进去的条数必须等于 tab 上写的数"


def test_openapi_universities_description_has_current_scale():
    spec = c.get("/openapi.json").json()
    desc = spec["paths"]["/api/universities"]["get"].get("description", "")
    assert "2893" in desc and "1333" in desc, desc
    assert "1308" not in desc, "旧本科数 1308 不能留在对外契约里"


def test_verify_route_docstring_has_current_scale():
    # /api/verify 没有进 OpenAPI description，扫源码才守得住这句文案。
    path = os.path.join(os.path.dirname(__file__), "..", "routers", "public", "verify.py")
    text = open(path, encoding="utf-8").read()
    assert "2868 所名单" not in text


def test_public_module_doc_has_current_scale():
    path = os.path.join(os.path.dirname(__file__), "..", "routers", "public", "_common.py")
    text = open(path, encoding="utf-8").read()
    assert "1308" not in text and ("2893" in text or "统一院校" in text)


def test_admin_sync_target_label_has_current_scale():
    from routers.admin_routes._common import TARGET_LABEL

    label = TARGET_LABEL["universities"]
    assert "2893" in label, label
    assert "2868 所" not in label, label
