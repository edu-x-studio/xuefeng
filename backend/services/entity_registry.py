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
            rows.append(
                {
                    "code": m.get("code", ""),
                    "name": m.get("name", ""),
                    "field": c.get("field", ""),
                    "value": c.get("value", ""),
                    "source_id": c.get("source_id", ""),
                    "tier": c.get("tier", ""),
                    "official_claim": bool(c.get("official_claim")),
                    "source_url": m.get("source_url", ""),
                    "data_source": m.get("source_tier", ""),
                }
            )
    return rows, len(rows)


def _control_line_rows() -> tuple[list[dict], int]:
    from services import control_lines as CL

    years = CL.available_years()
    rows = []
    # available_years 形如 {year: {...}} 或 {"years": [...]}，兼容两种
    keys = years.get("years") if isinstance(years, dict) else None
    if keys is None and isinstance(years, dict):
        keys = [int(y) for y in years if str(y).isdigit()]
    for y in keys or []:
        d = CL.get_control_lines(int(y))
        for prov, subjects in (d.get("data") or {}).items():
            for subj, tiers in (subjects or {}).items():
                for tier, info in (tiers or {}).items():
                    if not isinstance(info, dict):
                        continue
                    rows.append(
                        {
                            "year": int(y),
                            "province": prov,
                            "subject": subj,
                            "tier": tier,
                            "line": info.get("line", ""),
                            "score": info.get("score", 0),
                            "source_url": d.get("source_url", ""),
                            "data_source": "official",
                        }
                    )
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
                select(
                    SchoolLine.year,
                    func.count(SchoolLine.id).label("rows"),
                    func.count(func.distinct(SchoolLine.university)).label("schools"),
                )
                .group_by(SchoolLine.year)
                .order_by(SchoolLine.year.desc())
            ).all()
        rows = [
            {
                "year": int(r.year),
                "rows": int(r.rows),
                "schools": int(r.schools),
                "data_source": "aggregate",
            }
            for r in agg
        ]
    except Exception:  # noqa: BLE001 - 无库时给空视图
        rows = []
    return rows, len(rows)


# ---------------------------------------------------------------------------
# B2：全对象后台补齐。14 个新 loader 统一从权威源读取（DB 唯一权威源，
# 不直接 open JSON 文件），每条行带血统字段供 UI 徽标使用。
# ---------------------------------------------------------------------------


def _auth(namespace: str, key: str, default=None):
    """从权威源文档取子节点（DB 权威，构建期 seed 由 authoritative 负责）。

    仅用于非内容类 namespace（police/employment/civil/exam 等）；内容类
    （content/school_graph/domain_glossary）已改读行级表，不再走此函数。
    """
    from services import authoritative as A

    doc = A.doc(namespace) or {}
    return doc.get(key, default if default is not None else [])


def _content_rows(key: str) -> list[dict]:
    """内容数据统一从行级表服务读取（content 模块已从 majors/resources/questions 表装配）。"""
    from services import content as C

    mapping = {"MAJORS": C.MAJORS, "QUESTIONS": C.QUESTIONS, "RESOURCES": C.RESOURCES}
    rows = mapping.get(key, [])
    return [dict(r) for r in rows]


def _opinion_rows():
    rows = _content_rows("MAJORS")
    for r in rows:
        r["data_source"] = r.get("evidence_grade", "")
    return rows, len(rows)


def _diagnose_rows():
    rows = _content_rows("QUESTIONS")
    return rows, len(rows)


def _resource_rows():
    rows = _content_rows("RESOURCES")
    for r in rows:
        r["data_source"] = r.get("lic", "")
    return rows, len(rows)


def _content_source_rows():
    from services import content as C

    rows = [
        {
            "field": k,
            "value": (v if isinstance(v, str) else str(v))[:200],
            "data_source": "official",
        }
        for k, v in C.CONTENT_SOURCE.items()
    ]
    return rows, len(rows)


def _police_rows():
    doc = _auth("police_registry", "police") + _auth("police_registry", "justice")
    return doc, len(doc)


def _employment_rows():
    rows = _auth("employment_paths", "paths")
    for r in rows:
        r["data_source"] = r.get("data_source", "")
        r["jobs_n"] = len(r.get("jobs") or [])
    return rows, len(rows)


def _civil_rows():
    rows = _auth("civil_service_official", "summaries")
    return rows, len(rows)


def _exam_authority_rows():
    prov = _auth("exam_authorities", "provinces", {})
    rows = [
        {
            "province": k,
            "authority": v.get("authority", ""),
            "home": v.get("home", ""),
            "data_source": "official",
        }
        for k, v in prov.items()
    ]
    return rows, len(rows)


def _volunteer_rows():
    prov = _auth("volunteer_limits", "provinces", {})
    rows = [
        {
            "province": k,
            "mode": v.get("mode", ""),
            "undergrad": v.get("undergrad", 0),
            "junior": v.get("junior", 0),
            "data_source": "official",
        }
        for k, v in prov.items()
    ]
    return rows, len(rows)


def _major_group_rows():
    """院校专业组：按省统计真实有专业组口径的院校数（G11-B4 去占位）。

    旧实现把 ``groups`` 恒填 0，前端显示的是假数据。这里从 major_groups
    权威数据源按省聚合院校数——这是"该省专业组覆盖面"的真实代理指标。
    """
    from collections import Counter

    from services import major_groups as MG

    by_name, _ = MG._load()
    counts = Counter(u.get("province") for u in by_name.values() if u.get("province"))
    rows = [
        {
            "province": p,
            "mode": "3+1+2",
            "groups": int(counts.get(p, 0)),  # 真实院校数，非占位 0
            "data_source": "official",
        }
        for p in sorted(counts)
    ]
    return rows, len(rows)


def _glossary_rows():
    from services import glossary as GL

    rows = [dict(r) for r in GL.all()["nodes"]]
    for r in rows:
        r["data_source"] = r.get("category", "")
    return rows, len(rows)


def _school_graph_rows():
    from services import school_graph as SG

    doc = SG.all()["tiers"]
    rows = [
        {
            "key": r.get("key", ""),
            "name": r.get("name", ""),
            "count": r.get("count", 0),
            "source_url": r.get("source_url", ""),
            "data_source": r.get("nature", ""),
        }
        for r in doc
    ]
    return rows, len(rows)


def _rank_rows():
    """一分一段：按年聚合真实 rank_segments 表的省份数/分段数（G11-B4 去占位）。"""
    from sqlalchemy import func, select

    from db.database import session_scope
    from db.models import RankSegment

    try:
        with session_scope() as s:
            agg = s.execute(
                select(
                    RankSegment.year,
                    func.count(func.distinct(RankSegment.province)).label("provinces"),
                    func.count(RankSegment.id).label("segments"),
                )
                .group_by(RankSegment.year)
                .order_by(RankSegment.year.desc())
            ).all()
        rows = [
            {
                "year": int(r.year),
                "provinces": int(r.provinces),
                "segments": int(r.segments),
                "data_source": "official",
            }
            for r in agg
        ]
    except Exception:  # noqa: BLE001 - 无库时给空视图
        rows = []
    return rows, len(rows)


def _equiv_rows():
    """等位分：按省列出真实可用年份（G11-B4 去占位，来自 equiv_score 真实锚点）。

    只探测物理类（默认主科类），避免 31 省 × 多科类反复 curve 计算拖慢列表页。
    """
    from services import equiv_score as ES

    prov = _auth("exam_authorities", "provinces", {})
    rows = []
    for p in prov:
        years = ES.available_years(p, "物理类")
        rows.append(
            {
                "province": p,
                "years": ", ".join(str(y["year"]) for y in years),
                "year_count": len(years),
                "data_source": "derived",
            }
        )
    return rows, len(rows)


ENTITIES: dict[str, dict] = {
    "university": {
        "label": "院校库",
        "domain": "school",
        "pk": "code",
        "actions": ["view", "trace"],
        "provenance": {"tier": "data_source", "url": "source_url", "sha": "website_sha256"},
        "loader": _uu_rows,
    },
    "major": {
        "label": "专业库",
        "domain": "school",
        "pk": "name",
        "actions": ["view", "edit", "verify", "trace"],
        "provenance": {"tier": "mapping_type", "url": "", "sha": ""},
        "loader": _major_rows,
    },
    "school_line": {
        "label": "院校投档线",
        "domain": "admission",
        "pk": "year",
        "actions": ["view", "trace"],
        "provenance": {"tier": "data_source", "url": "source_url", "sha": ""},
        "loader": _school_line_rows,
    },
    "control_line": {
        "label": "省控线",
        "domain": "admission",
        "pk": "year",
        "actions": ["view", "trace"],
        "provenance": {"tier": "data_source", "url": "source_url", "sha": ""},
        "loader": _control_line_rows,
    },
    "military_claim": {
        "label": "军校证据",
        "domain": "military",
        "pk": "code",
        "actions": ["view", "edit", "trace"],
        "provenance": {"tier": "tier", "url": "source_url", "sha": ""},
        "loader": _mil_claim_rows,
    },
}

# B2：在原 5 对象基础上追加 14 个可管理对象（配置驱动，不写新页面）。
ENTITIES.update(
    {
        "opinion": {
            "label": "专业观点库",
            "domain": "school",
            "pk": "name",
            "actions": ["view", "edit", "verify", "trace"],
            "provenance": {"tier": "evidence_grade", "url": "view_source", "sha": ""},
            "loader": _opinion_rows,
        },
        "diagnose": {
            "label": "八连问问卷",
            "domain": "content",
            "pk": "id",
            "actions": ["view", "edit", "trace"],
            "provenance": {"tier": "data_source", "url": "", "sha": ""},
            "loader": _diagnose_rows,
        },
        "resource": {
            "label": "开源资源库",
            "domain": "content",
            "pk": "name",
            "actions": ["view", "edit", "trace"],
            "provenance": {"tier": "data_source", "url": "links", "sha": ""},
            "loader": _resource_rows,
        },
        "content_source": {
            "label": "内容来源治理",
            "domain": "content",
            "pk": "field",
            "actions": ["view", "edit", "trace"],
            "provenance": {"tier": "data_source", "url": "", "sha": ""},
            "loader": _content_source_rows,
        },
        "police": {
            "label": "公安院校库",
            "domain": "military",
            "pk": "code",
            "actions": ["view", "trace"],
            "provenance": {"tier": "data_source", "url": "", "sha": ""},
            "loader": _police_rows,
        },
        "employment": {
            "label": "就业职业库",
            "domain": "content",
            "pk": "major",
            "actions": ["view", "trace"],
            "provenance": {"tier": "data_source", "url": "", "sha": ""},
            "loader": _employment_rows,
        },
        "civil": {
            "label": "考公统计库",
            "domain": "content",
            "pk": "exam",
            "actions": ["view", "trace"],
            "provenance": {"tier": "data_source", "url": "source_url", "sha": ""},
            "loader": _civil_rows,
        },
        "exam_authority": {
            "label": "考试院来源",
            "domain": "rule",
            "pk": "province",
            "actions": ["view", "edit", "trace"],
            "provenance": {"tier": "data_source", "url": "home", "sha": ""},
            "loader": _exam_authority_rows,
        },
        "volunteer": {
            "label": "志愿数上限",
            "domain": "rule",
            "pk": "province",
            # G11-B3：逐省字段真实可编辑（走权威 doc 写 + 审计），不再是只读视图
            "actions": ["view", "edit", "trace"],
            "provenance": {"tier": "data_source", "url": "", "sha": ""},
            "loader": _volunteer_rows,
        },
        "major_group": {
            "label": "院校专业组",
            "domain": "rule",
            "pk": "province",
            "actions": ["view", "trace"],
            "provenance": {"tier": "data_source", "url": "", "sha": ""},
            "loader": _major_group_rows,
        },
        "equiv": {
            "label": "等位分规则",
            "domain": "rule",
            "pk": "province",
            "actions": ["view", "trace"],
            "provenance": {"tier": "data_source", "url": "", "sha": ""},
            "loader": _equiv_rows,
        },
        "glossary": {
            "label": "专业图谱词典",
            "domain": "content",
            "pk": "id",
            "actions": ["view", "trace"],
            "provenance": {"tier": "data_source", "url": "", "sha": ""},
            "loader": _glossary_rows,
        },
        "school_graph": {
            "label": "院校图谱口径",
            "domain": "content",
            "pk": "key",
            "actions": ["view", "trace"],
            "provenance": {"tier": "data_source", "url": "source_url", "sha": ""},
            "loader": _school_graph_rows,
        },
        "rank": {
            "label": "一分一段库",
            "domain": "admission",
            "pk": "year",
            "actions": ["view", "trace"],
            "provenance": {"tier": "data_source", "url": "", "sha": ""},
            "loader": _rank_rows,
        },
    }
)

# 域中文名（前端分组用）
DOMAINS = {
    "school": "院校与专业",
    "admission": "录取数据",
    "military": "军校证据",
    "rule": "口径规则",
    "content": "内容与就业",
    "system": "系统对象",
}


def list_entities() -> list[dict]:
    """返回可管理实体清单（供 /entities 与手办发现页）。"""
    return [
        {
            "key": k,
            "label": v["label"],
            "domain": v["domain"],
            "domain_label": DOMAINS.get(v["domain"], v["domain"]),
            "pk": v["pk"],
            "actions": v["actions"],
        }
        for k, v in ENTITIES.items()
    ]


def get(key: str) -> dict | None:
    return ENTITIES.get(key)


def load(
    key: str, *, q: str = "", page: int = 1, page_size: int = 20, filters: dict | None = None
) -> dict:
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
    chunk = rows[(page - 1) * page_size : page * page_size]
    return {
        "ok": True,
        "items": chunk,
        "total": total,
        "page": page,
        "pages": max(1, (total + page_size - 1) // page_size),
        "provenance": meta["provenance"],
        "actions": meta["actions"],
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
        "ok": True,
        "entity": key,
        "id": entity_id,
        "row": row,
        "provenance": {
            "tier": tier,
            "source_url": url,
            "sha256": sha,
            "can_verify": bool(url.startswith("http")),
        },
        "relations": _relations(key, row),
    }


def _relations(key: str, row: dict) -> dict:
    """详情关联数据分组（B4）：点开一条对象即见其关联数据，就地核验。

    每条关联行都带血统字段；预览/草稿关系由 draft_relations 端点注入，
    本函数只给「已存在的关联」聚合视图，不写库、不跨模块。
    """

    def grp(label: str, rows: list[dict], cols: list[str] | None = None) -> dict:
        return {"label": label, "cols": cols or [], "rows": rows[:200]}

    base = {"base": grp("基本信息", [row])}
    if key == "university":
        majors = _content_rows("MAJORS")[:12]
        base["major"] = grp("开设专业", majors, ["name", "cat", "view"])
        # 投档线明细走 /school-lines 端点（province+subject 维度）；此处不内联全量。
        base["school_line"] = grp("各省投档线", [], ["province", "year", "score", "rank"])
        # 溯源：统一院校表逐行血统（来源 URL / tier / 编码空间）
        trace = [
            {
                "name": row.get("name", ""),
                "code": row.get("code", ""),
                "source_url": row.get("source_url", ""),
                "source_tier": row.get("identity_type", "") or row.get("data_source", ""),
                "aliases": " / ".join(row.get("aliases", []) or []),
            }
        ]
        base["trace"] = grp("溯源", trace, ["name", "code", "source_url", "source_tier"])
        # 按身份动态追加页签（原型：普通 4 / 军校 6 / 公安司法 5）
        is_mil = bool(row.get("is_military")) or row.get("identity_type") == "military"
        is_police = bool(row.get("is_police")) or bool(row.get("police_type"))
        if is_mil:
            code = row.get("code", "")
            claims = [c for c in _mil_claim_rows()[0] if c.get("code") == code][:8]
            base["evidence"] = grp("三源证据", claims, ["field", "value", "tier", "source_id"])
            # 军校录取分：只读权威表；当前为空 → 空态，绝不臆造样例分数。
            from services import military_scores as MS

            scores = [s for s in MS.all_scores() if s.get("code") == code]
            if scores:
                base["score"] = grp(
                    "军校录取分",
                    scores[:8],
                    ["year", "province", "candidate_type", "min_score", "official_display"],
                )
            else:
                base["score"] = grp(
                    "军校录取分",
                    [],
                    ["year", "province", "candidate_type", "min_score", "official_display"],
                )
                base["score"]["empty_note"] = (
                    "无官方转录分：逐校分数表多为图片/PDF，需人工转录并经 sha256 存证后才可标官方；未转录前显示待核，绝不臆造分数。"
                )
        if is_police:
            police_rows = [
                {
                    "police_type": row.get("police_type", ""),
                    "supervisor_category": row.get("supervisor_category", ""),
                    "supervisor": row.get("belong", "") or row.get("supervisor", ""),
                    "aliases": " / ".join(row.get("aliases", []) or []),
                    "in_general_pool": row.get("in_general_pool", ""),
                }
            ]
            base["police"] = grp(
                "公安身份",
                police_rows,
                ["police_type", "supervisor_category", "supervisor", "aliases", "in_general_pool"],
            )
    elif key in ("opinion", "major"):
        base["evidence"] = grp(
            "证据来源",
            [
                {"source": r.get("view_source", ""), "grade": r.get("evidence_grade", "")}
                for r in _content_rows("MAJORS")[:8]
            ],
        )
        base["review"] = grp(
            "复核历史",
            [
                {"reviewed_at": r.get("reviewed_at", ""), "expires_at": r.get("expires_at", "")}
                for r in _content_rows("MAJORS")[:8]
            ],
        )
    elif key in ("school_line", "rank", "control_line", "equiv"):
        base["source"] = grp(
            "来源原表", [{"source": row.get("source_url", ""), "tier": row.get("data_source", "")}]
        )
    elif key in ("employment", "civil", "resource", "content_source"):
        base["related"] = grp(
            "关联数据",
            [{"field": k, "value": str(v)[:120]} for k, v in row.items() if k != "data_source"][:8],
        )
    else:
        base["related"] = grp(
            "关联数据", [{"field": k, "value": str(v)[:120]} for k, v in row.items()][:8]
        )
    # 变更历史（统一从审计表取最近 5 条）
    try:
        from services import data_versions as DV

        changes = DV.changes(limit=5)
        base["log"] = grp("变更历史", changes, ["created_at", "action", "field", "operator"])
    except Exception:  # noqa: BLE001
        base["log"] = grp("变更历史", [])
    return base
