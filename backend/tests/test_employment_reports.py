"""P5 高校官方就业质量报告测试：数据文件契约、落库、官方优先透传、API。"""
import json
import os

import main
from fastapi.testclient import TestClient
from sqlalchemy import select

from db import session_scope
from db.models import EmploymentReport
from services import employment as EM

c = TestClient(main.app)

DATA = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data",
                    "employment_reports.json")


def _load():
    with open(DATA, encoding="utf-8") as f:
        return json.load(f)


def test_manifest_has_enough_official_reports():
    """≥20 所高校、每条带 source_url 与报告标题，且 data_source=official。"""
    d = _load()
    reports = d["reports"]
    assert len(reports) >= 20
    assert d["meta"]["source_tier"] == "official"
    for r in reports:
        assert r.get("source_url", "").startswith("https://") or r.get("source_url", "").startswith("http://")
        assert r.get("university") and r.get("report_title")
        # 来源必须是高校官网（*.edu.cn）或教育部官方平台（ncss.cn / chsi.com.cn）
        assert any(h in r["source_url"] for h in (".edu.cn", "ncss.cn", "chsi.com.cn")), \
            r["source_url"]


def test_manifest_paths_have_evidence_and_jobs():
    """每条官方路径带原文证据、岗位、职业族；不得空 evidence（不编造）。"""
    d = _load()
    total = 0
    for r in d["reports"]:
        for p in r.get("paths", []):
            total += 1
            assert p.get("evidence"), (r["university"], p["major"])
            assert p.get("jobs") and isinstance(p["jobs"], list)
            assert p.get("family") and p.get("major")
    assert total >= 30


def test_official_rows_cover_subject_majors():
    """存在真正的「专业→行业/岗位」逐专业行（非仅全校汇总）。"""
    d = _load()
    major_specific = [(r["university"], p["major"])
                      for r in d["reports"] for p in r.get("paths", [])
                      if not p["major"].startswith("全校")]
    assert len(major_specific) >= 10
    # 湖北工程学院报告逐条给出机械电子工程/软件工程等
    assert any(m == "机械电子工程" for _, m in major_specific)
    assert any(m == "软件工程" for _, m in major_specific)


def test_jobs_of_prefers_official_over_derived():
    """软件工程有官方报告覆盖时，同职业族不再出现 derived 推导行。"""
    r = EM.jobs_of("软件工程")
    assert r["ok"] and r["official_count"] >= 1
    fams = {}
    for p in r["families"]:
        fams.setdefault(p["family"], []).append(p)
    for family, rows in fams.items():
        if any(x["data_source"] == "official" for x in rows):
            assert all(x["data_source"] == "official" for x in rows), family


def test_official_row_has_clickable_source_and_university():
    """官方行带 university/source_url/data_source=official，前端据此标徽章。"""
    rows = EM._official_paths("风景园林")
    hit = [x for x in rows if x["university"] == "湖北工程学院"]
    assert hit
    x = hit[0]
    assert x["data_source"] == "official"
    assert x["source_url"].startswith("https://")
    assert x["jobs"] and "住宅建筑施工" in x["jobs"][0]
    assert "官方" in " ".join(EM.jobs_of("风景园林")["notes"])


def test_paths_stats_include_official():
    r = EM.paths()
    assert r["ok"]
    assert r["official_count"] >= 30
    assert r["official_universities"] >= 20
    # 官方行统一 official 档，无野值
    assert all(p["data_source"] in ("official", "derived", "estimated")
               for p in r["paths"])


def test_db_seed_persists_official_reports():
    """种子把官方报告行落库，且 data_source=official。"""
    with session_scope() as s:
        rows = s.execute(select(EmploymentReport)).scalars().all()
    assert len(rows) >= 30
    assert {r.data_source for r in rows} == {"official"}


def test_api_employment_paths_exposes_official():
    r = c.get("/api/employment/paths")
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] and d["official_count"] >= 30
    off = [p for p in d["paths"] if p["data_source"] == "official"]
    assert off and all(p["source_url"] and p["university"] for p in off)


def test_api_employment_jobs_official_notes():
    r = c.get("/api/employment/jobs", params={"major": "风景园林"})
    assert r.status_code == 200
    d = r.json()
    assert any("官方" in n for n in d["notes"])
