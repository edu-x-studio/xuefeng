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

from services import content as C
from services import admission as A
from services import school_lines as SL
from services import data_quality as DQ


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
        {"file": f.get("file"), "province": f.get("province", ""), "year": f.get("year"),
         "source_url": f.get("source_url", ""), "source_org": f.get("source_org", ""),
         "rows": f.get("rows", 0), "imported_at": f.get("imported_at", "")}
        for f in files if f.get("source_url")
    ]

    return {
        "ok": True,
        "province": prov,
        "subject": (subject or "").strip(),
        "year": year,
        "data_date": C.DATA_DATE,            # 仓库数据版本日期，不是用户点同步的时间
        "admission_data_source": A.data_source(),
        "school_lines": {
            "total": sc.get("total", 0),
            "official": sc.get("official", 0),
            "estimated_real": sc.get("estimated_real", 0),
            "by_source": by_source,
            "grade": grade,
            "has_official": has_official,
            "official_coverage": sc.get("official_coverage", {}),
            "province_count": sc.get("province_count", 0),
        },
        "official_provinces": official_provinces,   # 官方省控线覆盖的 31 省
        "province_scope": {
            "official_control_line": province_official_control,
            "official_school_line_file": province_official_file,
            "missing_official_hint": (
                "该省暂未导入考试院官方投档表；「立即同步」补的是公开整理/估算数据，非官方源。"
                if prov and not province_official_file else ""
            ),
        },
        "sources": {
            "files": len(files),
            "rows": sum(int(f.get("rows") or 0) for f in files),
            "provinces": reg_provinces,
            "links": links,
        },
        "health": _health_summary(),
        "caveat": (
            "官方发布（可点开原始来源）与真实抓取/公开整理必须分档；"
            "estimated_real 永不标官方。同步只提升数据可用性，不提升权威等级。"
        ),
    }
