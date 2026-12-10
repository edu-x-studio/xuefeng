"""覆盖事实的唯一出口：数据库有行才算覆盖，磁盘只用于调试辅助。

板块清单来自 ``db.datasets`` 注册表（B0）：``rank_segments`` / ``school_lines`` /
``admission_baselines`` 参与「省 × 年」矩阵，其余板块只报行数与来源成色。
来源档位统一走 ``data_contract.split_tier``，不再维护第二张映射表。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import case, func, select

from db.database import session_scope
from db.datasets import SPECS, breakdown_keys, matrix_keys, spec
from db.models import AdmissionBaseline, RankSegment, SchoolLine
from services import data_contract as DC
from services.options import PROVINCES

# 兼容入口：DATASETS 仍是「参与矩阵」的板块；BREAKDOWN_DATASETS 是「有来源字段」的板块
DATASETS = matrix_keys()
BREAKDOWN_DATASETS = breakdown_keys()
DEFAULT_YEARS = (2022, 2023, 2024, 2025, 2026)
BREAKDOWN_TIERS = DC.DISPLAY_TIERS

_MODELS: dict[str, Any] = {
    "rank_segments": RankSegment,
    "school_lines": SchoolLine,
    "admission_baselines": AdmissionBaseline,
}


def source_breakdown(dataset: str) -> dict:
    """按 ``data_source`` 行数占比；固定档位全量返回（无数据即 0），不抛除零。"""
    if dataset not in BREAKDOWN_DATASETS:
        raise ValueError(f"unknown dataset: {dataset}")
    declared = spec(dataset)
    if declared.model is None or not declared.source_field:
        raise ValueError(f"dataset 未声明来源字段：{dataset}")
    field = getattr(declared.model, declared.source_field)
    with session_scope() as s:
        rows = s.execute(select(field, func.count()).group_by(field)).all()

    tiers = dict.fromkeys(BREAKDOWN_TIERS, 0)
    raw: dict[str, int] = {}
    unknown_values: dict[str, int] = {}
    for value, count in rows:
        key = str(value or "").strip().lower()
        raw[key] = raw.get(key, 0) + int(count)
        tier = DC.split_tier(key)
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
        "source_field": declared.source_field,
    }


def years() -> list[int]:
    """矩阵年份：库中真实年份 + 已知采集窗口，空库也保留 2026 的零覆盖事实。"""
    found: set[int] = set(DEFAULT_YEARS)
    with session_scope() as s:
        for model in (RankSegment, SchoolLine, AdmissionBaseline):
            found.update(int(row[0]) for row in s.execute(select(model.year).distinct()))
    return sorted(found, reverse=True)


def _official_sum(model, field_name: str = "data_source") -> Any:
    """事实层行数（official + 合规官方转录），取值白名单同样来自契约。"""
    field = getattr(model, field_name)
    return func.coalesce(func.sum(case((field.in_(DC.official_values()), 1), else_=0)), 0)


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


def _row_summary(dataset: str) -> dict:
    """非矩阵板块的统计口径：总行数 + 事实层行数（有来源字段才算）。"""
    declared = spec(dataset)
    model = declared.model
    if model is None:
        return {"mode": "none", "rows": 0, "official_rows": 0, "official_pct": 0.0}
    with session_scope() as s:
        stmt = select(func.count()).select_from(model)
        if declared.source_field:
            stmt = stmt.add_columns(_official_sum(model, declared.source_field))
            total, official = s.execute(stmt).one()
            official = int(official or 0)
        else:
            total = s.scalar(stmt) or 0
            official = 0
    total = int(total)
    return {
        "mode": "rows",
        "rows": total,
        "official_rows": official,
        "official_pct": round(official / total * 100, 1) if total else 0.0,
    }


def overview() -> dict[str, dict]:
    """轻量板块概览：label / domain / mode / 口径语义 + 行数与官方占比。

    ``/api/data-lineage`` 是按「省份 + 科类」的溯视图，用不到 155 格矩阵；
    但前端抽屉要展示「各板块规模」，所以给一份 12 板块的紧凑统计。
    只做整表计数（每个板块一次聚合），不构建矩阵——否则每次开抽屉要跑 465 格。
    """
    out: dict[str, dict] = {}
    for declared in SPECS:
        rows = _row_summary(declared.key)
        mode = "slots" if declared.coverage == "slots" and declared.model is not None else "rows"
        if declared.model is None:
            mode = "none"
        out[declared.key] = {
            "label": declared.label,
            "domain": declared.domain,
            "mode": mode,
            "year_semantics": declared.year_semantics,
            "summary": {**rows, "mode": mode, "label": declared.label},
        }
    return out


def summary() -> dict:
    out: dict[str, dict] = {}
    for declared in SPECS:
        dataset = declared.key
        if declared.coverage == "slots":
            cells = matrix(dataset)
            slots = len(cells)
            covered = sum(1 for cell in cells if cell["status"] == "covered")
            out[dataset] = {
                "mode": "slots",
                "label": declared.label,
                "slots": slots,
                "covered": covered,
                "missing": slots - covered,
                "pct": round(covered / slots * 100, 1) if slots else 0.0,
                "rows": sum(cell["rows"] for cell in cells),
                "official_rows": sum(cell["official_rows"] for cell in cells),
            }
        else:
            out[dataset] = {"label": declared.label, **_row_summary(dataset)}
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
