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
from datetime import datetime, timezone

from sqlalchemy import select

from .database import session_scope
from .models import (AdminUser, AdmissionBaseline, CivilServiceStat,
                     EliteUniversity, EmploymentPath, EmploymentReport, Major,
                     Resource, Setting, University)

DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data"))
SHARED_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "shared"))
TARGETS = ("universities", "admission", "content", "employment", "civil_service", "admin")

DEFAULT_ADMIN_USER = os.environ.get("XUEFENG_ADMIN_USER", "admin")
DEFAULT_ADMIN_PASSWORD = os.environ.get("XUEFENG_ADMIN_PASSWORD", "xuefeng@2026")


# ---------------------------------------------------------------- 工具函数

def _read_json(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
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
    version_year = int(year or base_year or datetime.now(timezone.utc).year)
    # 选官方省控线年份：优先 version_year，否则取 JSON 中最大可用年并标 carried
    by_year = control.get("by_year", {})
    _avail = sorted(int(y) for y in by_year)
    _pick = str(version_year) if str(version_year) in by_year else (str(_avail[-1]) if _avail else None)
    off_year = int(_pick) if _pick else 0
    carried_year = bool(off_year and off_year < version_year)
    batch_lines = (by_year.get(_pick, {}).get("batch_lines", {}) if _pick else {})
    ctrl_sources = control.get("meta", {}).get("sources", {})
    ctrl_url = ctrl_sources.get(str(off_year), "")            # 当年阳光高考总表 URL，31 省共用
    school_lines = legacy.get("school_tier_lines", {})         # 985/211 校线（旧文件，带位次）
    legacy_year = int(legacy.get("meta", {}).get("year") or 0)
    legacy_sources = legacy.get("meta", {}).get("sources", {})  # 旧文件：省→URL

    existing = {(r.year, r.province, r.subject, r.tier): r
                for r in session.scalars(select(AdmissionBaseline)).all()}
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
                sv = school_lines.get(province, {}).get(subject, {}).get(tier) if tier in ("985", "211") else None
                if ov:
                    payload.update({
                        "min_score": int(ov.get("score") or 0),
                        # 省控线主表不含位次：保留 estimated 基线算出的 min_rank（来自一分一段表），
                        # 避免把生效年份的官方行 min_rank 置 0 拉垮冲稳保实时排名。
                        "data_source": "official",
                        "line": ov.get("line") or "",
                        "source_year": off_year or base_year or version_year,
                        "carried": carried_year,
                        "source_url": ctrl_url,
                    })
                elif sv:
                    payload.update({
                        "min_score": int(sv.get("score") or 0),
                        "min_rank": int(sv.get("rank") or 0),
                        "data_source": "official",
                        "line": sv.get("line") or "",
                        "school": sv.get("school") or "",
                        "source_year": legacy_year or base_year or version_year,
                        "carried": bool(legacy_year and legacy_year < version_year),
                        "source_url": legacy_sources.get(province, ""),
                    })
                row = existing.get(key)
                if row is None:
                    session.add(AdmissionBaseline(province=province, subject=subject, tier=tier, **payload))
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
    _set_setting(session, "admission_meta", json.dumps(baseline.get("meta", {}), ensure_ascii=False))
    _set_setting(session, "official_meta", json.dumps(control.get("meta", {}), ensure_ascii=False))
    _set_setting(session, "official_coverage", json.dumps(control.get("meta", {}).get("coverage", []), ensure_ascii=False))
    session.flush()

    stat["year"] = version_year
    stat.update(register_version(session, "admission", version_year))
    return stat


def register_version(session, dataset: str, year: int, status: str | None = None) -> dict:
    """为 (数据集, 年份) 建立/刷新版本记录，并回写行数、官方行、覆盖率与校验和。"""
    from .models import DataVersion

    rows = [r for r in session.scalars(select(AdmissionBaseline)).all() if r.year == int(year)]
    version = session.scalar(select(DataVersion).where(DataVersion.dataset == dataset,
                                                       DataVersion.year == int(year)))
    official_rows = sum(1 for r in rows if r.data_source == "official")
    carried_rows = sum(1 for r in rows if r.carried)
    provinces = sorted({r.province for r in rows})
    checksum = _rows_checksum(rows)
    created = version is None
    if version is None:
        version = DataVersion(dataset=dataset, year=int(year), created_at=datetime.now(timezone.utc))
        session.add(version)
    version.row_count = len(rows)
    version.official_rows = official_rows
    version.carried_rows = carried_rows
    version.coverage = json.dumps(provinces, ensure_ascii=False)
    version.checksum = checksum
    version.updated_at = datetime.now(timezone.utc)
    if created:
        version.status = status or "published"
        version.published_at = datetime.now(timezone.utc)
    elif status:
        version.status = status
    session.flush()
    if version.status == "published":
        # 同一事务内写入，避免嵌套会话导致 SQLite 写锁
        _set_setting(session, f"data_active_year:{dataset}", str(int(year)))
    return {"version": {"dataset": dataset, "year": int(year), "status": version.status,
                        "rows": len(rows), "official_rows": official_rows,
                        "carried_rows": carried_rows, "checksum": checksum[:12]}}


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
    for it in majors:
        payload = {
            "cat": it.get("cat") or "",
            "view": it.get("view") or "recommend",
            "reason": it.get("reason") or "",
            "bias": it.get("bias") or "",
            "tags": json.dumps(it.get("tags") or [], ensure_ascii=False),
            "verify": it.get("verify") or "",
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

    _set_setting(session, "content_meta", json.dumps({
        "APP_VERSION": data.get("APP_VERSION", ""),
        "DATA_DATE": data.get("DATA_DATE", ""),
        "NOTE": data.get("NOTE", ""),
    }, ensure_ascii=False))
    session.flush()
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

    existing = {(e.university, e.major, e.family): e
                for e in session.scalars(select(EmploymentReport)).all()}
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
                "sha256": (rep.get("sha256") or "")[:64],          # U6 原件留档
                "archive_path": (rep.get("archive_path") or "")[:512],
            }
            row = existing.get(key)
            if row is None:
                session.add(EmploymentReport(university=university, major=major,
                                             family=family, **payload))
                stat["inserted"] += 1
            else:
                changed = any(getattr(row, k) != v for k, v in payload.items())
                if changed:
                    for k, v in payload.items():
                        setattr(row, k, v)
                    stat["updated"] += 1
                else:
                    stat["skipped"] += 1
    _set_setting(session, "employment_reports_meta",
                 json.dumps(data.get("meta", {}), ensure_ascii=False))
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
        rows_to_seed.append({
            "exam": exam, "year": year, "scope": "summary",
            "key": "ALL", "positions": int(s.get("positions") or 0),
            "recruits": int(s.get("recruits") or 0), "applicants": int(s.get("applicants") or 0),
            "ratio": int(s.get("ratio") or 0), "ease": "",
            "data_source": "official",  # 官方源强制 official，不采信文件里的旧值
            "source_year": int(s.get("source_year") or year),
            "source_url": s.get("source_url") or "", "note": s.get("note") or "",
        })
    # ---- 2) 官方 by_major（职位表聚合产物，若工具已落库则优先）----
    for m in official.get("by_major", []):
        rows_to_seed.append({
            "exam": m.get("exam") or "国考", "year": int(m.get("year") or 0), "scope": "major",
            "key": m.get("major") or "", "positions": int(m.get("positions") or 0),
            "recruits": int(m.get("recruits") or 0), "applicants": 0,
            "ratio": 0, "ease": m.get("ease") or "",
            "data_source": "official",
            "source_year": int(m.get("source_year") or 0),
            "source_url": m.get("source_url") or "", "note": m.get("note") or "",
        })

    # ---- 3) 第三方 summaries 兜底：官方已覆盖的同键跳过；其余降级标注 ----
    for s in data.get("summaries", []):
        exam = s.get("exam") or "国考"
        year = int(s.get("year") or 0)
        if (exam, year, "summary", "ALL") in official_summary_keys:
            continue  # 官方数字优先，第三方同键不入库
        rows_to_seed.append({
            "exam": exam, "year": year, "scope": "summary",
            "key": "ALL", "positions": int(s.get("positions") or 0),
            "recruits": int(s.get("recruits") or 0), "applicants": int(s.get("applicants") or 0),
            "ratio": int(s.get("ratio") or 0), "ease": "",
            "data_source": "third_party_transcribed",  # P0 契约：第三方永不标官方
            "source_year": int(s.get("source_year") or 0),
            "source_url": s.get("source_url") or "", "note": s.get("note") or "",
        })
    # ---- 4) 第三方 by_major：官方不发布此类汇总，保留但明确降级 ----
    official_major_keys = {(m.get("exam") or "国考", int(m.get("year") or 0), m.get("major") or "")
                           for m in official.get("by_major", [])}
    for m in data.get("by_major", []):
        exam = m.get("exam") or "国考"
        year = int(m.get("year") or 0)
        major = m.get("major") or ""
        if (exam, year, major) in official_major_keys:
            continue  # 官方职位表聚合已覆盖该大类
        rows_to_seed.append({
            "exam": exam, "year": year, "scope": "major",
            "key": major, "positions": 0,
            "recruits": int(m.get("recruits") or 0), "applicants": 0,
            "ratio": 0, "ease": m.get("ease") or "",
            "data_source": "third_party_transcribed",  # P1：第三方二次统计降级
            "source_year": int(m.get("source_year") or 0),
            "source_url": m.get("source_url") or "", "note": m.get("note") or "",
        })
    for p in data.get("positions", []):
        rows_to_seed.append({
            "exam": p.get("exam") or "国考", "year": int(p.get("year") or 0), "scope": "position",
            "key": f"{p.get('dept','')}·{p.get('position','')}"[:64],
            "positions": 1, "recruits": int(p.get("recruits") or 0),
            "applicants": int(p.get("applicants") or 0), "ratio": 0, "ease": "",
            "data_source": "third_party_transcribed",
            "source_year": int(p.get("source_year") or 0),
            "source_url": p.get("source_url") or "", "note": p.get("note") or "",
        })

    existing = {(e.exam, e.year, e.scope, e.key): e
                for e in session.scalars(select(CivilServiceStat)).all()}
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
        session.add(AdminUser(username=DEFAULT_ADMIN_USER, password_hash=pwd_hash, salt=salt,
                              role="admin", must_change_password=True))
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
            if target == "universities":
                sig = _signature(os.path.join(DATA_DIR, "universities_national.json"),
                                 os.path.join(DATA_DIR, "universities.json"))
            elif target == "admission":
                sig = _signature(os.path.join(DATA_DIR, "admission_real_baseline.json"),
                                 os.path.join(DATA_DIR, "admission_official_2024.json"))
            elif target == "content":
                sig = _signature(os.path.join(SHARED_DIR, "content.json"))
            elif target == "employment":
                sig = _signature(os.path.join(DATA_DIR, "employment_paths.json"),
                                 os.path.join(DATA_DIR, "employment_reports.json"))
            elif target == "civil_service":
                sig = _signature(os.path.join(DATA_DIR, "civil_service.json"),
                                 os.path.join(DATA_DIR, "civil_service_official.json"))
            else:
                sig = "-"
            if not force and _get_setting(session, sig_key) == sig:
                stats[target] = {"total": 0, "inserted": 0, "updated": 0, "skipped": 0,
                                 "note": "签名未变化，已跳过"}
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
