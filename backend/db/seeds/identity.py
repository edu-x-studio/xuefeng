"""种子 identity 域（G6 分层）。"""

from ._common import *  # noqa: F401,F403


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
            # B1：来源档位。教育部名单是静态官方源；军校/公安/司法来自官方名录转录，
            # 同样算事实层（但永不因「看起来像官方」而升级——取值全部走契约别名表）。
            "data_source": (
                "static_official_moe" if _bool(u.get("in_national_list", True)) else "official"
            ),
            "source_year": 2024,  # 教育部名单截至 2024-06-20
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


__all__ = ["sync_foundation_kv", "sync_identity", "sync_military", "sync_military_scores"]
