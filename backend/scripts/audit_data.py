"""数据完整度与时效性审计（只读，不改数据）。

用途：
  · 对项目核心数据集做一次「完整度 × 时效性」体检，输出结构化 JSON；
  · 供规划评审、CI 巡检、管理端「数据健康快照」复用同一口径。

设计原则：
  · 不重造轮子——全部复用 services 层现成的 coverage/source_counts/years/meta 接口；
  · 只读——不写库、不写文件；
  · 诚实标注——未覆盖/缺源/陈旧都如实计数，不做乐观填充。

用法：
  PYENV_VERSION=3.11.1 python scripts/audit_data.py            # 人类可读摘要
  PYENV_VERSION=3.11.1 python scripts/audit_data.py --json     # 完整 JSON
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# 数据目录基于脚本位置解析，不依赖运行时 cwd（测试从仓库根执行也能找到）
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")

import contextlib

from services import acquisition as AC
from services import content as C
from services import control_lines as CL
from services import data_quality as DQ
from services import data_versions as DV
from services import rank_tables as RT
from services import school_lines as SL

# 与项目其余模块（admin_todos 等）统一用北京时间口径，避免午夜边界
# 本地日期(date.today) 与 UTC 日期相差一天导致新鲜度计算与测试不一致。
TODAY = datetime.now(timezone(timedelta(hours=8))).date()


def _days_since(date_str: str) -> int | None:
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d").date()
        return (TODAY - d).days
    except Exception:
        return None


def section_dataset_version() -> dict:
    """时效性基线与数据版本台账。"""
    data_date = C.DATA_DATE
    versions = []
    try:
        for ds in ("admission", "school_lines", "rank_tables"):
            for v in DV.list_versions(ds):
                versions.append(
                    {
                        "dataset": ds,
                        "year": v.get("year"),
                        "status": v.get("status"),
                        "row_count": v.get("row_count", 0),
                        "official_rows": v.get("official_rows", 0),
                        "coverage_count": v.get("coverage_count", 0),
                        "is_active": v.get("is_active", False),
                        "created_at": v.get("created_at"),
                    }
                )
    except Exception as e:
        versions = [{"error": str(e)}]
    return {
        "app_version": C.APP_VERSION,
        "data_date": data_date,
        "data_age_days": _days_since(data_date),
        "compiled_date": C.CONTENT_SOURCE.get("compiled_date"),
        "compiled_year": C.CONTENT_SOURCE.get("compiled_year"),
        "active_year": DV.active_year("admission"),
        "versions": versions,
    }


def section_completeness() -> dict:
    """完整度：各数据集覆盖规模与来源分档。"""
    out: dict = {}

    # 院校库（S13：统一走统计出口，避免审计与看板给出两个数）
    from services import university_stats as US

    try:
        us = US.summary()
        out["universities"] = {
            "total": us["total"],
            "national": us["national_count"],
            "985": us["is_985"],
            "211": us["is_211"],
            "military": us["military"],
            "degraded": us["degraded"],
        }
    except Exception as e:
        out["universities"] = {"error": str(e)}

    # 专业 / 观点资源
    _pending = C.pending_reviews()
    out["majors"] = {
        "count": len(C.MAJORS),
        "resources": len(C.RESOURCES),
        "missing_view_source": _pending if isinstance(_pending, int) else len(_pending),
    }

    # 校线（种子）：总量 / 年份 / 省份 / 官方占比
    try:
        cov = SL.coverage()
        sc = SL.source_counts()
        total = sc.get("total", 0) or cov.get("total", 0)
        official = sc.get("official", 0)
        out["school_lines"] = {
            "total": total,
            "years": [y["year"] for y in cov.get("years", [])],
            "province_count": sc.get("province_count", 0),
            "official": official,
            "estimated_real": sc.get("estimated_real", 0),
            "official_pct": round(official / total * 100, 3) if total else 0,
            "grade": sc.get("grade"),
            "official_coverage": sc.get("official_coverage", {}),
        }
    except Exception as e:
        out["school_lines"] = {"error": str(e)}

    # 省控线：年份 × 省份覆盖 + 逐年 source_url
    try:
        av = CL.available_years()
        out["control_lines"] = {
            "years": av.get("years", []),
            "coverage_count": av.get("coverage_count", 0),
            "source_name": av.get("source_name"),
            "by_year": {
                str(y): {
                    "province_count": b.get("province_count", 0),
                    "source_url": bool(b.get("source_url")),
                }
                for y, b in av.get("by_year", {}).items()
            },
        }
    except Exception as e:
        out["control_lines"] = {"error": str(e)}

    # 一分一段表：年份 × 省份 × 行数 + source_url 覆盖
    try:
        years = RT.years()
        per_year = {}
        all_prov_set = set()
        rows_total = 0
        url_total = 0
        prov_total = 0
        for y in years:
            provs = y.get("provinces", [])
            rows = sum(int(p.get("rows") or 0) for p in provs)
            urls = sum(1 for p in provs if p.get("source_url"))
            per_year[str(y["year"])] = {
                "provinces": len(provs),
                "rows": rows,
                "with_source_url": urls,
            }
            rows_total += rows
            url_total += urls
            prov_total += len(provs)
            all_prov_set.update(p.get("province") for p in provs)
        out["rank_tables"] = {
            "years": [y["year"] for y in years],
            "province_union": len(all_prov_set),
            "province_year_slots": prov_total,
            "rows_total": rows_total,
            "with_source_url": url_total,
            "url_pct": round(url_total / prov_total * 100, 1) if prov_total else 0,
            "per_year": per_year,
        }
    except Exception as e:
        out["rank_tables"] = {"error": str(e)}

    # 就业 / 考公 / 志愿配额
    try:
        ep = json.load(open(os.path.join(DATA_DIR, "employment_paths.json"), encoding="utf-8"))
        out["employment"] = {
            "paths": len(ep.get("paths", [])),
            "meta_keys": list(ep.get("meta", {}).keys()),
        }
        # P5：高校官方就业质量报告覆盖（事实层），与通用推导分列统计
        erp = os.path.join(DATA_DIR, "employment_reports.json")
        if os.path.exists(erp):
            er = json.load(open(erp, encoding="utf-8"))
            reports = er.get("reports", [])
            off_paths = sum(len(r.get("paths", [])) for r in reports)
            out["employment"].update(
                {
                    "official_reports": len(reports),
                    "official_universities": len({r.get("university") for r in reports}),
                    "official_report_paths": off_paths,
                    "all_official_have_url": all(r.get("source_url") for r in reports),
                    "source_tier": er.get("meta", {}).get("source_tier", ""),
                }
            )
    except Exception as e:
        out["employment"] = {"error": str(e)}
    try:
        cs = json.load(open(os.path.join(DATA_DIR, "civil_service.json"), encoding="utf-8"))
        official_path = os.path.join(DATA_DIR, "civil_service_official.json")
        cso = (
            json.load(open(official_path, encoding="utf-8"))
            if os.path.exists(official_path)
            else {}
        )
        # P1：官方公告 summary + 第三方转录 by_major 的来源构成
        summ = cso.get("summaries") or cs.get("summaries", [])
        majors = cso.get("by_major") or cs.get("by_major", [])
        out["civil_service"] = {
            "summaries": len(summ),
            "by_major": len(majors),
            "positions": len(cs.get("positions", [])),
            "summaries_official": sum(1 for r in summ if r.get("data_source") == "official"),
            "by_major_official": sum(1 for r in majors if r.get("data_source") == "official"),
            "by_major_non_official": sum(1 for r in majors if r.get("data_source") != "official"),
            "official_summary_file": bool(cso),
            "all_with_source_url": all(r.get("source_url") for r in summ + majors),
        }
    except Exception as e:
        out["civil_service"] = {"error": str(e)}
    try:
        # P2：志愿数读官方版（每省考试院官网链接）
        vl_path = os.path.join(DATA_DIR, "volunteer_limits_official.json")
        if not os.path.exists(vl_path):
            vl_path = os.path.join(DATA_DIR, "volunteer_limits.json")
        vl = json.load(open(vl_path, encoding="utf-8"))
        provs = vl.get("provinces", {})
        out["volunteer_limits"] = {
            "provinces": len(provs),
            "presets": len(vl.get("split_presets", {})),
            "official": vl.get("meta", {}).get("source_type") == "provincial_exam_authority",
            "with_official_url": sum(
                1 for v in provs.values() if v.get("source_is_official") and v.get("source_url")
            ),
        }
    except Exception as e:
        out["volunteer_limits"] = {"error": str(e)}

    # 采集台账：状态分布（完整度的过程视角）
    try:
        m = AC.matrix()
        out["acquisition_ledger"] = {
            "cells": len(m.get("cells", [])),
            "years": m.get("years"),
            "provinces": len(m.get("provinces", [])),
            "categories": m.get("categories"),
            "counts": m.get("counts", {}),
            "updated_at": m.get("updated_at"),
        }
    except Exception as e:
        out["acquisition_ledger"] = {"error": str(e)}

    return out


def section_freshness() -> dict:
    """时效性：数据文件落盘时间、源年份新鲜度、体检告警。"""
    data_dir = DATA_DIR
    files = {}
    for name in sorted(os.listdir(data_dir)):
        p = os.path.join(data_dir, name)
        if not os.path.isfile(p):
            continue
        mt = datetime.fromtimestamp(os.path.getmtime(p), UTC).date()
        files[name] = {
            "mtime": str(mt),
            "age_days": (TODAY - mt).days,
            "size_kb": round(os.path.getsize(p) / 1024, 1),
        }

    # 一分一段表最新源年份（从 source_url 内嵌年份粗判）
    newest_rank_year = None
    try:
        years = [y["year"] for y in RT.years()]
        newest_rank_year = max(years) if years else None
    except Exception:
        pass
    control_years = []
    with contextlib.suppress(Exception):
        control_years = CL.years()

    # 体检告警（陈旧/缺失信号）
    alerts = {}
    try:
        h = DQ.health_report()
        alerts = {
            "cross_check_warnings": h.get("cross_check", {}).get("warnings", 0),
            "control_line_violations": h.get("control_line_violations", {}).get("count", 0),
            "year_over_year_anomalies": h.get("year_over_year_anomalies", {}).get("count", 0),
            "generated_at": h.get("generated_at"),
        }
    except Exception as e:
        alerts = {"error": str(e)}

    return {
        "today": str(TODAY),
        "newest_rank_table_year": newest_rank_year,
        "newest_control_line_year": max(control_years) if control_years else None,
        "files": files,
        "alerts": alerts,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true", help="输出完整 JSON")
    args = ap.parse_args()

    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "dataset_version": section_dataset_version(),
        "completeness": section_completeness(),
        "freshness": section_freshness(),
    }
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return

    dv = report["dataset_version"]
    cp = report["completeness"]
    fr = report["freshness"]
    print("=" * 60)
    print(
        f"数据审计  {fr['today']}  |  app {dv['app_version']}  |  DATA_DATE {dv['data_date']}（{dv['data_age_days']} 天前）"
    )
    print("=" * 60)
    print("【完整度】")
    print(f"  院校库      : {cp['universities']}")
    print(f"  专业/资源   : {cp['majors']}")
    print(f"  校线        : {cp['school_lines']}")
    print(f"  省控线      : {cp['control_lines']}")
    print(f"  一分一段表  : {cp['rank_tables']}")
    print(f"  就业/考公   : {cp['employment']} / {cp['civil_service']}")
    print(f"  志愿配额    : {cp['volunteer_limits']}")
    print(f"  采集台账    : {cp['acquisition_ledger']}")
    print("【时效性】")
    print(
        f"  最新一分段年: {fr['newest_rank_table_year']}  最新省控线年: {fr['newest_control_line_year']}"
    )
    print(f"  体检告警    : {fr['alerts']}")
    print("  数据文件 mtime:")
    for name, meta in fr["files"].items():
        print(f"    {name:44s} {meta['mtime']}  {meta['age_days']}d  {meta['size_kb']}KB")


if __name__ == "__main__":
    main()
