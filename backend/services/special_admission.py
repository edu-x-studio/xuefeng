"""G3a 地基：特殊招生类型统一模型。

把散落在 major_groups.py 硬编码、SOURCES.md 注释里的特殊招生规则收归一处：
军校、警校、公费师范、定向士官、艺术体育、中外合作——各有独立批次与资格要求，
**不参与普通批冲稳保判断**（避免"你能上军校"这种忽略政审体检的误导断言）。

提供：
- ``types()`` / ``get(name)``：配置查询；
- ``non_general_names()``：不进普通专业池的类型名集合（供 major_groups 生成 _NON_GENERAL）；
- ``qualification_for(name)``：面向用户的资格提示文案；
- ``is_special(name)`` / ``in_general_pool(name)``。
"""
from __future__ import annotations

import json
import os

_DATA = os.path.join(os.path.dirname(__file__), "..", "data", "special_admission_types.json")
_CACHE: dict | None = None


def _load() -> dict:
    global _CACHE
    if _CACHE is None:
        from services import authoritative as AUTH

        _doc = AUTH.doc("special_admission")
        if isinstance(_doc, dict) and _doc:
            _CACHE = _doc
        else:
            # DB 尚未播种：不固化空缓存，保留 None 以便下次重试（避免收集期污染）。
            return {"meta": {}, "types": {}}
    return _CACHE


def invalidate_cache() -> None:
    global _CACHE
    _CACHE = None


def types() -> dict:
    return _load().get("types", {})


def get(name: str) -> dict | None:
    return types().get(str(name or ""))


def non_general_names() -> set[str]:
    """不进普通专业池的类型名集合（G3a 取代 major_groups 硬编码 _NON_GENERAL）。"""
    return {name for name, cfg in types().items() if not cfg.get("in_general_pool", False)}


def is_special(name: str) -> bool:
    return name in types()


def in_general_pool(name: str) -> bool:
    cfg = get(name)
    return bool(cfg and cfg.get("in_general_pool", False))


def qualification_for(name: str) -> str:
    """面向用户的资格提示；普通类型返回空串。"""
    cfg = get(name)
    return (cfg.get("qualification_note") or "") if cfg else ""


def batch_of(name: str) -> str:
    cfg = get(name)
    return (cfg.get("batch") or "") if cfg else ""


def coverage() -> dict:
    t = types()
    return {
        "ok": True,
        "total": len(t),
        "non_general": sorted(non_general_names()),
        "with_qualification_note": sum(1 for c in t.values() if c.get("qualification_note")),
        "source": _load().get("meta", {}).get("source", ""),
    }
