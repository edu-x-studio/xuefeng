"""同分去向（S1）测试：位次区间过滤、排序、档位判定、来源标注、空数据、API。"""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import delete

import main
from db import session_scope
from db.models import SchoolLine

c = TestClient(main.app)

YEAR = 2097  # 测试专用年份，避免与真实数据冲突
PROVINCE = "同分测试省"
SUBJECT = "物理类"


def _seed(rows):
    with session_scope() as s:
        s.execute(delete(SchoolLine).where(SchoolLine.year == YEAR))
        for name, score, rank, ds, url in rows:
            s.add(
                SchoolLine(
                    year=YEAR,
                    province=PROVINCE,
                    subject=SUBJECT,
                    batch="本科批",
                    university=name,
                    university_input=name,
                    min_score=score,
                    min_rank=rank,
                    data_source=ds,
                    source_url=url,
                )
            )


def _cleanup():
    with session_scope() as s:
        s.execute(delete(SchoolLine).where(SchoolLine.year == YEAR))


def _rows():
    # 以 40000 为中心：更靠前 / 同档 / 更靠后，混合 official 与 estimated_real
    return [
        ("甲大学", 610, 37000, "official", "https://exam.example.cn/a"),
        ("乙大学", 600, 39500, "estimated_real", ""),
        ("丙大学", 590, 40000, "official", "https://exam.example.cn/c"),
        ("丁大学", 580, 41500, "estimated_real", ""),
        ("戊大学", 570, 43300, "official", "https://exam.example.cn/e"),
    ]


def test_same_rank_filters_interval_and_sorts_by_proximity():
    from services import same_rank as SR

    _seed(_rows())
    try:
        r = SR.schools_near_rank(PROVINCE, SUBJECT, 40000, year=YEAR, delta=3000)
        assert r["ok"] and r["year"] == YEAR
        names = [x["university"] for x in r["rows"]]
        # 全部落在 [37000, 43000]；戊大学 43300 超界被排除
        assert "戊大学" not in names and len(names) == 4
        # 按接近度：丙(0) → 乙(-500) → 丁(+1500) → 甲(-3000)
        assert names == ["丙大学", "乙大学", "丁大学", "甲大学"]
        assert r["rows"][0]["gap_rank"] == 0
    finally:
        _cleanup()


def test_same_rank_band_labels():
    from services import same_rank as SR

    _seed(_rows())
    try:
        r = SR.schools_near_rank(PROVINCE, SUBJECT, 40000, year=YEAR, delta=3000)
        bands = {x["university"]: x["band"] for x in r["rows"]}
        assert bands["甲大学"] == "ahead"  # 37000 < 40000 靠前
        assert bands["丙大学"] == "near"  # 相等
        assert bands["丁大学"] == "behind"  # 41500 > 40000 靠后
    finally:
        _cleanup()


def test_same_rank_source_annotation():
    from services import same_rank as SR

    _seed(_rows())
    try:
        r = SR.schools_near_rank(PROVINCE, SUBJECT, 40000, year=YEAR, delta=3000)
        assert r["official"] == 2
        by_name = {x["university"]: x for x in r["rows"]}
        assert by_name["丙大学"]["data_source"] == "official"
        assert by_name["丙大学"]["source_url"].startswith("https://")
        assert by_name["乙大学"]["data_source"] == "estimated_real"
        assert any("估算" in n for n in r["notes"])
    finally:
        _cleanup()


def test_same_rank_no_data_returns_error():
    from services import same_rank as SR

    r = SR.schools_near_rank("不存在省份XYZ", SUBJECT, 40000)
    assert r["ok"] is False and "暂无" in r["error"]


def test_same_rank_interval_empty_returns_error():
    from services import same_rank as SR

    _seed(_rows())
    try:
        # 80000 远离所有院校（最大 43300），±500 区间必空
        r = SR.schools_near_rank(PROVINCE, SUBJECT, 80000, year=YEAR, delta=500)
        assert r["ok"] is False and "±500" in r["error"]
    finally:
        _cleanup()


def test_same_rank_rejects_bad_rank():
    from services import same_rank as SR

    assert SR.schools_near_rank(PROVINCE, SUBJECT, 0)["ok"] is False
    assert SR.schools_near_rank(PROVINCE, SUBJECT, "abc")["ok"] is False


def test_same_rank_api_success():
    _seed(_rows())
    try:
        resp = c.get(
            "/api/same-rank/schools",
            params={
                "province": PROVINCE,
                "subject": SUBJECT,
                "rank": 40000,
                "year": YEAR,
                "delta": 3000,
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] and body["count"] == 4
        assert body["rows"][0]["university"] == "丙大学"
    finally:
        _cleanup()


def test_same_rank_api_not_found():
    resp = c.get(
        "/api/same-rank/schools",
        params={
            "province": "不存在省份XYZ",
            "subject": SUBJECT,
            "rank": 40000,
        },
    )
    assert resp.status_code == 404
    assert "暂无" in resp.json()["detail"]


def test_same_rank_normalizes_comprehensive_subject():
    """内容侧「综合/未改革」应归一化到投档线表的「综合」，否则综合改革省份查不到。"""
    from services import same_rank as SR

    with session_scope() as s:
        s.execute(delete(SchoolLine).where(SchoolLine.year == YEAR))
        s.add(
            SchoolLine(
                year=YEAR,
                province=PROVINCE,
                subject="综合",  # 库里存「综合」
                batch="本科批",
                university="综合大学",
                university_input="综合大学",
                min_score=600,
                min_rank=40000,
                data_source="official",
                source_url="",
            )
        )
    try:
        r = SR.schools_near_rank(PROVINCE, "综合/未改革", 40000, year=YEAR, delta=3000)
        assert r["ok"] is True and r["count"] == 1
        assert r["subject"] == "综合"  # 返回体用的是归一化后的库内口径
        assert r["rows"][0]["university"] == "综合大学"
    finally:
        _cleanup()
