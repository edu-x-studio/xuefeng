"""军校图谱（用户端）：面向前端「图谱库·军校图谱」段的只读数据聚合。

纪律：
- 名单真源是 military_registry.json（经 unified_universities 归一），
  三源交叉核实：阳光高考专题 + 辽宁考试院指南 + 军校招生公众号；
- 按军种分组展示，每所带官方详情页/来源链接（可点可审计）；
- 资格提示来自 special_admission（提前批/政审/体检/面试），不做"你能上军校"的断言；
- 别名归一，旧名只作匹配用，不作为独立院校。
"""

from __future__ import annotations

import os
from datetime import datetime

from services import data_contract as DC
from services import special_admission as SP
from services import unified_universities as UU

_DATA = os.path.join(os.path.dirname(__file__), "..", "data", "military_registry.json")


def _registry() -> dict:
    # D2：DB 权威源唯一读取；military_registry.json 仅为构建期种子。
    from services import authoritative as AUTH

    doc = AUTH.doc("military_registry")
    if isinstance(doc, dict) and doc.get("military"):
        return doc
    return {"meta": {}, "groups": [], "military": [], "cross_checks": [], "sources": []}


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
            members.append(
                {
                    "code": m["code"],
                    "name": m["name"],
                    "city": m.get("city", ""),
                    "is_985": bool(m.get("is_985") or u.get("is_985")),
                    "is_211": bool(m.get("is_211") or u.get("is_211")),
                    "aliases": m.get("aliases") or m.get("alias", []),
                    "note": m.get("note", ""),
                    "detail_url": m.get("detail_url", ""),
                    "website": u.get("website", ""),
                    "website_grade": DC.grade("official")
                    if u.get("website") and u.get("website_source")
                    else "",
                    "supervisor_category": u.get("supervisor_category", ""),
                    "source_url": u.get("source_url", "") or meta.get("source_url", ""),
                }
            )
        if members:
            groups.append(
                {
                    "key": g["key"],
                    "label": g["label"],
                    "count": len(members),
                    "military": members,
                }
            )

    sa = SP.get("军校") or {}
    total = sum(g["count"] for g in groups)
    with_source = sum(
        1
        for g in groups
        for m in g["military"]
        if str(m["detail_url"] or m["source_url"]).startswith("http")
    )
    return {
        "ok": True,
        "total": total,
        "data_date": meta.get("data_date", ""),
        "source_org": meta.get("source_org", ""),
        "source_tier": meta.get("source_tier", ""),
        "registry_url": meta.get("source_url", ""),
        "wechat_authority": meta.get("wechat_authority", ""),
        "cross_checks": meta.get("cross_checks")
        or [
            {
                "org": s.get("org", ""),
                "url": s.get("url", ""),
                "role": s.get("role", ""),
                "status": s.get("status", "active"),
            }
            for s in reg.get("sources", [])
        ],
        "qualification_note": sa.get("qualification_note", ""),
        "requirements": sa.get("requirements", []),
        "batch": sa.get("batch", "提前批"),
        "with_source": with_source,
        "groups": groups,
    }


def matrix() -> dict:
    """管理端证据矩阵（方案 §6）：三源实例 + 逐校 claims/resolution/links + 汇总。

    只读。字段全部来自 military_registry.json v3，不臆造；
    无 sha256 存证的官方字段只作参考，不冒充官方（can_be_official 校验）。
    """
    reg = _registry()
    meta = reg.get("meta", {})
    by_code = {u["code"]: u for u in UU.military()}
    sources = []
    for s in reg.get("sources", []):
        sources.append(
            {
                "id": s.get("id", ""),
                "role": s.get("role", ""),
                "org": s.get("org", ""),
                "url": s.get("url", ""),
                "source_tier": s.get("source_tier", ""),
                "observed_date": s.get("observed_date", ""),
                "artifact_sha256": s.get("artifact_sha256", ""),
                "status": s.get("status", "active"),
                "note": s.get("note", ""),
                "clickable": DC.website_is_clickable(s.get("url", "")),
            }
        )
    rows = []
    for m in reg.get("military", []):
        u = by_code.get(m["code"], {})
        claims = []
        for c in m.get("claims", []):
            tier = c.get("tier", "")
            sha = ""
            claims.append(
                {
                    "field": c.get("field", ""),
                    "value": c.get("value", ""),
                    "source_id": c.get("source_id", ""),
                    "tier": tier,
                    # 官方徽章需 url + sha256；registry 未存 sha 时不标官方
                    "official_claim": DC.can_be_official(tier, source_url="", sha256=sha),
                }
            )
        links = [
            {
                "kind": link.get("kind", ""),
                "url": link.get("url", ""),
                "source_id": link.get("source_id", ""),
                "official": bool(link.get("official")),
                "clickable": DC.website_is_clickable(link.get("url", "")),
                "note": link.get("note", ""),
            }
            for link in m.get("links", [])
        ]
        rows.append(
            {
                "code": m["code"],
                "name": m["name"],
                "evidence": m.get("evidence", {}),
                "evidence_complete": bool(m.get("evidence_complete")),
                "claims": claims,
                "resolution": m.get("resolution", {}),
                "links": links,
                "aliases": m.get("aliases") or m.get("alias", []),
                "source_url": u.get("source_url", "") or meta.get("source_url", ""),
                "source_tier": meta.get("source_tier", ""),
                "data_date": meta.get("data_date", ""),
            }
        )
    summary = {
        "total": len(rows),
        "evidence_complete": sum(1 for r in rows if r["evidence_complete"]),
        "link_complete": sum(1 for r in rows if any(link["clickable"] for link in r["links"])),
        "pending_manual": sum(1 for r in rows if not r["evidence_complete"]),
        "sources_pending": sum(1 for s in sources if s["status"] == "pending_manual"),
    }
    sa = SP.get("军校") or {}
    return {
        "ok": True,
        "version": meta.get("version", 0),
        "data_date": meta.get("data_date", ""),
        "observed_date": meta.get("observed_date", ""),
        "contract_tier": meta.get("contract_tier", ""),
        "note": meta.get("note", ""),
        "sources": sources,
        "summary": summary,
        "military": rows,
        "qualification_note": sa.get("qualification_note", ""),
        "requirements": sa.get("requirements", []),
    }


def _save_registry(reg: dict, *, operator: str = "admin", reason: str = "") -> dict:
    """D2：写权威表 + data_changes 审计（不再写回 JSON 种子文件）。"""
    from services import authoritative as AUTH

    return AUTH.put(
        "military_registry",
        reg,
        operator=operator,
        reason=reason or "军校三源证据变更",
        action="patch",
    )


def patch_evidence(
    code: str,
    *,
    url: str = "",
    role: str = "",
    add_link: str = "",
    winner_source_id: str = "",
    reason: str = "",
    operator: str = "admin",
) -> dict:
    """管理操作：为某校补链接 / 改裁决 winner / 补 bulletin 证据 URL。

    只写用户显式提供的字段，不臆造；补 URL 后该 source 的 status 由 pending_manual → active。
    """
    reg = _registry()
    row = next((m for m in reg.get("military", []) if m["code"] == code), None)
    if not row:
        return {"ok": False, "error": f"未知军校 code：{code}"}
    changed = []
    if add_link and DC.website_is_clickable(add_link):
        sid = winner_source_id or "S_WX"
        row.setdefault("links", []).append(
            {
                "kind": "detail",
                "url": add_link,
                "source_id": sid,
                "official": True,
                "note": f"管理端补链（{operator}）",
            }
        )
        changed.append("link")
        # 补的是 bulletin 校官网链接 → 勾上 bulletin 证据并重算 evidence_complete
        src: dict = next((s for s in reg.get("sources", []) if s["id"] == sid), {})
        if src.get("role") == "bulletin":
            ev = row.setdefault("evidence", {})
            ev["bulletin"] = True
            row["evidence_complete"] = all(
                ev.get(r, False) for r in ("roster", "policy", "bulletin")
            )
            changed.append("evidence")
    if url and DC.website_is_clickable(url):
        src_row = next((s for s in reg.get("sources", []) if s["id"] == (role or "S_WX")), None)
        if src_row:
            src_row["url"] = url
            src_row["status"] = "active"
            src_row.pop("note", None)
            changed.append("source_url")
    if winner_source_id:
        res = row.setdefault("resolution", {})
        res["winner_source_id"] = winner_source_id
        if reason:
            res["reason"] = reason
        res["decided_by"] = operator
        res["decided_at"] = datetime.now().isoformat(timespec="seconds")
        changed.append("resolution")
    if not changed:
        return {"ok": False, "error": "无可写入项（链接/URL 需为可点 http(s)，或提供裁决）"}
    saved = _save_registry(
        reg, operator=operator, reason=f"军校 {code} 证据变更：{','.join(changed)}"
    )
    return {
        "ok": True,
        "code": code,
        "changed": changed,
        "sha256": saved.get("sha256", ""),
        "source": "db",
    }
