"""数据溯源聚合（A2）：把管理端已有的治理台账聚合成用户侧可看懂的一页。

不重造轮子——全部复用现成字段：
  · content.DATA_DATE                  仓库数据版本日期（非用户点同步的时间）
  · admission.data_source/official_coverage  当前生效数据源 + 官方省控线覆盖省份
  · school_lines.source_counts/official_registry  行来源分布 + 官方文件溯源台账
  · data_quality.health_report()       一键体检结论摘要

诚实边界（写进返回，前端照此展示）：
  · estimated_real 永不标官方；官方行必须带可点 source_url；
  · 某省无官方投档表时明确提示「暂未导入官方投档表」，并标注可用「立即同步」补的是
    公开整理/估算种子，不是官方源（同步只提可用性，不提权威等级）。
"""

from __future__ import annotations

from typing import Any

from db.datasets import SPECS
from services import admission as A
from services import content as C
from services import control_lines as CL
from services import coverage as COV
from services import data_contract as DC
from services import data_quality as DQ
from services import freshness as FR
from services import school_lines as SL
from services.options import PROVINCES as _ALL_PROVINCES


def _health_summary() -> dict:
    """体检结论摘要（body 只取要点，samples 不外发，避免把全库明细丢给客户端）。"""
    try:
        h = DQ.health_report()
    except Exception:
        return {"available": False}
    cc = h.get("cross_check", {})
    cl = h.get("control_line_violations", {})
    return {
        "available": True,
        "generated_at": h.get("generated_at"),
        "school_line_total": h.get("school_lines", {}).get("total", 0),
        "cross_check": {
            "checked": cc.get("checked", 0),
            "warnings": cc.get("warnings", 0),
            "threshold_pct": cc.get("threshold_pct", 0),
        },
        "control_line_violations": cl.get("count", 0),
        "year_over_year_anomalies": h.get("year_over_year_anomalies", {}).get("count", 0),
        "seed": {"ok": bool(h.get("seed", {}).get("ok")), "rows": h.get("seed", {}).get("rows", 0)},
    }


def lineage(province: str = "", subject: str = "", year: int | None = None) -> dict:
    """返回某口径下的数据溯源明细：来源分布 / 官方覆盖 / 溯源台账 / 体检摘要。"""
    try:
        sc = SL.source_counts()
    except Exception:
        sc = {}
    try:
        reg = SL.official_registry()
    except Exception:
        reg = {}
    try:
        official_provinces = A.official_coverage()
    except Exception:
        official_provinces = []

    prov = (province or "").strip()
    breakdowns = {name: COV.source_breakdown(name) for name in COV.BREAKDOWN_DATASETS}
    by_source = sc.get("by_source", {}) or {}
    has_official = bool(sc.get("official", 0))
    grade = sc.get("grade", "estimated_real")

    # 按省下钻：该省是否在「官方省控线覆盖」与「官方文件溯源台账」内
    province_official_control = prov in official_provinces if prov else None
    reg_provinces = reg.get("provinces", []) or []
    province_official_file = prov in reg_provinces if prov else None

    # 文件级溯源：省过滤时只留本省（或无省的全省通用文件）
    files = reg.get("files", []) or []
    if prov:
        files = [f for f in files if not f.get("province") or f.get("province") == prov]
    links = [
        {
            "file": f.get("file"),
            "province": f.get("province", ""),
            "year": f.get("year"),
            "source_url": f.get("source_url", ""),
            "source_org": f.get("source_org", ""),
            "rows": f.get("rows", 0),
            "imported_at": f.get("imported_at", ""),
        }
        for f in files
        if f.get("source_url")
    ]

    return {
        "ok": True,
        "province": prov,
        "subject": (subject or "").strip(),
        "year": year,
        # P0：全端可信度口径单一真源（五档 tier + 判定规则），前端 theme.ts 与之逐字对齐
        "contract": DC.contract(),
        "breakdowns": breakdowns,
        "data_date": C.DATA_DATE,  # 仓库数据版本日期，不是用户点同步的时间
        # G3e：时效统一语义——DATA_DATE 是仓库版本日，数据实际时效见 freshness
        "data_date_semantics": "仓库数据版本日期（非数据实际观测日）",
        "freshness": FR.coverage(),
        "admission_data_source": A.data_source(),
        "school_lines": {
            "total": sc.get("total", 0),
            "official": sc.get("official", 0),
            "estimated_real": sc.get("estimated_real", 0),
            "by_source": by_source,
            "breakdown": breakdowns["school_lines"],
            "grade": grade,
            "has_official": has_official,
            "official_coverage": sc.get("official_coverage", {}),
            "province_count": sc.get("province_count", 0),
        },
        "official_provinces": official_provinces,  # 官方省控线覆盖的 31 省
        "province_scope": {
            "official_control_line": province_official_control,
            "official_school_line_file": province_official_file,
            "missing_official_hint": (
                "该省暂未导入考试院官方投档表；「立即同步」补的是公开整理/估算数据，非官方源。"
                if prov and not province_official_file
                else ""
            ),
        },
        "sources": {
            "files": len(files),
            "rows": sum(int(f.get("rows") or 0) for f in files),
            "provinces": reg_provinces,
            "links": links,
        },
        "health": _health_summary(),
        # B0：抽屉「各板块规模」读这里。up 到 2026-12-10 只有 coverage() 带 datasets，
        # 而抽屉调的是按省溯源的本接口 → 真实模式下该区块空白（演示数据把它盖住了）。
        "datasets": COV.overview(),
        "caveat": (
            "官方发布（可点开原始来源）与真实抓取/公开整理必须分档；"
            "estimated_real 永不标官方。同步只提升数据可用性，不提升权威等级。"
        ),
    }


# ---------------------------------------------------------------------------
# 覆盖矩阵（B2）：按年 × 省展示一分一段表 / 省控线覆盖，缺口原因诚实分类。
# ---------------------------------------------------------------------------


def coverage() -> dict:
    """数据覆盖矩阵：逐年 × 逐省的覆盖状态 + 缺口原因分类。

    只读，一分一段覆盖以数据库为唯一真源（services.coverage），省控线复用
    control_lines.available_years；不触发任何抓取。所有缺口都给出诚实原因，
    绝不显示为「同步即可得」。
    """
    rank_rows = COV.rank_coverage()

    try:
        cl = CL.available_years()
        cl_by_year = {int(y): set(b.get("provinces", [])) for y, b in cl.get("by_year", {}).items()}
    except Exception:
        cl_by_year = {}

    years = sorted(set(COV.years()) | set(cl_by_year.keys()), reverse=True)
    matrix = []
    for year in years:
        row: dict[str, Any] = {"year": year, "provinces": {}}
        for prov in _ALL_PROVINCES:
            rank_cov = rank_rows.get((year, prov), 0) > 0
            cl_cov = prov in cl_by_year.get(year, set())
            cell: dict[str, Any] = {
                "rank_table": rank_cov,
                "control_line": cl_cov,
            }
            if not rank_cov:
                cell["rank_gap_reason"] = COV.gap_reason("rank_segments", prov, year)
                # 缺口格也带可点开的考试院链接，人工可直接进去操作（缺口不是死路）
                cell.update(COV.gap_source("rank_segments", prov, year))
            row["provinces"][prov] = cell
        matrix.append(row)

    # 汇总统计（供关于页一句话概览）
    rank_total = sum(1 for r in matrix for c in r["provinces"].values() if c["rank_table"])
    cl_total = sum(1 for r in matrix for c in r["provinces"].values() if c["control_line"])
    slots = len(matrix) * len(_ALL_PROVINCES)
    dataset_summary = COV.summary()
    dataset_years = COV.years()
    # B0：板块清单来自注册表，矩阵只对 slots 板块有意义，其余板块给行数与来源成色
    datasets: dict[str, Any] = {}
    for declared in SPECS:
        item: dict[str, Any] = {
            "label": declared.label,
            "domain": declared.domain,
            "mode": dataset_summary[declared.key].get("mode", "rows"),
            "year_field": declared.year_field,
            "year_semantics": declared.year_semantics,
            "summary": dataset_summary[declared.key],
        }
        if declared.coverage == "slots":
            item["years"] = dataset_years
            item["provinces"] = _ALL_PROVINCES
            item["matrix"] = COV.matrix(declared.key)
        datasets[declared.key] = item
    return {
        "ok": True,
        "data_date": C.DATA_DATE,
        "data_date_semantics": "仓库数据版本日期（非数据实际观测日）",
        "freshness": FR.coverage(),
        "years": years,
        "provinces": _ALL_PROVINCES,
        "matrix": matrix,
        "datasets": datasets,
        "deprecated": ["matrix"],
        "summary": {
            "slots": slots,
            "rank_table_covered": rank_total,
            "rank_table_pct": round(rank_total / slots * 100, 1) if slots else 0,
            "control_line_covered": cl_total,
            "control_line_pct": round(cl_total / slots * 100, 1) if slots else 0,
        },
        "gap_reason_labels": {
            "official_not_published": "官方不发布该数据",
            "image_only_no_ocr": "官方仅图片版、不做 OCR",
            "site_unreachable": "源站不可达",
            "blocked": "已探明硬阻碍",
            "third_party_unavailable": "无可用第三方转录",
            "source_not_published": "源站当年未发布/尚未采集",
        },
        "caveat": "缺口均如实标注原因；一分一段表覆盖不代表官方投档线覆盖，两者独立分档。",
    }
