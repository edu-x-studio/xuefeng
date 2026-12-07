"""G3c 地基：科类口径单一真源（subject_registry）。

过去别名表散落四处（admission / equiv_score / major_groups / same_rank），
且 major_groups 的映射方向与其他相反——综合改革省新增别名要改四个文件，漏一个就静默错配。

本模块提供唯一归一入口，三种目标口径：
- data：物理类 / 历史类 / 综合（校线、基线、一分一段内部口径）；
- content：物理类 / 历史类 / 综合/未改革（前端、内容侧口径）；
- ranktable：同 data，但额外接受 选考*/理科/文科/科目组合 等落盘别名。

canonical(subject) → 无论哪种输入，归一到 data 三档（物理类/历史类/综合）。
normalize(subject, context) → 归一到指定口径。
"""

from __future__ import annotations

# 规范三档（data 口径）
CANONICAL = ("物理类", "历史类", "综合")

# 所有别名 → 规范档（data）。覆盖内容侧、落盘侧、选考科目。
ALIASES = {
    # 内容侧
    "综合/未改革": "综合",
    "综合类": "综合",
    "综合改革": "综合",
    "未改革": "综合",
    # 传统/落盘
    "理科": "物理类",
    "理工类": "物理类",
    "物理科目组合": "物理类",
    "物理方向": "物理类",
    "文科": "历史类",
    "文史类": "历史类",
    "历史科目组合": "历史类",
    "历史方向": "历史类",
    # 选考科目（山东等综合改革省同考生池）
    "选考物理": "综合",
    "选考化学": "综合",
    "选考生物": "综合",
    "选考思想政治": "综合",
    "选考历史": "综合",
    "选考地理": "综合",
    # 简写
    "物理": "物理类",
    "历史": "历史类",
    "综合": "综合",
}

# content 口径：综合 → 综合/未改革
_CONTENT_OVERRIDE = {"综合": "综合/未改革"}


def canonical(subject: str) -> str:
    """任意别名 → data 规范档（物理类/历史类/综合）；无法识别返回原值。"""
    s = str(subject or "").strip()
    if s in CANONICAL:
        return s
    return ALIASES.get(s, s)


def normalize(subject: str, context: str = "data") -> str:
    """归一到指定口径。context: data / content / ranktable。"""
    c = canonical(subject)
    if context == "content" and c in _CONTENT_OVERRIDE:
        return _CONTENT_OVERRIDE[c]
    return c


def is_valid(subject: str) -> bool:
    return canonical(subject) in CANONICAL


def equivalent(a: str, b: str) -> bool:
    """两个科类写法是否指向同一规范档。"""
    return canonical(a) == canonical(b)


def all_aliases() -> dict[str, str]:
    return dict(ALIASES)


def coverage() -> dict:
    return {
        "ok": True,
        "canonical": list(CANONICAL),
        "alias_count": len(ALIASES),
        "contexts": ["data", "content", "ranktable"],
    }
