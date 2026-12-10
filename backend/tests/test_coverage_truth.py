"""W1 覆盖矩阵真源门禁：覆盖只认数据库，磁盘只能出现在受鉴权的调试接口。"""

import json
import os
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from db.database import session_scope
from db.models import AdmissionBaseline, RankSegment, SchoolLine
from services import data_lineage as DL

YEAR = 2099
PROVINCE = "河南"


@pytest.fixture(autouse=True)
def _clean_probe_rows():
    def clean():
        with session_scope() as s:
            s.query(RankSegment).filter(RankSegment.year.in_((YEAR, YEAR - 1))).delete()
            s.query(SchoolLine).filter(SchoolLine.year == YEAR).delete()
            s.query(AdmissionBaseline).filter(AdmissionBaseline.year == YEAR).delete()

    clean()
    yield
    clean()


def _rank_rows(year: int = YEAR, count: int = 3):
    with session_scope() as s:
        s.add_all(
            [
                RankSegment(
                    year=year,
                    province=PROVINCE,
                    subject="物理类",
                    score=700 - i,
                    seg_ben=10,
                    cum_ben=10 * (i + 1),
                    data_source="official",
                    source_url="https://example.com/rank",
                )
                for i in range(count)
            ]
        )


def test_db_rows_win_when_disk_directory_is_empty(monkeypatch, tmp_path):
    """库里有 3 行、磁盘目录为空：旧 matrix 与新 datasets 都必须报已覆盖。"""
    _rank_rows()
    import rank_sync.common as common

    monkeypatch.setattr(common, "OUT_DIR", tmp_path)

    result = DL.coverage()
    old_cell = next(row for row in result["matrix"] if row["year"] == YEAR)["provinces"][PROVINCE]
    assert old_cell["rank_table"] is True

    cell = next(
        c
        for c in result["datasets"]["rank_segments"]["matrix"]
        if c["year"] == YEAR and c["province"] == PROVINCE
    )
    assert cell["rows"] == 3
    assert cell["status"] == "covered"


def test_disk_file_cannot_claim_coverage_without_db_rows(monkeypatch, tmp_path):
    """库为空、磁盘文件存在：必须报未覆盖，不能再采信 _covered()。"""
    year = 2026
    province = "西藏"  # 种子里该省无一分一段，官方历年均不发布
    year_dir = tmp_path / str(year)
    year_dir.mkdir()
    (year_dir / f"{province}.json").write_text(
        json.dumps({"subjects": {"物理类": {"rows": [{"score": 700}]}}}, ensure_ascii=False),
        encoding="utf-8",
    )
    import rank_sync.common as common

    monkeypatch.setattr(common, "OUT_DIR", tmp_path)

    result = DL.coverage()
    old_cell = next(row for row in result["matrix"] if row["year"] == year)["provinces"][province]
    assert old_cell["rank_table"] is False
    assert old_cell["rank_gap_reason"] == "official_not_published"

    cell = next(
        c
        for c in result["datasets"]["rank_segments"]["matrix"]
        if c["year"] == year and c["province"] == province
    )
    assert cell["rows"] == 0
    assert cell["status"] == "missing"


def test_summary_slots_are_complete_and_conserved():
    from services import coverage as COV

    summary = COV.summary()
    years = COV.years()
    assert summary["rank_segments"]["slots"] == len(years) * 31
    for dataset in COV.DATASETS:
        item = summary[dataset]
        assert item["covered"] + item["missing"] == item["slots"]
        assert 0 <= item["pct"] <= 100


def test_school_line_cells_expose_official_ratio():
    from services import coverage as COV

    with session_scope() as s:
        s.add_all(
            [
                SchoolLine(
                    year=YEAR,
                    province=PROVINCE,
                    subject="物理类",
                    university="甲大学",
                    group_code="A",
                    data_source="official",
                    source_url="https://example.com/official",
                ),
                SchoolLine(
                    year=YEAR,
                    province=PROVINCE,
                    subject="历史类",
                    university="乙大学",
                    group_code="B",
                    data_source="estimated_real",
                ),
            ]
        )

    cell = next(
        c for c in COV.matrix("school_lines") if c["year"] == YEAR and c["province"] == PROVINCE
    )
    assert cell["dataset"] == "school_lines"
    assert cell["rows"] == 2
    assert cell["schools"] == 2
    assert cell["subjects"] == {"物理类": 1, "历史类": 1}
    assert cell["official_rows"] == 1
    assert cell["official_pct"] == 50.0
    assert cell["official_rows"] <= cell["rows"]


def test_baseline_cells_aggregate_subject_and_tier():
    from services import coverage as COV

    with session_scope() as s:
        s.add(
            AdmissionBaseline(
                year=YEAR,
                province=PROVINCE,
                subject="物理类",
                tier="一本",
                min_score=550,
                min_rank=50000,
                data_source="official",
                source_url="https://example.com/baseline",
            )
        )

    cell = next(
        c
        for c in COV.matrix("admission_baselines")
        if c["year"] == YEAR and c["province"] == PROVINCE
    )
    assert cell["rows"] == 1
    assert cell["subjects"] == {"物理类": 1}
    assert cell["batches"] == {"一本": 1}
    assert cell["official_rows"] == 1
    assert cell["official_pct"] == 100.0


def test_source_breakdown_tiers_include_unknown_without_crashing():
    from services import coverage as COV

    before = COV.source_breakdown("school_lines")
    tiers = COV.BREAKDOWN_TIERS  # B0：档位只有契约一份定义（8 档：五档 + 两个细分 + unknown）
    assert set(before["tiers"]) == set(tiers)

    with session_scope() as s:
        s.add_all(
            [
                SchoolLine(
                    year=YEAR,
                    province=PROVINCE,
                    subject="物理类",
                    university=f"分档大学{i}",
                    group_code=str(i),
                    data_source=source,
                )
                for i, source in enumerate(
                    ("official", "estimated_real", "third_party_transcribed", "estimated", "manual")
                )
            ]
        )

    after = COV.source_breakdown("school_lines")
    assert after["total"] - before["total"] == 5
    for tier in ("official", "estimated_real", "third_party_transcribed", "estimated"):
        assert after["tiers"][tier] - before["tiers"][tier] == 1
    assert after["tiers"]["unknown"] - before["tiers"]["unknown"] == 1
    assert after["unknown_values"]["manual"] == 1
    assert sum(after["tiers"].values()) == after["total"]
    assert abs(sum(after["pct"].values()) - 100) <= 0.1

    for dataset in COV.BREAKDOWN_DATASETS:
        item = COV.source_breakdown(dataset)
        assert set(item["tiers"]) == set(tiers)
        assert sum(item["tiers"].values()) == item["total"]
        assert abs(sum(item["pct"].values()) - 100) <= 0.1


def test_lineage_exposes_school_breakdown_and_other_breakdowns():
    from services import coverage as COV

    result = DL.lineage()
    breakdown = result["school_lines"]["breakdown"]
    assert set(breakdown["tiers"]) == set(COV.BREAKDOWN_TIERS)
    assert set(result["breakdowns"]) == set(COV.BREAKDOWN_DATASETS)
    assert result["breakdowns"]["rank_segments"]["total"] > 0


def test_public_api_survives_unknown_source_value():
    import main

    with session_scope() as s:
        s.add(
            SchoolLine(
                year=YEAR,
                province=PROVINCE,
                subject="历史类",
                university="未知来源大学",
                group_code="X",
                data_source="manual",
            )
        )

    client = TestClient(main.app)
    response = client.get("/api/data-lineage")
    assert response.status_code == 200
    assert response.json()["breakdowns"]["school_lines"]["unknown_values"]["manual"] == 1


def test_public_api_adds_datasets_and_debug_requires_admin(monkeypatch, tmp_path):
    import main
    import rank_sync.common as common

    monkeypatch.setattr(common, "OUT_DIR", tmp_path)
    client = TestClient(main.app)
    public = client.get("/api/data-coverage")
    assert public.status_code == 200
    body = public.json()
    assert "matrix" in body["deprecated"]
    # B0：板块清单来自注册表，矩阵只对 slots 板块有 matrix 字段
    from db.datasets import SPEC_BY_KEY

    assert set(body["datasets"]) == set(SPEC_BY_KEY)
    assert body["datasets"]["school_lines"]["mode"] == "slots"
    assert body["datasets"]["majors"]["mode"] == "rows"
    assert "collected_on_disk" not in body

    assert client.get("/api/admin/data-coverage/debug").status_code == 401
    login = client.post("/api/admin/login", json={"username": "admin", "password": "xuefeng@2026"})
    assert login.status_code == 200
    token = login.json()["token"]
    debug = client.get(
        "/api/admin/data-coverage/debug", headers={"Authorization": f"Bearer {token}"}
    )
    assert debug.status_code == 200
    assert "collected_on_disk" in debug.json()
    assert debug.json()["collected_on_disk"]["rank_segments"] == []
