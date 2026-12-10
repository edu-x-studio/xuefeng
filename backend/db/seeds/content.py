"""种子 content 域（G6 分层）。"""

from ._common import *  # noqa: F401,F403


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
        cat_payload = _cat_payload(it["name"])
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
            # B4：有教育部目录代码的算官方口径，未映射的（扩量观点条目）是估算
            "data_source": "official" if cat_payload["code"] else "estimated",
            **cat_payload,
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
            "data_source": "official" if codes else "estimated",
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


def sync_volunteer_limits(session) -> dict:
    """志愿数上限落表（B5）：volunteer_limits.json → volunteer_limits 表。

    这些数字是「每个批次能填几个志愿」的政策事实，此前只存在于 JSON，
    库里没有表，导致它既不进覆盖、也不进版本、更无法被管理端编辑。
    来源是各省招生规定汇总（第三方整理，source_url 指向汇总页而非考试院原文），
    因此 ``data_source`` 一律 ``third_party_transcribed``，永不标官方。
    """
    stat = _empty_stat()
    path = os.path.join(DATA_DIR, "volunteer_limits.json")
    if not os.path.isfile(path):
        return stat
    doc = _read_json(path)
    meta = doc.get("meta", {})
    year = int(meta.get("reference_year") or 0)
    url = meta.get("source_url") or ""
    note = meta.get("note") or ""
    existing = {(r.year, r.province): r for r in session.scalars(select(VolunteerLimit)).all()}
    for province, item in (doc.get("provinces") or {}).items():
        payload = {
            "mode": item.get("mode") or "",
            "undergrad": int(item.get("undergrad") or 0),
            "junior": int(item.get("junior") or 0),
            "data_source": "third_party_transcribed",
            "source_url": url,
            "note": note,
        }
        key = (year, province)
        row = existing.get(key)
        if row is None:
            session.add(VolunteerLimit(year=year, province=province, **payload))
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
    session.flush()
    return stat


__all__ = [
    "sync_content",
    "sync_content_source",
    "sync_glossary",
    "sync_major_catalog",
    "sync_questions",
    "sync_school_graph",
    "sync_volunteer_limits",
]
