"""官方资产核验（A1）：聚合四类官方数据的来源、规模与时效，供管理端只读展示。

四类资产：
- 考公 official 汇总（civil_service_official.json）
- 志愿数官方（volunteer_limits_official.json）
- 就业官方报告（employment_reports.json）
- 投档表官方源清单（province_admission_sources.json）

纪律：只读 JSON，不改数据；每行尽量带可点 source_url 供人工核验；
数据文件缺失/损坏时单项隔离，不影响其余资产展示。
"""

from __future__ import annotations

import os

from services import content as CT

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")

# 文件名 → 权威表 namespace（D0：运行时只读 DB，JSON 降级为构建期种子）
_NS = {
    "civil_service_official.json": "civil_service_official",
    "volunteer_limits_official.json": "volunteer_limits_official",
    "employment_reports.json": "employment_reports",
    "province_admission_sources.json": "province_admission_sources",
}


def _load(name: str) -> dict:
    from services import authoritative as AUTH

    ns = _NS.get(name)
    if not ns:
        return {}
    doc = AUTH.doc(ns)
    if not isinstance(doc, dict):
        return {}
    return doc


def _first_url(obj: dict, keys=("source_url", "url", "original_url")) -> str:
    for k in keys:
        v = obj.get(k)
        if isinstance(v, str) and v.startswith(("http://", "https://")):
            return v
    return ""


def _asset(key: str, label: str, filename: str, rows: list[dict], meta: dict | None = None) -> dict:
    meta = meta or {}
    with_url = sum(1 for r in rows if _first_url(r))
    source_url = _first_url(meta)
    if not source_url and rows:
        source_url = _first_url(rows[0])
    return {
        "key": key,
        "label": label,
        "file": filename,
        "rows": len(rows),
        "rows_with_source": with_url,
        "data_date": str(meta.get("data_date") or meta.get("updated") or ""),
        "source_url": source_url,
        "source_type": str(meta.get("source_type") or meta.get("source_tier") or ""),
        "basis": str(meta.get("basis") or meta.get("source") or meta.get("note") or "")[:240],
        "sample": rows[0] if rows else {},
    }


def overview() -> dict:
    """返回四类官方资产的来源与规模，逐项隔离失败。"""
    assets: list[dict] = []
    try:
        cs = _load("civil_service_official.json")
        rows = list(cs.get("summaries") or [])
        assets.append(
            _asset(
                "civil_service",
                "考公官方汇总（国考）",
                "civil_service_official.json",
                rows,
                cs.get("meta"),
            )
        )
    except Exception as exc:  # noqa: BLE001
        assets.append({"key": "civil_service", "label": "考公官方汇总（国考）", "error": str(exc)})

    try:
        vl = _load("volunteer_limits_official.json")
        prov = vl.get("provinces") or {}
        rows = [dict(v, province=k) for k, v in prov.items() if isinstance(v, dict)]
        assets.append(
            _asset(
                "volunteer_limits",
                "志愿数官方（分省）",
                "volunteer_limits_official.json",
                rows,
                vl.get("meta"),
            )
        )
    except Exception as exc:  # noqa: BLE001
        assets.append({"key": "volunteer_limits", "label": "志愿数官方（分省）", "error": str(exc)})

    try:
        em = _load("employment_reports.json")
        rows = list(em.get("reports") or [])
        assets.append(
            _asset("employment", "就业官方报告", "employment_reports.json", rows, em.get("meta"))
        )
    except Exception as exc:  # noqa: BLE001
        assets.append({"key": "employment", "label": "就业官方报告", "error": str(exc)})

    try:
        pa = _load("province_admission_sources.json")
        rows = list(pa.get("sources") or [])
        assets.append(
            _asset(
                "province_admission_sources",
                "投档表官方源清单",
                "province_admission_sources.json",
                rows,
                pa.get("meta"),
            )
        )
    except Exception as exc:  # noqa: BLE001
        assets.append(
            {"key": "province_admission_sources", "label": "投档表官方源清单", "error": str(exc)}
        )

    return {
        "ok": True,
        "data_date": getattr(CT, "DATA_DATE", ""),
        "assets": assets,
        "total": len(assets),
        "with_source": sum(1 for a in assets if a.get("source_url")),
    }
