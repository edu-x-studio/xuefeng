"""S13-B1 门禁：院校统计唯一出口（先红后绿）。

背景：学校事实源原有 5 条读取路径（旧表 / 身份表 / 两份 JSON / 内容快照），
看板 2868 与实体浏览器 2893 同屏矛盾。本测试锁定 `university_stats` 的口径：

- total 以身份表为准（2893），national_count 取 meta（2868），二者不可互换；
- 层次与身份两个维度都必须可加和到 total，不允许再出现「专科恒为 0」；
- 精英计数排除 virtual_group（聚合条目与其分校重复），985 仍含国防科大；
- 军校无校址，省份单列 unknown，不硬回填。

锁定具体数字是刻意的：数据更新时这里一起改，避免再次静默漂移。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from services import unified_universities as UU
from services import university_stats as US


def test_total_matches_identity_doc():
    summary = US.summary()
    assert summary["total"] == len(UU.all())
    assert summary["total"] == UU.meta().get("total") == 2893
    assert summary["degraded"] is False


def test_national_count_comes_from_meta_not_row_flag():
    """in_national_list 是 2869（含合并别名），对外名单数必须取 meta 的 2868。"""
    summary = US.summary()
    flagged = sum(1 for u in UU.all() if u.get("in_national_list"))
    assert flagged == 2869
    assert summary["national_count"] == 2868
    assert summary["national_count"] != flagged


def test_level_partition_adds_up():
    summary = US.summary()
    assert summary["benke"] + summary["zhuanke"] + summary["unknown_level"] == summary["total"]
    assert summary["benke"] == 1333
    assert summary["zhuanke"] == 1560


def test_identity_partition_adds_up():
    summary = US.summary()
    parts = (
        summary["national_count"]
        + summary["military"]
        + summary["virtual_group"]
        + summary["merged_alias"]
    )
    assert parts == summary["total"], (
        f"身份分组不可加和：{summary['national_count']}+{summary['military']}"
        f"+{summary['virtual_group']}+{summary['merged_alias']} != {summary['total']}"
    )
    assert summary["military"] == 22
    assert summary["virtual_group"] == 2


def test_elite_counts_exclude_virtual_group():
    """中国地质大学/中国石油大学是聚合条目，计 211 会与两所分校重复。"""
    summary = US.summary()
    assert summary["is_985"] == 39
    assert summary["is_211"] == 115
    assert summary["is_211_non_985"] == 76
    assert summary["is_211_non_985"] == summary["is_211"] - summary["is_985"]


def test_province_unknown_is_bucketed():
    summary = US.summary()
    rows = US.by_province()
    assert summary["province_unknown"] == 19
    assert sum(r["count"] for r in rows) + summary["province_unknown"] == summary["total"]
    assert "河南" in {r["province"] for r in rows}
    assert all(r["province"] for r in rows), "空省份必须进 unknown 桶，不能作为空键出现在列表里"


def test_by_level_and_identity_shapes():
    levels = {r["level"]: r["count"] for r in US.by_level()}
    assert levels == {"本科": 1333, "专科": 1560}

    ident = {r["identity_type"]: r["count"] for r in US.by_identity()}
    assert ident["national"] == 2868
    assert ident["military"] == 22
    assert ident["virtual_group"] == 2
    assert sum(ident.values()) == 2893


def test_summary_is_stable_across_calls():
    first = US.summary()
    second = US.summary()
    assert first == second


def test_cache_invalidate_reflects_new_rows(monkeypatch):
    """缓存必须随 UU.invalidate_cache() 失效，否则导入新院校后统计长期陈旧。"""
    US.summary()
    original = UU.all()

    def _shrunk():
        return original[:-1]

    monkeypatch.setattr(UU, "all", _shrunk)
    US.cache_invalidate()
    assert US.summary()["total"] == len(original) - 1
    monkeypatch.undo()
    US.cache_invalidate()
    assert US.summary()["total"] == len(original)
