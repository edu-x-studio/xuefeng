"""G3c 地基：科类口径单一真源契约测试（回归守护）。

核心纪律：
- 任意别名在四种 context 归一到同一规范档；
- 选考* / 理科 / 文科 / 科目组合 → 规范三档；
- content 口径综合→综合/未改革，data 口径综合→综合；
- 兼容导出（各服务的 SUBJECT_ALIASES / RANKTABLE_SUBJECT_ALIASES）仍可用。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from services import subject_registry as S


def test_canonical_three_tiers():
    for alias in ("物理", "物理类", "理科", "理工类", "物理科目组合", "物理方向"):
        assert S.canonical(alias) == "物理类", alias
    for alias in ("历史", "历史类", "文科", "文史类", "历史科目组合", "历史方向"):
        assert S.canonical(alias) == "历史类", alias
    for alias in ("综合", "综合类", "综合/未改革", "未改革", "选考物理", "选考化学", "选考历史"):
        assert S.canonical(alias) == "综合", alias


def test_context_normalize():
    assert S.normalize("选考物理", "data") == "综合"
    assert S.normalize("选考物理", "content") == "综合/未改革"
    assert S.normalize("选考物理", "ranktable") == "综合"
    assert S.normalize("理科", "content") == "物理类"


def test_equivalent_across_aliases():
    assert S.equivalent("选考物理", "综合/未改革") is True
    assert S.equivalent("理科", "物理") is True
    assert S.equivalent("理科", "文科") is False


def test_is_valid():
    assert S.is_valid("理科") is True
    assert S.is_valid("综合/未改革") is True
    assert S.is_valid("随便") is False


def test_service_compat_exports():
    from services import admission as A
    from services import equiv_score as E
    from services import same_rank as SR

    assert A.SUBJECT_ALIASES["综合/未改革"] == "综合"
    assert E.RANKTABLE_SUBJECT_ALIASES["理科"] == "物理类"
    assert SR.SUBJECT_ALIASES["选考物理"] == "综合"


def test_major_groups_content_context():
    from services import major_groups as MG

    assert MG._norm_subject("物理") == "物理类"
    assert MG._norm_subject("选考物理") == "综合/未改革"
    assert MG._norm_subject("理科") == "物理类"
