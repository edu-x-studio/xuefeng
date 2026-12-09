"""懂分帝 · Python 后端。

FastAPI 应用，提供：
  - GET  /api/health            健康检查 + 数据源（完整快照，向后兼容）
  - GET  /api/health/live       存活探针（不查 DB）
  - GET  /api/health/ready      就绪探针（DB + 种子，不可用 503）
  - GET  /metrics               Prometheus 文本指标
  - GET  /api/content           单一数据源（版本/问卷）
  - GET  /api/majors            专业图谱（含视图/偏见校正）
  - GET  /api/resources         开源资源中心
  - GET  /api/admission/search  按位次筛 冲/稳/保 可达专业（数据侧）
  - GET  /api/universities      全国普通高等学校静态总表（2868 所：本科 1308 + 专科 1560）
  - POST /api/verify            观点×数据 交叉核验（P2 核心）
  - POST /api/verify/batch      批量交叉核验（P1→P2 打通：画布推荐方向一次算完）
  - GET  /api/equiv/years       等位分换算：某省/科类可用的年份与数据源
  - GET  /api/equiv/curve       等位分换算：某年「位次→分数」锚点曲线
  - GET  /api/equiv/convert     等位分换算：分数/位次 跨年换算（rank / percentile 两法）
  - GET  /api/verdict           结论：位次 → 一句判断 + 放弃/主攻/保底三个动作（决策入口）
  - GET  /api/recommend/schools 院校推荐：按位次给出 冲/稳/保 院校清单（A3）
  - GET  /api/major-groups/universities 院校选择器（按省/层次/985/211/关键字）
  - GET  /api/major-groups     新高考「院校专业组」推导（专业选科要求 × 院校类别专业池）
  - GET  /api/school-lines     院校投档线（逐校真实数据，D1 导入后可用）
  - GET  /api/school-lines/coverage 院校投档线覆盖概况
  - /api/admin/*                管理端：登录、看板、数据浏览、同步、导出
  - /admin                      管理端控制台（Vue3 + Element Plus）

数据默认落库到 SQLite（backend/data/xuefeng.db），由 db/seed.py 从 JSON 幂等播种。

运行：uvicorn main:app --reload --port 8000
文档：http://localhost:8000/docs
"""

import os
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from db import init_db
from db import repository as repo
from routers import admin as admin_api
from schemas import HealthOut
from services import admission as A
from services import content as C
from services import db_config as DBC
from services import errors as ERR
from services import observability as OBS
from services import school_lines as SL
from services.config import settings

APP_VERSION = C.APP_VERSION

# 启动期数据库状态（供排障/健康检查读取；lifespan 每次启动刷新）
DB_BOOT: dict[str, Any] = {}


def bootstrap() -> dict[str, Any]:
    """装载数据库配置并初始化：建表 → 迁移 → 幂等播种 → 切换 content 权威源。

    G10：从 import 期搬到 lifespan。理由有三：
    1. import main 不该有「建库 + 播种 1.4 万行」的副作用（CLI/代码生成/测试都会被拖慢，
       还可能意外建出库文件）；
    2. gunicorn --preload 会在 fork 前执行 import，Engine/连接会跨进程继承，属于隐性雷；
    3. 迁移失败必须让启动失败（fail-fast），而不是在 import 时被 try 吞掉继续跑。
    """
    global DB_BOOT
    DBC.bootstrap()
    DB_BOOT = init_db()
    # D0：init_db 后把 content 模块级导出切换到 DB 权威源（import 期仅用种子引导）。
    C.reload_from_db()
    _warn_default_password()
    return DB_BOOT


def _warn_default_password() -> None:
    """初始口令未改时大声告警：这是公网部署最常见的失守点。"""
    if settings.disable_admin:
        return
    import logging

    try:
        from services import admin_auth as AUTH

        if AUTH.default_password_in_use():
            logging.getLogger("xuefeng.security").warning(
                "管理端仍在使用初始口令（账号 %s）：任何能访问 /admin 的人都能改数据。"
                "请立即登录修改密码，或设置 XUEFENG_ADMIN_PASSWORD。",
                settings.admin_user,
            )
    except Exception:  # noqa: BLE001 - 告警失败不影响启动
        pass


@asynccontextmanager
async def lifespan(_app: FastAPI):
    bootstrap()
    yield


app = FastAPI(
    title="懂分帝 · 后端",
    description="就业确定性优先 + 开源资源 + P2 观点×数据交叉核验 API + 管理端",
    version=APP_VERSION,
    lifespan=lifespan,
)

# 统一错误响应契约：detail 原文保留 + 新增 code/ok/error（前端零改动）
ERR.install(app)


# 允许前端跨域调用。默认放行本地开发端口，生产环境用
# XUEFENG_CORS_ORIGINS="https://a.example.com,https://b.example.com" 显式白名单，
# 避免 CORS 全开带来的数据被任意站点读取风险。
def _cors_origins() -> list[str]:
    # 解析逻辑已收敛到 services.config；保留函数壳供测试/外部引用
    return settings.cors_origin_list


CORS_ORIGINS = _cors_origins()

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


# 管理端静态资源禁缓存：免构建 Vue ESM 若被浏览器启发式缓存，pull 新代码后
# 仍会加载旧的 main.js/vue.js，典型症状是 "does not provide an export named ..." 整页空白。
# no-cache 让浏览器每次向服务器校验（变了拿 200、没变拿 304），兼顾正确性与带宽。
@app.middleware("http")
async def _admin_no_cache(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path == "/admin" or path.startswith("/admin/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


@app.middleware("http")
async def _export_privacy(request: Request, call_next):
    """导出链接支持 ?token=（浏览器直接下载带不了 header），
    代价是 URL 可能进访问日志/Referer。这里至少掐掉 Referer 外泄链路，并禁止缓存。"""
    response = await call_next(request)
    if request.url.path.startswith("/api/admin/export/"):
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
    return response


# 访问日志：每请求一个 request id + 一行 JSON（慢请求标 warn）
OBS.install(app)

# 数据库初始化已移入 lifespan（见上方 bootstrap）：import 不再有副作用。
# 环境变量 XUEFENG_DATABASE_URL / XUEFENG_DB_PATH 优先级更高，部署态不会被页面配置覆盖。

# 公开 demo 部署（C1）时可用 XUEFENG_DISABLE_ADMIN=1 关掉管理端：
# 只保留只读的公开 API，避免把管理端控制台/默认口令暴露在公网上。
DISABLE_ADMIN = settings.disable_admin
if not DISABLE_ADMIN:
    app.include_router(admin_api.router)

_ADMIN_DIR = os.path.join(os.path.dirname(__file__), "admin")
if os.path.isdir(_ADMIN_DIR) and not DISABLE_ADMIN:
    app.mount("/admin", StaticFiles(directory=_ADMIN_DIR, html=True), name="admin")


# 公开 API 路由按业务域拆分到 routers/public/（G5）；路径契约不变。

from routers.public import (
    admission,
    content,
    employment,
    graph,
    meta,
    school,
    sync,
    verify,
)
from routers.public import (
    health as health_probe,
)

app.include_router(health_probe.router)  # G9: /api/health/live|ready + /metrics
app.include_router(meta.router)
app.include_router(admission.router)
app.include_router(content.router)
app.include_router(verify.router)
app.include_router(graph.router)
app.include_router(school.router)
app.include_router(sync.router)
app.include_router(employment.router)


@app.get("/", include_in_schema=False)
def root() -> Any:
    if DISABLE_ADMIN:
        return {"app": "懂分帝 · 公开 API", "docs": "/docs", "health": "/api/health"}
    return RedirectResponse("/admin")


def _default_password_flag() -> bool:
    try:
        from services import admin_auth as AUTH

        return AUTH.default_password_in_use()
    except Exception:  # noqa: BLE001
        return False


@app.get("/api/health", response_model=HealthOut, response_model_exclude_unset=True)
def health() -> dict[str, Any]:
    try:
        from db.database import active_url_source, database_url

        DBC_ACTIVE_URL = database_url()  # 运行期可切换，故每次现取
        DBC_SOURCE = active_url_source()
    except Exception:
        DBC_ACTIVE_URL, DBC_SOURCE = "", "unknown"
    try:
        from services import university_stats as US

        # S13：院校数统一取统计出口；数据库连通性仍由 repo.db_info 判定。
        ustats = US.summary()
        db_info = repo.db_info()
        db_ok = True
    except Exception:
        ustats, db_info, db_ok = {}, {"active_year": None}, False
    try:
        school_lines = SL.coverage()
    except Exception:
        school_lines = {"total": 0, "years": []}
    try:
        sl_sources = SL.source_counts()
    except Exception:
        sl_sources = {
            "total": 0,
            "by_source": {},
            "official": 0,
            "estimated_real": 0,
            "provinces": [],
            "province_count": 0,
            "has_official": False,
            "grade": "estimated_real",
        }
    # S7-A：官方逐校投档线落地区是否就绪、有多少行待落库
    try:
        landing = SL.official_landing_rows()
    except Exception:
        landing = {"dir_exists": False, "accepted_count": 0, "rejected_count": 0, "files": []}
    # S7-B：自托管种子的完整性与体积
    try:
        seed_state = SL.verify_seed()
    except Exception:
        seed_state = {"exists": False, "ok": False, "rows": 0, "sha256": "", "size_bytes": 0}
    # S8-A：官方文件溯源台账（几个文件 / 多少行 / 覆盖哪些省）
    try:
        official_sources = SL.official_registry()
    except Exception:
        official_sources = {"count": 0, "rows": 0, "provinces": [], "files": []}
    # S8-B：证据门槛校准台账（各 (省/科类) 落哪一档）
    try:
        from services.verify import gate_profile

        gate = gate_profile()
    except Exception:
        gate = {"combos": 0, "bands": {"full": 0, "thin": 0, "none": 0}, "thresholds": {}}
    return {
        "status": "ok",
        "version": APP_VERSION,
        "data_date": C.DATA_DATE,
        "admission_data_source": A.data_source(),
        "official_provinces": A.official_coverage(),
        "active_year": db_info.get("active_year"),
        "majors": len(C.MAJORS),
        "resources": len(C.RESOURCES),
        "cors_origins": CORS_ORIGINS,
        "database": {
            "enabled": db_ok,
            "dialect": DBC._dialect_of_url(DBC_ACTIVE_URL),
            "url": DBC._mask_url(DBC_ACTIVE_URL),
            "config_source": DBC_SOURCE,
            "size_kb": db_info.get("size_kb", 0),
            "universities": ustats.get("total", 0),
            "national_count": ustats.get("national_count", 0),
            "count_985": ustats.get("is_985", 0),
            "count_211": ustats.get("is_211", 0),
            "degraded": ustats.get("degraded", False),
        },
        "school_lines": {
            "total": school_lines.get("total", 0),
            "years": [y["year"] for y in school_lines.get("years", [])],
            "official": sl_sources.get("official", 0),
            "estimated_real": sl_sources.get("estimated_real", 0),
            "provinces": sl_sources.get("province_count", 0),
            "grade": sl_sources.get("grade", "estimated_real"),
            "has_official": sl_sources.get("has_official", False),
            "official_coverage": sl_sources.get("official_coverage", {}),
            "official_landing": {
                "dir_ready": landing.get("dir_exists", False),
                "pending_rows": landing.get("accepted_count", 0),
                "rejected_rows": landing.get("rejected_count", 0),
                "files": [f["file"] for f in landing.get("files", [])],
            },
            "seed": {
                "available": seed_state.get("exists", False),
                "rows": seed_state.get("rows", 0),
                "sha256_ok": bool(seed_state.get("ok")),
                "compressed": str(seed_state.get("path", "")).endswith(".gz"),
                "size_kb": round(seed_state.get("size_bytes", 0) / 1024, 1),
            },
            # S8-A：官方文件溯源台账
            "official_sources": {
                "files": official_sources.get("count", 0),
                "rows": official_sources.get("rows", 0),
                "provinces": official_sources.get("provinces", []),
            },
            # S8-B：证据门槛校准（各组合落在 full / thin / none 哪档）
            "evidence_gate": {
                "combos": gate.get("combos", 0),
                "bands": gate.get("bands", {}),
                "thresholds": gate.get("thresholds", {}),
            },
        },
        "pending_views": C.pending_reviews(),
        "security": {"default_password": _default_password_flag()},
        "observability": OBS.snapshot(recent=5),
        "admin_console": None if DISABLE_ADMIN else "/admin",
    }
