"""专业图谱词典服务（行级表 glossary_nodes / glossary_edges 为唯一运行时源）。

返回与 shared/domain_glossary.json 同形：{meta, nodes, edges}。
"""
from __future__ import annotations

import json
from functools import lru_cache


def _load_rows() -> tuple[list[dict], list[dict]] | None:
    try:
        from db.database import session_scope
        from db.models import GlossaryEdge, GlossaryNode
        from sqlalchemy import select
        with session_scope() as s:
            nodes = [json.loads(r.payload or "{}")
                     for r in s.scalars(select(GlossaryNode)).all() if r.id != "__meta__"]
            meta_row = s.get(GlossaryNode, "__meta__")
            meta = json.loads(meta_row.payload) if meta_row else {}
            edges = [{"source": e.source, "target": e.target, "relation": e.relation}
                     for e in s.scalars(select(GlossaryEdge)).all()]
        return [{"meta": meta}, nodes, edges]
    except Exception:  # noqa: BLE001
        return None


@lru_cache(maxsize=1)
def all() -> dict:
    rows = _load_rows()
    if not rows:
        return {"meta": {}, "nodes": [], "edges": []}
    meta_holder, nodes, edges = rows
    return {"meta": meta_holder.get("meta", {}), "nodes": nodes, "edges": edges}


def invalidate_cache() -> None:
    all.cache_clear()
