"""数据可信度契约（P0）：全端对「什么算官方、什么算派生」只有一套口径。

这是施工图 P0 的产物——**不动数据，只立规矩**。所有服务引用本模块的
`SOURCE_TIERS` / `is_fact()` / `display_label()` / `mark_derived()`，不再各自
硬编码字符串字面量。

五档口径（与前端 theme.ts 的 credGrade 对齐）：
- official              考试院/教育部官方原件，带可点 source_url
- official_transcribed  人工从官方 PDF/图片转录，带 source_url + sha256，可标「官方」
- derived               算法派生指标（ease/bands/难度系数等），非采集事实
- estimated             模型估算或第三方转述（含历史值 estimated_real/real/...），永不标官方
- demo                  离线演示样例

关键纪律（写进代码，不靠自觉）：
1. `estimated_real` 及一切第三方/估算别名 **永不** is_fact、`never_official()`。
2. `official_transcribed` 可标官方，但必须同时带 source_url 与 sha256 才算数。
3. `mark_derived()` 给派生字段打标，杜绝派生指标冒充采集事实。
"""
from __future__ import annotations

from typing import Any, Iterable

# 五档规范 tier（唯一真源；前端 credGrade 与本表逐字对齐）
SOURCE_TIERS = ("official", "official_transcribed", "derived", "estimated", "demo")

# 事实层：只有官方原件与官方转录是「采集事实」，派生/估算/演示都不是。
FACT_TIERS = frozenset({"official", "official_transcribed"})

# 可被用户看到的「官方」徽章档位：仅官方原件 + 合规的官方转录。
# estimated_* / real / third_party_* 一律不在此列。
OFFICIAL_TIERS = frozenset({"official"})  # official_transcribed 需经 can_be_official() 校验后才算

# 历史散落取值 → 规范 tier。凡未列出的值一律归 estimated（宁可降级，不冒充官方）。
_ALIASES = {
    # 官方原件
    "official": "official",
    "official_table": "official",
    "official_overlay": "official",
    "static_official_moe": "official",   # 教育部名单静态官方源
    "moe_official": "official",
    # 官方转录（人工从 PDF 转录，合规时算官方）
    "official_transcribed": "official_transcribed",
    "transcribed_official": "official_transcribed",
    # 派生
    "derived": "derived",
    "estimate": "estimated",
    # 估算 / 第三方 / 真实抓取（一律非官方）
    "estimated": "estimated",
    "estimated_real": "estimated",       # 真实抓取校线但按估算处理，永不标官方
    "real": "estimated",
    "third_party": "estimated",
    "third_party_text": "estimated",
    "third_party_transcribed": "estimated",
    "third_party_snapshot": "estimated",
    "school_line": "estimated",
    "db": "estimated",
    # 演示
    "demo": "demo",
    "sample": "demo",
}

_DISPLAY = {
    "official": "官方可溯源",
    "official_transcribed": "官方原件转录",
    "derived": "模型派生",
    "estimated": "估算/参考",
    "demo": "演示数据",
}

# 前端四档：official / real / estimated / demo（theme.ts CredGrade）
# 五 tier 收敛到四档；official_transcribed 合规时落 official 档。
_TO_GRADE = {
    "official": "official",
    "official_transcribed": "official",
    "derived": "estimated",
    "estimated": "estimated",
    "estimated_real": "estimated",
    "demo": "demo",
}


def normalize(value: Any) -> str:
    """把任意历史取值归一到规范 tier；未知值降级为 estimated。"""
    key = str(value or "").strip().lower()
    return _ALIASES.get(key, "estimated")


def is_fact(value: Any) -> bool:
    """是否事实层（官方原件/官方转录）。estimated_real 恒为 False。"""
    return normalize(value) in FACT_TIERS


def never_official(value: Any) -> bool:
    """该取值是否「永不标官方」。用于守护 estimated_real 等。"""
    return normalize(value) not in FACT_TIERS


def can_be_official(value: Any, *, source_url: str = "", sha256: str = "") -> bool:
    """能否对外显示「官方」徽章。

    - official：恒可（原件本就带 source_url）。
    - official_transcribed：必须同时有 source_url + sha256 才算官方转录，
      否则降级为估算（防止「口头说是转录」冒充官方）。
    - 其余一律 False。
    """
    tier = normalize(value)
    if tier == "official":
        return True
    if tier == "official_transcribed":
        return bool(source_url) and bool(sha256)
    return False


def display_label(value: Any) -> str:
    """统一对外文案；未知值显示「估算/参考」，绝不 undefined。"""
    return _DISPLAY.get(normalize(value), _DISPLAY["estimated"])


def grade(value: Any) -> str:
    """映射到前端四档 CredGrade（official/real/estimated/demo）。"""
    key = str(value or "").strip().lower()
    return _TO_GRADE.get(key, _TO_GRADE.get(normalize(value), "estimated"))


def mark_derived(data: dict, fields: Iterable[str], *, note: str = "") -> dict:
    """给派生字段打标：在 dict 上写 ``data_source=derived`` 与可选说明。

    只标注、不伪造事实层来源。用于 verdict/recommend/civil_service 的
    bands / ease / 难度系数等派生指标（P6 全面接入）。返回同一 dict 便于链式调用。
    """
    data["data_source"] = "derived"
    for f in fields:
        data.setdefault("_derived_fields", []).append(f)
    if note:
        data["_derived_note"] = note
    return data


def mark_field_derived(data: dict, fields: Iterable[str], *, note: str = "") -> dict:
    """给「部分字段」打派生标记，不改变顶层 data_source。

    与 mark_derived() 的区别：后者把整个对象的 data_source 改成 derived，适用于
    整个返回体都是派生的场景；本函数适用于「对象里既有官方事实字段、又有算法
    派生字段」的混合场景（如 verdict 的 bands、civil_service 的 ease），只标记
    哪些字段是派生的，避免把官方门槛一起降级。

    写入 ``_derived_fields``（累积）与可选 ``_derived_note``，供前端/审计识别。
    """
    bucket = data.setdefault("_derived_fields", [])
    for f in fields:
        if f not in bucket:
            bucket.append(f)
    if note:
        data["_derived_note"] = note
    return data


def contract() -> dict:
    """供 /api/data-contract 与前端对齐用的契约描述。"""
    return {
        "ok": True,
        "tiers": list(SOURCE_TIERS),
        "fact_tiers": sorted(FACT_TIERS),
        "display": dict(_DISPLAY),
        "grade_map": {t: grade(t) for t in SOURCE_TIERS},
        "estimated_real_is_fact": is_fact("estimated_real"),
        "official_transcribed_needs_proof": True,  # source_url + sha256
    }
