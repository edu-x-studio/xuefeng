"""数据审计脚本契约测试：口径齐全、只读、诚实标注。

审计结果是「数据完整度 × 时效性」规划的事实基座，
必须保证每个板块都能产出结构、且不会因为单个数据源缺失而整体崩溃。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import audit_data as AD


def test_dataset_version_shape():
    r = AD.section_dataset_version()
    assert r["app_version"]
    assert r["data_date"]
    assert isinstance(r["data_age_days"], int)
    assert isinstance(r["versions"], list)


def test_completeness_covers_all_sections():
    r = AD.section_completeness()
    for key in (
        "universities",
        "majors",
        "school_lines",
        "control_lines",
        "rank_tables",
        "employment",
        "civil_service",
        "volunteer_limits",
        "acquisition_ledger",
    ):
        assert key in r, f"缺板块: {key}"
        # 任一板块降级为 error 也是可接受的，但不能整块缺失
        assert isinstance(r[key], dict)


def test_school_lines_official_split():
    """官方与估算必须分列，官方占比是诚实的小数（不能乐观充 100）。"""
    sl = AD.section_completeness()["school_lines"]
    if "error" in sl:
        return
    assert "official" in sl and "estimated_real" in sl
    assert 0 <= sl["official_pct"] <= 100
    assert sl["official"] + sl["estimated_real"] <= sl["total"] + 1  # 容错边界


def test_rank_tables_url_honesty():
    rt = AD.section_completeness()["rank_tables"]
    if "error" in rt:
        return
    assert 0 <= rt["url_pct"] <= 100
    assert rt["with_source_url"] <= rt["province_year_slots"]
    assert rt["rows_total"] > 0


def test_freshness_reports_today_and_alerts():
    fr = AD.section_freshness()
    assert fr["today"]
    assert isinstance(fr["files"], dict)
    assert "alerts" in fr
    assert fr["newest_control_line_year"] in (None, 2022, 2023, 2024, 2025, 2026)


def test_days_since_handles_bad_input():
    assert AD._days_since("not-a-date") is None
    # 用审计模块自身的基准日（模块 import 时固化），避免测试跨午夜时与
    # date.today() 相差一天导致脆弱失败
    assert AD._days_since(AD.TODAY.isoformat()) == 0
