"""S13-B3：院校池唯一查询层。

公开 `/api/universities`、管理端院校列表、推荐池三处此前各写一套筛选与计数
（管理端甚至有 `count_benke = total, count_zhuanke = 0` 的假值），导致同一产品
出现 2868 / 2893 两套数字。本模块是唯一实现，其余入口只做参数透传。

口径（决策 D1–D4）：

- ``total`` 为身份文档全量（2893，含军校/聚合条目），``national_count`` 另给；
- 条目 ``id`` 统一为 ``code``，与身份视图一致（破坏性：旧接口是整型自增）；
- ``pool_only=True`` 用于推荐：排除军校、虚拟集团、合并别名，池规模等于
  教育部名单 2868，避免「中国地质大学」与其两所分校同屏重复；
- 计数一律按**过滤后**的行计算，不再用 total 冒充本科数。
"""

from __future__ import annotations

from typing import Any

from services import unified_universities as UU

_MAX_LIMIT = 1000


def _str(value: Any) -> str:
    """身份文档允许空值；对外字段一律补成空串，避免 response_model 校验 500。"""
    return "" if value is None else str(value)


def item(u: dict) -> dict[str, Any]:
    """身份文档行 → 统一条目结构（对外字段名保持不变，值取自身份表）。"""
    return {
        "id": _str(u.get("code")),
        "name": _str(u.get("name")),
        "province": _str(u.get("province")),
        "city": _str(u.get("city")),
        "level": _str(u.get("level")),
        "nature": _str(u.get("nature")),
        "supervisor": _str(u.get("belong")),
        "code": _str(u.get("code")),
        "category": _str(u.get("category")),
        "is_985": bool(u.get("is_985")),
        "is_211": bool(u.get("is_211")),
        "is_dfc": bool(u.get("is_dfc")),
        "website": _str(u.get("website")),
        "identity_type": _str(u.get("identity_type")) or "national",
        "supervisor_category": _str(u.get("supervisor_category")),
        "is_police": bool(u.get("is_police")),
        "police_type": _str(u.get("police_type")),
        "aliases": u.get("aliases") or [],
        "source_url": _str(u.get("source_url")),
    }


def filter_rows(
    rows: list[dict],
    q: str | None = None,
    province: str | None = None,
    level: str | None = None,
    nature: str | None = None,
    tier: str | None = None,
    category: str | None = None,
    dfc_include_elite: bool = False,
) -> list[dict]:
    """通用筛选：关键词（校名/别名）、省份、层次、性质、院校档次、门类。

    ``dfc_include_elite``：部分管理端作业沿用旧口径，把 985/211 名单也算作
    「双一流」候选；公开接口不启用，保持 ``is_dfc`` 严格语义。
    """
    if q:
        kw = str(q).strip()
        if kw:
            rows = [
                u
                for u in rows
                if kw in str(u.get("name", "")) or kw in " ".join(u.get("aliases", []) or [])
            ]
    if province:
        rows = [u for u in rows if u.get("province") == province]
    if level:
        rows = [u for u in rows if u.get("level") == level]
    if nature:
        rows = [u for u in rows if u.get("nature") == nature]
    if category:
        rows = [u for u in rows if u.get("category") == category]
    # 档次筛选与精英计数同规则：聚合条目（virtual_group）不是可筛选的实体校。
    if tier == "985":
        rows = [u for u in rows if u.get("is_985") and not _is_virtual(u)]
    elif tier == "211":
        rows = [u for u in rows if u.get("is_211") and not _is_virtual(u)]
    elif tier == "dfc":
        if dfc_include_elite:
            rows = [
                u
                for u in rows
                if not _is_virtual(u) and (u.get("is_dfc") or u.get("in_elite_list"))
            ]
        else:
            rows = [u for u in rows if u.get("is_dfc") and not _is_virtual(u)]
    return rows


def _by_identity(rows: list[dict], identity: str | None) -> list[dict]:
    if not identity or identity == "all":
        return rows
    if identity == "military":
        return [u for u in rows if u.get("is_military")]
    if identity == "police":
        return [u for u in rows if u.get("is_police")]
    if identity == "justice":
        return [u for u in rows if u.get("police_type") == "司法"]
    if identity == "elite":
        # T1：与看板 KPI 同一口径（is_985 / is_211 且排除聚合条目），
        # 否则 tab 上写 112、看板写 211 115，同一屏两套数。
        return [u for u in rows if (u.get("is_985") or u.get("is_211")) and not _is_virtual(u)]
    if identity == "elite_official":
        # 官方精英清单（in_elite_list=112）：含 2 个聚合条目、不含 5 所分校，
        # 与上面的「标记口径」不同，保留给需要核对原始名单的场景。
        return [u for u in rows if u.get("in_elite_list")]
    return rows


def identity_counts() -> dict[str, int]:
    """身份视图各档条数（唯一实现，管理端 tab 与看板必须同数）。

    ``elite`` 走看板的 985/211 口径；``elite_official`` 是官方精英清单口径。
    两者的差额按集合差动态算，不在文案里硬写「5 所分校 / 2 个聚合条目」——
    数据一变文案就错，这本身就是本模块要消灭的问题。
    """
    rows = UU.all()
    elite = _by_identity(rows, "elite")
    official = _by_identity(rows, "elite_official")
    elite_codes = {u["code"] for u in elite}
    official_codes = {u["code"] for u in official}
    return {
        "all": len(rows),
        "military": len(_by_identity(rows, "military")),
        "police": len(_by_identity(rows, "police")),
        "justice": len(_by_identity(rows, "justice")),
        "elite": len(elite),
        "elite_official": len(official),
        # elite 有而官方清单没有 = 分校等按标记计入的院校
        "elite_branch_only": len(elite_codes - official_codes),
        # 官方清单有而 elite 没有 = 聚合条目（与其分校重复，看板口径不计）
        "elite_aggregate_only": len(official_codes - elite_codes),
    }


def _counts(rows: list[dict]) -> dict[str, int]:
    return {
        "count_benke": sum(1 for u in rows if u.get("level") == "本科"),
        "count_zhuanke": sum(1 for u in rows if u.get("level") == "专科"),
        # 与统计出口一致：聚合条目不参与精英计数，避免与分校重复。
        "count_985": sum(1 for u in rows if u.get("is_985") and not _is_virtual(u)),
        "count_211": sum(1 for u in rows if u.get("is_211") and not _is_virtual(u)),
    }


def _is_virtual(u: dict) -> bool:
    return u.get("identity_type") == "virtual_group"


def _data_source(identity: str | None, supervisor: str | None) -> str:
    """说明本次返回的是哪一刀切出来的集合（管理端展示用）。

    S13-B3 把四个分支收成一次查询后，后缀统一成了 ``pool``，管理端就分不清
    「军校 22 所」与「全校名单」的区别了。这里按实际生效的过滤条件还原后缀，
    仍然只有这一处产出 data_source，不回到分支各写一遍的老路。
    """
    if identity and identity != "all":
        if identity in ("police", "justice") or supervisor:
            return "unified_universities/core-fields"
        return f"unified_universities/{identity}"
    if supervisor:
        return "unified_universities/core-fields"
    return "unified_universities/pool"


def query(
    *,
    q: str | None = None,
    province: str | None = None,
    level: str | None = None,
    nature: str | None = None,
    tier: str | None = None,
    category: str | None = None,
    identity: str | None = None,
    supervisor: str | None = None,
    pool_only: bool = False,
    page: int = 1,
    page_size: int = 20,
    limit: int | None = None,
    offset: int = 0,
) -> dict[str, Any]:
    """统一查询。``limit=None`` 表示不分页取全量（供推荐侧构池）。"""
    rows = UU.all()
    if not rows:
        return {
            "ok": False,
            "error": "院校身份文档为空（尚未播种）",
            "universities": [],
            "total": 0,
            "total_matched": 0,
            "count": 0,
            "count_benke": 0,
            "count_zhuanke": 0,
            "count_985": 0,
            "count_211": 0,
            "pages": 0,
            "page": 1,
            "page_size": 0,
            "data_source": "unified_universities/empty",
        }

    if pool_only:
        rows = [u for u in rows if u.get("in_general_pool") is not False]

    rows = _by_identity(rows, identity)
    if supervisor:
        rows = [u for u in rows if u.get("supervisor_category") == supervisor]
    rows = filter_rows(
        rows, q=q, province=province, level=level, nature=nature, tier=tier, category=category
    )

    total = len(rows)
    counts = _counts(rows)

    if limit is None:
        start, size = 0, total
        page, page_size = 1, total
    else:
        size = max(1, min(int(limit), _MAX_LIMIT))
        start = max(0, int(offset))
        offset = start
        page = start // size + 1
        page_size = size

    chunk = rows[start : start + size] if limit is not None else rows
    pages = max(1, (total + size - 1) // size) if size else 1

    return {
        "ok": True,
        "count": len(chunk),
        "total": total,
        "total_matched": total,
        "universities": [item(u) for u in chunk],
        "data_source": _data_source(identity, supervisor),
        "page": page,
        "page_size": page_size,
        "pages": pages,
        "offset": start,
        "limit": size,
        **counts,
    }
