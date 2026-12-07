"""F0-F6 核心字段落库回归：官网 / 院校身份 / 公安对齐 / 契约审计。

验收点：
1. L1（军校+公安）官网已核实项可点、带 official 来源
2. 官网不臆造：未核实项 website 为空、进 source_archive 待办
3. 主管类别规范取值、军校/公安判定正确
4. 公安对齐：36 公安（含海南）、17 司法；更名旧名入 aliases
5. 公安用教育部标识码、军校用 MIL_*；身份边界不混
6. health_report 含 core_fields_check
7. 公开图谱端点 /api/police/graph 可用
"""

import json
import os

from fastapi.testclient import TestClient

from main import app
from services import data_contract as DC
from services import data_quality as DQ
from services import military_graph as MG
from services import police_graph as PG
from services import unified_universities as UU

DATA = os.path.join(os.path.dirname(__file__), "..", "data")


def _rows():
    with open(os.path.join(DATA, "unified_universities.json"), encoding="utf-8") as f:
        return json.load(f)["universities"]


def test_website_verified_clickable():
    web = json.load(open(os.path.join(DATA, "university_websites.json"), encoding="utf-8"))
    verified = [w for w in web["websites"] if w.get("website")]
    assert len(verified) >= 5
    for w in verified:
        assert DC.website_is_clickable(w["website"])
        assert any(l.get("official") for l in w["links"]), w["name"]
        assert w.get("sha256") and w.get("verified_at")


def test_website_no_fabrication():
    web = json.load(open(os.path.join(DATA, "university_websites.json"), encoding="utf-8"))
    pending = [w for w in web["websites"] if w.get("status") == "pending_manual"]
    assert pending
    for w in pending:
        assert w.get("website", "") == "", w["name"]


def test_supervisor_category_valid():
    rows = _rows()
    for c in {r.get("supervisor_category") for r in rows}:
        assert c in DC.SUPERVISOR_CATEGORIES, c
    # 军校判定正确：标军校的必是 is_military；非军校不得标军校
    for r in rows:
        if r.get("supervisor_category") == "军校":
            assert r.get("is_military"), r["name"]
    assert all(r.get("supervisor_category") == "军校" for r in rows if r.get("is_military"))


def test_police_alignment():
    police = [r for r in _rows() if r.get("is_police")]
    justice = [r for r in _rows() if r.get("police_type") == "司法"]
    assert len(police) == 36
    assert len(justice) == 17
    names = {r["name"] for r in police}
    assert "海南警察学院" in names
    by_name = {r["name"]: r for r in _rows()}
    assert "天津公安警官职业学院" in by_name["天津警察学院"]["aliases"]
    assert "内蒙古警察职业学院" in by_name["内蒙古警察学院"]["aliases"]
    assert "铁道警察学院" in by_name["郑州警察学院"]["aliases"]
    # 消防专科不作公安
    assert by_name["公安消防部队高等专科学校"]["is_police"] is False


def test_police_vs_military_code():
    rows = _rows()
    police = [r for r in rows if r.get("is_police")]
    mil = [r for r in rows if r.get("is_military")]
    assert all(r["code"].isdigit() and r.get("in_national_list") for r in police)
    assert all(r["code"].startswith("MIL_") and not r.get("in_national_list") for r in mil)


def test_health_report_core_fields_check():
    h = DQ.health_report()
    cf = h.get("core_fields_check", {})
    assert cf.get("police") == 36 and cf.get("justice") == 17
    assert cf.get("website_filled", 0) > 0


def test_public_police_graph_endpoint():
    r = TestClient(app).get("/api/police/graph")
    assert r.status_code == 200
    j = r.json()
    assert j["ok"] and j["police_count"] == 36 and j["justice_count"] == 17
    assert {g["key"] for g in j["groups"]} == {"police", "justice"}


def test_contract_exposes_core_fields():
    c = DC.core_fields_contract()
    assert "website" in c["fields"] and "is_police" in c["fields"]
    assert set(c["supervisor_categories"]) >= {"教育部", "地方", "军校", "公安部", "司法部"}
