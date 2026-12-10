"""覆盖事实的唯一出口：数据库有行才算覆盖，磁盘只用于调试辅助。

三个板块共用一套单元格 schema，聚合全部在 SQL 完成，不把整表读进内存：
``rank_segments`` / ``school_lines`` / ``admission_baselines``。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import case, func, select

from db.database import session_scope
from db.models import AdmissionBaseline, RankSegment, SchoolLine
from services.options import PROVINCES

DATASETS = ("rank_segments", "school_lines", "admission_baselines")
DEFAULT_YEARS = (2022, 2023, 2024, 2025, 2026)
BREAKDOWN_TIERS = ("official", "estimated_real", "third_party_transcribed", "estimated", "unknown")

_MODELS: dict[str, Any] = {
    "rank_segments": RankSegment,
    "school_lines": SchoolLine,
    "admission_baselines": AdmissionBaseline,
}

# 四档 + unknown：只登记已知取值，未登记值必须落到 unknown 暴露写入绕过契约。
_SOURCE_TIER = {
    "official": "official",
    "official_table": "official",
    "official_overlay": "official",
    "official_transcribed": "official",
    "transcribed_official": "official",
    "estimated_real": "estimated_real",
    "real": "estimated_real",
    "third_party_transcribed": "third_party_transcribed",
    "third_party_text": "third_party_transcribed",
    "third_party": "third_party_transcribed",
    "third_party_snapshot": "third_party_transcribed",
    "estimated": "estimated",
    "estimate": "estimated",
    "derived": "estimated",
    "db": "estimated",
    "school_line": "estimated",
}


def source_breakdown(dataset: str) -> dict:
    """按 ``data_source`` 行数占比；固定四档 + unknown，空表返回 0 不抛除零。"""
    if dataset not in DATASETS:
        raise ValueError(f"unknown dataset: {dataset}")
    model = _MODELS[dataset]
    with session_scope() as s:
        rows = s.execute(select(model.data_source, func.count()).group_by(model.data_source)).all()

    tiers = dict.fromkeys(BREAKDOWN_TIERS, 0)
    raw: dict[str, int] = {}
    unknown_values: dict[str, int] = {}
    for value, count in rows:
        key = str(value or "").strip().lower()
        raw[key] = raw.get(key, 0) + int(count)
        tier = _SOURCE_TIER.get(key, "unknown")
        tiers[tier] += int(count)
        if tier == "unknown":
            unknown_values[key] = unknown_values.get(key, 0) + int(count)
    total = sum(tiers.values())
    return {
        "dataset": dataset,
        "total": total,
        "tiers": tiers,
        "pct": {
            tier: round(count / total * 100, 1) if total else 0.0 for tier, count in tiers.items()
        },
        "raw": raw,
        "unknown_values": unknown_values,
    }


def years() -> list[int]:
    """矩阵年份：库中真实年份 + 已知采集窗口，空库也保留 2026 的零覆盖事实。"""
    found: set[int] = set(DEFAULT_YEARS)
    with session_scope() as s:
        for model in (RankSegment, SchoolLine, AdmissionBaseline):
            found.update(int(row[0]) for row in s.execute(select(model.year).distinct()))
    return sorted(found, reverse=True)


def _official_sum(model) -> Any:
    return func.coalesce(func.sum(case((model.data_source == "official", 1), else_=0)), 0)


def _first_source(model) -> Any:
    return func.min(case((model.source_url != "", model.source_url), else_=None))


def _rank_detail() -> dict[tuple[int, str], dict]:
    out: dict[tuple[int, str], dict] = {}
    stmt = select(
        RankSegment.year,
        RankSegment.province,
        RankSegment.subject,
        func.count(),
        _official_sum(RankSegment),
        _first_source(RankSegment),
    ).group_by(RankSegment.year, RankSegment.province, RankSegment.subject)
    with session_scope() as s:
        rows = s.execute(stmt).all()
    for year, province, subject, count, official, source_url in rows:
        node = out.setdefault(
            (int(year), province),
            {"rows": 0, "schools": 0, "subjects": {}, "official_rows": 0, "source_url": ""},
        )
        subject = subject or "unknown"
        node["rows"] += int(count)
        node["subjects"][subject] = node["subjects"].get(subject, 0) + int(count)
        node["official_rows"] += int(official or 0)
        node["source_url"] = node["source_url"] or source_url or ""
    return out


def rank_coverage() -> dict[tuple[int, str], int]:
    """``{(year, province): rows}``，只认 rank_segments。"""
    return {key: value["rows"] for key, value in _rank_detail().items()}


def school_line_coverage() -> dict[tuple[int, str], dict]:
    out: dict[tuple[int, str], dict] = {}
    subject_stmt = select(
        SchoolLine.year,
        SchoolLine.province,
        SchoolLine.subject,
        func.count(),
        _official_sum(SchoolLine),
        _first_source(SchoolLine),
    ).group_by(SchoolLine.year, SchoolLine.province, SchoolLine.subject)
    school_stmt = select(
        SchoolLine.year, SchoolLine.province, func.count(func.distinct(SchoolLine.university))
    ).group_by(SchoolLine.year, SchoolLine.province)
    with session_scope() as s:
        subject_rows = s.execute(subject_stmt).all()
        school_rows = s.execute(school_stmt).all()
    schools = {(int(y), p): int(n) for y, p, n in school_rows}
    for year, province, subject, count, official, source_url in subject_rows:
        key = (int(year), province)
        node = out.setdefault(
            key,
            {
                "rows": 0,
                "schools": schools.get(key, 0),
                "subjects": {},
                "official_rows": 0,
                "source_url": "",
            },
        )
        subject = subject or "unknown"
        node["rows"] += int(count)
        node["subjects"][subject] = node["subjects"].get(subject, 0) + int(count)
        node["official_rows"] += int(official or 0)
        node["source_url"] = node["source_url"] or source_url or ""
    return out


def baseline_coverage() -> dict[tuple[int, str, str, str], dict]:
    """``{(year, province, subject, tier): detail}``，tier 是基线表的批次字段。"""
    stmt = select(
        AdmissionBaseline.year,
        AdmissionBaseline.province,
        AdmissionBaseline.subject,
        AdmissionBaseline.tier,
        func.count(),
        _official_sum(AdmissionBaseline),
        _first_source(AdmissionBaseline),
    ).group_by(
        AdmissionBaseline.year,
        AdmissionBaseline.province,
        AdmissionBaseline.subject,
        AdmissionBaseline.tier,
    )
    out: dict[tuple[int, str, str, str], dict] = {}
    with session_scope() as s:
        rows = s.execute(stmt).all()
    for year, province, subject, tier, count, official, source_url in rows:
        out[(int(year), province, subject or "unknown", tier or "unknown")] = {
            "rows": int(count),
            "official_rows": int(official or 0),
            "source_url": source_url or "",
        }
    return out


def adapter_facts(province: str) -> dict:
    """适配器注册事实，不读磁盘覆盖文件。"""
    from rank_sync import BLOCKED, REGISTRY, _known_years

    mod = REGISTRY.get(province)
    if mod is not None:
        return {
            "status": "ready",
            "known_gaps": getattr(mod, "KNOWN_GAPS", {}) or {},
            "years": sorted(_known_years(mod)),
        }
    if province in BLOCKED:
        return {"status": "blocked", "known_gaps": {}, "years": []}
    return {"status": "planned", "known_gaps": {}, "years": []}


def gap_reason(dataset: str, province: str, year: int) -> str:
    if dataset == "rank_segments":
        if province == "西藏":
            return "official_not_published"
        entry = adapter_facts(province)
        known = (entry.get("known_gaps") or {}).get(str(year)) or (
            entry.get("known_gaps") or {}
        ).get(year)
        if known:
            text = str(known)
            if "图片" in text or "OCR" in text or "JPG" in text:
                return "image_only_no_ocr"
            if "HTTPS" in text or "沙箱" in text or "不通" in text:
                return "site_unreachable"
            return "third_party_unavailable"
        if entry.get("status") == "blocked":
            return "blocked"
    return "source_not_published"


def gap_source(dataset: str, province: str, year: int) -> dict:
    """缺口格的可点来源；只使用适配器/考试院注册事实，不触发抓取。"""
    if dataset != "rank_segments":
        return {"source_url": "", "source_is_official": None}
    try:
        from rank_sync import REGISTRY
        from services import exam_authorities as EA
        from services.source_archive import _links_for_year

        mod = REGISTRY.get(province)
        if mod:
            notice, attachment = _links_for_year(mod, year)
            raw = notice or attachment or getattr(mod, "SITE", "")
            resolved = EA.resolving(province, raw)
            out = {
                "source_url": resolved["source_url"],
                "source_is_official": resolved["is_official"],
            }
            if resolved.get("mirror_url"):
                out["source_mirror_url"] = resolved["mirror_url"]
            return out
        official = EA.official_url(province)
        if official:
            return {"source_url": official, "source_is_official": EA.is_official(official)}
    except Exception:
        pass
    return {"source_url": "", "source_is_official": None}


def _detail_for(dataset: str) -> dict[tuple, dict]:
    if dataset == "rank_segments":
        return _rank_detail()
    if dataset == "school_lines":
        return school_line_coverage()
    if dataset == "admission_baselines":
        detailed = baseline_coverage()
        merged: dict[tuple[int, str], dict] = {}
        for (year, province, subject, tier), value in detailed.items():
            node = merged.setdefault(
                (year, province),
                {
                    "rows": 0,
                    "schools": 0,
                    "subjects": {},
                    "batches": {},
                    "official_rows": 0,
                    "source_url": "",
                },
            )
            node["rows"] += value["rows"]
            node["subjects"][subject] = node["subjects"].get(subject, 0) + value["rows"]
            node["batches"][tier] = node["batches"].get(tier, 0) + value["rows"]
            node["official_rows"] += value["official_rows"]
            node["source_url"] = node["source_url"] or value["source_url"]
        return merged
    raise ValueError(f"unknown dataset: {dataset}")


def matrix(dataset: str) -> list[dict]:
    """统一单元格 schema；缺口格也占位，绝不漏年或漏省。"""
    if dataset not in DATASETS:
        raise ValueError(f"unknown dataset: {dataset}")
    detail = _detail_for(dataset)
    cells: list[dict] = []
    for year in years():
        for province in PROVINCES:
            value = detail.get((year, province), {})
            rows = int(value.get("rows") or 0)
            official_rows = int(value.get("official_rows") or 0)
            covered = rows > 0
            source = gap_source(dataset, province, year) if not covered else {}
            source_url = value.get("source_url") or source.get("source_url", "")
            source_is_official = source.get("source_is_official")
            if covered:
                source_is_official = (
                    True if official_rows == rows else False if official_rows == 0 else None
                )
            cells.append(
                {
                    "dataset": dataset,
                    "year": year,
                    "province": province,
                    "rows": rows,
                    "schools": int(value.get("schools") or 0),
                    "subjects": value.get("subjects") or {},
                    "batches": value.get("batches") or {},
                    "official_rows": official_rows,
                    "official_pct": round(official_rows / rows * 100, 1) if rows else 0.0,
                    "status": "covered" if covered else "missing",
                    "gap_reason": "" if covered else gap_reason(dataset, province, year),
                    "source_url": source_url,
                    "source_is_official": source_is_official,
                }
            )
    return cells


def summary() -> dict:
    out: dict[str, dict] = {}
    for dataset in DATASETS:
        cells = matrix(dataset)
        slots = len(cells)
        covered = sum(1 for cell in cells if cell["status"] == "covered")
        out[dataset] = {
            "slots": slots,
            "covered": covered,
            "missing": slots - covered,
            "pct": round(covered / slots * 100, 1) if slots else 0.0,
            "rows": sum(cell["rows"] for cell in cells),
            "official_rows": sum(cell["official_rows"] for cell in cells),
        }
    return out


def debug() -> dict:
    """管理端专用：公开覆盖事实 + 磁盘采集辅助，不能反向提升覆盖状态。"""
    from rank_sync import ALL_PROVINCES, _covered

    disk = [
        {"province": province, "year": year, "rows": value.get("rows", 0)}
        for province in ALL_PROVINCES
        for year, value in sorted(_covered(province).items())
    ]
    return {"ok": True, "datasets": summary(), "collected_on_disk": {"rank_segments": disk}}
