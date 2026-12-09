"""种子 scores 域（G6 分层）。"""

from ._common import *  # noqa: F401,F403


def sync_rank_segments(session) -> dict:
    """L2：把 data/rank_tables/*.json 的官方一分一段落库到 rank_segments（幂等）。"""
    stat = _empty_stat()
    import glob as _glob

    from ..database import bulk_insert_rows as _bulk_insert
    from ..migrate import _default_year  # noqa: F401  保持口径一致

    existing = {
        (r.year, r.province, r.subject, r.score): r
        for r in session.scalars(select(RankSegment)).all()
    }
    pending: list[dict] = []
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
                    # 批量插入（2026-12-09）：逐条 session.add 在 PostgreSQL 上
                    # 101492 行要 45 秒，切库请求会被网关掐断；改成 executemany 后是秒级。
                    pending.append(
                        {
                            "year": year,
                            "province": province,
                            "subject": subject,
                            "score": score,
                            **payload,
                        }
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
        if pending:
            _bulk_insert(session, RankSegment, pending)
            pending.clear()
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


__all__ = [
    "_sync_employment_reports",
    "sync_civil_service",
    "sync_employment",
    "sync_rank_segments",
]
