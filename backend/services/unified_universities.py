"""G1 地基：统一院校主数据服务（院校身份单一真源）。

下游（院线 university_code / 推荐 / 军校 / 专业组 / 核验）都应以 code 关联院校，
而不是校名字符串。校名仅作展示与录入辅助。

提供：
- ``by_code(code)`` / ``by_name(name)``：按主键或校名取规范院校；
- ``code_of(name)``：校名 → code（先精确、再归一化），供校线导入时补 university_code；
- ``normalize_name(name)``：NFKC + 去空白，供匹配；
- ``all()`` / ``military()`` / ``police()`` / ``elite(tier)``：列表查询；
- ``meta()`` / ``coverage()``：治理信息。

F1 公安身份：公安属教育部名单用真实标识码，司法类 police_type=司法；
更名旧名（天津/内蒙古警察学院等）在 aliases 里，by_name 自动归一。
"""

from __future__ import annotations

import unicodedata

_CACHE: dict | None = None
_BY_CODE: dict[str, dict] = {}
_BY_NAME: dict[str, dict] = {}
_ALIAS: dict[str, str] = {}  # 军校旧名/别名 → 现役名


def _load() -> dict:
    global _CACHE, _BY_CODE, _BY_NAME, _ALIAS
    if _CACHE is None:
        # D0：DB 权威源唯一读取（不再读 JSON 种子）。
        from services import authoritative as AUTH

        _doc = AUTH.doc("unified_universities")
        if not isinstance(_doc, dict) or not _doc.get("universities"):
            # DB 尚未播种：不固化空缓存，保留 None 以便下次重试。
            return {"meta": {}, "universities": []}
        _CACHE = _doc
        _BY_CODE = {u["code"]: u for u in _CACHE.get("universities", [])}
        _BY_NAME = {u["name"]: u for u in _CACHE.get("universities", [])}
        _ALIAS = {}
        for u in _CACHE.get("universities", []):
            for a in u.get("aliases", []):
                _ALIAS[normalize_name(a)] = u["name"]
    return _CACHE


def invalidate_cache() -> None:
    global _CACHE, _BY_CODE, _BY_NAME, _ALIAS
    _CACHE = None
    _BY_CODE = {}
    _BY_NAME = {}
    _ALIAS = {}


def revision() -> int:
    """当前文档对象标识，供下游缓存判断是否需要重算。

    ``invalidate_cache()`` 会把 ``_CACHE`` 置空，下次 ``_load()`` 重建新对象，
    标识随之变化，因此不需要额外的版本号字段。
    """
    return id(_load())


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
    # 现役名优先；再查军校旧名别名（归一到现役名）
    return _BY_NAME.get(key) or _BY_NAME.get(str(name or "")) or _BY_NAME.get(_ALIAS.get(key, ""))


def code_of(name: str) -> str:
    """校名 → 规范 code。精确 + 归一化 + 军校旧名别名；匹配不到返回空串（不臆造）。"""
    u = by_name(name)
    return u["code"] if u else ""


def code_map(session=None) -> dict[str, str]:
    """一次性构建「校名/别名 → code」映射，供批量导入逐行 O(1) 查表。

    批量场景不要逐行调 ``code_of``：那会逐行开 session 读权威表（同一事务里还读
    不到未提交数据，白跑一趟）。这里一次读完，把精确名、归一化名、别名都铺进字典。
    """
    if session is None:
        doc = _load()
    else:
        from services import authoritative as AUTH

        doc = AUTH.doc("unified_universities", session=session) or {}
    out: dict[str, str] = {}
    for u in doc.get("universities") or []:
        code = u.get("code") or ""
        if not code:
            continue
        name = u.get("name") or ""
        out[name] = code
        out[normalize_name(name)] = code
        for alias in u.get("aliases") or []:
            out[alias] = code
            out[normalize_name(alias)] = code
    return out


def canonical_military_name(name: str) -> str:
    """军校现役名或旧名别名 → 现役规范名；非军校返回空串。

    供校线匹配在模糊匹配前精确归一（避免「国防科学技术大学」误配中科大）。
    """
    _load()
    key = normalize_name(name)
    canonical = _ALIAS.get(key, key)
    u = _BY_NAME.get(canonical)
    return u["name"] if u and u.get("is_military") else ""


def military() -> list[dict]:
    return [u for u in all() if u.get("is_military")]


def police(police_type: str = "") -> list[dict]:
    """公安/司法类院校（F1）。police_type='公安'/'司法'，空则返回全部。"""
    rows = [u for u in all() if u.get("is_police") or u.get("police_type")]
    if police_type:
        return [u for u in rows if u.get("police_type") == police_type]
    return rows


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
        # G3a/U2 军校核验：来源覆盖、别名归一、重复检测、身份字段一致性
        "military_with_source": sum(
            1
            for u in rows
            if u.get("is_military") and str(u.get("source_url", "")).startswith("http")
        ),
        "military_non_general": sum(
            1 for u in rows if u.get("is_military") and u.get("in_general_pool") is False
        ),
        "military_aliases": sum(len(u.get("aliases", [])) for u in rows if u.get("is_military")),
        "military_duplicate_names": _duplicate_names(rows),
        "military_source_url": m.get("military_source_url", ""),
        "military_data_date": m.get("military_data_date", ""),
        # F0/F1/F2 核心字段覆盖
        "website_filled": sum(1 for u in rows if u.get("website")),
        "website_pending": sum(1 for u in rows if u.get("is_military") or u.get("is_police"))
        - sum(1 for u in rows if u.get("website") and (u.get("is_military") or u.get("is_police"))),
        "police": sum(1 for u in rows if u.get("is_police")),
        "justice": sum(1 for u in rows if u.get("police_type") == "司法"),
        "supervisor_category_dist": _dist(rows, "supervisor_category"),
    }


def _dist(rows: list[dict], field: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for u in rows:
        k = str(u.get(field, "") or "未分类")
        out[k] = out.get(k, 0) + 1
    return out


def _duplicate_names(rows: list[dict]) -> list[str]:
    seen: set[str] = set()
    dup: set[str] = set()
    for u in rows:
        n = u.get("name", "")
        if n in seen:
            dup.add(n)
        seen.add(n)
    return sorted(dup)
