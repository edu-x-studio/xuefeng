"""分层健康检查与指标（G9）：liveness / readiness / metrics。

- ``/api/health/live``：进程存活——不碰 DB，永远快速返回，供 K8s livenessProbe。
- ``/api/health/ready``：就绪——DB 可达 + 种子就绪，不可用时返回 503，供 readinessProbe。
- ``/metrics``：Prometheus 文本指标，复用 observability.prometheus()。
- ``/api/health``（在 main.py）：完整健康+数据源快照，保持向后兼容，不在此重复定义。
"""

from __future__ import annotations

import secrets
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.responses import PlainTextResponse

from services import observability as OBS

router = APIRouter()

CONTENT_TYPE_TEXT = "text/plain; version=0.0.4; charset=utf-8"


@router.get("/api/health/live", tags=["health"], summary="存活探针（不查 DB）")
def health_live() -> dict[str, Any]:
    """进程存活：只要能响应就是 alive，不依赖数据库，避免 DB 抖动触发无谓重启。"""
    return {"status": "live", "ok": True}


@router.get("/api/health/ready", tags=["health"], summary="就绪探针（DB + 种子）")
def health_ready(response: Response) -> dict[str, Any]:
    """就绪：DB 可达且关键种子已落库；否则置 503，让流量暂不打到本实例。"""
    checks: dict[str, Any] = {}
    ready = True
    try:
        from services import university_stats as US

        # S13：就绪只看「身份文档可用且非空」，不再要求等于某个固定条数。
        stats = US.summary()
        checks["db"] = {
            "ok": True,
            "universities": stats["total"],
            "national_count": stats["national_count"],
            "degraded": stats["degraded"],
        }
        if stats["total"] <= 0:
            ready = False
            checks["db"]["ok"] = False
    except Exception as exc:  # noqa: BLE001 - 探针必须把异常转成状态码，不能抛出
        ready = False
        checks["db"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    try:
        from services import content as C

        checks["seed"] = {"ok": bool(C.MAJORS), "majors": len(C.MAJORS)}
        if not C.MAJORS:
            ready = False
    except Exception as exc:  # noqa: BLE001
        ready = False
        checks["seed"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    # G10：schema 版本也属于「就绪」的一部分。
    # 历史行为只查院校数，迁移半途失败（或缺版本）时照样报 ready，流量打进来才炸。
    try:
        from db.database import get_engine
        from db.migrations import STEPS, applied_versions

        expected = {version for version, _name, _fn in STEPS}
        applied = applied_versions(get_engine())
        missing = sorted(expected - applied)
        checks["schema"] = {
            "ok": not missing,
            "applied": sorted(applied),
            "expected": sorted(expected),
            "missing": missing,
        }
        if missing:
            ready = False
    except Exception as exc:  # noqa: BLE001
        ready = False
        checks["schema"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "ready" if ready else "not_ready", "ok": ready, "checks": checks}


@router.get("/metrics", tags=["health"], summary="Prometheus 指标")
def metrics(request: Request) -> PlainTextResponse:
    """Prometheus 文本指标。

    配置 ``XUEFENG_METRICS_TOKEN`` 后需带 ``Authorization: Bearer <token>``。
    公网部署务必设置：指标会暴露流量规模与错误率，属于基础设施信息。
    """
    from services.config import settings

    token = settings.metrics_token
    if token:
        provided = request.headers.get("authorization", "")
        if not secrets.compare_digest(provided, f"Bearer {token}"):
            raise HTTPException(status_code=403, detail="指标接口需要授权访问")
    return PlainTextResponse(OBS.prometheus(), media_type=CONTENT_TYPE_TEXT)
