"""G11-B4 门禁：工作台明细来自真实表，不再拼占位数据。

体检确认：rank.provinces 恒为 0、equiv.years 恒为空、major_group.groups 恒为 0，
由考试院省份列表拼出。本测试断言三个 loader 返回真实统计值。
"""

import os

os.environ.setdefault("XUEFENG_DB_PATH", "/tmp/xf_test.db")

from services import entity_registry as ER


def test_rank_rows_have_real_province_counts():
    page = ER.load("rank", page_size=200)
    total, rows = page["total"], page["items"]
    assert total > 0, "前置：一分一段应有数据"
    provinces = [r.get("provinces", 0) for r in rows]
    assert any(int(p) > 0 for p in provinces), (
        f"rank.provinces 不应恒为 0（占位未清）：{provinces[:5]}"
    )


def test_equiv_rows_have_real_years():
    page = ER.load("equiv", page_size=200)
    total, rows = page["total"], page["items"]
    assert total > 0
    year_strings = [r.get("years", "") for r in rows]
    assert any(s for s in year_strings), (
        f"equiv.years 不应恒为空（占位未清）：{year_strings[:5]}"
    )


def test_major_group_rows_have_real_counts():
    page = ER.load("major_group", page_size=200)
    total, rows = page["total"], page["items"]
    assert total > 0
    groups = [r.get("groups", 0) for r in rows]
    assert any(int(g) > 0 for g in groups), (
        f"major_group.groups 不应恒为 0（占位未清）：{groups[:5]}"
    )


def test_school_lines_aggregate_still_works():
    """校线聚合视图回归：按年统计行数/院校数，不受本批改动影响。"""
    page = ER.load("school_line", page_size=200)
    total, rows = page["total"], page["items"]
    assert total > 0
    assert all(r.get("data_source") == "aggregate" for r in rows)
