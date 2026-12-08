"""待办任务化状态服务（G11-B5）。

动态计算项（缺口/异常）由 admin_todos 聚合，本服务只管「人对任务」的状态：
认领、完成、退回、备注、截止时间。计算项 id 即 todo_key，与任务状态 1:1。

设计：
- 任务状态不覆盖计算结果（count/level 仍由聚合给），只在 overview 合并展示；
- 每次状态变更都落 data_changes 审计；
- 重复认领（已 done）会被拒绝，避免误操作覆盖闭环结果。
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select

from db.database import session_scope
from db.models import TodoTask
from services import audit

VALID_STATUS = {"open", "claimed", "done", "reopened"}


def _now() -> datetime:
    return datetime.now(UTC)


def _get_or_create(s, todo_key: str) -> TodoTask:
    row = s.scalar(select(TodoTask).where(TodoTask.todo_key == todo_key))
    if row is None:
        row = TodoTask(todo_key=todo_key, status="open")
        s.add(row)
        s.flush()
    return row


def states() -> dict[str, dict[str, Any]]:
    """一次取全部任务状态，供 overview 合并（避免 N+1）。"""
    with session_scope() as s:
        rows = s.scalars(select(TodoTask)).all()
        return {
            r.todo_key: {
                "assignee": r.assignee,
                "status": r.status,
                "result": r.result,
                "comment": r.comment,
                "due_at": r.due_at.isoformat() if r.due_at else None,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }
            for r in rows
        }


def claim(todo_key: str, assignee: str, operator: str) -> dict[str, Any]:
    with session_scope() as s:
        row = _get_or_create(s, todo_key)
        if row.status == "done":
            raise HTTPException(status_code=409, detail="任务已完成，如需重开请先退回")
        old = row.status
        row.status = "claimed"
        row.assignee = assignee or operator
        audit.record_change(
            s,
            dataset="todo_tasks",
            action="claim",
            entity=todo_key,
            field="status",
            old_value=old,
            new_value="claimed",
            reason="认领待办",
            operator=operator,
        )
        return {"ok": True, "todo_key": todo_key, "status": row.status, "assignee": row.assignee}


def complete(todo_key: str, result: str, operator: str) -> dict[str, Any]:
    with session_scope() as s:
        row = _get_or_create(s, todo_key)
        old = row.status
        row.status = "done"
        row.result = result or ""
        if not row.assignee:
            row.assignee = operator
        audit.record_change(
            s,
            dataset="todo_tasks",
            action="complete",
            entity=todo_key,
            field="status",
            old_value=old,
            new_value="done",
            reason=f"完成待办：{(result or '')[:80]}",
            operator=operator,
        )
        return {"ok": True, "todo_key": todo_key, "status": row.status, "result": row.result}


def reopen(todo_key: str, reason: str, operator: str) -> dict[str, Any]:
    with session_scope() as s:
        row = _get_or_create(s, todo_key)
        old = row.status
        row.status = "reopened"
        row.result = ""
        row.comment = reason or ""
        audit.record_change(
            s,
            dataset="todo_tasks",
            action="reopen",
            entity=todo_key,
            field="status",
            old_value=old,
            new_value="reopened",
            reason=reason or "退回待办",
            operator=operator,
        )
        return {"ok": True, "todo_key": todo_key, "status": row.status}


def comment(todo_key: str, text: str, operator: str) -> dict[str, Any]:
    with session_scope() as s:
        row = _get_or_create(s, todo_key)
        row.comment = text or ""
        audit.record_change(
            s,
            dataset="todo_tasks",
            action="comment",
            entity=todo_key,
            field="comment",
            new_value=(text or "")[:200],
            reason="备注待办",
            operator=operator,
        )
        return {"ok": True, "todo_key": todo_key, "comment": row.comment}
