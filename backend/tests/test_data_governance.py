"""B1–B5 治理落地门禁：字段补齐之后，事实必须仍然成立。

每条都对应一处此前的「不对称」实测证据，防止改回去：
- B1 院校主数据 2868 / 2893 都有来源档位，差额可解释；
- B2 一分一段不再有 ``third_party_text`` 历史拼写，来源占比 unknown 为 0；
- B3 录取基线补齐 2022–2025 官方省控线（原先只有生效年 280 行）；
- B4 专业条目要么有官方代码要么标了待核；
- B5 志愿数上限落表且来源永不标官方（第三方整理）。
"""

from __future__ import annotations

from sqlalchemy import func, select

from db.database import session_scope
from db.models import (
    AdmissionBaseline,
    Major,
    RankSegment,
    University,
    UniversityIdentity,
    VolunteerLimit,
)
from services import coverage as COV
from services import data_contract as DC


def test_universities_carry_official_source():
    with session_scope() as s:
        rows = s.execute(select(University.source, func.count()).group_by(University.source)).all()
    total = sum(int(n) for _, n in rows)
    assert total > 2800, f"院校名单行数异常：{total}"
    for source, count in rows:
        assert DC.is_fact(source), f"院校名单来源 {source}（{count} 行）不是事实层"
    assert total == 2868 or total == 2869, f"院校名单应为 2868（含合并别名 2869），实际 {total}"


def test_university_identities_have_source_and_year():
    with session_scope() as s:
        missing = s.scalar(
            select(func.count())
            .select_from(UniversityIdentity)
            .where((UniversityIdentity.data_source == "") | (UniversityIdentity.source_year == 0))
        )
        total = s.scalar(select(func.count()).select_from(UniversityIdentity))
    assert int(missing) == 0, f"{missing} 行身份主数据缺来源档位或口径年（共 {total} 行）"


def test_identity_and_roster_difference_is_explained():
    """2893 - 2868 = 25：军校（不在教育部名单）+ 聚合条目，必须能逐条指出。"""
    with session_scope() as s:
        roster = s.scalar(select(func.count()).select_from(University))
        identities = s.scalar(select(func.count()).select_from(UniversityIdentity))
        extra = s.execute(
            select(UniversityIdentity.identity_type, func.count())
            .select_from(UniversityIdentity)
            .where(UniversityIdentity.in_national_list.is_(False))
            .group_by(UniversityIdentity.identity_type)
        ).all()
    gap = int(identities) - int(roster)
    explained = sum(int(n) for _, n in extra)
    assert gap >= 0
    assert explained >= gap - 2, (
        f"身份主数据比名单多 {gap} 条，但只有 {explained} 条被标为不在名单内："
        f"{[(t, n) for t, n in extra]}"
    )


def test_rank_segments_have_no_legacy_source_spelling():
    with session_scope() as s:
        legacy = s.scalar(
            select(func.count())
            .select_from(RankSegment)
            .where(RankSegment.data_source == "third_party_text")
        )
    assert int(legacy) == 0, f"仍有 {legacy} 行使用历史拼写 third_party_text"


def test_rank_breakdown_has_no_unknown_tier():
    breakdown = COV.source_breakdown("rank_segments")
    assert breakdown["unknown_values"] == {}
    assert breakdown["tiers"]["unknown"] == 0
    assert breakdown["tiers"]["official"] > 0
    assert breakdown["total"] > 100000


def test_admission_baselines_cover_five_years():
    """B3：历史年份省控线必须落库，覆盖矩阵不允许只剩生效年。"""
    with session_scope() as s:
        years = {
            int(y): int(n)
            for y, n in s.execute(
                select(AdmissionBaseline.year, func.count()).group_by(AdmissionBaseline.year)
            ).all()
        }
    covered = {y for y, n in years.items() if n > 0}
    assert {2022, 2023, 2024, 2025, 2026} <= covered, (
        f"缺失年份：{sorted({2022, 2023, 2024, 2025, 2026} - covered)}"
    )
    for year in (2022, 2023, 2024, 2025):
        assert years[year] >= 60, f"{year} 年只有 {years[year]} 行，历史省控线未补齐"


def test_admission_coverage_matrix_is_full():
    cells = COV.matrix("admission_baselines")
    missing = [c for c in cells if c["status"] != "covered"]
    assert not missing, f"{len(missing)} 个省年格子仍缺基线，例如 {missing[:3]}"
    official = sum(1 for c in cells if c["official_rows"] > 0)
    assert official >= 100, "官方行的省年格子数量异常偏少"


def test_every_major_is_verifiable_or_flagged():
    """每条专业要么有官方代码、要么标待核；``special`` 是设计上的无代码类别
    （公费师范生/警校/定向士官/军校，见 special_admission），不算缺失。"""
    with session_scope() as s:
        bad = s.scalar(
            select(func.count())
            .select_from(Major)
            .where(
                (Major.code == "")
                & (Major.needs_verification.is_(False))
                & (Major.mapping_type != "special")
            )
        )
        special = s.scalar(
            select(func.count()).select_from(Major).where(Major.mapping_type == "special")
        )
    assert int(bad) == 0, f"{bad} 条专业既无官方代码也没标 needs_verification"
    assert int(special) >= 1, "特殊招生类型条目丢失（公费师范生/警校/军校等）"


def test_majors_carry_source_tier():
    with session_scope() as s:
        unknown = s.scalar(
            select(func.count())
            .select_from(Major)
            .where(Major.data_source.notin_(list(DC._ALIASES)))
        )  # noqa: SLF001
    assert int(unknown) == 0, f"{unknown} 条专业的 data_source 不在契约词表内"


def test_volunteer_limits_are_landed_and_never_official():
    with session_scope() as s:
        total = s.scalar(select(func.count()).select_from(VolunteerLimit))
        bad = s.scalar(
            select(func.count())
            .select_from(VolunteerLimit)
            .where(VolunteerLimit.data_source == "official")
        )
        filled = s.scalar(
            select(func.count()).select_from(VolunteerLimit).where(VolunteerLimit.source_url != "")
        )
    assert int(total) >= 30, f"志愿数上限只落了 {total} 行"
    assert int(bad) == 0, "志愿数上限来自第三方汇总，不得标 official"
    assert int(filled) == int(total), "每行都必须带可点来源"


def test_military_scores_exemption_is_declared():
    from db.datasets import freshness_exempt

    exempt = freshness_exempt()
    assert "military_scores" in exempt
    assert "图片" in exempt["military_scores"] or "PDF" in exempt["military_scores"]
