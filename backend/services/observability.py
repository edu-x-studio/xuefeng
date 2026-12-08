"""可观测性（D3）：请求 ID、结构化访问日志、慢请求标记、运行时快照。

为什么不用第三方库
------------------
部署目标是「一个 uvicorn + SQLite」的小服务，日志只要能被 `docker logs` / Render 日志
采集即可；用 stdlib 打一行 JSON，比引 opentelemetry 更省事，也不影响冷启动。

约定
----
- 每个请求都有 `X-Request-ID`（客户端传了就沿用，便于串联前后端）；
- 访问日志一行一个 JSON：`time / level / rid / method / path / status / ms / ip`；
- 慢请求（默认 > 800ms）标 `level=warn` 并计入 `slow` 指标；
- `/admin/vendor/*` 静态资源不记访问日志（噪音大、无诊断价值）。
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from collections import deque
from datetime import UTC, datetime

from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest

from services.config import settings

SLOW_MS = settings.slow_ms
LOG_ACCESS = settings.access_log

# G10-B6：Prometheus 直方图（route 模板打标，避免原始 path 造成标签基数爆炸）。
# 用独立 registry，不把进程/GC 等默认指标混进业务输出。
_REGISTRY = CollectorRegistry()
_HTTP_REQUESTS = Counter(
    "xuefeng_http_requests_total",
    "HTTP 请求总数（按方法/路由模板/状态码）",
    ["method", "route", "status"],
    registry=_REGISTRY,
)
_HTTP_LATENCY = Histogram(
    "xuefeng_http_request_duration_seconds",
    "HTTP 请求耗时（秒，按方法/路由模板/状态码）",
    ["method", "route", "status"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
    registry=_REGISTRY,
)

_LOGGER = logging.getLogger("xuefeng.access")
_STARTED_AT = time.time()
_RECENT: deque[dict] = deque(maxlen=100)
_STATS = {"requests": 0, "errors": 0, "slow": 0, "total_ms": 0.0}


def _setup_logger() -> None:
    if _LOGGER.handlers:
        return
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    _LOGGER.addHandler(handler)
    _LOGGER.setLevel(logging.INFO)
    _LOGGER.propagate = False


def _emit(record: dict) -> None:
    _LOGGER.info(json.dumps(record, ensure_ascii=False))


def _observe(method: str, route: str, status: int, ms: float) -> None:
    """写入 Prometheus 指标；route 用模板（如 /api/admin/entities/{key}）。"""
    labels = (method, route, str(status))
    _HTTP_REQUESTS.labels(*labels).inc()
    _HTTP_LATENCY.labels(*labels).observe(max(ms, 0.0) / 1000.0)


def _record(method: str, path: str, status: int, ms: float, rid: str, ip: str) -> None:
    slow = ms >= SLOW_MS
    error = status >= 500
    _STATS["requests"] += 1
    _STATS["total_ms"] += ms
    if slow:
        _STATS["slow"] += 1
    if error:
        _STATS["errors"] += 1
    record = {
        "ts": datetime.now(UTC).isoformat(timespec="milliseconds"),
        "level": "warn" if (slow or error) else "info",
        "rid": rid,
        "method": method,
        "path": path,
        "status": status,
        "ms": round(ms, 1),
        "ip": ip,
    }
    _RECENT.append(record)
    if LOG_ACCESS:
        _emit(record)


def install(app) -> None:
    """挂载访问日志中间件（在 app 定义之后、启动之前调用一次）。"""
    _setup_logger()

    @app.middleware("http")
    async def access_log(request, call_next):
        path = request.url.path
        if path.startswith("/admin/vendor/"):
            return await call_next(request)

        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        # G10：让异常处理器也能拿到同一枚 rid，500 的响应体/日志/访问日志才能串起来
        request.state.rid = rid
        ip = (request.client.host if request.client else "") or ""
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            ms = (time.perf_counter() - started) * 1000
            _record(request.method, path, 500, ms, rid, ip)
            _observe(request.method, _route_template(request, path), 500, ms)
            raise
        ms = (time.perf_counter() - started) * 1000
        response.headers["X-Request-ID"] = rid
        _record(request.method, path, response.status_code, ms, rid, ip)
        _observe(request.method, _route_template(request, path), response.status_code, ms)
        return response


def snapshot(recent: int = 20) -> dict:
    """运行时快照：给 /api/health 用，也方便排障时一眼看清负载。"""
    total = _STATS["requests"]
    return {
        "uptime_seconds": int(time.time() - _STARTED_AT),
        "requests": total,
        "errors": _STATS["errors"],
        "slow": _STATS["slow"],
        "avg_ms": round(_STATS["total_ms"] / total, 1) if total else 0.0,
        "slow_threshold_ms": SLOW_MS,
        "recent": list(_RECENT)[-max(1, recent) :],
    }


def _route_template(request, fallback: str) -> str:
    """取路由模板而不是原始 path：``/entities/major`` 与 ``/entities/opinion``
    属于同一条路由，打标时合并，标签基数才可控。"""
    route = request.scope.get("route")
    template = getattr(route, "path", None)
    return template if isinstance(template, str) and template else fallback


def prometheus() -> str:
    """Prometheus 文本格式指标（G9/G10）：直方图由官方客户端输出，运行时快照手写。

    指标名用 ``xuefeng_`` 前缀避免与通用 exporter 冲突；均为累计量/即时量，
    适合 scrape。返回 text/plain; version=0.0.4 可直接被 Prometheus 抓取。
    """
    snap = snapshot(recent=1)
    # 官方客户端输出直方图/计数器（含 # HELP/# TYPE），拼上手写的运行时快照指标
    head = generate_latest(_REGISTRY).decode("utf-8").rstrip("\n")
    lines = [head] if head else []
    lines += [
        "# HELP xuefeng_up 进程存活（恒为 1，探针能响应即为 up）",
        "# TYPE xuefeng_up gauge",
        "xuefeng_up 1",
        "# HELP xuefeng_requests_total 累计请求数",
        "# TYPE xuefeng_requests_total counter",
        f"xuefeng_requests_total {snap['requests']}",
        "# HELP xuefeng_errors_total 累计 5xx 错误数",
        "# TYPE xuefeng_errors_total counter",
        f"xuefeng_errors_total {snap['errors']}",
        "# HELP xuefeng_slow_requests_total 累计慢请求数",
        "# TYPE xuefeng_slow_requests_total counter",
        f"xuefeng_slow_requests_total {snap['slow']}",
        "# HELP xuefeng_request_avg_ms 平均请求耗时（毫秒）",
        "# TYPE xuefeng_request_avg_ms gauge",
        f"xuefeng_request_avg_ms {snap['avg_ms']}",
        "# HELP xuefeng_uptime_seconds 进程运行时长（秒）",
        "# TYPE xuefeng_uptime_seconds gauge",
        f"xuefeng_uptime_seconds {snap['uptime_seconds']}",
    ]
    return "\n".join(lines) + "\n"
