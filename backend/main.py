"""懂分帝 · Python 后端。

FastAPI 应用，提供：
  - GET  /api/health            健康检查 + 数据源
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

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from services import content as C
from services import admission as A
from services import control_lines as CL
from services import rank_tables as RT
from services import volunteer_limits as VL
from services import verify as V
from services import equiv_score as E
from services import recommend as R
from services import major_groups as MG
from services import school_lines as SL
from services import verdict as VD
from services import same_rank as SR
from services import employment as EM
from services import civil_service as CS
from services import observability as OBS
from services import db_config as DBC
from services import client_sync as CLS
from services import data_lineage as DL
from services import exam_authorities as EA
from services import military_graph as MGRAPH
from services import police_graph as PGRAPH
from services import military_scores as MSCORES
from db import init_db
from db import repository as repo
from routers import admin as admin_api

APP_VERSION = C.APP_VERSION

app = FastAPI(
    title="懂分帝 · 后端",
    description="就业确定性优先 + 开源资源 + P2 观点×数据交叉核验 API + 管理端",
    version=APP_VERSION,
)

# 允许前端跨域调用。默认放行本地开发端口，生产环境用
# XUEFENG_CORS_ORIGINS="https://a.example.com,https://b.example.com" 显式白名单，
# 避免 CORS 全开带来的数据被任意站点读取风险。
def _cors_origins() -> list[str]:
    raw = os.environ.get("XUEFENG_CORS_ORIGINS", "").strip()
    if raw == "*":
        return ["*"]
    if raw:
        return [o.strip() for o in raw.split(",") if o.strip()]
    return [
        "http://localhost:5173", "http://127.0.0.1:5173","http://172.0.100.168:5173", "http://172.0.100.88:5173",   # uni-app H5 dev
        "http://localhost:8000", "http://127.0.0.1:8000","http://172.0.100.168:8000", "http://172.0.100.88:8000",   # 本机后端 / 管理端
        "http://localhost:8080", "http://127.0.0.1:8080",
    ]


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


# 访问日志：每请求一个 request id + 一行 JSON（慢请求标 warn）
OBS.install(app)

# 启动先装载管理端落盘的数据库配置（backend/data/db_config.json），
# 再初始化数据库：建表 + 幂等播种（源文件未变则跳过）。
# 环境变量 XUEFENG_DATABASE_URL / XUEFENG_DB_PATH 优先级更高，部署态不会被页面配置覆盖。
DB_BOOT = {}
try:
    DBC.bootstrap()
    DB_BOOT = init_db()
    # D0：init_db 后把 content 模块级导出切换到 DB 权威源（import 期仅用种子引导）。
    C.reload_from_db()
except Exception as exc:  # 落库失败时仍可依赖 JSON 兜底对外服务
    DB_BOOT = {"error": f"{type(exc).__name__}: {exc}"}

# 公开 demo 部署（C1）时可用 XUEFENG_DISABLE_ADMIN=1 关掉管理端：
# 只保留只读的公开 API，避免把管理端控制台/默认口令暴露在公网上。
DISABLE_ADMIN = os.environ.get("XUEFENG_DISABLE_ADMIN", "").strip().lower() in ("1", "true", "yes")
if not DISABLE_ADMIN:
    app.include_router(admin_api.router)

_ADMIN_DIR = os.path.join(os.path.dirname(__file__), "admin")
if os.path.isdir(_ADMIN_DIR) and not DISABLE_ADMIN:
    app.mount("/admin", StaticFiles(directory=_ADMIN_DIR, html=True), name="admin")


@app.get("/", include_in_schema=False)
def root():
    if DISABLE_ADMIN:
        return {"app": "懂分帝 · 公开 API", "docs": "/docs", "health": "/api/health"}
    return RedirectResponse("/admin")


@app.get("/api/health")
def health():
    try:
        from db.database import active_url_source, database_url
        DBC_ACTIVE_URL = database_url()          # 运行期可切换，故每次现取
        DBC_SOURCE = active_url_source()
    except Exception:
        DBC_ACTIVE_URL, DBC_SOURCE = "", "unknown"
    try:
        db_counts = repo.university_counts()
        db_info = repo.db_info()
        db_ok = True
    except Exception:
        db_counts, db_info, db_ok = {}, {"active_year": None}, False
    try:
        school_lines = SL.coverage()
    except Exception:
        school_lines = {"total": 0, "years": []}
    try:
        sl_sources = SL.source_counts()
    except Exception:
        sl_sources = {"total": 0, "by_source": {}, "official": 0,
                      "estimated_real": 0, "provinces": [], "province_count": 0,
                      "has_official": False, "grade": "estimated_real"}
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
            "universities": db_counts.get("total", 0),
            "count_985": db_counts.get("count_985", 0),
            "count_211": db_counts.get("count_211", 0),
        },
        "school_lines": {"total": school_lines.get("total", 0),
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
                             "files": [f["file"] for f in landing.get("files", [])]},
                         "seed": {"available": seed_state.get("exists", False),
                                  "rows": seed_state.get("rows", 0),
                                  "sha256_ok": bool(seed_state.get("ok")),
                                  "compressed": str(seed_state.get("path", "")).endswith(".gz"),
                                  "size_kb": round(seed_state.get("size_bytes", 0) / 1024, 1)},
                         # S8-A：官方文件溯源台账
                         "official_sources": {"files": official_sources.get("count", 0),
                                              "rows": official_sources.get("rows", 0),
                                              "provinces": official_sources.get("provinces", [])},
                         # S8-B：证据门槛校准（各组合落在 full / thin / none 哪档）
                         "evidence_gate": {"combos": gate.get("combos", 0),
                                           "bands": gate.get("bands", {}),
                                           "thresholds": gate.get("thresholds", {})}},
        "pending_views": C.pending_reviews(),
        "observability": OBS.snapshot(recent=5),
        "admin_console": None if DISABLE_ADMIN else "/admin",
    }


@app.get("/api/data-lineage")
def data_lineage(province: str = Query("", max_length=32),
                 subject: str = Query("", max_length=32),
                 year: int | None = Query(None)):
    """A2 数据溯源明细：把管理端台账聚合成用户侧可看懂的一页。

    聚合 health 现成字段 + health_report 摘要，不重造轮子。
    province 过滤时下钻该省官方覆盖，并诚实标注「暂未导入官方投档表」。
    """
    return DL.lineage(province=province, subject=subject, year=year)


@app.get("/api/data-coverage")
def data_coverage():
    """B2 数据覆盖矩阵：逐年 × 逐省的一分一段表/省控线覆盖 + 缺口诚实分类。

    只读聚合，不触发抓取；供关于页与管理端展示「哪些数据有、哪些没有、为什么」。
    """
    return DL.coverage()


@app.get("/api/exam-authorities")
def exam_authorities():
    """G0 地基：31 省考试院权威源注册概况（官方域名合法性 + 第三方镜像标注）。"""
    return EA.coverage()


@app.get("/api/admission/control-line-years")
def control_line_years():
    """近五年官方省控线：可用年份、覆盖省份、来源链接（年度罗盘入口）。"""
    return CL.available_years()


@app.get("/api/admission/control-lines")
def control_lines(year: int, province: str = None):
    """近五年官方省控线按年查询（年度罗盘）。

    year：必填，2022–2026 之一；province：可选，限定单省。
    数据来自阳光高考逐年官方主表，含 source_url 可追溯，不含一分一段位次。
    """
    return CL.get_control_lines(year, province)


@app.get("/api/rank-tables")
def rank_tables_overview():
    """一分一段表覆盖概览：年份 × 省份 × 科类（官方成绩分段统计，按年落盘）。"""
    return {"years": RT.years()}


@app.get("/api/rank-tables/provinces")
def rank_tables_provinces():
    """31 省看板：适配器是否就绪 / 已落盘年份 / 上次同步结果（管理端一键同步的数据源）。"""
    import rank_sync

    return rank_sync.overview()


@app.get("/api/rank-tables/{year}/{province}")
def rank_table_doc(year: int, province: str):
    """单年单省完整一分一段表（含 source_url 溯源与顶部分数备注）。"""
    d = RT.doc(year, province)
    if not d:
        raise HTTPException(404, f"无 {province} {year} 年一分一段数据")
    return d


@app.get("/api/rank-tables/lookup")
def rank_table_lookup(year: int, province: str, subject: str, score: int):
    """分数 -> 位次（cum_ben=本科档累计、cum_zhuan=专科档累计，两档口径不同）。"""
    r = RT.lookup(year, province, subject, score)
    if not r:
        raise HTTPException(404, "无匹配数据（年份/省份/科类/分数超出覆盖）")
    return r


@app.get("/api/admission/volunteer-limit")
def volunteer_limit(province: str):
    """各省高考志愿个数上限（S10-B）：本科批/专科批配额 + 建议的 冲/稳/保 分布。

    数据来源阳光高考及各省考试院 2025 年规定，仅作填报参考；每年可能调整，
    正式填报以本省教育考试院当年规定为准。
    """
    r = VL.recommended_split(province)
    if not r:
        raise HTTPException(404, f"暂无 {province} 的志愿上限数据")
    return {"ok": True, "province": province, **r}


@app.get("/api/content")
def get_content():
    return {
        "APP_VERSION": C.APP_VERSION,
        "DATA_DATE": C.DATA_DATE,
        "QUESTIONS": C.QUESTIONS,
        "content_source": C.CONTENT_SOURCE,
        "admission_data_source": A.data_source(),
    }


@app.get("/api/content/bundle")
def get_content_bundle():
    """前端内容聚合端点：一次返回前端 ensureContent() 所需全部字段。

    数据全部来自行级表（content 模块从 majors/resources/questions/content_sources
    装配；school_graph/glossary 服务从各自行级表装配），用于替代前端打包的
    3 个 JSON。字段与前端 buildData() 对齐，MAJORS 为 list（与种子同形）。
    """
    from services import school_graph as SG, glossary as GL
    return {
        "ok": True,
        "APP_VERSION": C.APP_VERSION,
        "DATA_DATE": C.DATA_DATE,
        "QUESTIONS": C.QUESTIONS,
        "MAJORS": C.MAJORS,
        "RESOURCES": C.RESOURCES,
        "CONTENT_SOURCE": C.CONTENT_SOURCE,
        "SCHOOL_GRAPH": SG.all(),
        "GLOSSARY": GL.all(),
    }


@app.get("/api/majors")
def get_majors(cat: str = "all"):
    majors = C.MAJORS if cat == "all" else [m for m in C.MAJORS if m["cat"] == cat]
    return {"count": len(majors), "majors": majors}


@app.get("/api/resources")
def get_resources(cat: str = "all"):
    res = C.RESOURCES if cat == "all" else [r for r in C.RESOURCES if r["cat"] == cat]
    return {"count": len(res), "resources": res}


@app.get("/api/admission/search")
def admission_search(province: str, subject: str, user_rank: int, limit: int = 20):
    err = A.validate_user_rank(user_rank)
    if err:
        raise HTTPException(status_code=400, detail=err)
    result = A.search(province, subject, user_rank, limit)
    if not result["ok"]:
        raise HTTPException(status_code=404, detail=result["error"])
    repo.record_event("search", province=province, subject=subject, user_rank=user_rank)
    return result


@app.get("/api/universities")
def universities(province: str = None, tier: str = None, category: str = None,
                 level: str = None, q: str = None, nature: str = None,
                 limit: int = 500, offset: int = 0):
    """全国普通高等学校静态总表（教育部官方名单，2868 所：本科 1308 + 专科 1560）。

    可按 省(province)/层次(tier: 985|211|dfc)/门类(category)/办学层次(level: 本科|专科)/
    办学性质(nature)/校名(q) 筛选；分页 limit/offset，total_matched 为过滤后总数。
    """
    result = A.universities(province=province, tier=tier, category=category,
                            level=level, q=q, nature=nature, limit=limit, offset=offset)
    if not result["ok"]:
        raise HTTPException(status_code=404, detail=result["error"])
    return result


class VerifyRequest(BaseModel):
    province: str
    subject: str
    user_rank: int = Field(gt=0, le=A.MAX_USER_RANK, description="高考位次，必须为正整数")
    major_name: str


class VerifyBatchRequest(BaseModel):
    province: str
    subject: str
    user_rank: int = Field(gt=0, le=A.MAX_USER_RANK, description="高考位次，必须为正整数")
    major_names: list[str] = Field(default_factory=list, description=f"待核验专业名，最多 {V.MAX_BATCH} 个")


@app.post("/api/verify")
def verify(req: VerifyRequest):
    major = next((m for m in C.MAJORS if m["name"] == req.major_name), None)
    if not major:
        raise HTTPException(status_code=404, detail=f"未找到专业：{req.major_name}")
    result = V.verify_major_entry(req.province, req.subject, req.user_rank, major)
    if not result["ok"]:
        raise HTTPException(status_code=404, detail=result["error"])
    best = result.get("best_reachable") or {}
    repo.record_event("verify", province=req.province, subject=req.subject,
                      user_rank=req.user_rank, major_name=req.major_name,
                      alignment=result.get("alignment", ""), best_tier=best.get("tier", ""))
    return result


@app.post("/api/verify/batch")
def verify_batch(req: VerifyBatchRequest):
    """P1→P2 打通：一次核验多个专业（诊断画布的推荐方向 / 数据侧冲稳保列表）。

    结果按「冲突 → 需谨慎 → 一致」排序，让用户先看风险项。
    """
    names = [n.strip() for n in req.major_names if isinstance(n, str) and n.strip()]
    if not names:
        raise HTTPException(status_code=400, detail="major_names 不能为空")
    if len(names) > V.MAX_BATCH:
        raise HTTPException(status_code=400, detail=f"单次最多核验 {V.MAX_BATCH} 个专业")

    index = {m["name"]: m for m in C.MAJORS}
    picked = [n for n in names if n in index]
    unknown = [n for n in names if n not in index]
    if not picked:
        raise HTTPException(status_code=404, detail=f"未找到专业：{unknown[0]}")

    result = V.verify_many(req.province, req.subject, req.user_rank,
                           [index[n] for n in picked])
    if not result["ok"]:
        raise HTTPException(status_code=400, detail=result["error"])
    if unknown:
        result["unknown"] = unknown

    for r in result["results"]:
        best = r.get("best_reachable") or {}
        repo.record_event("verify", province=req.province, subject=req.subject,
                          user_rank=req.user_rank, major_name=r["major"],
                          alignment=r["reachability"], best_tier=best.get("tier", ""))
    s = result["summary"]
    repo.record_event("verify_batch", province=req.province, subject=req.subject,
                      user_rank=req.user_rank, major_name=f"{len(result['results'])}个专业",
                      alignment=f"不可及{s['out_of_reach']}/低{s['low']}/一本{s['mid']}/高{s['high']}")
    return result


# ---------------------------------------------------------------- 等位分换算（C2）

@app.get("/api/equiv/years")
def equiv_years(province: str, subject: str):
    """某省/科类可用年份：官方省控线年 + 估算基线年 + 可选的一分一段表年。"""
    return {"ok": True, "province": province, "subject": subject,
            "years": E.available_years(province, subject)}


@app.get("/api/equiv/curve")
def equiv_curve(province: str, subject: str, year: int = Query(..., ge=2000, le=2100)):
    """某年「位次 → 分数」锚点曲线（一分一段的稀疏近似）。"""
    r = E.curve(province, subject, year)
    if not r["ok"]:
        raise HTTPException(status_code=404, detail=r["error"])
    return r


@app.get("/api/equiv/convert")
def equiv_convert(province: str, subject: str,
                  year: int = Query(..., ge=2000, le=2100),
                  target_year: int = Query(..., ge=2000, le=2100),
                  score: float = Query(None, ge=0, le=750),
                  rank: int = Query(None, ge=1, le=A.MAX_USER_RANK),
                  method: str = Query("rank", pattern="^(rank|percentile)$")):
    """跨年等位分换算：分数/位次 → 目标年的等效分数与位次。

    score 与 rank 至少给一个（同时给出以 rank 为准）。
    method=rank（同位次等效分，默认）或 percentile（按考生规模归一，需 cohort_size）。
    """
    r = E.convert(province, subject, year, target_year, score=score, rank=rank, method=method)
    if not r["ok"]:
        code = 404 if "暂无" in r["error"] else 400
        raise HTTPException(status_code=code, detail=r["error"])
    repo.record_event("equiv", province=province, subject=subject,
                      user_rank=r["from"]["rank"], alignment=f"{year}->{target_year}")
    return r


# ---------------------------------------------------------------- 结论（决策入口）

@app.get("/api/verdict")
def verdict(province: str, subject: str,
            user_rank: int = Query(..., gt=0, le=A.MAX_USER_RANK)):
    """位次 → 一句判断 + 放弃/主攻/保底三个动作。

    与 `/api/recommend/schools` 的区别：那个给「池子」，这个给「结论」。
    结论页不铺口径，来源与沿用年份收在 basis 一行。
    """
    r = VD.build(province=province, subject=subject, user_rank=user_rank)
    if not r["ok"]:
        code = 404 if "暂无" in r["error"] else 400
        raise HTTPException(status_code=code, detail=r["error"])
    repo.record_event("verdict", province=province, subject=subject, user_rank=user_rank,
                      best_tier=r.get("case") or "")
    return r


# ---------------------------------------------------------------- 院校推荐（A3）

@app.get("/api/recommend/schools")
def recommend_schools(province: str, subject: str,
                      user_rank: int = Query(..., gt=0, le=A.MAX_USER_RANK),
                      major_name: str = None,
                      limit: int = Query(12, ge=1, le=R.MAX_LIMIT),
                      nature: str = None, category: str = None, q: str = None,
                      prefer_local: bool = True):
    """按位次给出 冲/稳/保 三档院校清单（教育部 2868 所名单 + 各省批次门槛位次）。"""
    r = R.recommend_schools(province=province, subject=subject, user_rank=user_rank,
                            major_name=major_name, limit=limit, nature=nature,
                            category=category, q=q, prefer_local=prefer_local)
    if not r["ok"]:
        code = 404 if "暂无" in r["error"] else 400
        raise HTTPException(status_code=code, detail=r["error"])
    top = next((t for t in r["tiers"] if t["level"] != "不可及"), None)
    repo.record_event("recommend", province=province, subject=subject, user_rank=user_rank,
                      major_name=major_name or "", best_tier=top["tier"] if top else "")
    return r


# ---------------------------------------------------------------- 院校专业组（P4）

@app.get("/api/major-groups/universities")
def major_group_universities(province: str = None, level: str = None,
                             only_985: bool = False, only_211: bool = False,
                             q: str = None,
                             limit: int = Query(30, ge=1, le=100)):
    """院校选择器：按省 / 本科专科 / 985·211 / 关键字筛选（含类别与类别来源）。"""
    return MG.list_universities(province=province, level=level, only_985=only_985,
                                only_211=only_211, q=q, limit=limit)


@app.get("/api/major-groups")
def major_groups(university: str, subject: str = "物理类"):
    """推导某院校的「院校专业组」结构：按专业选科要求聚组，返回是否可报。

    数据为规则推导（estimated），非官方公布的专业组划分。
    """
    r = MG.groups_for(university=university, subject=subject)
    if not r["ok"]:
        raise HTTPException(status_code=404, detail=r["error"])
    repo.record_event("major_groups", province=r["university"].get("province") or "",
                      subject=r["student_subject"], major_name=university,
                      best_tier=f"{r['eligible_groups']}/{r['total_groups']}")
    return r


# ---------------------------------------------------------------- 院校投档线（D1）

@app.get("/api/school-lines")
def school_lines(province: str, subject: str, university: str = None,
                 year: int = None, limit: int = Query(100, ge=1, le=1000)):
    """院校投档线查询：某省/科类下逐校（可到专业组）的最低分与最低位次。

    数据来自管理端导入的各省投档表；未导入时返回空列表（前端应回退到层次估算）。
    """
    return SL.lines_for(province=province, subject=subject, university=university,
                        year=year, limit=limit)


@app.get("/api/school-lines/coverage")
def school_lines_coverage():
    """院校投档线覆盖概况：按年份统计行数、覆盖省份与院校数。"""
    return SL.coverage()


# ---------------------------------------------------------------- 同分去向（S1）

@app.get("/api/same-rank/schools")
def same_rank_schools(province: str, subject: str,
                      rank: int = Query(..., gt=0, le=A.MAX_USER_RANK),
                      year: int = Query(None, ge=2000, le=2100),
                      delta: int = Query(3000, ge=500, le=50000),
                      limit: int = Query(30, ge=1, le=100)):
    """同分去向：按位次区间查「同分考生实际去了哪些院校」（复用投档线，零新数据源）。

    年份缺省取该省最新有数据的年份；每行标注 official / estimated_real 口径。
    """
    r = SR.schools_near_rank(province, subject, rank, year=year, delta=delta, limit=limit)
    if not r["ok"]:
        raise HTTPException(404, r["error"])
    repo.record_event("same_rank", province=province, subject=subject, user_rank=rank)
    return r


@app.get("/api/same-rank/coverage")
def same_rank_coverage():
    """同分去向可用性：哪些省/年份有逐校投档线。"""
    return SR.coverage()


# ---------------------------------------------------------------- 前端按需同步（受控）
class ClientSyncRequest(BaseModel):
    target: str = Field(..., description="同步目标：rank_table / school_lines / admission")
    province: str = Field("", max_length=16, description="省份（rank_table 必填）")
    year: int | None = Field(None, ge=2015, le=2030, description="年份（rank_table 可选）")


@app.get("/api/client-sync/catalog")
def client_sync_catalog():
    """前端按需同步：返回可同步的数据类与开关/限流状态（只读，前端据此决定显示按钮）。"""
    return CLS.catalog()


@app.post("/api/client-sync")
def client_sync(req: ClientSyncRequest, request: Request):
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
        raise HTTPException(status_code=500, detail="同步失败，请稍后重试或联系管理员")


@app.get("/api/employment/jobs")
def employment_jobs(major: str = Query(..., min_length=1, max_length=64)):
    """查就业：某专业的职业族 + 岗位清单（精确匹配 major）。"""
    return EM.jobs_of(major)


@app.get("/api/employment/families")
def employment_families():
    """查就业：全部职业族 + 收录专业数（供筛选器）。"""
    return EM.families()


@app.get("/api/employment/majors")
def employment_majors(job: str = Query(..., min_length=1, max_length=64),
                     limit: int = Query(50, ge=1, le=200)):
    """查就业反向：某岗位可来自哪些专业（子串匹配岗位名）。"""
    return EM.majors_of(job, limit=limit)


@app.get("/api/employment/paths")
def employment_paths():
    """查就业全量映射：供图谱页一次加载按 major 建 map（避免 N+1 请求）。"""
    return EM.paths()


@app.get("/api/civil-service/overview")
def civil_overview(exam: str = Query("国考", max_length=16)):
    """查考公：国考招录总览（各年度招录/报名/报录比，可溯源）。"""
    r = CS.overview(exam)
    if not r["ok"]:
        raise HTTPException(404, r["error"])
    repo.record_event("civil_service")
    return r


@app.get("/api/civil-service/by-major")
def civil_by_major(major: str = Query(..., min_length=1, max_length=64)):
    """查考公：具体专业 → 所属招录大类的招录规模（业绩粒度诚实标注）。"""
    r = CS.by_major(major)
    if not r["ok"]:
        raise HTTPException(404, r["error"])
    repo.record_event("civil_service", major_name=major)
    return r


@app.get("/api/civil-service/ranking")
def civil_ranking(scope: str = Query("major", pattern="^(major|position|summary)$"),
                  year: int = Query(2026, ge=2000, le=2100),
                  limit: int = Query(20, ge=1, le=100)):
    """查考公：按招录人数排行（热门专业大类 / 地区 / 职位）。"""
    r = CS.ranking(scope, year, limit)
    if not r["ok"]:
        raise HTTPException(404, r["error"])
    repo.record_event("civil_service", subject=scope)
    return r


@app.get("/api/military/graph")
def military_graph():
    """军校图谱：按军种分组的 22 所招生军校（阳光高考/考试院/公众号三源核实）。

    每所带官方详情页/来源链接、别名、985/211 身份、资格提示；提前批特殊口径，
    位次仅供参考，不做"你能上军校"的断言。
    """
    return MGRAPH.graph()


@app.get("/api/military/scores")
def military_scores(year: str = "", province: str = "", candidate_type: str = ""):
    """军校录取分（生长军官学员×选考科目×最高/平均/最低/特控线）。

    无官方原表时为空并显示待核；每条带契约档与特控线交叉校验结果。
    """
    return {"ok": True, "rows": MSCORES.query(year, province, candidate_type),
            "coverage": MSCORES.coverage()}


@app.get("/api/police/graph")
def police_graph():
    """公安院校图谱：公安类（公安联考）+ 司法类（司法联考）分组。

    公安属教育部名单用真实标识码，官网/详情链接可点可审计；更名旧名作别名；
    资格提示来自特殊招生配置，不做"能当警察"的断言。
    """
    return PGRAPH.graph()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)
