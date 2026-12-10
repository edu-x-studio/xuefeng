"""G3e 地基：时效基线契约测试（回归守护）。

核心纪律：
- 统一四件套 observed_at/ingested_at/source_year/carried；
- 兼容别名 fetched_at/imported_at/year；
- freshness_label 全端一致（沿用/官方/普通）；
- is_stale 与采集窗口判定正确；
- DATA_DATE 语义显式标注为"仓库版本日"（不是未来日期，也不是观测日）。
"""

import os
import sys
from datetime import UTC, datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from services import freshness as FR


def test_normalize_four_fields():
    n = FR.normalize(
        source_year=2024, observed_at="2024-06-25", ingested_at="2024-07-01", carried=True
    )
    assert n == {
        "source_year": 2024,
        "observed_at": "2024-06-25",
        "ingested_at": "2024-07-01",
        "carried": True,
    }


def test_normalize_compat_aliases():
    n = FR.normalize(fetched_at="2025-06-20T00:00:00+00:00")
    assert n["ingested_at"].startswith("2025-06-20")
    assert n["source_year"] == 2025
    n2 = FR.normalize(imported_at="2023-07-01")
    assert n2["source_year"] == 2023


def test_freshness_label():
    assert FR.freshness_label(2024, carried=True) == "2024 年数据（当年未更新，沿用）"
    assert FR.freshness_label(2026, data_source="official") == "2026 年官方数据"
    assert FR.freshness_label(2025) == "2025 年数据"
    assert FR.freshness_label(0) == "时效未知"


def test_is_stale():
    now = datetime(2026, 12, 5, tzinfo=UTC)
    assert FR.is_stale("2024-06-25", now=now) is True
    assert FR.is_stale("2026-06-25", now=now) is False
    assert FR.is_stale(source_year=2024, now=now) is True


def test_acquisition_window():
    assert FR.in_acquisition_window(datetime(2026, 7, 15, tzinfo=UTC)) is True
    assert FR.in_acquisition_window(datetime(2026, 12, 5, tzinfo=UTC)) is False


def test_coverage():
    c = FR.coverage()
    assert c["ok"] is True
    assert set(c["fields"]) == {"observed_at", "ingested_at", "source_year", "carried"}


def test_data_lineage_exposes_semantics():
    from services import data_lineage as DL

    r = DL.lineage()
    assert r["data_date_semantics"] == "仓库数据版本日期（非数据实际观测日）"
    assert "freshness" in r
    c = DL.coverage()
    assert "data_date_semantics" in c


# ---------------------------------------------------------------------------
# W5/B0 新鲜度门禁：带 source_year 的板块要么纳管、要么带原因豁免。
# 名单来自 db.datasets 注册表（B0 起不再手写两份集合）。
# ---------------------------------------------------------------------------

from db.datasets import freshness_exempt, freshness_gated  # noqa: E402


def _source_year_models() -> dict:
    from db.database import Base

    return {
        mapper.class_.__tablename__: mapper.class_
        for mapper in Base.registry.mappers
        if hasattr(mapper.class_, "source_year")
    }


def test_every_source_year_table_is_gated_or_exempt():
    gated = freshness_gated()
    exempt = freshness_exempt()
    discovered = set(_source_year_models())
    unknown = discovered - set(gated) - set(exempt)
    assert not unknown, f"新增 source_year 表未纳入新鲜度门禁：{sorted(unknown)}"
    assert all(reason for reason in exempt.values()), "豁免必须写原因，不能静默跳过"
    assert not (set(gated) & set(exempt)), "同一板块不能既纳管又豁免"


def test_source_year_is_fresh_for_gated_datasets():
    from sqlalchemy import func, select

    from db.database import session_scope

    current_year = datetime.now(UTC).year
    models = _source_year_models()
    stale: list[str] = []
    for name in freshness_gated():
        model = models[name]
        with session_scope() as s:
            max_year = int(s.scalar(select(func.max(model.source_year))) or 0)
        if max_year < current_year - 1:
            stale.append(f"{name}: max(source_year)={max_year} < {current_year - 1}")
    assert not stale, "数据已过期，必须补采或显式豁免：\n" + "\n".join(stale)
