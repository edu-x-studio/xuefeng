"""高风险操作双人复核（G11-B6）。

publish / rollback 这类不可逆操作改为两阶段：
1. prepare：提议人提交，生成变更摘要，落 approvals（pending）；
2. confirm：第二人确认，**禁止自确认**，确认后才真正执行操作并写结果。

这样即使某角色的令牌泄露，单人也完成不了发布/回滚。
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select

from db.database import session_scope
from db.models import Approval
from services import audit

ALLOWED_ACTIONS = {"publish", "rollback"}

# 数据集对外叫法（摘要直接给使用者看，不暴露内部键名）
DATASET_LABEL = {
    "admission": "录取数据",
    "school_line": "投档线",
    "control_line": "省控线",
}


def _now() -> datetime:
    return datetime.now(UTC)


def prepare(action: str, payload: dict[str, Any], proposed_by: str) -> dict[str, Any]:
    if action not in ALLOWED_ACTIONS:
        raise HTTPException(status_code=400, detail=f"不支持审批的操作：{action}")
    summary = _summarize(action, payload)
    with session_scope() as s:
        row = Approval(
            action=action,
            payload=json.dumps(payload, ensure_ascii=False),
            summary=summary,
            proposed_by=proposed_by,
            status="pending",
        )
        s.add(row)
        s.flush()
        audit.record_change(
            s,
            dataset="approvals",
            action="prepare",
            entity=str(row.id),
            field="action",
            new_value=action,
            reason=summary,
            operator=proposed_by,
        )
        return {"ok": True, "id": row.id, "status": row.status, "summary": summary}


def _summarize(action: str, payload: dict[str, Any]) -> str:
    # 摘要会原样显示在审批页给人看，所以这里用业务名，不印 dataset=admission 这类内部值
    label = DATASET_LABEL.get(str(payload.get("dataset", "admission")), "录取数据")
    if action == "publish":
        return f"发布 {payload.get('year', '?')} 年{label}"
    return f"回滚 {payload.get('year', '?')} 年{label}"


def confirm(approval_id: int, confirmed_by: str) -> dict[str, Any]:
    with session_scope() as s:
        row = s.get(Approval, approval_id)
        if row is None:
            raise HTTPException(status_code=404, detail="审批不存在")
        if row.status != "pending":
            raise HTTPException(status_code=409, detail=f"审批已处理：{row.status}")
        if row.proposed_by == confirmed_by:
            # 关键：禁止自操作自确认，否则双人复核形同虚设
            raise HTTPException(status_code=409, detail="不能确认自己发起的审批")
        payload = json.loads(row.payload or "{}")
        action, target = row.action, row.proposed_by

    # 在事务外执行真实操作（DV 自己管理事务），避免长事务与锁
    result = _execute(action, payload, operator=confirmed_by)

    with session_scope() as s:
        row = s.get(Approval, approval_id)
        if row is not None:
            row.status = "done" if result.get("ok") else "rejected"
            row.confirmed_by = confirmed_by
            row.confirmed_at = _now()
            row.result = json.dumps(result, ensure_ascii=False)[:2000]
            audit.record_change(
                s,
                dataset="approvals",
                action="confirm",
                entity=str(approval_id),
                field="status",
                old_value="pending",
                new_value=row.status,
                reason=f"由 {confirmed_by} 确认（提议人 {target}）",
                operator=confirmed_by,
            )
    return {"ok": bool(result.get("ok")), "approval_id": approval_id, "result": result}


def _execute(action: str, payload: dict[str, Any], *, operator: str) -> dict[str, Any]:
    from services import data_versions as DV

    year = int(payload.get("year", 0))
    dataset = str(payload.get("dataset", "admission"))
    if action == "publish":
        return DV.publish_year(
            year, dataset=dataset, operator=operator, force=bool(payload.get("force", False))
        )
    return DV.rollback(dataset, year, operator=operator, reason=str(payload.get("reason", "")))


def list_approvals(limit: int = 50) -> dict[str, Any]:
    with session_scope() as s:
        rows = s.scalars(
            select(Approval).order_by(Approval.id.desc()).limit(max(1, min(limit, 200)))
        ).all()
        return {
            "ok": True,
            "rows": [
                {
                    "id": r.id,
                    "action": r.action,
                    "summary": r.summary,
                    "proposed_by": r.proposed_by,
                    "confirmed_by": r.confirmed_by,
                    "status": r.status,
                    "result": r.result[:200],
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                    "confirmed_at": r.confirmed_at.isoformat() if r.confirmed_at else None,
                }
                for r in rows
            ],
        }
