"""种子 core 域（G6 分层）。"""

from ._common import *  # noqa: F401,F403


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
            # 契约取值的规范拼写（别名表里 moe/static_official_moe 都归 official）
            "source": "static_official_moe",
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


def sync_control_lines_history(session) -> dict:
    """官方省控线历史年份落库（B3）：2022–2025 全部官方行，生效年份由 sync_admission 负责。

    历史缺口是实测出来的：``admission_baselines`` 此前只有生效年（2026）的 280 行，
    覆盖矩阵「31 省 × 5 年」只有 31/155 格 —— 而 ``admission_control_lines_2022_2026.json``
    里 2022–2025 四年的官方主表一直都在（31 省 × 2 科类），只是从没落库。

    纪律：
    - **只写 JSON 里有的**，不插值、不补空；
    - 生效年份（JSON 中最大年）跳过，避免覆盖 sync_admission 的官方 + 估算混合版本；
    - 省控线主表不含位次，``min_rank`` 留 0（表示「无位次数据」），不臆造排名；
    - 科类沿用 ``admission_real_baseline.json`` 的 ``tier_baseline`` 口径
      （合并批次省是「综合」，官方转录里是物理/历史双写，取其一即可）。
    """
    control_path = os.path.join(DATA_DIR, "admission_control_lines_2022_2026.json")
    if not os.path.isfile(control_path):
        return _empty_stat()
    control = _read_json(control_path)
    baseline = _read_json(os.path.join(DATA_DIR, "admission_real_baseline.json"))
    by_year = control.get("by_year", {})
    if not by_year:
        return _empty_stat()
    active_year = max(int(y) for y in by_year)  # 生效年（2026）交给 sync_admission
    sources = control.get("meta", {}).get("sources", {})
    tier_baseline = baseline.get("tier_baseline", {})

    existing = {
        (r.year, r.province, r.subject, r.tier): r
        for r in session.scalars(select(AdmissionBaseline)).all()
    }
    stat = _empty_stat()
    for year_text, node in by_year.items():
        year = int(year_text)
        if year >= active_year:
            continue
        batch_lines = (node or {}).get("batch_lines", {})
        url = sources.get(year_text, "")
        for province, subjects in tier_baseline.items():
            for subject, tiers in subjects.items():
                for tier in tiers:
                    ov = _official_ctrl_line(batch_lines, province, subject, tier)
                    if not ov:
                        continue
                    payload = {
                        "min_score": int(ov.get("score") or 0),
                        "min_rank": 0,  # 省控线主表无位次，不臆造
                        "data_source": "official",
                        "line": ov.get("line") or "",
                        "school": "",
                        "source_year": year,
                        "carried": False,
                        "source_url": url,
                    }
                    key = (year, province, subject, tier)
                    row = existing.get(key)
                    if row is None:
                        session.add(
                            AdmissionBaseline(
                                year=year, province=province, subject=subject, tier=tier, **payload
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
    session.flush()
    return stat


def register_version(session, dataset: str, year: int, status: str | None = None) -> dict:
    """为 (数据集, 年份) 建立/刷新版本记录，并回写行数、官方行、覆盖率与校验和。"""
    from ..models import DataVersion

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


__all__ = [
    "_official_ctrl_line",
    "_rows_checksum",
    "register_version",
    "sync_admission",
    "sync_control_lines_history",
    "sync_elite",
    "sync_universities",
]
