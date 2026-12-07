"""G3d 地基：批次口径映射（batch_taxonomy）。

产品 tier（普通一本/普通二本/专科）是对官方批次的二次解释。本服务把每省每档
实际对应的官方口径显式化，供前端展示真实文案，杜绝"≈原一本线"这类误导。

提供：
- ``mapping_for(province, tier)``：{official, label, is_secondary_interpretation}；
- ``label_for(province, tier)``：面向用户的口径文案；
- ``describe(province)``：该省批次体系说明；
- ``coverage()``。
"""

from __future__ import annotations

import os

_DATA = os.path.join(os.path.dirname(__file__), "..", "data", "batch_taxonomy.json")
_CACHE: dict | None = None


def _load() -> dict:
    global _CACHE
    if _CACHE is None:
        from services import authoritative as AUTH

        _doc = AUTH.doc("batch_taxonomy")
        if isinstance(_doc, dict) and _doc:
            _CACHE = _doc
        else:
            return {"meta": {}, "official_batch_types": {}, "tier_mapping": {}}
    return _CACHE


def invalidate_cache() -> None:
    global _CACHE
    _CACHE = None


def _group_for(province: str) -> dict:
    tm = _load().get("tier_mapping", {})
    for key in ("_merged_bachelor", "_comprehensive", "_beijing_shanghai"):
        g = tm.get(key, {})
        if province in (g.get("provinces") or []):
            return g
    return tm.get("_default", {})


def mapping_for(province: str, tier: str) -> dict:
    """返回 tier 在该省的官方口径映射；无该档（如山东无二本）返回 None。"""
    group = _group_for(province)
    m = group.get(tier)
    if m is None:
        return {
            "tier": tier,
            "official": "",
            "label": "",
            "available": False,
            "note": f"{province} 无「{tier}」这一档（官方批次体系不同）",
        }
    return {
        "tier": tier,
        "official": m.get("official", ""),
        "label": m.get("label", ""),
        "available": True,
        "is_secondary_interpretation": tier in ("普通一本", "普通二本"),
    }


def label_for(province: str, tier: str) -> str:
    m = mapping_for(province, tier)
    return m["label"] if m["available"] else ""


def describe(province: str) -> str:
    group = _group_for(province)
    return group.get("_note", "按未合并批次省份口径：本科一批/二批/专科批。")


def coverage() -> dict:
    d = _load()
    tm = d.get("tier_mapping", {})
    provinces = set()
    for key in ("_merged_bachelor", "_comprehensive", "_beijing_shanghai"):
        provinces |= set(tm.get(key, {}).get("provinces") or [])
    return {
        "ok": True,
        "official_batch_types": len(d.get("official_batch_types", {})),
        "special_provinces": sorted(provinces),
        "source": d.get("meta", {}).get("source", ""),
    }
