"""异步作业提交与进度（G11-B5）。

同步版 ``POST /api/admin/sync`` 保持兼容（既有测试/脚本直接拿结果）；
新增 ``POST /api/admin/sync/async`` 把长同步丢到后台线程，立即返回 job_id，
前端用 ``GET /api/admin/jobs/{id}`` 轮询进度。

作业记录复用 sync_jobs 表（不必新建表）：一条 kind="async:sync" 的总作业，
线程内跑完 data_sync.run 后写入汇总结果；各子目标仍由 data_sync 自己留痕。
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException

from db.database import session_scope
from db.models import SyncJob
from services import data_sync as DS


def _now() -> datetime:
    return datetime.now(UTC)


def submit_sync(targets: list[str], *, force: bool, refresh: bool, operator: str) -> dict[str, Any]:
    """校验目标后立即建 running 作业并返回 job_id，实际执行在后台线程。"""
    # 先做目标校验（与 DS.run 同口径），避免把明显无效的请求丢进后台
    valid = set(DS.SEED_TARGETS) | set(DS.PIPELINE_TARGETS)
    unknown = [t for t in targets if t not in valid]
    if not targets or any(t in valid for t in targets) is False:
        raise HTTPException(status_code=400, detail="未指定有效的同步目标")

    with session_scope() as s:
        job = SyncJob(
            kind="async:sync",
            status="running",
            message=f"targets={','.join(targets)}"
            + (f"; unknown={','.join(unknown)}" if unknown else ""),
            operator=operator,
        )
        s.add(job)
        s.flush()
        job_id = job.id

    def _worker() -> None:
        try:
            result = DS.run(targets, force=force, refresh=refresh, operator=operator)
            totals = result.get("totals") or {}
            status = "success" if result.get("ok") else "failed"
            message = result.get("error") or f"完成 {len(result.get('results') or {})} 个目标"
            DS._finish(job_id, status, totals, message)
        except Exception as exc:  # noqa: BLE001 - 后台线程必须吞掉异常并落库
            DS._finish(
                job_id,
                "failed",
                {"total": 0, "inserted": 0, "updated": 0, "skipped": 0},
                f"后台异常：{exc}"[:2000],
            )

    threading.Thread(target=_worker, name=f"xf-sync-{job_id}", daemon=True).start()
    return {"ok": True, "job_id": job_id, "status": "running", "targets": targets}


def job_status(job_id: int) -> dict[str, Any]:
    with session_scope() as s:
        job = s.get(SyncJob, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="作业不存在")
        return {
            "ok": True,
            "id": job.id,
            "kind": job.kind,
            "status": job.status,
            "total": job.total,
            "inserted": job.inserted,
            "updated": job.updated,
            "skipped": job.skipped,
            "message": job.message,
            "operator": job.operator,
            "created_at": job.created_at.isoformat() if job.created_at else None,
            "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        }
