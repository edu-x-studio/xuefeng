"""A2 数据溯源聚合测试：复用 health 现成字段、不在客户端外发明细 samples、
estimated_real 永不升格官方、按省诚实标注缺官方投档表。"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from services import data_lineage as DL
from services import content as C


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
