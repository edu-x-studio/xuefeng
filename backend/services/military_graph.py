"""军校图谱（用户端）：面向前端「图谱库·军校图谱」段的只读数据聚合。

纪律：
- 名单真源是 military_registry.json（经 unified_universities 归一），
  三源交叉核实：阳光高考专题 + 辽宁考试院指南 + 军校招生公众号；
- 按军种分组展示，每所带官方详情页/来源链接（可点可审计）；
- 资格提示来自 special_admission（提前批/政审/体检/面试），不做"你能上军校"的断言；
- 别名归一，旧名只作匹配用，不作为独立院校。
"""
from __future__ import annotations

import json
import os

from services import special_admission as SP, unified_universities as UU
from services import data_contract as DC

_DATA = os.path.join(os.path.dirname(__file__), "..", "data", "military_registry.json")


def _registry() -> dict:
    try:
        with open(_DATA, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"meta": {}, "groups": [], "military": [], "cross_checks": []}


def graph() -> dict:
    """返回军校图谱：按军种分组的 22 所 + 资格提示 + 三源核实信息。"""
    reg = _registry()
    meta = reg.get("meta", {})
    by_code = {u["code"]: u for u in UU.military()}
    groups = []
    for g in sorted(reg.get("groups", []), key=lambda x: x.get("order", 99)):
        members = []
        for m in reg.get("military", []):
            if m.get("group") != g["key"]:
                continue
            u = by_code.get(m["code"], {})
            members.append({
                "code": m["code"],
                "name": m["name"],
                "city": m.get("city", ""),
                "is_985": bool(m.get("is_985") or u.get("is_985")),
                "is_211": bool(m.get("is_211") or u.get("is_211")),
                "aliases": m.get("alias", []),
                "note": m.get("note", ""),
                "detail_url": m.get("detail_url", ""),
                "website": u.get("website", ""),
                "website_grade": DC.grade("official") if u.get("website") and u.get("website_source") else "",
                "supervisor_category": u.get("supervisor_category", ""),
                "source_url": u.get("source_url", "") or meta.get("source_url", ""),
            })
        if members:
            groups.append({
                "key": g["key"], "label": g["label"],
                "count": len(members), "military": members,
            })

    sa = SP.get("军校") or {}
    total = sum(g["count"] for g in groups)
    with_source = sum(1 for g in groups for m in g["military"] if str(m["detail_url"] or m["source_url"]).startswith("http"))
    return {
        "ok": True,
        "total": total,
        "data_date": meta.get("data_date", ""),
        "source_org": meta.get("source_org", ""),
        "source_tier": meta.get("source_tier", ""),
        "registry_url": meta.get("source_url", ""),
        "wechat_authority": meta.get("wechat_authority", ""),
        "cross_checks": meta.get("cross_checks", []),
        "qualification_note": sa.get("qualification_note", ""),
        "requirements": sa.get("requirements", []),
        "batch": sa.get("batch", "提前批"),
        "with_source": with_source,
        "groups": groups,
    }
