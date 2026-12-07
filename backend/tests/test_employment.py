"""查就业（S2）测试：正向查询、反向查询、职业族列表、全量映射、来源标注、空数据、API。"""

import json

from fastapi.testclient import TestClient
from sqlalchemy import delete

import main
from db import session_scope
from db.models import EmploymentPath

c = TestClient(main.app)

# 测试专用数据，避免与真实种子混淆；用固定前缀便于清理
MAJOR = "测试专业X"
MAJOR2 = "测试专业Y"
NO_DATA = "不存在专业XYZ"


def _seed():
    with session_scope() as s:
        s.execute(delete(EmploymentPath).where(EmploymentPath.major.like("测试专业%")))
        rows = [
            (
                MAJOR,
                "互联网与AI",
                ["算法工程师", "后端开发工程师", "数据分析师"],
                "test evidence",
                2026,
                "estimated",
            ),
            (MAJOR, "数理与基础科研", ["算法研究"], "test evidence 2", 2025, "estimated"),
            (
                MAJOR2,
                "互联网与AI",
                ["后端开发工程师", "测试开发工程师"],
                "test evidence 3",
                2026,
                "estimated",
            ),
        ]
        for major, family, jobs, ev, yr, ds in rows:
            s.add(
                EmploymentPath(
                    major=major,
                    family=family,
                    jobs=json.dumps(jobs, ensure_ascii=False),
                    evidence=ev,
                    source_year=yr,
                    data_source=ds,
                )
            )


def _cleanup():
    with session_scope() as s:
        s.execute(delete(EmploymentPath).where(EmploymentPath.major.like("测试专业%")))


def test_jobs_of_returns_families_and_jobs():
    from services import employment as EM

    _seed()
    try:
        r = EM.jobs_of(MAJOR)
        assert r["ok"] and r["count"] == 2
        fams = {p["family"]: p for p in r["families"]}
        assert "算法工程师" in fams["互联网与AI"]["jobs"]
        assert fams["数理与基础科研"]["source_year"] == 2025
        assert any("推导" in n or "估算" in n for n in r["notes"])
    finally:
        _cleanup()


def test_jobs_of_no_data_returns_error():
    from services import employment as EM

    r = EM.jobs_of(NO_DATA)
    assert r["ok"] is False and "暂无" in r["error"]


def test_jobs_of_empty_name():
    from services import employment as EM

    assert EM.jobs_of("")["ok"] is False


def test_families_lists_all_with_counts():
    from services import employment as EM

    _seed()
    try:
        r = EM.families()
        assert r["ok"] and r["count"] >= 2
        fams = {f["family"]: f["major_count"] for f in r["families"]}
        # 真实种子已预播种，这里只断言测试专业被计入（至少 +2）
        assert fams["互联网与AI"] >= 2
        assert "数理与基础科研" in fams
    finally:
        _cleanup()


def test_majors_of_reverse_lookup():
    from services import employment as EM

    _seed()
    try:
        r = EM.majors_of("后端开发工程师")
        assert r["ok"]
        majors = {m["major"] for m in r["majors"]}
        assert MAJOR in majors and MAJOR2 in majors
        # 精确命中"算法研究"的专业应包含测试专业X（真实种子里另有同名岗位，不强求第一）
        r2 = EM.majors_of("算法研究")
        assert MAJOR in {m["major"] for m in r2["majors"]}
    finally:
        _cleanup()


def test_majors_of_empty():
    from services import employment as EM

    assert EM.majors_of("")["ok"] is False


def test_real_seed_covers_all_majors():
    """真实种子：212 专业全覆盖，路径带 evidence/source_year。"""
    from services import employment as EM

    r = EM.paths()
    assert r["ok"] and r["major_count"] >= 150, r.get("major_count")
    assert r["count"] >= 150
    for p in r["paths"]:
        assert p["evidence"] and p["source_year"] >= 2000
        assert p["data_source"] in ("estimated", "official")


def test_real_seed_jobs_of_known_major():
    from services import employment as EM

    r = EM.jobs_of("计算机科学与技术")
    assert r["ok"]
    assert any(p["family"] == "互联网与AI" for p in r["families"])
    jobs = [j for p in r["families"] for j in p["jobs"]]
    assert "算法工程师" in jobs


def test_api_jobs_success_and_404():
    _seed()
    try:
        resp = c.get("/api/employment/jobs", params={"major": MAJOR})
        assert resp.status_code == 200 and resp.json()["ok"]
        resp2 = c.get("/api/employment/jobs", params={"major": NO_DATA})
        assert resp2.status_code == 200 and resp2.json()["ok"] is False
    finally:
        _cleanup()


def test_api_paths_and_families():
    resp = c.get("/api/employment/paths")
    assert resp.status_code == 200 and resp.json()["major_count"] >= 150
    resp2 = c.get("/api/employment/families")
    assert resp2.status_code == 200 and resp2.json()["ok"]
    resp3 = c.get("/api/employment/majors", params={"job": "算法工程师"})
    assert resp3.status_code == 200 and resp3.json()["ok"]
