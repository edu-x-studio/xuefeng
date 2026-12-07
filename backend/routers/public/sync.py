"""公开 API sync 域路由（G5 从 main.py 拆分）。"""

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from services import client_sync as CLS

from ._common import (  # noqa: F401
    ClientSyncRequest,
    VerifyBatchRequest,
    VerifyRequest,
)

router = APIRouter()


@router.post("/api/client-sync")
def client_sync(req: ClientSyncRequest, request: Request) -> dict[str, Any]:
    """前端「未同步提示 → 立即同步」的受控入口。

    复用 admin 同款固定源同步引擎，但带开关 / 单 IP 限流 / 白名单 / 审计留痕。
    写库失败或解析失败时抛 4xx，前端优雅降级为「稍后重试 / 去管理端」。
    """
    ip = CLS._client_ip(request)
    try:
        return CLS.run(req.target, province=req.province, year=req.year, ip=ip)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 - 同步引擎异常转用户友好错误
        CLS._audit(req.target, ip, "failed", f"异常：{type(exc).__name__}: {exc}")
        raise HTTPException(status_code=500, detail="同步失败，请稍后重试或联系管理员") from None


@router.get("/api/client-sync/catalog")
def client_sync_catalog() -> dict[str, Any]:
    """前端按需同步：返回可同步的数据类与开关/限流状态（只读，前端据此决定显示按钮）。"""
    return CLS.catalog()
