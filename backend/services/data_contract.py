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

from collections.abc import Iterable
from typing import Any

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
    "static_official_moe": "official",  # 教育部名单静态官方源
    "moe_official": "official",
    "moe": "official",  # 历史短拼写（universities.source 默认值）
    # 官方转录（人工从 PDF 转录，合规时算官方）
    "official_transcribed": "official_transcribed",
    "transcribed_official": "official_transcribed",
    # 派生
    "derived": "derived",
    "estimate": "estimated",
    # 估算 / 第三方 / 真实抓取（一律非官方）
    "estimated": "estimated",
    "estimated_real": "estimated",  # 真实抓取校线但按估算处理，永不标官方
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


# 展示档位：五档之上把 estimated 细分为两种「真实但非官方」，并保留 unknown。
# 覆盖矩阵/来源占比用它，判定规则也只有这一份 —— 不允许第二个模块再维护映射表
# （历史上 coverage 自带一张 _SOURCE_TIER，导致 third_party_text 在一个出口是
# estimated、在另一个出口是 unknown，17% 的一分一段被显示成「来源未知」）。
DISPLAY_TIERS = (
    "official",
    "official_transcribed",
    "estimated_real",
    "third_party_transcribed",
    "estimated",
    "derived",
    "demo",
    "unknown",
)

# 真实抓取但非官方（第三方逐校抓取/真实位次），单独成档便于看数据成色
_ESTIMATED_REAL_ALIASES = frozenset({"estimated_real", "real"})


def split_tier(value: Any) -> str:
    """把原始 ``data_source`` 归一到展示档位（:data:`DISPLAY_TIERS`）。

    与 :func:`normalize` 的关系：先走同一张别名表得到规范 tier，只有
    ``estimated`` 再按原始值细分（``estimated_real`` / ``third_party_*``）。
    别名表里**没有**的取值一律 ``unknown``——unknown 的语义是「代码写了一个
    词表不认识的来源」，必须暴露出来，不能悄悄折进 estimated。
    """
    key = str(value or "").strip().lower()
    aliased = _ALIASES.get(key)
    if aliased is None:
        return "unknown"
    if aliased != "estimated":
        return aliased
    if key in _ESTIMATED_REAL_ALIASES:
        return "estimated_real"
    if key.startswith("third_party"):
        return "third_party_transcribed"
    return "estimated"


def official_values() -> tuple[str, ...]:
    """所有「事实层」原始取值的白名单（SQL ``IN`` 用，避免逐行 Python 判定）。"""
    return tuple(sorted(k for k, v in _ALIASES.items() if v in FACT_TIERS))


# 落库拼写归一：历史数据集文件里写的是 ``third_party_text``（B2 前），
# 库内统一存 ``third_party_transcribed``。放在契约里而不是各写入方各写一张表，
# 否则每加一个写入入口就多一份别名。
STORE_ALIASES = {
    "third_party_text": "third_party_transcribed",
}


def canonical_source(value: Any) -> str:
    """把写入方的来源拼写归一到库内规范取值（未登记的原样返回，交由校验拒绝）。"""
    key = str(value or "").strip().lower()
    return STORE_ALIASES.get(key, key)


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
        "display_tiers": list(DISPLAY_TIERS),
        "fact_tiers": sorted(FACT_TIERS),
        "display": dict(_DISPLAY),
        "grade_map": {t: grade(t) for t in SOURCE_TIERS},
        "estimated_real_is_fact": is_fact("estimated_real"),
        "official_transcribed_needs_proof": True,  # source_url + sha256
    }


# ---------------------------------------------------------------------------
# 核心字段落库契约（F0）：官网 / 院校身份字段的统一口径。
# 与五档 tier 同源——官网等元数据同样不臆造、可点、走契约。
# ---------------------------------------------------------------------------

# 主管部门类别（对齐权威站点「教育部/其他部委/地方/军校」口径，补公安）
SUPERVISOR_CATEGORIES = ("教育部", "其他部委", "地方", "军校", "公安部", "司法部", "其他")
POLICE_TYPES = ("公安", "司法")

# 官网落库分层：L1 重点院校逐所核实，L2 精英半自动，L3 普通留空待核
WEBSITE_TIERS = ("L1", "L2", "L3", "pending")


# 官网字段合法性：官网必须可点 http(s)，且带一条 official 来源才可标"官方"
def website_is_clickable(url: Any) -> bool:
    return str(url or "").startswith(("http://", "https://"))


def supervisor_category(belong: Any) -> str:
    """把 belong 自由文本规范到主管部门类别；无法判定归「其他」（不臆造）。"""
    b = str(belong or "").strip()
    if not b:
        return "其他"
    # 军校判定从严：仅「军队/军委/解放军/武警部队」等军事机关；
    # 「空军装备部/兵器工业」等军工部委属其他部委，不误判为军校
    if any(k in b for k in ("军委", "解放军", "武警部队", "中央军委")) or b in ("军队", "部队"):
        return "军校"
    if "公安" in b:
        return "公安部"
    if "司法" in b:
        return "司法部"
    if b == "教育部" or "教育部直属" in b:
        return "教育部"
    if (
        "地方" in b
        or any(b.endswith(s) for s in ("省", "市", "自治区", "教育厅"))
        or "省属" in b
        or "市属" in b
    ):
        return "地方"
    if "部" in b:
        return "其他部委"
    return "其他"


def core_fields_contract() -> dict:
    """供 /api/admin/core-fields 与前端对齐的核心字段口径。"""
    return {
        "ok": True,
        "fields": {
            "website": "院校官网首页：可点 http(s)，须来自官方源，取不到留空标待核，不臆造",
            "links": "多入口链接数组：{kind,url,source_id,official,sha256}，官网/招生网/官方名单",
            "supervisor_category": "主管部门类别（规范取值，见 categories）",
            "is_police": "是否公安/司法类院校（教育部名单内，真实标识码）",
            "police_type": "公安类（公安联考）/ 司法类（司法联考）",
            "is_military": "是否军校（非教育部名单，MIL_* 虚拟码）",
            "aliases": "旧名/别名数组：更名旧名仅作匹配，不作为独立院校",
        },
        "supervisor_categories": list(SUPERVISOR_CATEGORIES),
        "police_types": list(POLICE_TYPES),
        "website_tiers": list(WEBSITE_TIERS),
        "discipline": {
            "no_fabrication": "官网取不到留空标待核，禁止填第三方站点冒充",
            "clickable_required": "可点 http(s) 且带 official 来源才可标官方",
            "contract_bound": "source_tier 走五档契约，无 sha256 只标参考",
            "not_in_recommend": "官网是元数据，不进推荐算法、不改可信度等级",
            "identity_key_unchanged": "公安用教育部标识码、军校用 MIL_*，主键不动",
        },
    }
