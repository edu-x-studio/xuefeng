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

import os

_DATA = os.path.join(os.path.dirname(__file__), "..", "data", "major_catalog.json")
_CACHE: dict | None = None
_BY_CODE: dict[str, list[str]] = {}


def _load() -> dict:
    global _CACHE, _BY_CODE
    if _CACHE is None:
        # D0：DB 权威源唯一读取；JSON 仅为构建期种子，由 seed 灌库后不再读。
        from services import authoritative as AUTH

        _doc = AUTH.doc("major_catalog")
        if not isinstance(_doc, dict) or not _doc.get("majors"):
            # DB 尚未播种：不固化空缓存，保留 None 以便下次重试。
            return {"meta": {}, "majors": {}}
        _CACHE = _doc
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


# ---------------------------------------------------------------- L0 读库审计路径
# 不改动上面的 JSON 口径（测试与下游依赖），另提供 DB 副本查询，供后台审计"落库是否完整"。
def set_codes(
    name: str,
    *,
    codes: list[str],
    mapping_type: str = "",
    needs_verification: bool = False,
    reason: str = "",
    operator: str = "admin",
) -> dict:
    """管理端补码/修正专业口径：写权威表 + data_changes 审计，不再写回 JSON。

    - codes：官方专业代码列表（4 位专业类码或 6 位专业码，可带 K/T 后缀）；
    - needs_verification：补码后置 False；无码保持 True（不臆造）。
    """
    import re

    from services import authoritative as AUTH

    valid = []
    for c in codes or []:
        c = str(c).strip()
        # 校验：4/6 位数字，可带 K/T 后缀（教育部惯例，如 100201K / 100203TK）
        if re.fullmatch(r"\d{4}[KT]{0,2}|\d{6}[KT]{0,2}", c):
            valid.append(c)
    if not valid and needs_verification is False:
        # 无有效代码却要清除待核标记 → 拒绝（不臆造）
        return {"ok": False, "error": "无有效官方代码时不能清除待核标记"}
    doc = AUTH.doc("major_catalog")
    if not isinstance(doc, dict) or name not in doc.get("majors", {}):
        return {"ok": False, "error": f"未知专业：{name}"}
    entry = doc["majors"][name]
    old = {
        "codes": list(entry.get("codes") or []),
        "mapping_type": entry.get("mapping_type", ""),
        "needs_verification": bool(entry.get("needs_verification")),
    }
    entry["codes"] = valid
    if mapping_type:
        entry["mapping_type"] = mapping_type
    entry["needs_verification"] = bool(needs_verification)
    doc.setdefault("meta", {})["needs_verification"] = sum(
        1 for e in doc["majors"].values() if e.get("needs_verification")
    )
    saved = AUTH.put(
        "major_catalog",
        doc,
        operator=operator,
        reason=reason or f"专业 {name} 口径补码",
        action="patch",
    )
    invalidate_cache()
    return {
        "ok": True,
        "name": name,
        "old": old,
        "source": "db",
        "codes": valid,
        "needs_verification": bool(needs_verification),
        "sha256": saved.get("sha256", ""),
    }


def list_majors() -> dict:
    """管理端专业库清单（读权威表）：逐条口径 + 覆盖统计。"""
    doc = _load()
    majors = doc.get("majors", {})
    rows = [
        {
            "name": name,
            "codes": list(e.get("codes") or []),
            "mapping_type": e.get("mapping_type", "unmapped"),
            "needs_verification": bool(e.get("needs_verification")),
            "note": e.get("note", ""),
        }
        for name, e in majors.items()
    ]
    rows.sort(key=lambda r: (r["needs_verification"], r["name"]))
    return {"ok": True, "total": len(rows), "rows": rows, "coverage": coverage(), "source": "db"}


def warehouse_stats() -> dict:
    """DB 副本覆盖统计（读库）。库不可用/未播种时回退 JSON 口径并标注来源。"""
    try:
        from sqlalchemy import func, select

        from db.database import session_scope
        from db.models import Major

        with session_scope() as s:
            total = s.scalar(select(func.count()).select_from(Major)) or 0
            with_code = (
                s.scalar(select(func.count()).select_from(Major).where(Major.code != "")) or 0
            )
            needs = (
                s.scalar(
                    select(func.count())
                    .select_from(Major)
                    .where(Major.needs_verification.is_(True))
                )
                or 0
            )
        return {
            "ok": True,
            "source": "db",
            "total": total,
            "with_code": with_code,
            "needs_verification": needs,
        }
    except Exception as exc:  # noqa: BLE001 - 离线/未播种兜底
        c = coverage()
        return {
            "ok": True,
            "source": "json_fallback",
            "total": c["total"],
            "with_code": c["with_code"],
            "needs_verification": c["needs_verification"],
            "fallback_reason": f"{type(exc).__name__}: {exc}",
        }
