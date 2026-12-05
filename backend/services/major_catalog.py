"""G3b 地基：专业口径主数据服务（专业身份单一真源）。

下游（就业/考公/核验/专业组）以教育部专业代码关联专业，替代中文名字符串。
但产品 212 专业名并非都是标准专业——本服务按映射类型区分：

- code_of(name)：主代码（standard/variant 取首位；group/category 取首位；special/vocational/unmapped 空）；
- codes_of(name)：全部官方代码（合并写法可多个）；
- type_of(name)：映射类型；
- equivalent(a, b)：两个产品专业名是否指向同一官方代码（用于跨服务一致性）。
- 名称匹配仍可用（fallback），但 code 优先，名称写法不同不再导致错配。

纪律：needs_verification 的专业不臆造代码（code_of 返回空），调用方须保留名称 fallback。
"""
from __future__ import annotations

import json
import os

_DATA = os.path.join(os.path.dirname(__file__), "..", "data", "major_catalog.json")
_CACHE: dict | None = None
_BY_CODE: dict[str, list[str]] = {}


def _load() -> dict:
    global _CACHE, _BY_CODE
    if _CACHE is None:
        try:
            with open(_DATA, "r", encoding="utf-8") as f:
                _CACHE = json.load(f)
        except Exception:
            _CACHE = {"meta": {}, "majors": {}}
        _BY_CODE = {}
        for name, e in _CACHE.get("majors", {}).items():
            for code in e.get("codes", []):
                _BY_CODE.setdefault(code, []).append(name)
    return _CACHE


def invalidate_cache() -> None:
    global _CACHE, _BY_CODE
    _CACHE = None
    _BY_CODE = {}


def get(name: str) -> dict | None:
    return _load().get("majors", {}).get(str(name or ""))


def codes_of(name: str) -> list[str]:
    e = get(name)
    return list(e.get("codes") or []) if e else []


def code_of(name: str) -> str:
    codes = codes_of(name)
    return codes[0] if codes else ""


def type_of(name: str) -> str:
    e = get(name)
    return e.get("mapping_type", "unmapped") if e else "unmapped"


def needs_verification(name: str) -> bool:
    e = get(name)
    return bool(e and e.get("needs_verification"))


def equivalent(name_a: str, name_b: str) -> bool:
    """两名是否指向同一官方专业代码；无代码时退化为名称相等（不臆造等价）。"""
    ca, cb = codes_of(name_a), codes_of(name_b)
    if ca and cb:
        return bool(set(ca) & set(cb))
    return str(name_a) == str(name_b)


def names_for_code(code: str) -> list[str]:
    _load()
    return list(_BY_CODE.get(str(code).rstrip("TK"), []) + _BY_CODE.get(str(code), []))


def coverage() -> dict:
    m = _load().get("meta", {})
    majors = _load().get("majors", {})
    with_code = sum(1 for e in majors.values() if e.get("codes"))
    return {
        "ok": True,
        "total": len(majors),
        "with_code": with_code,
        "needs_verification": m.get("needs_verification", 0),
        "type_distribution": m.get("type_distribution", {}),
        "source": m.get("source", ""),
    }
