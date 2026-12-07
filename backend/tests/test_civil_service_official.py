"""P1 考公官方化单测：官方职位表聚合 + 来源降级纪律。"""

import csv
import json
import os
import sys

import pytest

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)
sys.path.insert(0, os.path.join(BACKEND, "scripts"))

import import_civil_positions as ICP  # noqa: E402


@pytest.fixture
def gk_csv(tmp_path):
    p = tmp_path / "positions.csv"
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerows(
            [
                ["招录机关", "用人司局", "招考职位", "招考人数", "专业", "学历"],
                ["国家税务总局", "北京税务局", "执法员", 3, "财政学类", "本科"],
                ["国家税务总局", "广东税务局", "执法员", 5, "经济学类", "本科"],
                ["海关总署", "深圳海关", "监管员", 2, "计算机类", "本科"],
                ["某机关", "某司", "异常", 999999, "财政学类", "本科"],
                ["某机关", "某司", "零人", 0, "金融学类", "本科"],
            ]
        )
    return str(p)


class TestOfficialUrl:
    @pytest.mark.parametrize(
        "url",
        [
            "https://www.scs.gov.cn/gk/2026.html",
            "https://www.gov.cn/xinwen/2026/",
            "https://www.12371.cn/special/2026gk/",
            "https://scs.gov.cn/a",
        ],
    )
    def test_official_domains(self, url):
        assert ICP.is_official_url(url) is True

    @pytest.mark.parametrize(
        "url",
        [
            "https://www.eol.cn/baokao/x",
            "https://www.huatu.com/2026/",
            "https://m.ah.huatu.com/x",
            "",
        ],
    )
    def test_third_party_rejected(self, url):
        assert ICP.is_official_url(url) is False


class TestAggregate:
    def test_aggregates_by_major(self, gk_csv):
        contract, report = ICP.aggregate(gk_csv, 2026, "国考", "https://www.scs.gov.cn/x")
        assert report["raw_rows"] == 5
        assert report["accepted_rows"] == 3
        assert report["rejected_rows"] == 2
        assert report["total_recruits"] == 10  # 3+5+2
        assert set(report["by_major"]) == {"财政学类", "经济学类", "计算机类"}
        assert len(contract["summaries"]) == 1
        assert len(contract["by_major"]) == 3

    def test_all_official_with_source_and_sha(self, gk_csv):
        contract, _ = ICP.aggregate(gk_csv, 2026, "国考", "https://www.scs.gov.cn/x")
        rows = contract["summaries"] + contract["by_major"]
        assert all(r["data_source"] == "official" for r in rows)
        assert all(r["source_url"].startswith("https://www.scs.gov.cn") for r in rows)
        assert all(len(r["source_sha256"]) == 64 for r in rows)

    def test_main_rejects_non_official_url(self, gk_csv):
        rc = ICP.main(
            [gk_csv, "--year", "2026", "--source-url", "https://www.eol.cn/x", "--dry-run"]
        )
        assert rc == 2


class TestOfficialJson:
    def test_official_announcement_file(self):
        with open(
            os.path.join(BACKEND, "data", "civil_service_official.json"), encoding="utf-8"
        ) as f:
            d = json.load(f)
        assert d["meta"]["source_type"] == "official_announcement"
        assert all(s["data_source"] == "official" for s in d["summaries"])
        assert all(s["source_url"] for s in d["summaries"])
        s26 = [s for s in d["summaries"] if s["year"] == 2026][0]
        assert s26["recruits"] == 38119 and s26["positions"] == 20714
        # 官方从不发布按专业大类汇总，留空
        assert d["by_major"] == []


class TestSeedPriority:
    def test_official_summary_wins_third_party(self):
        """官方公告数字优先于第三方同键 summary，第三方大类降级。"""
        from sqlalchemy import select

        from db.database import init_db, session_scope
        from db.models import CivilServiceStat
        from db.seed import sync_civil_service

        init_db(seed=False)
        with session_scope() as s:
            sync_civil_service(s)
        with session_scope() as s:
            rows = s.execute(select(CivilServiceStat)).scalars().all()
        sources = {r.data_source for r in rows}
        assert "official" in sources
        assert "third_party_transcribed" in sources
        # 2026 summary 必须是 official 且数字为官方公布值
        s26 = [r for r in rows if r.scope == "summary" and r.year == 2026]
        assert len(s26) == 1 and s26[0].data_source == "official"
        assert s26[0].recruits == 38119 and s26[0].positions == 20714
        # 第三方大类不冒充官方
        majors = [r for r in rows if r.scope == "major"]
        assert majors and all(r.data_source == "third_party_transcribed" for r in majors)
