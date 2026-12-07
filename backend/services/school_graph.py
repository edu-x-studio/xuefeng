"""院校图谱口径服务（行级表 school_graph_nodes 为唯一运行时源）。

数据从 school_graph_nodes 表按 kind 聚合，返回与 shared/school_graph.json 同形：
{meta, tiers, leagues, provinces, schools}。表未建/未播种返回空结构。
"""

from __future__ import annotations

import json
from typing import Any


def _load_rows() -> list[dict] | None:
    try:
        from sqlalchemy import select

        from db.database import session_scope
        from db.models import SchoolGraphNode

        with session_scope() as s:
            return [
                {"kind": r.kind, "name": r.name, "payload": json.loads(r.payload or "{}")}
                for r in s.scalars(
                    select(SchoolGraphNode).order_by(
                        SchoolGraphNode.kind, SchoolGraphNode.sort_order
                    )
                ).all()
            ]
    except Exception:  # noqa: BLE001 - 建表前/无库
        return None


def all() -> dict:
    rows = _load_rows()
    out: dict[str, Any] = {"meta": {}, "tiers": [], "leagues": [], "provinces": [], "schools": []}
    if not rows:
        return out
    for r in rows:
        kind = r["kind"]
        payload = r["payload"]
        if kind == "meta":
            out["meta"] = payload
        elif kind in ("tier", "tiers"):
            out["tiers"].append(payload)
        elif kind in ("league", "leagues"):
            out["leagues"].append(payload)
        elif kind == "province":
            out["provinces"].append({r["name"]: payload})
        elif kind == "school":
            out["schools"].append(payload)
    return out


def invalidate_cache() -> None:
    """兼容旧调用点；无缓存可清。"""
    return None
