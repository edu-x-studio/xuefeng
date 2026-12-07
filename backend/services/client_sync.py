"""前端「未同步提示 → 立即同步」的受控同步入口。

背景
----
运营/部署者在前端（H5/小程序）查数据时，若某省/某年数据尚未导入，
过去只能看到一句「暂无数据，请去管理端同步」的提示。本模块让前端可
**就地触发后端已有的固定源同步**（复用与 admin 完全相同的引擎与校验），
把「提示」变成「可操作」。

与安全边界（与 admin 同步的关键区别）
------------------------------------
admin 的 /api/admin/sync 需登录鉴权；本入口面向公开的 H5/小程序，因此：

1. **默认开关**：XUEFENG_CLIENT_SYNC=0 可整体关闭（返回 403，前端优雅降级）；
2. **单 IP 限流**：滑动窗口内最多 N 次（默认 60s/6 次），防滥用；
3. **只读白名单**：只能同步三类预置目标（rank_table/school_lines/admission），
   不接受任意脚本/URL，杜绝 SSRF 与任意代码路径；
4. **全局串行锁**：同步写库互斥，避免并发把 DB 写坏；
5. **审计留痕**：每次请求写 SyncJob（operator=调用 IP）+ 结构化日志，
   管理端「同步历史」可见，出问题可追溯。

不新增任何数据写入逻辑——落库全部复用 rank_store / school_lines / data_sync。
"""

from __future__ import annotations

import logging
import os
import threading
import time
from collections import defaultdict, deque
from datetime import UTC, datetime

from fastapi import HTTPException

# ---- 开关与限流参数（环境变量可覆盖，默认对自部署开源工具友好） ----
ENABLED = os.environ.get("XUEFENG_CLIENT_SYNC", "1").strip().lower() not in ("0", "false", "no")
WINDOW_SEC = int(os.environ.get("XUEFENG_CLIENT_SYNC_WINDOW", "60"))
MAX_PER_WINDOW = int(os.environ.get("XUEFENG_CLIENT_SYNC_MAX", "6"))
TIMEOUT_SEC = int(os.environ.get("XUEFENG_CLIENT_SYNC_TIMEOUT", "300"))

_LOGGER = logging.getLogger("xuefeng.client_sync")
if not _LOGGER.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(message)s"))
    _LOGGER.addHandler(_h)
    _LOGGER.setLevel(logging.INFO)
    _LOGGER.propagate = False

# 单 IP 滑动窗口计数
_HITS: dict[str, deque[float]] = defaultdict(deque)
# 全局同步串行锁（同步写库互斥）
_SYNC_LOCK = threading.Lock()
_HITS_LOCK = threading.Lock()

# 允许的同步目标（白名单）：key -> 中文说明
TARGETS = {
    "rank_table": "一分一段表",
    "school_lines": "院校投档线",
    "admission": "录取数据/省控线",
}

import json as _json

_PROVINCES_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "rank_tables")
_ALLOWED_YEARS = range(2015, 2031)


def _client_ip(request) -> str:
    """取调用方 IP（信任 X-Forwarded-For 的第一个，兼容反代部署）。"""
    try:
        xff = request.headers.get("x-forwarded-for", "")
        if xff:
            return xff.split(",")[0].strip()[:64]
        return (request.client.host if request.client else "unknown")[:64]
    except Exception:
        return "unknown"


def _check_enabled():
    if not ENABLED:
        raise HTTPException(
            status_code=403, detail="该部署未开启前端按需同步（XUEFENG_CLIENT_SYNC=0）"
        )


def _rate_limit(ip: str) -> None:
    """单 IP 滑动窗口限流；超限抛 429。"""
    now = time.time()
    with _HITS_LOCK:
        q = _HITS[ip]
        while q and now - q[0] > WINDOW_SEC:
            q.popleft()
        if len(q) >= MAX_PER_WINDOW:
            retry = max(1, int(WINDOW_SEC - (now - q[0])))
            raise HTTPException(status_code=429, detail=f"同步请求过于频繁，请 {retry} 秒后再试")
        q.append(now)


def _audit(
    kind: str,
    ip: str,
    status: str,
    message: str,
    total: int = 0,
    inserted: int = 0,
    updated: int = 0,
) -> None:
    """审计：写 SyncJob（管理端同步历史可见）+ 结构化日志。"""
    try:
        from db.database import session_scope
        from db.models import SyncJob

        with session_scope() as s:
            job = SyncJob(
                kind=f"client:{kind}",
                status=status,
                operator=ip,
                total=total,
                inserted=inserted,
                updated=0,
                skipped=0,
                message=(message or "")[:2000],
                created_at=datetime.now(UTC),
                finished_at=datetime.now(UTC),
            )
            s.add(job)
    except Exception as e:  # 审计失败不影响同步主流程
        _LOGGER.info(
            _json.dumps({"event": "client_sync_audit_failed", "error": str(e)}, ensure_ascii=False)
        )
    _LOGGER.info(
        _json.dumps(
            {
                "event": "client_sync",
                "kind": kind,
                "ip": ip,
                "status": status,
                "total": total,
                "inserted": inserted,
                "message": (message or "")[:300],
                "ts": datetime.now(UTC).isoformat(timespec="seconds"),
            },
            ensure_ascii=False,
        )
    )


def catalog() -> dict:
    """前端可请求的同步目标清单 + 当前开关状态。"""
    return {
        "ok": True,
        "enabled": ENABLED,
        "targets": [{"key": k, "label": v} for k, v in TARGETS.items()],
        "rate_limit": {"window_sec": WINDOW_SEC, "max": MAX_PER_WINDOW},
    }


def run(target: str, province: str = "", year: int | None = None, ip: str = "unknown") -> dict:
    """执行前端按需同步。返回统一结构 {ok, message, ...}。"""
    _check_enabled()
    _rate_limit(ip)

    if target not in TARGETS:
        raise HTTPException(status_code=400, detail=f"不支持的同步目标：{target}")
    if target == "rank_table":
        province = (province or "").strip()
        if not province:
            raise HTTPException(status_code=400, detail="一分一段表同步需要指定省份")
        from rank_sync import BLOCKED, REGISTRY

        if province not in REGISTRY:
            hint = BLOCKED.get(province, "该省暂未配置一分一段表适配器")
            raise HTTPException(status_code=400, detail=f"{province}：{hint}")
        if year is not None and int(year) not in _ALLOWED_YEARS:
            raise HTTPException(status_code=400, detail="年份超出支持范围（2015-2030）")

    # 全局串行：同一时刻只允许一个同步写库
    if not _SYNC_LOCK.acquire(timeout=TIMEOUT_SEC):
        raise HTTPException(status_code=429, detail="已有同步任务在执行，请稍后重试")
    try:
        if target == "rank_table":
            return _sync_rank_table(province, year, ip)
        if target == "school_lines":
            return _sync_school_lines(ip)
        return _sync_admission(ip)
    finally:
        _SYNC_LOCK.release()


def _sync_rank_table(province: str, year: int | None, ip: str) -> dict:
    """抓取 → 强校验 → 落盘 → 写 rank_segments（复用 admin 同款路径）。"""
    import rank_sync
    from rank_sync import common as RSC
    from services import rank_store

    rep = rank_sync.sync(province, years=[year] if year else None)
    if rep.get("error"):
        _audit("rank_table", ip, "failed", rep["error"])
        raise HTTPException(status_code=400, detail=rep["error"])

    db_rows = []
    for r in rep["years"]:
        if not r.get("ok"):
            continue
        path = RSC.OUT_DIR / str(r["year"]) / f"{province}.json"
        try:
            db_rows.append(rank_store.import_file(path))
        except Exception as exc:
            db_rows.append({"year": r["year"], "error": f"{type(exc).__name__}: {exc}"})

    total = sum(int(r.get("rows", 0) or 0) for r in rep["years"] if r.get("ok"))
    ok = bool(db_rows) and all("error" not in r for r in db_rows)
    msg = f"{province} 同步 {len(db_rows)} 个年份 / {total} 行"
    _audit("rank_table", ip, "success" if ok else "failed", msg, total=total, inserted=total)
    return {"ok": ok, "message": msg, "province": province, "years": rep["years"], "db": db_rows}


def _sync_school_lines(ip: str) -> dict:
    """幂等播种院校投档线种子（estimated_real + official），无需联网。"""
    from services import school_lines as SL

    rep = SL.import_seed(commit=True, operator=f"client:{ip}")
    total = int(rep.get("inserted", 0)) + int(rep.get("updated", 0))
    ok = bool(rep.get("ok"))
    msg = f"院校投档线：新增 {rep.get('inserted', 0)} / 更新 {rep.get('updated', 0)} 行"
    _audit(
        "school_lines",
        ip,
        "success" if ok else "failed",
        msg,
        total=total,
        inserted=int(rep.get("inserted", 0)),
        updated=int(rep.get("updated", 0)),
    )
    return {"ok": ok, "message": msg, **rep}


def _sync_admission(ip: str) -> dict:
    """幂等播种录取基线 + 官方省控线覆盖层。"""
    from services import data_sync as DS

    rep = DS.run(["admission"], force=True, operator=f"client:{ip}")
    result = (rep.get("results") or {}).get("admission", {})
    totals = result.get("totals") or {}
    total = int(totals.get("total", 0))
    ok = bool(rep.get("ok"))
    msg = result.get("message") or rep.get("message") or "录取数据同步完成"
    _audit(
        "admission",
        ip,
        "success" if ok else "failed",
        msg,
        total=total,
        inserted=int(totals.get("inserted", 0)),
        updated=int(totals.get("updated", 0)),
    )
    return {"ok": ok, "message": msg, "totals": totals}
