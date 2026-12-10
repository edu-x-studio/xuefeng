"""查考公（S3）测试：总览结构、by_major 精确/大类/模糊/未命中、ranking 排序、来源标注、空数据、API。"""

from fastapi.testclient import TestClient

import main
from services import civil_service as CS

c = TestClient(main.app)


def test_overview_structure_and_sources():
    r = CS.overview("国考")
    assert r["ok"] and r["count"] >= 2
    years = [s["year"] for s in r["summaries"]]
    assert years == sorted(years, reverse=True)  # 降序
    latest = r["summaries"][0]
    assert latest["year"] == 2027
    assert latest["source_url"].startswith("https://") and latest["source_year"] >= 2025
    assert latest["data_source"] in ("official", "estimated")
    # 2026 官方总览含职位数与报录比
    y2026 = [s for s in r["summaries"] if s["year"] == 2026][0]
    assert y2026["recruits"] == 38119 and y2026["positions"] == 20714
    assert y2026["ratio"] == 98 and y2026["applicants"] == 3718000
    assert "国家公务员局" in r["note"]


def test_overview_no_data():
    r = CS.overview("不存在考试XYZ")
    assert r["ok"] is False and "暂无" in r["error"]


def test_by_major_exact_category():
    r = CS.by_major("计算机类")
    assert r["ok"] and r["match_type"] == "exact"
    assert r["matched_category"] == "计算机类"
    assert r["stats"][0]["recruits"] == 8286
    assert r["stats"][0]["source_url"].startswith("https://")


def test_by_major_via_category_mapping():
    # 具体专业经映射表关联到招录大类
    r = CS.by_major("计算机科学与技术")
    assert r["ok"] and r["match_type"] == "category"
    assert r["matched_category"] == "计算机类"
    assert r["stats"][0]["recruits"] == 8286
    # notes 必须说明「仅到专业大类粒度」与「非真实录取概率」
    assert any("大类" in n for n in r["notes"])
    assert any("概率" in n for n in r["notes"])


def test_by_major_fuzzy():
    # 「财政学」不在映射表精确键里，但模糊命中「财政学类」
    r = CS.by_major("财政学")
    assert r["ok"] and r["matched_category"] == "财政学类"
    assert r["stats"][0]["recruits"] == 12905


def test_by_major_not_found():
    r = CS.by_major("临床医学")
    assert r["ok"] is False and "暂无" in r["error"]


def test_by_major_empty():
    assert CS.by_major("")["ok"] is False


def test_ranking_sorted_by_recruits():
    r = CS.ranking(scope="major", year=2026, limit=10)
    assert r["ok"] and r["count"] >= 5
    recruits = [x["recruits"] for x in r["rows"]]
    assert recruits == sorted(recruits, reverse=True)
    assert r["rows"][0]["key"] == "财政学类"
    for row in r["rows"]:
        assert row["source_year"] >= 2000 and row["source_url"].startswith("https://")
        assert row["ease"] in ("岗位充裕", "较易", "中等", "竞争集中")


def test_ranking_ease_consistency():
    # 易考度与招录规模分档一致（自算口径）
    r = CS.ranking(scope="major", year=2026)
    for row in r["rows"]:
        n = row["recruits"]
        expect = (
            "岗位充裕"
            if n >= 10000
            else "较易"
            if n >= 7500
            else "中等"
            if n >= 6000
            else "竞争集中"
        )
        assert row["ease"] == expect


def test_ranking_invalid_scope_and_empty_year():
    assert CS.ranking(scope="bad")["ok"] is False
    assert CS.ranking(scope="major", year=1999)["ok"] is False


def test_position_ranking_exposes_derived_ratio():
    """逐岗官方 ratio 仍为 0，但 applicants/recruits 可算出估算竞争比并必须打标。"""
    r = CS.ranking(scope="position", year=2026, limit=10)
    assert r["ok"] and r["count"] == 3
    for row in r["rows"]:
        assert row["ratio"] == 0
        assert row["ratio_derived"] == round(row["applicants"] / row["recruits"])
        assert "ratio_derived" in row["_derived_fields"]
        assert "非官方报录比" in row["_derived_note"]


def test_api_overview_and_by_major():
    resp = c.get("/api/civil-service/overview")
    assert resp.status_code == 200 and resp.json()["ok"]
    resp2 = c.get("/api/civil-service/by-major", params={"major": "软件工程"})
    assert resp2.status_code == 200 and resp2.json()["ok"]
    assert resp2.json()["matched_category"] == "计算机类"
    resp3 = c.get("/api/civil-service/by-major", params={"major": "临床医学"})
    assert resp3.status_code == 404


def test_api_ranking():
    resp = c.get("/api/civil-service/ranking", params={"scope": "major", "year": 2026, "limit": 5})
    assert resp.status_code == 200 and resp.json()["count"] == 5
    resp2 = c.get("/api/civil-service/ranking", params={"scope": "bad"})
    assert resp2.status_code == 422  # Query 正则校验
