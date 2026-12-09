"""S13：院校统计唯一出口。

背景：学校事实源曾有 5 条读取路径（旧表 `universities` / 身份表
`university_identities` / `universities_national.json` / `unified_universities.json`
/ `shared/content.json`），导致管理端看板 2868 与院校浏览器 2893 同屏矛盾。
本模块是**唯一**统计出口，其他模块不再各自 `count()`。

口径（见 `docs/roadmap-S13-2026-12-09.md` D1–D5）：

- ``total``：身份表全量，含军校、虚拟集团、合并别名（2893）。
- ``national_count``：取 ``meta.national_count``（2868）。**不等于**
  ``in_national_list`` 行数（2869）——多出的那条是已合并的别名院校。
- 精英计数排除 ``identity_type == "virtual_group"``：中国地质大学/中国石油大学
  是聚合条目，与其北京/武汉、北京/华东分校并列计数会重复。
- 军校无校址，省份为空进 ``province_unknown`` 桶，不硬回填。

降级：身份文档为空（新库尚未播种）时回退旧表并置 ``degraded=True``，
调用方据此报 warn 而不是 fail。
"""

from __future__ import annotations

from typing import Any

from services import unified_universities as UU

_CACHE: dict[str, Any] = {"revision": None, "data": None}

_LEVELS = ("本科", "专科")


def _from_identity(rows: list[dict]) -> dict[str, Any]:
    meta = UU.meta() or {}
    total = len(rows)

    benke = sum(1 for r in rows if r.get("level") == "本科")
    zhuanke = sum(1 for r in rows if r.get("level") == "专科")
    military = sum(1 for r in rows if r.get("is_military"))
    virtual_group = sum(1 for r in rows if r.get("identity_type") == "virtual_group")
    merged_alias = sum(1 for r in rows if r.get("identity_type") == "merged_alias")

    national_count = int(meta.get("national_count") or 0)
    if not national_count:
        # meta 缺失时按身份分组反推，保证分项仍可加和到 total。
        national_count = total - military - virtual_group - merged_alias

    # 虚拟集团是聚合条目，不进精英计数，避免与其分校重复。
    elite_rows = [r for r in rows if r.get("identity_type") != "virtual_group"]
    is_985 = sum(1 for r in elite_rows if r.get("is_985"))
    is_211 = sum(1 for r in elite_rows if r.get("is_211"))

    return {
        "total": total,
        "national_count": national_count,
        "military": military,
        "virtual_group": virtual_group,
        "merged_alias": merged_alias,
        "benke": benke,
        "zhuanke": zhuanke,
        "unknown_level": total - benke - zhuanke,
        "is_985": is_985,
        "is_211": is_211,
        "is_211_non_985": max(is_211 - is_985, 0),
        "is_dfc": sum(1 for r in elite_rows if r.get("is_dfc")),
        "province_unknown": sum(1 for r in rows if not r.get("province")),
        "website_filled": sum(1 for r in rows if r.get("website")),
        "degraded": False,
    }


def _from_legacy() -> dict[str, Any]:
    """身份文档为空时的降级口径：旧表只有教育部名单，无军校/虚拟集团。"""
    from db import repository as repo

    counts = repo.university_counts()
    total = int(counts.get("total", 0) or 0)
    benke = int(counts.get("count_benke", 0) or 0)
    zhuanke = int(counts.get("count_zhuanke", 0) or 0)
    return {
        "total": total,
        "national_count": total,
        "military": 0,
        "virtual_group": 0,
        "merged_alias": 0,
        "benke": benke,
        "zhuanke": zhuanke,
        "unknown_level": max(total - benke - zhuanke, 0),
        "is_985": int(counts.get("count_985", 0) or 0),
        "is_211": int(counts.get("count_211", 0) or 0),
        "is_211_non_985": max(
            int(counts.get("count_211", 0) or 0) - int(counts.get("count_985", 0) or 0), 0
        ),
        "is_dfc": int(counts.get("count_dfc", 0) or 0),
        "province_unknown": 0,
        "website_filled": 0,
        "degraded": True,
    }


def cache_invalidate() -> None:
    _CACHE["revision"] = None
    _CACHE["data"] = None


def summary() -> dict[str, Any]:
    """一次拿到全部口径数字。缓存随身份文档失效，不设时间窗。"""
    revision = UU.revision()
    if _CACHE["revision"] == revision and _CACHE["data"] is not None:
        return dict(_CACHE["data"])
    rows = UU.all()
    data = _from_identity(rows) if rows else _from_legacy()
    _CACHE["revision"] = revision
    _CACHE["data"] = data
    return dict(data)


def by_province() -> list[dict[str, Any]]:
    """按省分组，空省份单独成桶（军校不按校址统计）。"""
    buckets: dict[str, int] = {}
    for r in UU.all():
        key = str(r.get("province") or "").strip()
        if not key:
            continue
        buckets[key] = buckets.get(key, 0) + 1
    return [
        {"province": k, "count": v}
        for k, v in sorted(buckets.items(), key=lambda kv: (-kv[1], kv[0]))
    ]


def by_level() -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    for r in UU.all():
        key = str(r.get("level") or "").strip() or "未知"
        counts[key] = counts.get(key, 0) + 1
    order = {name: idx for idx, name in enumerate(_LEVELS)}
    return [
        {"level": k, "count": v}
        for k, v in sorted(counts.items(), key=lambda kv: (order.get(kv[0], 99), kv[0]))
    ]


def by_identity() -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    for r in UU.all():
        key = str(r.get("identity_type") or "unknown")
        counts[key] = counts.get(key, 0) + 1
    return [
        {"identity_type": k, "count": v}
        for k, v in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]


def province_distribution(top: int = 10) -> list[dict[str, Any]]:
    """看板用的省份分布：前 N 省 + 其余省合计 + 未标注桶。

    三项相加恒等于 ``total``，避免图表总数与 KPI 对不上——军校不按校址统计，
    单独成桶而不是混进「未知省」。
    """
    rows = by_province()
    head = rows[: max(int(top), 1)]
    out = [{"name": r["province"], "value": r["count"]} for r in head]
    rest = rows[len(head) :]
    if rest:
        out.append({"name": f"其他 {len(rest)} 省", "value": sum(r["count"] for r in rest)})
    unknown = summary()["province_unknown"]
    if unknown:
        out.append({"name": "未标注省份（军校）", "value": unknown})
    return out
