"""实体注册表（静态配置，不入库）。

设计纪律（瘦身复审后）：
- 这是**代码级配置**，不是业务数据，故意不放 DB 表；
- 每个实体声明：数据来源 loader、主键、允许操作、血统字段映射；
- 统一 API 从这里取元数据，前端从 entities.js 取 UI 配置；
- 新增实体 = 加一个 dict 条目，不建表、不改 DB。

本模块只做「注册 + 列表适配」；写操作仍走各实体原有 service（MC.set_codes /
MG.patch_evidence 等），保持真源纪律与 data_changes 审计不变。
"""
from __future__ import annotations

# key -> 实体元数据。loader 为「延迟导入的 lambda」返回 (rows: list[dict], total: int)
# 统一 API 负责分页切片，loader 只负责给出规范化的行列表。


def _uu_rows() -> tuple[list[dict], int]:
    from services import unified_universities as UU
    rows = UU.all()
    return rows, len(rows)


def _major_rows() -> tuple[list[dict], int]:
    from services import major_catalog as MC
    data = MC.list_majors()
    return data.get("rows", []), int(data.get("total", 0))


def _mil_claim_rows() -> tuple[list[dict], int]:
    from services import military_graph as MG
    mx = MG.matrix()
    rows = []
    for m in mx.get("military", []):
        for c in m.get("claims", []):
            rows.append({
                "code": m.get("code", ""), "name": m.get("name", ""),
                "field": c.get("field", ""), "value": c.get("value", ""),
                "source_id": c.get("source_id", ""), "tier": c.get("tier", ""),
                "official_claim": bool(c.get("official_claim")),
                "source_url": m.get("source_url", ""),
                "data_source": m.get("source_tier", ""),
            })
    return rows, len(rows)


def _control_line_rows() -> tuple[list[dict], int]:
    from services import control_lines as CL
    years = CL.available_years()
    rows = []
    # available_years 形如 {year: {...}} 或 {"years": [...]}，兼容两种
    keys = years.get("years") if isinstance(years, dict) else None
    if keys is None and isinstance(years, dict):
        keys = [int(y) for y in years.keys() if str(y).isdigit()]
    for y in (keys or []):
        d = CL.get_control_lines(int(y))
        for prov, subjects in (d.get("data") or {}).items():
            for subj, tiers in (subjects or {}).items():
                for tier, info in (tiers or {}).items():
                    if not isinstance(info, dict):
                        continue
                    rows.append({
                        "year": int(y), "province": prov, "subject": subj,
                        "tier": tier, "line": info.get("line", ""),
                        "score": info.get("score", 0),
                        "source_url": d.get("source_url", ""),
                        "data_source": "official",
                    })
    return rows, len(rows)


def _school_line_rows() -> tuple[list[dict], int]:
    # 校线 10 万+，不能全量拉到内存。直接对 DB 做「按年份聚合」的低成本视图；
    # 逐条明细仍走既有 /school-lines 端点（province+subject 维度）。
    from sqlalchemy import func, select
    from db.database import session_scope
    from db.models import SchoolLine
    try:
        with session_scope() as s:
            agg = s.execute(
                select(SchoolLine.year, func.count(SchoolLine.id).label("rows"),
                       func.count(func.distinct(SchoolLine.university)).label("schools"))
                .group_by(SchoolLine.year).order_by(SchoolLine.year.desc())
            ).all()
        rows = [{"year": int(r.year), "rows": int(r.rows), "schools": int(r.schools),
                 "data_source": "aggregate"} for r in agg]
    except Exception:  # noqa: BLE001 - 无库时给空视图
        rows = []
    return rows, len(rows)


ENTITIES: dict[str, dict] = {
    "university": {
        "label": "院校库", "domain": "school", "pk": "code",
        "actions": ["view", "trace"],
        "provenance": {"tier": "data_source", "url": "source_url", "sha": "website_sha256"},
        "loader": _uu_rows,
    },
    "major": {
        "label": "专业库", "domain": "school", "pk": "name",
        "actions": ["view", "edit", "verify", "trace"],
        "provenance": {"tier": "mapping_type", "url": "", "sha": ""},
        "loader": _major_rows,
    },
    "school_line": {
        "label": "院校投档线", "domain": "admission", "pk": "year",
        "actions": ["view", "trace"],
        "provenance": {"tier": "data_source", "url": "source_url", "sha": ""},
        "loader": _school_line_rows,
    },
    "control_line": {
        "label": "省控线", "domain": "admission", "pk": "year",
        "actions": ["view", "trace"],
        "provenance": {"tier": "data_source", "url": "source_url", "sha": ""},
        "loader": _control_line_rows,
    },
    "military_claim": {
        "label": "军校证据", "domain": "military", "pk": "code",
        "actions": ["view", "edit", "trace"],
        "provenance": {"tier": "tier", "url": "source_url", "sha": ""},
        "loader": _mil_claim_rows,
    },
}

# 域中文名（前端分组用）
DOMAINS = {
    "school": "院校与专业", "admission": "录取数据", "military": "军校证据",
    "rule": "口径规则", "content": "内容与就业", "system": "系统对象",
}


def list_entities() -> list[dict]:
    """返回可管理实体清单（供 /entities 与手办发现页）。"""
    return [
        {"key": k, "label": v["label"], "domain": v["domain"],
         "domain_label": DOMAINS.get(v["domain"], v["domain"]),
         "pk": v["pk"], "actions": v["actions"]}
        for k, v in ENTITIES.items()
    ]


def get(key: str) -> dict | None:
    return ENTITIES.get(key)


def load(key: str, *, q: str = "", page: int = 1, page_size: int = 20,
         filters: dict | None = None) -> dict:
    """统一列表适配：loader -> 关键字过滤 -> 字段过滤 -> 分页。"""
    meta = ENTITIES.get(key)
    if not meta:
        return {"ok": False, "error": f"未知实体：{key}"}
    rows, total = meta["loader"]()
    if q:
        kw = q.strip().lower()
        rows = [r for r in rows if any(kw in str(v or "").lower() for v in r.values())]
    for field, value in (filters or {}).items():
        if value in (None, "", "all"):
            continue
        rows = [r for r in rows if str(r.get(field, "")) == str(value)]
    total = len(rows)
    page = max(1, page)
    page_size = max(1, min(page_size, 200))
    chunk = rows[(page - 1) * page_size: page * page_size]
    return {
        "ok": True, "items": chunk, "total": total, "page": page,
        "pages": max(1, (total + page_size - 1) // page_size),
        "provenance": meta["provenance"], "actions": meta["actions"],
        "pk": meta["pk"],
    }


def detail(key: str, entity_id: str) -> dict:
    """单条详情 + 血统摘要。按主键匹配，命中后返回整行。"""
    meta = ENTITIES.get(key)
    if not meta:
        return {"ok": False, "error": f"未知实体：{key}"}
    rows, _ = meta["loader"]()
    pk = meta["pk"]
    row = next((r for r in rows if str(r.get(pk, "")) == str(entity_id)), None)
    if row is None:
        return {"ok": False, "error": f"未找到 {key}：{entity_id}"}
    prov = meta["provenance"]
    tier = str(row.get(prov["tier"], "") or "")
    url = str(row.get(prov["url"], "") or "") if prov["url"] else ""
    sha = str(row.get(prov["sha"], "") or "") if prov["sha"] else ""
    return {
        "ok": True, "entity": key, "id": entity_id, "row": row,
        "provenance": {
            "tier": tier, "source_url": url, "sha256": sha,
            "can_verify": bool(url.startswith("http")),
        },
    }
