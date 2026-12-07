"""采集草稿关系服务（B5）。

纪律（与 D0/D1 一脉相承）：
- 预览只在内存算，**不写任何库表**——复用 school_lines.import_table(dry_run=True)；
- 生成草稿写入 draft_relations（与正式数据物理隔离），状态 draft；
- 确认（confirm）硬校验血统：source_url 必须 http(s) 且 sha256 非空，
  校验通过才写正式 SchoolLine 并记 data_changes；否则拒绝；
- 退回（reject）只改状态 + 记原因，不写业务表。

匹配口径与投档线导入完全共用（match_university / normalize_row），
杜绝「预览一套、生成另一套」的双口径。
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

from sqlalchemy import select


def match_rows(raw: bytes, filename: str, defaults: dict | None = None) -> dict:
    """纯内存预览：解析 + 校验 + 校名匹配，返回报告，不写库。"""
    from services import school_lines as SL

    report = SL.import_table(raw, filename, defaults or {}, dry_run=True)
    if not report.get("ok"):
        return report
    # 归一为向导展示结构：matched / unmatched
    matched = []
    for r in report.get("preview", []):
        matched.append(
            {
                "university_input": r.get("university_input", ""),
                "university": r.get("university", ""),
                "university_code": r.get("university_code", ""),
                "match_method": r.get("match_method", ""),
                "province": r.get("province", ""),
                "year": r.get("year", 0),
                "subject": r.get("subject", ""),
                "min_score": r.get("min_score", 0),
                "min_rank": r.get("min_rank", 0),
                "source_url": r.get("source_url", ""),
            }
        )
    return {
        "ok": True,
        "dry_run": True,
        "filename": filename,
        "total_rows": report.get("total_rows", 0),
        "valid": report.get("valid", 0),
        "unmatched_count": report.get("unmatched_count", 0),
        "invalid_count": report.get("invalid_count", 0),
        "match_rate": report.get("match_rate", 0),
        "matched_methods": report.get("matched_methods", {}),
        "matched": matched,
        "unmatched": report.get("unmatched", []),
        "invalid": report.get("invalid", []),
        "unknown_headers": report.get("unknown_headers", []),
    }


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def create_drafts(
    items: list[dict],
    *,
    entity_key: str = "school_line",
    operator: str = "system",
    source_url: str = "",
    source_tier: str = "",
) -> dict:
    """生成草稿关系（写 draft_relations，不写正式表）。"""
    from db.database import session_scope
    from db.models import DataChange, DraftRelation

    created = []
    with session_scope() as s:
        for it in items:
            url = it.get("source_url") or source_url
            sha = it.get("source_sha256") or _sha(
                json.dumps(it, ensure_ascii=False, sort_keys=True)
            )
            row = DraftRelation(
                entity_key=entity_key,
                entity_id=it.get("university_code") or it.get("university", ""),
                relation_type=it.get("relation_type", "school_line"),
                province=it.get("province", ""),
                year=int(it.get("year") or 0),
                subject=it.get("subject", ""),
                score=int(it.get("min_score") or 0),
                rank=int(it.get("min_rank") or 0),
                source_url=url,
                source_sha256=sha,
                source_tier=it.get("source_tier")
                or source_tier
                or ("official" if url.startswith("http") else ""),
                status="draft",
                raw_row=json.dumps(it, ensure_ascii=False)[:2000],
                operator=operator,
            )
            s.add(row)
            s.flush()
            created.append(row.id)
            s.add(
                DataChange(
                    dataset=f"draft:{entity_key}",
                    year=row.year,
                    action="draft",
                    entity=row.entity_id,
                    field=row.relation_type,
                    old_value="",
                    new_value=sha[:16],
                    reason="采集生成草稿关系",
                    operator=operator,
                )
            )
    return {"ok": True, "created": len(created), "ids": created}


def list_drafts(
    *, entity_key: str = "", entity_id: str = "", status: str = "draft", limit: int = 100
) -> list[dict]:
    from db.database import session_scope
    from db.models import DraftRelation

    with session_scope() as s:
        q = select(DraftRelation)
        if entity_key:
            q = q.where(DraftRelation.entity_key == entity_key)
        if entity_id:
            q = q.where(DraftRelation.entity_id == entity_id)
        if status:
            q = q.where(DraftRelation.status == status)
        rows = s.scalars(q.order_by(DraftRelation.id.desc()).limit(limit)).all()
        return [_to_dict(r) for r in rows]


def _to_dict(r) -> dict:
    return {
        "id": r.id,
        "entity_key": r.entity_key,
        "entity_id": r.entity_id,
        "relation_type": r.relation_type,
        "province": r.province,
        "year": r.year,
        "subject": r.subject,
        "score": r.score,
        "rank": r.rank,
        "source_url": r.source_url,
        "source_sha256": r.source_sha256,
        "source_tier": r.source_tier,
        "status": r.status,
        "raw_row": r.raw_row,
        "operator": r.operator,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


def _valid_provenance(r) -> str | None:
    """确认前的血统硬校验：无来源 / 无 sha / 非 http 一律拒绝。"""
    if not r.source_url or not r.source_url.lower().startswith(("http://", "https://")):
        return "缺少有效的官方来源链接（source_url）"
    if not r.source_sha256:
        return "缺少来源存证（sha256）"
    return None


def confirm(draft_id: int, *, operator: str = "system", reason: str = "") -> dict:
    """确认草稿 → 校验血统 → 写正式 SchoolLine → 状态 confirmed。"""
    from db.database import session_scope
    from db.models import DataChange, DraftRelation, SchoolLine

    with session_scope() as s:
        r = s.get(DraftRelation, draft_id)
        if not r:
            return {"ok": False, "error": "草稿不存在"}
        if r.status != "draft":
            return {"ok": False, "error": f"草稿状态为 {r.status}，不可确认"}
        bad = _valid_provenance(r)
        if bad:
            return {"ok": False, "error": bad}
        # 写正式关系（投档线）：同键已存在则更新，避免唯一约束冲突
        if r.relation_type == "school_line":
            existing = s.scalar(
                select(SchoolLine).where(
                    SchoolLine.year == r.year,
                    SchoolLine.province == r.province,
                    SchoolLine.subject == r.subject,
                    SchoolLine.university == r.entity_id,
                    SchoolLine.group_code == "",
                )
            )
            if existing:
                existing.min_score, existing.min_rank = r.score, r.rank
                existing.source_url = r.source_url
                existing.data_source = r.source_tier or "official"
                existing.match_method = "draft_confirm"
            else:
                s.add(
                    SchoolLine(
                        year=r.year,
                        province=r.province,
                        subject=r.subject,
                        university=r.entity_id,
                        min_score=r.score,
                        min_rank=r.rank,
                        source_url=r.source_url,
                        data_source=r.source_tier or "official",
                        match_method="draft_confirm",
                    )
                )
        r.status = "confirmed"
        r.decided_at = datetime.now(UTC)
        r.decision_reason = reason or "核验通过转正式关系"
        s.add(
            DataChange(
                dataset=f"draft:{r.entity_key}",
                year=r.year,
                action="confirm",
                entity=r.entity_id,
                field=r.relation_type,
                old_value=r.source_sha256[:16],
                new_value=r.source_sha256[:16],
                reason=r.decision_reason,
                operator=operator,
            )
        )
    return {"ok": True, "id": draft_id, "status": "confirmed"}


def reject(draft_id: int, *, operator: str = "system", reason: str = "") -> dict:
    from db.database import session_scope
    from db.models import DataChange, DraftRelation

    with session_scope() as s:
        r = s.get(DraftRelation, draft_id)
        if not r:
            return {"ok": False, "error": "草稿不存在"}
        if r.status != "draft":
            return {"ok": False, "error": f"草稿状态为 {r.status}，不可退回"}
        r.status = "rejected"
        r.decided_at = datetime.now(UTC)
        r.decision_reason = reason or "核验退回"
        s.add(
            DataChange(
                dataset=f"draft:{r.entity_key}",
                year=r.year,
                action="reject",
                entity=r.entity_id,
                field=r.relation_type,
                old_value="draft",
                new_value="rejected",
                reason=r.decision_reason,
                operator=operator,
            )
        )
    return {"ok": True, "id": draft_id, "status": "rejected"}
