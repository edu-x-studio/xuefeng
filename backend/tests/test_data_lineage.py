"""A2 数据溯源聚合测试：复用 health 现成字段、不在客户端外发明细 samples、
estimated_real 永不升格官方、按省诚实标注缺官方投档表。"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from services import content as C
from services import data_lineage as DL


def test_lineage_shape():
    r = DL.lineage()
    assert r["ok"] is True
    assert r["data_date"] == C.DATA_DATE
    assert "school_lines" in r and "sources" in r and "health" in r
    sl = r["school_lines"]
    assert sl["total"] >= 0
    assert sl["grade"] in ("official", "mixed", "estimated_real")
    # by_source 保持原样（不篡改来源口径）
    assert isinstance(sl["by_source"], dict)
    # estimated_real 与 official 分列，不能相加冒充官方
    assert "official" in sl and "estimated_real" in sl


def test_lineage_carries_dataset_overview():
    """抽屉「各板块规模」读 lineage 的 datasets（B0）。

    回归背景：``datasets`` 最初只加在 ``coverage()`` 上，而抽屉调的是按省溯源的
    ``lineage()``，真实模式下该区块直接空白——演示数据自带 datasets，把缺口盖住了。
    这里同时守「字段在」与「12 板块齐全且每块带 summary.rows」。
    """
    r = DL.lineage()
    datasets = r.get("datasets")
    assert isinstance(datasets, dict) and len(datasets) == 12
    assert "volunteer_limits" in datasets and "rank_segments" in datasets
    for key, item in datasets.items():
        assert item.get("label"), f"{key} 缺 label"
        assert item.get("mode") in ("slots", "rows", "none"), f"{key} mode 非法"
        summary = item.get("summary") or {}
        assert "rows" in summary and "official_pct" in summary, f"{key} summary 不全"


def test_lineage_health_is_summary_only():
    """health 摘要不外发 cross_check.samples（避免把全库明细丢给客户端）。"""
    r = DL.lineage()
    h = r["health"]
    if h.get("available"):
        assert "samples" not in h
        assert "checked" in h["cross_check"] and "warnings" in h["cross_check"]
        assert "control_line_violations" in h
        assert "seed" in h


def test_province_scope_honest():
    """按省下钻：有档案省时给出官方覆盖判断；无官方文件时给缺数据诚实提示。"""
    r = DL.lineage(province="河南", subject="物理类", year=2026)
    assert r["province"] == "河南"
    scope = r["province_scope"]
    assert scope["official_control_line"] in (True, False)
    assert isinstance(scope["official_school_line_file"], bool)
    # 缺官方投档表时的提示必须明确「非官方源」纪律
    hint = scope["missing_official_hint"]
    if hint:
        assert "非官方源" in hint and "同步" in hint


def test_caveat_discipline():
    """返回体必须写明 estimated_real 永不标官方、同步不提权威等级。"""
    r = DL.lineage()
    assert "estimated_real" in r["caveat"]
    assert "永不标官方" in r["caveat"]
    assert "不提升权威等级" in r["caveat"]


def test_coverage_matrix_shape():
    """覆盖矩阵：5 年 × 31 省 = 155 槽，两个数据集各自计数，缺口带原因。"""
    r = DL.coverage()
    assert r["ok"] is True
    assert r["data_date"] == C.DATA_DATE
    assert len(r["years"]) == 5
    assert len(r["provinces"]) == 31
    assert len(r["matrix"]) == 5
    assert r["summary"]["slots"] == 155
    assert 0 <= r["summary"]["rank_table_pct"] <= 100
    assert 0 <= r["summary"]["control_line_pct"] <= 100
    # 每个省年槽都明确标注了两个数据集是否覆盖
    for row in r["matrix"]:
        assert len(row["provinces"]) == 31
        for _prov, cell in row["provinces"].items():
            assert isinstance(cell["rank_table"], bool)
            assert isinstance(cell["control_line"], bool)
            if not cell["rank_table"]:
                assert cell["rank_gap_reason"] in r["gap_reason_labels"]


def test_coverage_gap_reasons_honest():
    """缺口原因必须诚实：西藏=官方不发布，不能显示成「同步即可得」。"""
    r = DL.coverage()
    y2026 = next(row for row in r["matrix"] if row["year"] == 2026)
    assert y2026["provinces"]["西藏"]["rank_gap_reason"] == "official_not_published"
    # 每个 reason 都有可读中文标签
    for label in r["gap_reason_labels"].values():
        assert label
    # 不能出现「同步即可得」这类误导措辞
    assert "同步即可" not in str(r["caveat"])
