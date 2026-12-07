"""院校身份视图契约（施工图批次 2）。

原型 university 页 = 一个实体源 + 5 身份视图 tab + 随身份切换功能区 + 动态详情抽屉。
铁律：身份视图是筛选不是实体；军校分数绝不臆造（空态）；不新建院校表/端点。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient

import main
from tests.helpers import ready_headers

c = TestClient(main.app)


def test_identity_counts_five_views():
    r = c.get("/api/admin/universities/identity-counts", headers=ready_headers(c))
    assert r.status_code == 200, r.text
    j = r.json()
    for k in ("all", "military", "police", "justice", "elite"):
        assert k in j and j[k] >= 0
    assert j["source"] == "unified_universities"
    assert j["all"] >= j["military"] + j["police"] + j["justice"]


def test_all_five_identity_filters_return_rows():
    h = ready_headers(c)
    from services import unified_universities as UU

    counts = c.get("/api/admin/universities/identity-counts", headers=h).json()
    for ident in ("military", "police", "justice", "elite"):
        r = c.get(f"/api/admin/universities?identity={ident}&page_size=3", headers=h)
        assert r.status_code == 200, (ident, r.text)
        j = r.json()
        assert j["total"] == counts[ident], f"{ident} 列表总数与计数不符"
        assert len(j["universities"]) <= 3


def test_university_detail_tabs_by_identity():
    """详情按身份动态出页签：普通 4 / 军校 6(+evidence,score) / 公安 5(+police)。"""
    from services import entity_registry as ER
    from services import unified_universities as UU

    def keys(code):
        d = ER.detail("university", code)
        return set(d["relations"].keys())

    mil = UU.military()[0]["code"]
    pol = [u for u in UU.all() if u.get("is_police")][0]["code"]
    nor = [u for u in UU.all() if not u.get("is_military") and not u.get("is_police")][0]["code"]
    assert {"base", "major", "school_line", "trace"} <= keys(nor)
    m = keys(mil)
    assert {"evidence", "score"} <= m and "police" not in m
    p = keys(pol)
    assert "police" in p and "score" not in p


def test_military_score_empty_never_fabricates():
    """军校录取分当前为空 → 空态说明存在且无样例分数。"""
    from services import entity_registry as ER
    from services import unified_universities as UU

    mil = UU.military()[0]["code"]
    score = ER.detail("university", mil)["relations"]["score"]
    assert len(score["rows"]) == 0
    assert "绝不臆造" in score["empty_note"]
    assert "sha256" in score["empty_note"]
