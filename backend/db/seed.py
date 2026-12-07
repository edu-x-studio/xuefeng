"""幂等播种：把 JSON 数据源灌入数据库。

设计要点：
  - 以源文件 SHA-256 作为签名，签名未变则跳过，避免每次启动重复写库；
  - 同一 (省, 科类, 批次) 只保留一行，官方值覆盖估算值并标注 data_source；
  - 所有写入可重复执行（upsert），不会产生重复数据。
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
from datetime import UTC, datetime

from sqlalchemy import select

from .database import session_scope
from .models import (
    AdminUser,
    AdmissionBaseline,
    CivilServiceStat,
    ContentSource,
    EliteUniversity,
    EmploymentPath,
    EmploymentReport,
    FoundationKv,
    GlossaryEdge,
    GlossaryNode,
    Major,
    MilitaryClaim,
    MilitaryScore,
    MilitarySource,
    Question,
    RankSegment,
    Resource,
    SchoolGraphNode,
    Setting,
    University,
    UniversityIdentity,
)

DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data"))
SHARED_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "shared"))
TARGETS = (
    "authoritative",  # D0：功能数据权威源文档（须最先灌库，其余服务读此表）
    "universities",
    "admission",
    "content",
    "employment",
    "civil_service",
    "admin",
    # L0–L4 新增地基真源落库目标
    "identity",
    "major_catalog",
    "military",
    "military_scores",
    "foundation_kv",
    "rank_segments",
    # L2：内容行级表（原前端 shared/*.json 落库，替代 blob）
    "questions",
    "content_source",
    "school_graph",
    "glossary",
)

DEFAULT_ADMIN_USER = os.environ.get("XUEFENG_ADMIN_USER", "admin")
DEFAULT_ADMIN_PASSWORD = os.environ.get("XUEFENG_ADMIN_PASSWORD", "xuefeng@2026")


# ---------------------------------------------------------------- 工具函数


def _read_json(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _file_stamp(path: str):
    try:
        st = os.stat(path)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


_SIG_CACHE: dict[tuple, str] = {}


def _signature(*paths: str) -> str:
    """源文件签名（SHA-256 前 32 位），用于「文件没变就跳过播种」。

    按 (路径, mtime, size) 缓存：管理端看板一次要算 5 个文件的签名，
    每次都整读 2MB+ JSON 会让 /api/admin/sources 慢到 1s 以上。
    """
    stamps = tuple((p, _file_stamp(p)) for p in paths)
    cached = _SIG_CACHE.get(stamps)
    if cached is not None:
        return cached
    h = hashlib.sha256()
    for p, stamp in stamps:
        if stamp is not None:
            with open(p, "rb") as f:
                h.update(f.read())
    value = h.hexdigest()[:32]
    if len(_SIG_CACHE) > 64:  # 文件状态变化会累积键，简单限容
        _SIG_CACHE.clear()
    _SIG_CACHE[stamps] = value
    return value


def _dir_signature(root: str) -> str:
    """目录签名：按 (相对路径, size, mtime) 聚合，避免整读 94 个 JSON（2MB+）。"""
    h = hashlib.sha256()
    for dirpath, _dirs, files in os.walk(root):
        for name in sorted(files):
            if not name.endswith(".json"):
                continue
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root)
            h.update(rel.encode("utf-8"))
            h.update(str(_file_stamp(full)).encode("utf-8"))
    return h.hexdigest()[:32]


def _get_setting(session, key: str) -> str | None:
    row = session.get(Setting, key)
    return row.value if row else None


def _set_setting(session, key: str, value: str) -> None:
    row = session.get(Setting, key)
    if row:
        row.value = value
    else:
        session.add(Setting(key=key, value=value))


def _empty_stat() -> dict:
    return {"total": 0, "inserted": 0, "updated": 0, "skipped": 0}


# ---------------------------------------------------------------- 各目标同步


def sync_universities(session) -> dict:
    """教育部全国普通高校名单 → universities 表。"""
    path = os.path.join(DATA_DIR, "universities_national.json")
    data = _read_json(path)
    items = data["universities"]
    existing = {u.name: u for u in session.scalars(select(University)).all()}
    stat = _empty_stat()
    stat["total"] = len(items)
    for it in items:
        row = existing.get(it["name"])
        payload = {
            "province": it.get("province") or "",
            "city": it.get("city") or "",
            "level": it.get("level") or "",
            "nature": it.get("nature") or "",
            "supervisor": it.get("supervisor") or "",
            "code": it.get("code") or "",
            "category": it.get("category") or "",
            "is_985": bool(it.get("is_985")),
            "is_211": bool(it.get("is_211")),
            "is_dfc": bool(it.get("is_dfc")),
            "website": it.get("website") or "",
            "source": "moe",
        }
        if row is None:
            session.add(University(name=it["name"], **payload))
            stat["inserted"] += 1
        else:
            changed = any(getattr(row, k) != v for k, v in payload.items())
            if changed:
                for k, v in payload.items():
                    setattr(row, k, v)
                stat["updated"] += 1
            else:
                stat["skipped"] += 1
    session.flush()
    return stat


def sync_elite(session) -> dict:
    """985/211 权威清单（112 所，含军校/拆分校区）→ elite_universities 表。"""
    path = os.path.join(DATA_DIR, "universities.json")
    data = _read_json(path)
    items = data["universities"]
    existing = {u.name: u for u in session.scalars(select(EliteUniversity)).all()}
    stat = _empty_stat()
    stat["total"] = len(items)
    for it in items:
        row = existing.get(it["name"])
        payload = {
            "short": it.get("short") or "",
            "province": it.get("province") or "",
            "city": it.get("city") or "",
            "category": it.get("category") or "",
            "supervisor": it.get("supervisor") or "",
            "is_985": bool(it.get("is_985")),
            "is_211": bool(it.get("is_211")),
            "is_dfc": bool(it.get("is_dfc")),
        }
        if row is None:
            session.add(EliteUniversity(name=it["name"], **payload))
            stat["inserted"] += 1
        else:
            changed = any(getattr(row, k) != v for k, v in payload.items())
            if changed:
                for k, v in payload.items():
                    setattr(row, k, v)
                stat["updated"] += 1
            else:
                stat["skipped"] += 1
    session.flush()
    return stat


def _official_ctrl_line(batch_lines: dict, province: str, subject: str, tier: str) -> dict | None:
    """从官方省控线取 (省, 科类, 档位) 的值，兼容合并批次省的科目别名。

    合并批次省（上海/北京/天津/浙江/海南/山东等）在基线里科目叫 ``综合``（不分物理/历史），
    而官方转录按 ``物理类``/``历史类`` 双写；此处先直查，再回退到别名科目。
    """
    p = batch_lines.get(province, {})
    if tier in p.get(subject, {}):
        return p[subject][tier]
    alts = ("物理类", "历史类") if subject == "综合" else ("综合",)
    for alt in alts:
        if tier in p.get(alt, {}):
            return p[alt][tier]
    return None


def sync_admission(session, year: int | None = None) -> dict:
    """31 省估算基线 + 31 省官方省控线覆盖层 → admission_baselines 表（按年份分版本）。

    官方省控线来自 ``admission_control_lines_2022_2026.json``（阳光高考逐年主表转录，31 省全量）；
    985/211 官方入门投档来自旧文件 ``admission_official_2024.json``（6 省，带真实位次）。
    省控线主表不含位次，官方行的 min_rank 保留 estimated 基线值（来自一分一段表），
    避免把生效年份的官方行 min_rank 置 0 拉垮冲稳保实时排名。
    """
    baseline = _read_json(os.path.join(DATA_DIR, "admission_real_baseline.json"))
    # 官方省控线：31 省全量（阳光高考逐年主表转录，2022-2026），替代旧 11 省覆盖层
    control_path = os.path.join(DATA_DIR, "admission_control_lines_2022_2026.json")
    control = _read_json(control_path) if os.path.exists(control_path) else {}
    # 985/211 官方入门投档：仅旧文件独有（6 省，带真实位次），新全量 JSON 不含此项
    legacy_path = os.path.join(DATA_DIR, "admission_official_2024.json")
    legacy = _read_json(legacy_path) if os.path.exists(legacy_path) else {}

    tier_order = baseline.get("tier_order", [])
    base_year = int(baseline.get("meta", {}).get("year") or 0)
    version_year = int(year or base_year or datetime.now(UTC).year)
    # 选官方省控线年份：优先 version_year，否则取 JSON 中最大可用年并标 carried
    by_year = control.get("by_year", {})
    _avail = sorted(int(y) for y in by_year)
    _pick = (
        str(version_year) if str(version_year) in by_year else (str(_avail[-1]) if _avail else None)
    )
    off_year = int(_pick) if _pick else 0
    carried_year = bool(off_year and off_year < version_year)
    batch_lines = by_year.get(_pick, {}).get("batch_lines", {}) if _pick else {}
    ctrl_sources = control.get("meta", {}).get("sources", {})
    ctrl_url = ctrl_sources.get(str(off_year), "")  # 当年阳光高考总表 URL，31 省共用
    school_lines = legacy.get("school_tier_lines", {})  # 985/211 校线（旧文件，带位次）
    legacy_year = int(legacy.get("meta", {}).get("year") or 0)
    legacy_sources = legacy.get("meta", {}).get("sources", {})  # 旧文件：省→URL

    existing = {
        (r.year, r.province, r.subject, r.tier): r
        for r in session.scalars(select(AdmissionBaseline)).all()
    }
    stat = _empty_stat()
    seen = set()

    for province, subjects in baseline.get("tier_baseline", {}).items():
        for subject, tiers in subjects.items():
            for tier, base in tiers.items():
                key = (version_year, province, subject, tier)
                seen.add(key)
                payload = {
                    "min_score": int(base.get("min_score") or 0),
                    "min_rank": int(base.get("min_rank") or 0),
                    "data_source": "estimated",
                    "line": "",
                    "school": "",
                    "year": version_year,
                    "source_year": base_year or version_year,
                    "carried": False,
                    "source_url": "",
                }
                ov = _official_ctrl_line(batch_lines, province, subject, tier)
                sv = (
                    school_lines.get(province, {}).get(subject, {}).get(tier)
                    if tier in ("985", "211")
                    else None
                )
                if ov:
                    payload.update(
                        {
                            "min_score": int(ov.get("score") or 0),
                            # 省控线主表不含位次：保留 estimated 基线算出的 min_rank（来自一分一段表），
                            # 避免把生效年份的官方行 min_rank 置 0 拉垮冲稳保实时排名。
                            "data_source": "official",
                            "line": ov.get("line") or "",
                            "source_year": off_year or base_year or version_year,
                            "carried": carried_year,
                            "source_url": ctrl_url,
                        }
                    )
                elif sv:
                    payload.update(
                        {
                            "min_score": int(sv.get("score") or 0),
                            "min_rank": int(sv.get("rank") or 0),
                            "data_source": "official",
                            "line": sv.get("line") or "",
                            "school": sv.get("school") or "",
                            "source_year": legacy_year or base_year or version_year,
                            "carried": bool(legacy_year and legacy_year < version_year),
                            "source_url": legacy_sources.get(province, ""),
                        }
                    )
                row = existing.get(key)
                if row is None:
                    session.add(
                        AdmissionBaseline(province=province, subject=subject, tier=tier, **payload)
                    )
                    stat["inserted"] += 1
                else:
                    changed = any(getattr(row, k) != v for k, v in payload.items())
                    if changed:
                        for k, v in payload.items():
                            setattr(row, k, v)
                        stat["updated"] += 1
                    else:
                        stat["skipped"] += 1
                stat["total"] += 1

    # 只清理当前版本内已不存在于数据源的旧行（其他年份的版本保持不动）
    for key, row in existing.items():
        if key[0] == version_year and key not in seen:
            session.delete(row)

    _set_setting(session, "tier_order", json.dumps(tier_order, ensure_ascii=False))
    _set_setting(
        session, "admission_meta", json.dumps(baseline.get("meta", {}), ensure_ascii=False)
    )
    _set_setting(session, "official_meta", json.dumps(control.get("meta", {}), ensure_ascii=False))
    _set_setting(
        session,
        "official_coverage",
        json.dumps(control.get("meta", {}).get("coverage", []), ensure_ascii=False),
    )
    session.flush()

    stat["year"] = version_year
    stat.update(register_version(session, "admission", version_year))
    return stat


def register_version(session, dataset: str, year: int, status: str | None = None) -> dict:
    """为 (数据集, 年份) 建立/刷新版本记录，并回写行数、官方行、覆盖率与校验和。"""
    from .models import DataVersion

    rows = [r for r in session.scalars(select(AdmissionBaseline)).all() if r.year == int(year)]
    version = session.scalar(
        select(DataVersion).where(DataVersion.dataset == dataset, DataVersion.year == int(year))
    )
    official_rows = sum(1 for r in rows if r.data_source == "official")
    carried_rows = sum(1 for r in rows if r.carried)
    provinces = sorted({r.province for r in rows})
    checksum = _rows_checksum(rows)
    created = version is None
    if version is None:
        version = DataVersion(dataset=dataset, year=int(year), created_at=datetime.now(UTC))
        session.add(version)
    version.row_count = len(rows)
    version.official_rows = official_rows
    version.carried_rows = carried_rows
    version.coverage = json.dumps(provinces, ensure_ascii=False)
    version.checksum = checksum
    version.updated_at = datetime.now(UTC)
    if created:
        version.status = status or "published"
        version.published_at = datetime.now(UTC)
    elif status:
        version.status = status
    session.flush()
    if version.status == "published":
        # 同一事务内写入，避免嵌套会话导致 SQLite 写锁
        _set_setting(session, f"data_active_year:{dataset}", str(int(year)))
    return {
        "version": {
            "dataset": dataset,
            "year": int(year),
            "status": version.status,
            "rows": len(rows),
            "official_rows": official_rows,
            "carried_rows": carried_rows,
            "checksum": checksum[:12],
        }
    }


def _rows_checksum(rows) -> str:
    """基于行内容计算指纹，用于判断版本是否发生实质变化。"""
    import hashlib

    payload = "|".join(
        f"{r.year}:{r.province}:{r.subject}:{r.tier}:{r.min_score}:{r.min_rank}:{r.data_source}"
        for r in sorted(rows, key=lambda x: (x.province, x.subject, x.tier))
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def sync_content(session) -> dict:
    """专业图谱 + 开源资源 → majors / resources 表。"""
    data = _read_json(os.path.join(SHARED_DIR, "content.json"))
    stat = _empty_stat()

    majors = data.get("MAJORS", [])
    existing = {m.name: m for m in session.scalars(select(Major)).all()}
    # L0：G3b 专业口径（major_catalog.json）随 content 一并写库，避免两次播种顺序依赖
    catalog_path = os.path.join(DATA_DIR, "major_catalog.json")
    catalog = {}
    if os.path.isfile(catalog_path):
        try:
            catalog = _read_json(catalog_path).get("majors", {})
        except Exception:
            catalog = {}

    def _cat_payload(name: str) -> dict:
        e = catalog.get(name) or {}
        codes = e.get("codes") or []
        return {
            "code": codes[0] if codes else "",
            "codes": json.dumps(codes, ensure_ascii=False),
            "mapping_type": e.get("mapping_type") or "unmapped",
            "needs_verification": bool(e.get("needs_verification")),
        }

    for it in majors:
        payload = {
            "cat": it.get("cat") or "",
            "view": it.get("view") or "recommend",
            "reason": it.get("reason") or "",
            "bias": it.get("bias") or "",
            "tags": json.dumps(it.get("tags") or [], ensure_ascii=False),
            "verify": it.get("verify") or "",
            # 内容治理字段落库（原仅存 content.json blob）
            "source_year": int(it.get("source_year") or 0),
            "source_note": it.get("source_note") or "",
            "view_source": it.get("view_source") or "",
            "evidence_grade": it.get("evidence_grade") or "",
            "source_url": it.get("source_url") or "",
            "reviewed_at": it.get("reviewed_at") or "",
            "expires_at": it.get("expires_at") or "",
            **_cat_payload(it["name"]),
        }
        row = existing.get(it["name"])
        if row is None:
            session.add(Major(name=it["name"], **payload))
            stat["inserted"] += 1
        else:
            changed = any(getattr(row, k) != v for k, v in payload.items())
            if changed:
                for k, v in payload.items():
                    setattr(row, k, v)
                stat["updated"] += 1
            else:
                stat["skipped"] += 1
        stat["total"] += 1

    resources = data.get("RESOURCES", [])
    existing_r = {r.name: r for r in session.scalars(select(Resource)).all()}
    for it in resources:
        payload = {
            "cat": it.get("cat") or "",
            "lic": it.get("lic") or "",
            "meta": it.get("meta") or "",
            "desc": it.get("desc") or "",
            "links": json.dumps(it.get("links") or [], ensure_ascii=False),
        }
        row = existing_r.get(it["name"])
        if row is None:
            session.add(Resource(name=it["name"], **payload))
            stat["inserted"] += 1
        else:
            changed = any(getattr(row, k) != v for k, v in payload.items())
            if changed:
                for k, v in payload.items():
                    setattr(row, k, v)
                stat["updated"] += 1
            else:
                stat["skipped"] += 1
        stat["total"] += 1

    _set_setting(
        session,
        "content_meta",
        json.dumps(
            {
                "APP_VERSION": data.get("APP_VERSION", ""),
                "DATA_DATE": data.get("DATA_DATE", ""),
                "NOTE": data.get("NOTE", ""),
            },
            ensure_ascii=False,
        ),
    )
    session.flush()
    return stat


# ---------------------------------------------------------------- L2 内容行级表同步（替代 blob）


def sync_questions(session) -> dict:
    """QUESTIONS → questions 表（八连问问卷，行级可编辑）。"""
    data = _read_json(os.path.join(SHARED_DIR, "content.json"))
    stat = _empty_stat()
    existing = {q.id: q for q in session.scalars(select(Question)).all()}
    for idx, it in enumerate(data.get("QUESTIONS", [])):
        payload = {
            "label": it.get("label") or "",
            "type": it.get("type") or "",
            "options": json.dumps(it.get("options") or [], ensure_ascii=False),
            "hint": it.get("hint") or "",
            "sort_order": idx,
        }
        row = existing.get(str(it.get("id", "")))
        if row is None:
            session.add(Question(id=str(it.get("id", "")), **payload))
            stat["inserted"] += 1
        else:
            if any(getattr(row, k) != v for k, v in payload.items()):
                for k, v in payload.items():
                    setattr(row, k, v)
                stat["updated"] += 1
            else:
                stat["skipped"] += 1
        stat["total"] += 1
    return stat


def sync_content_source(session) -> dict:
    """CONTENT_SOURCE → content_sources 表（KV）。"""
    data = _read_json(os.path.join(SHARED_DIR, "content.json"))
    stat = _empty_stat()
    existing = {r.field: r for r in session.scalars(select(ContentSource)).all()}
    for key, val in (data.get("CONTENT_SOURCE") or {}).items():
        value = val if isinstance(val, str) else json.dumps(val, ensure_ascii=False)
        row = existing.get(key)
        if row is None:
            session.add(ContentSource(field=key, value=value))
            stat["inserted"] += 1
        else:
            if row.value != value:
                row.value = value
                stat["updated"] += 1
            else:
                stat["skipped"] += 1
        stat["total"] += 1
    return stat


def sync_school_graph(session) -> dict:
    """school_graph.json → school_graph_nodes 表（meta/tier/league/school 统一行级）。"""
    data = _read_json(os.path.join(SHARED_DIR, "school_graph.json"))
    stat = _empty_stat()
    existing = {r.node_key: r for r in session.scalars(select(SchoolGraphNode)).all()}
    groups = [("meta", [data.get("meta") or {}])]
    for kind in ("tiers", "leagues", "schools"):
        groups.append((kind[:-1] if kind != "schools" else "school", data.get(kind) or []))
    # provinces 是 [{省名: [...]}]，按省名展开为独立节点
    provinces = data.get("provinces") or []
    prov_nodes = []
    for item in provinces:
        if isinstance(item, dict):
            for pname, payload in item.items():
                prov_nodes.append({"name": pname, "_value": payload})
    groups.append(("province", prov_nodes))
    for kind, rows in groups:
        for idx, it in enumerate(rows):
            if not isinstance(it, dict):
                continue
            name = str(it.get("name", ""))
            node_key = f"{kind}:{name or 'meta'}"
            payload = json.dumps(it.get("_value", it), ensure_ascii=False)
            row = existing.get(node_key)
            if row is None:
                session.add(
                    SchoolGraphNode(
                        node_key=node_key, kind=kind, name=name, payload=payload, sort_order=idx
                    )
                )
                stat["inserted"] += 1
            else:
                if row.payload != payload or row.sort_order != idx:
                    row.payload, row.name, row.sort_order = payload, name, idx
                    stat["updated"] += 1
                else:
                    stat["skipped"] += 1
            stat["total"] += 1
    return stat


def sync_glossary(session) -> dict:
    """domain_glossary.json → glossary_nodes / glossary_edges 表。"""
    data = _read_json(os.path.join(SHARED_DIR, "domain_glossary.json"))
    stat = _empty_stat()
    existing = {n.id: n for n in session.scalars(select(GlossaryNode)).all()}
    # meta 作为特殊节点落库（id=__meta__），保证运行时不读 JSON 文件
    meta_payload = json.dumps(data.get("meta") or {}, ensure_ascii=False)
    meta_row = existing.get("__meta__")
    if meta_row is None:
        session.add(GlossaryNode(id="__meta__", term="", category="meta", payload=meta_payload))
        stat["inserted"] += 1
    elif meta_row.payload != meta_payload:
        meta_row.payload = meta_payload
        stat["updated"] += 1
    else:
        stat["skipped"] += 1
    stat["total"] += 1
    for idx, it in enumerate(data.get("nodes", [])):
        payload = json.dumps(it, ensure_ascii=False)
        row = existing.get(str(it.get("id", "")))
        if row is None:
            session.add(
                GlossaryNode(
                    id=str(it.get("id", "")),
                    term=it.get("term", ""),
                    category=it.get("category", ""),
                    payload=payload,
                    sort_order=idx,
                )
            )
            stat["inserted"] += 1
        else:
            if row.payload != payload or row.sort_order != idx:
                row.payload, row.term, row.category, row.sort_order = (
                    payload,
                    it.get("term", ""),
                    it.get("category", ""),
                    idx,
                )
                stat["updated"] += 1
            else:
                stat["skipped"] += 1
        stat["total"] += 1
    existing_edges = {
        (e.source, e.target, e.relation) for e in session.scalars(select(GlossaryEdge)).all()
    }
    for idx, it in enumerate(data.get("edges", [])):
        key = (str(it.get("source", "")), str(it.get("target", "")), str(it.get("relation", "")))
        if key not in existing_edges:
            session.add(GlossaryEdge(source=key[0], target=key[1], relation=key[2], sort_order=idx))
            stat["inserted"] += 1
        else:
            stat["skipped"] += 1
        stat["total"] += 1
    return stat


# ---------------------------------------------------------------- L0–L4 新增地基真源落库


def sync_major_catalog(session) -> dict:
    """L0：专业口径目录（major_catalog.json）独立可重灌（主写入也在 sync_content 内）。"""
    stat = _empty_stat()
    path = os.path.join(DATA_DIR, "major_catalog.json")
    if not os.path.isfile(path):
        return stat
    catalog = _read_json(path).get("majors", {})
    existing = {m.name: m for m in session.scalars(select(Major)).all()}
    for name, e in catalog.items():
        codes = e.get("codes") or []
        payload = {
            "code": codes[0] if codes else "",
            "codes": json.dumps(codes, ensure_ascii=False),
            "mapping_type": e.get("mapping_type") or "unmapped",
            "needs_verification": bool(e.get("needs_verification")),
        }
        row = existing.get(name)
        if row is None:
            # 口径表里可能有 content 未收录的专业：以最小图谱行落库
            session.add(Major(name=name, **payload))
            stat["inserted"] += 1
        else:
            changed = any(getattr(row, k) != v for k, v in payload.items())
            if changed:
                for k, v in payload.items():
                    setattr(row, k, v)
                stat["updated"] += 1
            else:
                stat["skipped"] += 1
        stat["total"] += 1
    return stat


def sync_identity(session) -> dict:
    """L0：院校统一身份主数据（unified_universities.json → university_identities）。"""
    stat = _empty_stat()
    path = os.path.join(DATA_DIR, "unified_universities.json")
    if not os.path.isfile(path):
        return stat
    rows = _read_json(path).get("universities", [])
    existing = {u.code: u for u in session.scalars(select(UniversityIdentity)).all()}

    def _bool(v):
        return bool(v) if isinstance(v, bool) else str(v).lower() in ("true", "1", "yes")

    for u in rows:
        code = u.get("code", "")
        if not code:
            continue

        # JSON 中大量字段为显式 null（如 website 2863 行），NOT NULL 列必须归一为 ""
        def _s(v):
            return "" if v is None else str(v)

        payload = {
            "name": _s(u.get("name")),
            "short": _s(u.get("short")),
            "province": _s(u.get("province")),
            "city": _s(u.get("city")),
            "level": _s(u.get("level")),
            "nature": _s(u.get("nature")),
            "category": _s(u.get("category")),
            "belong": _s(u.get("belong")),
            "in_national_list": _bool(u.get("in_national_list", True)),
            "in_elite_list": _bool(u.get("in_elite_list")),
            "is_985": _bool(u.get("is_985")),
            "is_211": _bool(u.get("is_211")),
            "is_dfc": _bool(u.get("is_dfc")),
            "is_military": _bool(u.get("is_military")),
            "identity_type": _s(u.get("identity_type")),
            "in_general_pool": _bool(u.get("in_general_pool", True)),
            "supervisor_category": _s(u.get("supervisor_category")),
            "is_police": _bool(u.get("is_police")),
            "police_type": _s(u.get("police_type")),
            "aliases": json.dumps(u.get("aliases") or [], ensure_ascii=False),
            "links": json.dumps(u.get("links") or [], ensure_ascii=False),
            "website": _s(u.get("website")),
            "website_source": _s(u.get("website_source")),
            "website_sha256": _s(u.get("website_sha256")),
            "website_verified_at": _s(u.get("website_verified_at")),
            "source_url": _s(u.get("source_url")),
        }
        row = existing.get(code)
        if row is None:
            session.add(UniversityIdentity(code=code, **payload))
            stat["inserted"] += 1
        else:
            changed = any(getattr(row, k) != v for k, v in payload.items())
            if changed:
                for k, v in payload.items():
                    setattr(row, k, v)
                stat["updated"] += 1
            else:
                stat["skipped"] += 1
        stat["total"] += 1
    return stat


def sync_military(session) -> dict:
    """L1：军校三源与逐校证据（military_registry.json v3 → military_sources/claims）。"""
    stat = _empty_stat()
    path = os.path.join(DATA_DIR, "military_registry.json")
    if not os.path.isfile(path):
        return stat
    reg = _read_json(path)
    # 三源实例
    ex_s = {s.id: s for s in session.scalars(select(MilitarySource)).all()}
    for s in reg.get("sources", []):
        sid = s.get("id", "")
        if not sid:
            continue
        payload = {
            "role": s.get("role", ""),
            "org": s.get("org", ""),
            "url": s.get("url", ""),
            "source_tier": s.get("source_tier", ""),
            "artifact_sha256": s.get("artifact_sha256", ""),
            "observed_date": s.get("observed_date", ""),
            "status": s.get("status", "active"),
            "note": s.get("note", ""),
        }
        row = ex_s.get(sid)
        if row is None:
            session.add(MilitarySource(id=sid, **payload))
            stat["inserted"] += 1
        else:
            if any(getattr(row, k) != v for k, v in payload.items()):
                for k, v in payload.items():
                    setattr(row, k, v)
                stat["updated"] += 1
            else:
                stat["skipped"] += 1
        stat["total"] += 1
    # 逐校 claims
    ex_c = {(c.code, c.field): c for c in session.scalars(select(MilitaryClaim)).all()}
    for m in reg.get("military", []):
        code = m.get("code", "")
        resolution = json.dumps(m.get("resolution") or {}, ensure_ascii=False)
        links = json.dumps(m.get("links") or [], ensure_ascii=False)
        complete = bool(m.get("evidence_complete"))
        for c in m.get("claims", []):
            field = c.get("field", "")
            if not code or not field:
                continue
            payload = {
                "value": str(c.get("value", "")),
                "source_id": c.get("source_id", ""),
                "tier": c.get("tier", ""),
                "resolution": resolution,
                "links": links,
                "evidence_complete": complete,
            }
            key = (code, field)
            row = ex_c.get(key)
            if row is None:
                session.add(MilitaryClaim(code=code, field=field, **payload))
                stat["inserted"] += 1
            else:
                if any(getattr(row, k) != v for k, v in payload.items()):
                    for k, v in payload.items():
                        setattr(row, k, v)
                    stat["updated"] += 1
                else:
                    stat["skipped"] += 1
            stat["total"] += 1
    return stat


def sync_military_scores(session) -> dict:
    """L1：军校录取分（military_scores.json → military_scores 表，无 URL 拒收）。"""
    stat = _empty_stat()
    path = os.path.join(DATA_DIR, "military_scores.json")
    if not os.path.isfile(path):
        return stat
    rows = _read_json(path).get("scores", [])
    from sqlalchemy import select as _sel

    existing = {
        (r.code, r.province, r.year, r.subject_combo): r
        for r in session.scalars(_sel(MilitaryScore)).all()
    }
    for s in rows:
        if not str(s.get("source_url", "")).startswith("http"):
            continue  # 无官方来源不入库（纪律）
        key = (
            s.get("code", ""),
            s.get("province", ""),
            int(s.get("year") or 0),
            s.get("subject_combo", ""),
        )
        payload = {
            "name": s.get("name", ""),
            "candidate_type": s.get("candidate_type") or "生长军官学员",
            "max_score": int(s.get("max_score") or 0),
            "avg_score": int(s.get("avg_score") or 0),
            "min_score": int(s.get("min_score") or 0),
            "control_line": int(s.get("control_line") or 0),
            "source_url": s["source_url"],
            "artifact_sha256": s.get("artifact_sha256", ""),
            "note": s.get("note", ""),
        }
        row = existing.get(key)
        if row is None:
            session.add(
                MilitaryScore(
                    code=key[0], province=key[1], year=key[2], subject_combo=key[3], **payload
                )
            )
            stat["inserted"] += 1
        else:
            changed = any(getattr(row, k) != v for k, v in payload.items())
            if changed:
                for k, v in payload.items():
                    setattr(row, k, v)
                stat["updated"] += 1
            else:
                stat["skipped"] += 1
        stat["total"] += 1
    return stat


def sync_foundation_kv(session) -> dict:
    """L3：口径真源通用落库（考试院/特招/批次/志愿数/省控线/官网采集）。"""
    stat = _empty_stat()
    sources = {
        "exam_authorities": "exam_authorities.json",
        "special_admission": "special_admission_types.json",
        "batch_taxonomy": "batch_taxonomy.json",
        "volunteer_limits": "volunteer_limits.json",
        "volunteer_limits_official": "volunteer_limits_official.json",
        "control_lines": "admission_control_lines_2022_2026.json",
        "university_websites": "university_websites.json",
        "province_admission_sources": "province_admission_sources.json",
    }
    existing = {(r.category, r.key): r for r in session.scalars(select(FoundationKv)).all()}
    for category, fname in sources.items():
        path = os.path.join(DATA_DIR, fname)
        if not os.path.isfile(path):
            continue
        doc = _read_json(path)
        meta = doc.get("meta", {}) if isinstance(doc, dict) else {}
        for key, val in doc.items() if isinstance(doc, dict) else []:
            if key == "meta":
                continue
            payload = json.dumps(val, ensure_ascii=False)
            src = (meta.get("source") or meta.get("source_url") or fname)[:128]
            k = (category, key)
            row = existing.get(k)
            if row is None:
                session.add(FoundationKv(category=category, key=key, payload=payload, source=src))
                stat["inserted"] += 1
            else:
                if row.payload != payload or row.source != src:
                    row.payload, row.source = payload, src
                    stat["updated"] += 1
                else:
                    stat["skipped"] += 1
            stat["total"] += 1
    return stat


def sync_rank_segments(session) -> dict:
    """L2：把 data/rank_tables/*.json 的官方一分一段落库到 rank_segments（幂等）。"""
    stat = _empty_stat()
    import glob as _glob

    from .migrate import _default_year  # noqa: F401  保持口径一致

    existing = {
        (r.year, r.province, r.subject, r.score): r
        for r in session.scalars(select(RankSegment)).all()
    }
    for path in sorted(_glob.glob(os.path.join(DATA_DIR, "rank_tables", "*", "*.json"))):
        try:
            doc = _read_json(path)
        except Exception:
            continue
        meta = doc.get("meta", {})
        year = int(meta.get("year") or 0)
        province = meta.get("province", "")
        source_url = meta.get("source_url", "")
        for subject, block in (doc.get("subjects") or {}).items():
            rows = block.get("rows") or [] if isinstance(block, dict) else []
            for row in rows:
                if not isinstance(row, (list, tuple)) or len(row) < 3:
                    continue
                score = int(row[0] or 0)
                key = (year, province, subject, score)
                payload = {
                    "seg_ben": int(row[1] or 0),
                    "cum_ben": int(row[2] or 0),
                    "seg_zhuan": int(row[3] or 0) if len(row) > 3 else 0,
                    "cum_zhuan": int(row[4] or 0) if len(row) > 4 else 0,
                    "data_source": meta.get("data_source") or "official",
                    "source_url": source_url,
                }
                ex = existing.get(key)
                if ex is None:
                    session.add(
                        RankSegment(
                            year=year, province=province, subject=subject, score=score, **payload
                        )
                    )
                    stat["inserted"] += 1
                else:
                    changed = any(getattr(ex, k) != v for k, v in payload.items())
                    if changed:
                        for k, v in payload.items():
                            setattr(ex, k, v)
                        stat["updated"] += 1
                    else:
                        stat["skipped"] += 1
                stat["total"] += 1
        session.flush()  # 分批 flush，避免大表全量驻留内存
    return stat


def sync_employment(session) -> dict:
    """专业→职业族→岗位映射 → employment_paths 表（S2 派生数据）。

    按 (major, family) 唯一键 upsert；evidence 缺失或空的行跳过（不编造无来源数据）。
    """
    path = os.path.join(DATA_DIR, "employment_paths.json")
    if not os.path.exists(path):
        return _empty_stat()
    data = _read_json(path)
    stat = _empty_stat()
    paths = data.get("paths", [])

    existing = {(e.major, e.family): e for e in session.scalars(select(EmploymentPath)).all()}
    seen: set[tuple[str, str]] = set()
    for it in paths:
        major = (it.get("major") or "").strip()
        family = (it.get("family") or "").strip()
        evidence = (it.get("evidence") or "").strip()
        if not major or not family or not evidence:
            stat["skipped"] += 1
            continue
        key = (major, family)
        if key in seen:  # 源文件内重复
            stat["skipped"] += 1
            continue
        seen.add(key)
        payload = {
            "jobs": json.dumps(it.get("jobs") or [], ensure_ascii=False),
            "evidence": evidence[:255],
            "source_year": int(it.get("source_year") or 0),
            "data_source": it.get("data_source") or "estimated",
        }
        row = existing.get(key)
        if row is None:
            session.add(EmploymentPath(major=major, family=family, **payload))
            stat["inserted"] += 1
        else:
            changed = any(getattr(row, k) != v for k, v in payload.items())
            if changed:
                for k, v in payload.items():
                    setattr(row, k, v)
                stat["updated"] += 1
            else:
                stat["skipped"] += 1
        stat["total"] += 1

    _set_setting(session, "employment_meta", json.dumps(data.get("meta", {}), ensure_ascii=False))

    # P5：高校官方《就业质量报告》逐校转录（事实层），与通用推导并存，官方优先。
    rstat = _sync_employment_reports(session)
    stat["official_reports"] = rstat.get("reports", 0)
    stat["official_paths"] = rstat.get("inserted", 0) + rstat.get("updated", 0)
    session.flush()
    return stat


def _sync_employment_reports(session) -> dict:
    """高校官方就业质量报告逐条转录 → employment_reports 表（P5 事实层）。

    按 (university, major, family) 幂等 upsert；无 source_url/evidence 的行跳过
    （不编造无来源数据）。data_source 固定 official，前端 credGrade 落官方档。
    """
    path = os.path.join(DATA_DIR, "employment_reports.json")
    if not os.path.exists(path):
        return {"reports": 0, "inserted": 0, "updated": 0, "skipped": 0}
    data = _read_json(path)
    reports = data.get("reports", [])
    stat = {"reports": 0, "inserted": 0, "updated": 0, "skipped": 0}

    existing = {
        (e.university, e.major, e.family): e
        for e in session.scalars(select(EmploymentReport)).all()
    }
    seen: set[tuple[str, str, str]] = set()
    for rep in reports:
        university = (rep.get("university") or "").strip()
        source_url = (rep.get("source_url") or "").strip()
        if not university or not source_url:
            stat["skipped"] += 1
            continue
        stat["reports"] += 1
        for it in rep.get("paths", []):
            major = (it.get("major") or "").strip()
            family = (it.get("family") or "").strip()
            evidence = (it.get("evidence") or "").strip()
            if not major or not family or not evidence:
                stat["skipped"] += 1
                continue
            key = (university, major, family)
            if key in seen:
                stat["skipped"] += 1
                continue
            seen.add(key)
            payload = {
                "jobs": json.dumps(it.get("jobs") or [], ensure_ascii=False),
                "evidence": evidence,
                "metric": (it.get("metric") or "").strip()[:32],
                "report_title": (rep.get("report_title") or "")[:255],
                "source_url": source_url,
                "source_org": (rep.get("source_org") or "")[:128],
                "report_year": int(rep.get("report_year") or 0),
                "data_source": "official",
                "sha256": (rep.get("sha256") or "")[:64],  # U6 原件留档
                "archive_path": (rep.get("archive_path") or "")[:512],
            }
            row = existing.get(key)
            if row is None:
                session.add(
                    EmploymentReport(university=university, major=major, family=family, **payload)
                )
                stat["inserted"] += 1
            else:
                changed = any(getattr(row, k) != v for k, v in payload.items())
                if changed:
                    for k, v in payload.items():
                        setattr(row, k, v)
                    stat["updated"] += 1
                else:
                    stat["skipped"] += 1
    _set_setting(
        session, "employment_reports_meta", json.dumps(data.get("meta", {}), ensure_ascii=False)
    )
    return stat


def sync_civil_service(session) -> dict:
    """公考招录数据 → civil_service_stats 表（S3）。

    以 (exam, year, scope, key) 为唯一键 upsert；无 source_url 的行跳过（不编造无来源数据）。
    summary 用 key="ALL"；major 用专业大类名；position 用「部门·职位」标识。
    """
    path = os.path.join(DATA_DIR, "civil_service.json")
    official_path = os.path.join(DATA_DIR, "civil_service_official.json")
    if not os.path.exists(path) and not os.path.exists(official_path):
        return _empty_stat()
    data = _read_json(path) if os.path.exists(path) else {}
    # P1：官方公告数字（civil_service_official.json）优先；第三方 JSON 退为兜底。
    official = _read_json(official_path) if os.path.exists(official_path) else {}
    stat = _empty_stat()

    rows_to_seed = []
    # ---- 1) 官方 summary：国家公务员局公布的招录/过审数字，标 official ----
    official_summary_keys: set[tuple] = set()
    for s in official.get("summaries", []):
        exam = s.get("exam") or "国考"
        year = int(s.get("year") or 0)
        official_summary_keys.add((exam, year, "summary", "ALL"))
        rows_to_seed.append(
            {
                "exam": exam,
                "year": year,
                "scope": "summary",
                "key": "ALL",
                "positions": int(s.get("positions") or 0),
                "recruits": int(s.get("recruits") or 0),
                "applicants": int(s.get("applicants") or 0),
                "ratio": int(s.get("ratio") or 0),
                "ease": "",
                "data_source": "official",  # 官方源强制 official，不采信文件里的旧值
                "source_year": int(s.get("source_year") or year),
                "source_url": s.get("source_url") or "",
                "note": s.get("note") or "",
            }
        )
    # ---- 2) 官方 by_major（职位表聚合产物，若工具已落库则优先）----
    for m in official.get("by_major", []):
        rows_to_seed.append(
            {
                "exam": m.get("exam") or "国考",
                "year": int(m.get("year") or 0),
                "scope": "major",
                "key": m.get("major") or "",
                "positions": int(m.get("positions") or 0),
                "recruits": int(m.get("recruits") or 0),
                "applicants": 0,
                "ratio": 0,
                "ease": m.get("ease") or "",
                "data_source": "official",
                "source_year": int(m.get("source_year") or 0),
                "source_url": m.get("source_url") or "",
                "note": m.get("note") or "",
            }
        )

    # ---- 3) 第三方 summaries 兜底：官方已覆盖的同键跳过；其余降级标注 ----
    for s in data.get("summaries", []):
        exam = s.get("exam") or "国考"
        year = int(s.get("year") or 0)
        if (exam, year, "summary", "ALL") in official_summary_keys:
            continue  # 官方数字优先，第三方同键不入库
        rows_to_seed.append(
            {
                "exam": exam,
                "year": year,
                "scope": "summary",
                "key": "ALL",
                "positions": int(s.get("positions") or 0),
                "recruits": int(s.get("recruits") or 0),
                "applicants": int(s.get("applicants") or 0),
                "ratio": int(s.get("ratio") or 0),
                "ease": "",
                "data_source": "third_party_transcribed",  # P0 契约：第三方永不标官方
                "source_year": int(s.get("source_year") or 0),
                "source_url": s.get("source_url") or "",
                "note": s.get("note") or "",
            }
        )
    # ---- 4) 第三方 by_major：官方不发布此类汇总，保留但明确降级 ----
    official_major_keys = {
        (m.get("exam") or "国考", int(m.get("year") or 0), m.get("major") or "")
        for m in official.get("by_major", [])
    }
    for m in data.get("by_major", []):
        exam = m.get("exam") or "国考"
        year = int(m.get("year") or 0)
        major = m.get("major") or ""
        if (exam, year, major) in official_major_keys:
            continue  # 官方职位表聚合已覆盖该大类
        rows_to_seed.append(
            {
                "exam": exam,
                "year": year,
                "scope": "major",
                "key": major,
                "positions": 0,
                "recruits": int(m.get("recruits") or 0),
                "applicants": 0,
                "ratio": 0,
                "ease": m.get("ease") or "",
                "data_source": "third_party_transcribed",  # P1：第三方二次统计降级
                "source_year": int(m.get("source_year") or 0),
                "source_url": m.get("source_url") or "",
                "note": m.get("note") or "",
            }
        )
    for p in data.get("positions", []):
        rows_to_seed.append(
            {
                "exam": p.get("exam") or "国考",
                "year": int(p.get("year") or 0),
                "scope": "position",
                "key": f"{p.get('dept', '')}·{p.get('position', '')}"[:64],
                "positions": 1,
                "recruits": int(p.get("recruits") or 0),
                "applicants": int(p.get("applicants") or 0),
                "ratio": 0,
                "ease": "",
                "data_source": "third_party_transcribed",
                "source_year": int(p.get("source_year") or 0),
                "source_url": p.get("source_url") or "",
                "note": p.get("note") or "",
            }
        )

    existing = {
        (e.exam, e.year, e.scope, e.key): e for e in session.scalars(select(CivilServiceStat)).all()
    }
    seen: set[tuple] = set()
    for row in rows_to_seed:
        if not row["key"] or not row["source_url"]:
            stat["skipped"] += 1
            continue
        key = (row["exam"], row["year"], row["scope"], row["key"])
        if key in seen:
            stat["skipped"] += 1
            continue
        seen.add(key)
        existing_row = existing.get(key)
        if existing_row is None:
            session.add(CivilServiceStat(**row))
            stat["inserted"] += 1
        else:
            changed = any(getattr(existing_row, k) != v for k, v in row.items())
            if changed:
                for k, v in row.items():
                    setattr(existing_row, k, v)
                stat["updated"] += 1
            else:
                stat["skipped"] += 1
        stat["total"] += 1

    # meta 优先官方；专业→大类映射第三方 JSON 仍有价值（官方留空时兜底）
    meta = official.get("meta") or data.get("meta", {})
    _set_setting(session, "civil_service_meta", json.dumps(meta, ensure_ascii=False))
    major_map = official.get("major_to_category") or data.get("major_to_category", {})
    _set_setting(session, "civil_service_major_map", json.dumps(major_map, ensure_ascii=False))
    session.flush()
    return stat


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    """PBKDF2-HMAC-SHA256（20 万次迭代）。"""
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return dk.hex(), salt


def verify_password(password: str, password_hash: str, salt: str) -> bool:
    calc, _ = hash_password(password, salt)
    return secrets.compare_digest(calc, password_hash)


def ensure_admin(session) -> dict:
    """确保管理员账号与鉴权密钥存在（不覆盖已改过的密码）。"""
    stat = {"created": 0, "existing": 0}
    user = session.scalar(select(AdminUser).where(AdminUser.username == DEFAULT_ADMIN_USER))
    if user is None:
        pwd_hash, salt = hash_password(DEFAULT_ADMIN_PASSWORD)
        session.add(
            AdminUser(
                username=DEFAULT_ADMIN_USER,
                password_hash=pwd_hash,
                salt=salt,
                role="admin",
                must_change_password=True,
            )
        )
        stat["created"] = 1
    else:
        stat["existing"] = 1
    if _get_setting(session, "auth_secret") is None:
        _set_setting(session, "auth_secret", secrets.token_urlsafe(48))
    session.flush()
    return stat


# ---------------------------------------------------------------- 对外入口


def _run(session, targets: list[str]) -> dict:
    result = {}
    if "authoritative" in targets:
        from services import authoritative as AUTH

        result["authoritative"] = AUTH.seed_into(session)
    if "universities" in targets:
        result["universities"] = sync_universities(session)
        result["elite"] = sync_elite(session)
    if "admission" in targets:
        result["admission"] = sync_admission(session)
    if "content" in targets:
        result["content"] = sync_content(session)
    if "employment" in targets:
        result["employment"] = sync_employment(session)
    if "civil_service" in targets:
        result["civil_service"] = sync_civil_service(session)
    if "identity" in targets:
        result["identity"] = sync_identity(session)
    if "major_catalog" in targets:
        result["major_catalog"] = sync_major_catalog(session)
    if "military" in targets:
        result["military"] = sync_military(session)
    if "military_scores" in targets:
        result["military_scores"] = sync_military_scores(session)
    if "foundation_kv" in targets:
        result["foundation_kv"] = sync_foundation_kv(session)
    if "rank_segments" in targets:
        result["rank_segments"] = sync_rank_segments(session)
    if "questions" in targets:
        result["questions"] = sync_questions(session)
    if "content_source" in targets:
        result["content_source"] = sync_content_source(session)
    if "school_graph" in targets:
        result["school_graph"] = sync_school_graph(session)
    if "glossary" in targets:
        result["glossary"] = sync_glossary(session)
    if "admin" in targets:
        ensure_admin(session)
        result["admin"] = {"total": 1, "inserted": 0, "updated": 0, "skipped": 1}
    return result


def sync_all(targets: list[str] | None = None, force: bool = False) -> dict:
    """执行同步（管理端调用，force=True 时忽略签名强制重灌）。"""
    targets = [t for t in (targets or list(TARGETS)) if t in TARGETS]
    started = time.time()
    stats: dict = {}
    with session_scope() as session:
        for target in targets:
            sig_key = f"seed_sig:{target}"
            if target == "authoritative":
                from services.authoritative import DIR_SEEDS as _DIRS
                from services.authoritative import SEEDS as _AUTH_SEEDS
                from services.authoritative import SHARED_SEEDS as _SHARED

                # B1：seed 分散在 data/ 与 shared/，目录型用聚合签名；
                # 用权威源模块自己的常量拼路径，避免拼出不存在的 shared/ 路径。
                _paths = []
                for _ns, _f in _AUTH_SEEDS.items():
                    if _ns in _DIRS:
                        continue  # 目录型单独用 _dir_signature
                    _base = SHARED_DIR if _ns in _SHARED else DATA_DIR
                    _paths.append(os.path.join(_base, os.path.basename(_f)))
                sig = _signature(*_paths)
                for _ns in _DIRS:
                    sig += "|" + _dir_signature(os.path.join(DATA_DIR, _AUTH_SEEDS[_ns]))
            elif target == "universities":
                sig = _signature(
                    os.path.join(DATA_DIR, "universities_national.json"),
                    os.path.join(DATA_DIR, "universities.json"),
                )
            elif target == "admission":
                sig = _signature(
                    os.path.join(DATA_DIR, "admission_real_baseline.json"),
                    os.path.join(DATA_DIR, "admission_official_2024.json"),
                )
            elif target == "content":
                sig = _signature(os.path.join(SHARED_DIR, "content.json"))
            elif target == "employment":
                sig = _signature(
                    os.path.join(DATA_DIR, "employment_paths.json"),
                    os.path.join(DATA_DIR, "employment_reports.json"),
                )
            elif target == "civil_service":
                sig = _signature(
                    os.path.join(DATA_DIR, "civil_service.json"),
                    os.path.join(DATA_DIR, "civil_service_official.json"),
                )
            elif target == "identity":
                sig = _signature(os.path.join(DATA_DIR, "unified_universities.json"))
            elif target == "major_catalog":
                sig = _signature(os.path.join(DATA_DIR, "major_catalog.json"))
            elif target == "military":
                sig = _signature(os.path.join(DATA_DIR, "military_registry.json"))
            elif target == "military_scores":
                sig = _signature(os.path.join(DATA_DIR, "military_scores.json"))
            elif target == "foundation_kv":
                sig = _signature(
                    os.path.join(DATA_DIR, "exam_authorities.json"),
                    os.path.join(DATA_DIR, "special_admission_types.json"),
                    os.path.join(DATA_DIR, "batch_taxonomy.json"),
                    os.path.join(DATA_DIR, "volunteer_limits.json"),
                    os.path.join(DATA_DIR, "volunteer_limits_official.json"),
                    os.path.join(DATA_DIR, "admission_control_lines_2022_2026.json"),
                    os.path.join(DATA_DIR, "university_websites.json"),
                    os.path.join(DATA_DIR, "province_admission_sources.json"),
                )
            elif target == "rank_segments":
                # 94 个文件的签名：用目录聚合 stamp（文件名+大小+mtime）
                sig = _dir_signature(os.path.join(DATA_DIR, "rank_tables"))
            elif target in ("questions", "content_source"):
                sig = _signature(os.path.join(SHARED_DIR, "content.json"))
            elif target == "school_graph":
                sig = _signature(os.path.join(SHARED_DIR, "school_graph.json"))
            elif target == "glossary":
                sig = _signature(os.path.join(SHARED_DIR, "domain_glossary.json"))
            else:
                sig = "-"
            if not force and _get_setting(session, sig_key) == sig:
                stats[target] = {
                    "total": 0,
                    "inserted": 0,
                    "updated": 0,
                    "skipped": 0,
                    "note": "签名未变化，已跳过",
                }
                continue
            partial = _run(session, [target])
            stats.update(partial)
            if target != "admin":
                _set_setting(session, sig_key, sig)
            stats.setdefault(target, {"total": 0, "inserted": 0, "updated": 0, "skipped": 0})
    stats["duration_ms"] = int((time.time() - started) * 1000)
    return stats


def ensure_seeded() -> dict:
    """启动时调用：仅在数据缺失或源文件变化时播种。"""
    try:
        return sync_all(force=False)
    except Exception as exc:  # 播种失败不应导致服务无法启动
        return {"error": f"{type(exc).__name__}: {exc}"}
