"""G1 地基：统一院校主数据服务（院校身份单一真源）。

下游（院线 university_code / 推荐 / 军校 / 专业组 / 核验）都应以 code 关联院校，
而不是校名字符串。校名仅作展示与录入辅助。

提供：
- ``by_code(code)`` / ``by_name(name)``：按主键或校名取规范院校；
- ``code_of(name)``：校名 → code（先精确、再归一化），供校线导入时补 university_code；
- ``normalize_name(name)``：NFKC + 去空白，供匹配；
- ``all()`` / ``military()`` / ``elite(tier)``：列表查询；
- ``meta()`` / ``coverage()``：治理信息。
"""
from __future__ import annotations

import json
import os
import unicodedata

_DATA = os.path.join(os.path.dirname(__file__), "..", "data", "unified_universities.json")
_CACHE: dict | None = None
_BY_CODE: dict[str, dict] = {}
_BY_NAME: dict[str, dict] = {}


def _load() -> dict:
    global _CACHE, _BY_CODE, _BY_NAME
    if _CACHE is None:
        try:
            with open(_DATA, "r", encoding="utf-8") as f:
                _CACHE = json.load(f)
        except Exception:
            _CACHE = {"meta": {}, "universities": []}
        _BY_CODE = {u["code"]: u for u in _CACHE.get("universities", [])}
        _BY_NAME = {u["name"]: u for u in _CACHE.get("universities", [])}
    return _CACHE


def invalidate_cache() -> None:
    global _CACHE, _BY_CODE, _BY_NAME
    _CACHE = None
    _BY_CODE = {}
    _BY_NAME = {}


def normalize_name(name: str) -> str:
    return "".join(unicodedata.normalize("NFKC", str(name or "")).split())


def all() -> list[dict]:
    return list(_load().get("universities", []))


def by_code(code: str) -> dict | None:
    _load()
    return _BY_CODE.get(str(code or ""))


def by_name(name: str) -> dict | None:
    _load()
    key = normalize_name(name)
    return _BY_NAME.get(key) or _BY_NAME.get(str(name or ""))


def code_of(name: str) -> str:
    """校名 → 规范 code。精确 + 归一化匹配；匹配不到返回空串（不臆造）。"""
    u = by_name(name)
    return u["code"] if u else ""


def military() -> list[dict]:
    return [u for u in all() if u.get("is_military")]


def elite(tier: str = "") -> list[dict]:
    out = [u for u in all() if u.get("in_elite_list")]
    if tier == "985":
        return [u for u in out if u.get("is_985")]
    if tier == "211":
        return [u for u in out if u.get("is_211") and not u.get("is_985")]
    return out


def meta() -> dict:
    return _load().get("meta", {})


def coverage() -> dict:
    m = meta()
    rows = all()
    codes = [u["code"] for u in rows]
    return {
        "ok": True,
        "total": len(rows),
        "unique_codes": len(set(codes)),
        "national": sum(1 for u in rows if u.get("in_national_list")),
        "special": sum(1 for u in rows if not u.get("in_national_list")),
        "military": sum(1 for u in rows if u.get("is_military")),
        "elite_985": sum(1 for u in rows if u.get("is_985")),
        "source": m.get("source", ""),
    }
