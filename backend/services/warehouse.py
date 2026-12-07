"""落库状态审计（L0–L4）：对比 DB 真源副本与 JSON 真源，供后台只读核验。

纪律：
- 只读；不改任何真源；
- 每个单元独立 try，单个失败不影响其余；
- DB 不可用/未播种时如实标注 status=unavailable，不冒充已落库。
"""

from __future__ import annotations

import json
import os

_DATA = os.path.join(os.path.dirname(__file__), "..", "data")

# (单元key, 展示名, 表名, JSON文件, JSON内取数路径)
_UNITS = (
    (
        "university_identities",
        "院校统一身份",
        "university_identities",
        "unified_universities.json",
        "universities",
    ),
    ("major_catalog", "专业口径目录", "majors", "major_catalog.json", "majors"),
    ("military_sources", "军校三源", "military_sources", "military_registry.json", "sources"),
    ("military_claims", "军校逐校证据", "military_claims", "military_registry.json", "military"),
    ("military_scores", "军校录取分", "military_scores", "military_scores.json", "scores"),
    ("foundation_kv", "口径真源", "foundation_kv", None, None),
    ("rank_segments", "一分一段", "rank_segments", None, None),
)


def _json_count(fname: str | None, path: str | None) -> int | None:
    if not fname:
        return None
    try:
        with open(os.path.join(_DATA, fname), encoding="utf-8") as f:
            doc = json.load(f)
        node = doc.get(path) if path else doc
        return len(node) if node is not None else None
    except Exception:
        return None


def status() -> dict:
    units = []
    try:
        from sqlalchemy import func, select

        from db.database import session_scope
        from db.models import (
            FoundationKv,
            Major,
            MilitaryClaim,
            MilitaryScore,
            MilitarySource,
            RankSegment,
            UniversityIdentity,
        )

        model_map = {
            "university_identities": UniversityIdentity,
            "majors": Major,
            "military_sources": MilitarySource,
            "military_claims": MilitaryClaim,
            "military_scores": MilitaryScore,
            "foundation_kv": FoundationKv,
            "rank_segments": RankSegment,
        }
        with session_scope() as s:
            counts = {
                name: s.scalar(select(func.count()).select_from(model))
                for name, model in model_map.items()
            }
    except Exception as exc:  # noqa: BLE001
        counts = {}
        db_error = f"{type(exc).__name__}: {exc}"
    else:
        db_error = ""

    for key, label, table, fname, jpath in _UNITS:
        db_count = counts.get(table)
        jc = _json_count(fname, jpath)
        if db_error:
            status_str, note = "unavailable", db_error
        elif db_count is None:
            status_str, note = "unavailable", "表不存在"
        elif db_count == 0 and jc and jc > 0:
            status_str, note = "empty", "真源有数据但库为空，需同步"
        elif db_count == 0:
            status_str, note = "empty", "真源与库均空（如军校录取分待补录）"
        else:
            status_str, note = "ok", "DB 副本已落库"
        units.append(
            {
                "key": key,
                "label": label,
                "table": table,
                "db_count": db_count,
                "json_count": jc,
                "status": status_str,
                "note": note,
            }
        )

    ok = sum(1 for u in units if u["status"] == "ok")
    return {
        "ok": not db_error,
        "units": units,
        "summary": {"total": len(units), "ok": ok, "attention": len(units) - ok},
        "json_source": _DATA,
    }
