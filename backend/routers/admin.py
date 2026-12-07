"""管理端 API：登录鉴权、数据看板、院校/基线检索、数据同步、日志与导出。"""

from __future__ import annotations

import contextlib
import csv
import io
import json
import os
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from db import repository as repo
from db import seed as seed_mod
from db.database import session_scope
from db.models import AdminUser, ContentSource, DataChange, Major, Question, Resource
from services import acquisition as ACQ
from services import admin_auth as auth
from services import admission as A
from services import data_quality as DQ
from services import data_sync as DS
from services import data_versions as DV
from services import db_config as DBC
from services import school_lines as SL
from services import source_archive as SA

router = APIRouter(prefix="/api/admin", tags=["admin"])

TARGET_LABEL = {
    "universities": "院校总表（教育部 2868 所 + 985/211 权威清单）",
    "admission": "录取基线（31 省估算 + 11 省官方覆盖）",
    "content": "内容数据（专业图谱 / 开源资源）",
    "admin": "管理员账号与密钥",
    "ingest_baseline": "重新生成录取基线（gaokao-advisor 参数）",
    "build_universities": "重新构建全国院校总表（教育部名单）",
}


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


class SyncRequest(BaseModel):
    targets: list[str] = Field(default_factory=lambda: ["universities", "admission", "content"])
    force: bool = False
    refresh: bool = False  # pipeline 目标：拉取上游最新数据后再生成


# ---------------------------------------------------------------- 数据版本


class CloneRequest(BaseModel):
    from_year: int = Field(ge=2000, le=2100)
    to_year: int = Field(ge=2000, le=2100)
    dataset: str = "admission"
    note: str = ""


class PublishRequest(BaseModel):
    dataset: str = "admission"
    force: bool = False
    note: str = ""


class RollbackRequest(BaseModel):
    dataset: str = "admission"
    reason: str = ""


class BaselinePatch(BaseModel):
    min_score: int | None = None
    min_rank: int | None = None
    data_source: str | None = None
    line: str | None = None
    school: str | None = None
    source_url: str | None = None
    source_year: int | None = None
    carried: bool | None = None
    reason: str = ""
    publish: bool = False


class BaselineCreate(BaseModel):
    year: int
    province: str
    subject: str
    tier: str
    min_score: int
    min_rank: int
    data_source: str | None = "estimated"
    line: str | None = ""
    school: str | None = ""
    source_url: str | None = ""
    source_year: int | None = None
    carried: bool = False
    reason: str = ""


# ---------------------------------------------------------------- 鉴权


@router.post("/login")
def login(req: LoginRequest, request: Request):
    """账号密码登录：失败限流锁定（默认 5 次/5 分钟 → 锁 15 分钟），成功/失败均留审计。"""
    ip = (request.client.host if request.client else "") or ""
    ua = request.headers.get("user-agent", "")
    result = auth.login(req.username, req.password, ip=ip, user_agent=ua)
    if not result["ok"]:
        detail = result.get("detail", "用户名或密码错误")
        if result.get("reason") == "locked":
            raise HTTPException(
                status_code=429,
                detail=detail,
                headers={"Retry-After": str(int(result.get("retry_after", 60)))},
            )
        raise HTTPException(status_code=401, detail=detail)
    token = auth.create_token(
        result["user"]["username"], result["user"]["role"], pwd=result.get("pwd")
    )
    return {"ok": True, "user": result["user"], **token}


@router.get("/login-attempts")
def login_attempts(limit: int = 50, admin: dict = Depends(auth.require_admin)):
    """最近登录审计（成功/失败/锁定），用于排查异常登录。"""
    return {"ok": True, "rows": auth.recent_attempts(max(1, min(limit, 200)))}


@router.get("/me")
def me(admin: dict = Depends(auth.require_admin)):
    return {"ok": True, "user": auth.admin_profile(admin["username"])}


@router.post("/change-password")
def change_password(
    req: ChangePasswordRequest, request: Request, admin: dict = Depends(auth.require_admin)
):
    """改密后旧令牌立即失效；响应返回新令牌，页面可直接续用。"""
    ip = (request.client.host if request.client else "") or ""
    result = auth.change_password(admin["username"], req.old_password, req.new_password, ip=ip)
    profile = auth.admin_profile(admin["username"])
    token = auth.create_token(profile["username"], profile["role"], pwd=result["pwd"])
    return {"ok": True, "message": "密码已更新，旧登录已全部失效", "user": profile, **token}


# ---------------------------------------------------------------- 数据库配置（S9-A）


class DbConfigRequest(BaseModel):
    """多数据库配置。``password`` 留空且目标库未变时表示沿用已保存口令。"""

    dialect: str = "sqlite"
    mode: str = "form"  # form：按字段拼装 | url：直接填连接串
    host: str = ""
    port: int | None = None
    database: str = ""
    username: str = ""
    password: str = ""
    path: str = ""
    url: str = ""
    ssl: bool = False
    seed: bool = True  # apply 时是否立即播种（默认：配置成功即落盘数据）


@router.get("/db-config")
def db_config_state(admin: dict = Depends(auth.require_admin)):
    """当前数据库配置（口令掩码）+ 各方言驱动可用性 + 上次应用结果。"""
    return DBC.state()


@router.post("/db-config/test")
def db_config_test(req: DbConfigRequest, admin: dict = Depends(auth.require_admin_ready)):
    """只试连：不改配置、不切换、不落盘。"""
    try:
        result = DBC.test_connection(req.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": result["ok"], **result}


@router.post("/db-config/apply")
def db_config_apply(req: DbConfigRequest, admin: dict = Depends(auth.require_admin_ready)):
    """试连 → 落盘配置 → 切换连接 → 建表迁移播种（立即初始化并落盘数据）。"""
    try:
        result = DBC.apply_config(
            req.model_dump(), seed=req.seed, username=admin.get("username", "")
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not result.get("ok"):
        # 连通性/初始化失败都以 400 返回，附修复提示；服务仍停在原库上
        raise HTTPException(
            status_code=400,
            detail=result.get("error") or "配置失败",
            headers={"X-Db-Hint": (result.get("hint") or "")[:200]},
        )
    return {"ok": True, "message": "数据库已切换并完成初始化播种", **result}


@router.post("/db-config/reset")
def db_config_reset(admin: dict = Depends(auth.require_admin_ready)):
    """恢复默认 SQLite：清除落盘配置并重新初始化。"""
    result = DBC.reset_to_default(username=admin.get("username", ""))
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error") or "恢复默认失败")
    return {"ok": True, "message": "已恢复默认 SQLite 数据库", **result}


# ---------------------------------------------------------------- 看板


def _source_signatures() -> dict:
    return {
        "universities": seed_mod._signature(
            os.path.join(seed_mod.DATA_DIR, "universities_national.json"),
            os.path.join(seed_mod.DATA_DIR, "universities.json"),
        ),
        "admission": seed_mod._signature(
            os.path.join(seed_mod.DATA_DIR, "admission_real_baseline.json"),
            os.path.join(seed_mod.DATA_DIR, "admission_official_2024.json"),
        ),
        "content": seed_mod._signature(os.path.join(seed_mod.SHARED_DIR, "content.json")),
    }


def _pending_sync(sigs: dict | None = None) -> list[str]:
    sigs = sigs or _source_signatures()
    pending = []
    with session_scope() as s:
        for target, sig in sigs.items():
            from db.models import Setting

            row = s.get(Setting, f"seed_sig:{target}")
            if row is None or row.value != sig:
                pending.append(target)
    return pending


@router.get("/overview")
def overview(admin: dict = Depends(auth.require_admin)):
    counts = repo.university_counts()
    content = repo.content_counts()
    queries = repo.query_stats()
    db_info = repo.db_info()
    coverage = repo.official_coverage()
    pending = _pending_sync()
    jobs = repo.recent_jobs(6)

    # A3：看板口径改用真实地基/官方资产，不再硬编码旧数（majors==38 等）
    from services import foundation as FD
    from services import official_assets as OA

    foundation = FD.overview()
    official = OA.overview()
    fdata = {i["key"]: (i.get("data") or {}) for i in foundation["items"]}
    major_total = fdata.get("major_catalog", {}).get("total", 0) or content["majors"]
    elite_985 = fdata.get("unified_universities", {}).get("elite_985", 0) or counts["count_985"]

    profile = auth.admin_profile(admin["username"])
    checks = [
        {
            "key": "db",
            "label": "数据库连接",
            "status": "ok",
            "detail": f"{db_info['path']} · {db_info['size_kb']} KB",
        },
        {
            "key": "universities",
            "label": "院校总表",
            "status": "ok" if counts["total"] == 2868 else "warn",
            "detail": f"{counts['total']} 所（本科 {counts['count_benke']} / 专科 {counts['count_zhuanke']}）",
        },
        {
            "key": "elite",
            "label": "985/211 权威清单",
            "status": "ok" if elite_985 >= 39 and counts["count_211"] >= 112 else "warn",
            "detail": f"985 {elite_985} 所 · 211 {counts['count_211']} 所（院校统一 ID 口径）",
        },
        {
            "key": "baselines",
            "label": "录取基线",
            "status": "ok" if db_info["active_rows"] >= 280 else "warn",
            "detail": f"{db_info['active_year']} 年生效版本 {db_info['active_rows']} 行"
            f"（官方 {db_info['official_rows']} / 估算 {db_info['estimated_rows']}；全库 {db_info['baseline_rows']} 行）",
        },
        {
            "key": "official",
            "label": "官方数据覆盖",
            "status": "ok" if coverage else "warn",
            "detail": f"{len(coverage)} 省：{'、'.join(coverage) if coverage else '未接入'}",
        },
        {
            "key": "content",
            "label": "内容数据",
            "status": "ok" if major_total > 0 else "warn",
            "detail": f"专业目录 {major_total} · 资源 {content['resources']}（专业目录 G3b 口径）",
        },
        {
            "key": "foundation",
            "label": "数据地基完整性",
            "status": "ok" if foundation["ok_count"] == foundation["total"] else "warn",
            "detail": f"G0–G4 九类地基 {foundation['ok_count']}/{foundation['total']} 正常",
        },
        {
            "key": "official_assets",
            "label": "官方资产登记",
            "status": "ok" if official["with_source"] == official["total"] else "warn",
            "detail": f"考公/志愿数/就业/投档源 {official['total']} 类，{official['with_source']} 类带可点来源",
        },
        {
            "key": "contract",
            "label": "数据契约合规",
            "status": "ok"
            if fdata.get("data_contract", {}).get("estimated_real_is_fact") is False
            else "warn",
            "detail": "五档契约 "
            + " / ".join(fdata.get("data_contract", {}).get("tiers", []))
            + "；estimated_real 非事实层",
        },
        {
            "key": "sync",
            "label": "数据同步状态",
            "status": "warn" if pending else "ok",
            "detail": ("待同步：" + "、".join(TARGET_LABEL.get(p, p) for p in pending))
            if pending
            else "所有数据源均为最新",
        },
        {
            "key": "password",
            "label": "管理员密码",
            "status": "warn" if profile.get("must_change_password") else "ok",
            "detail": "仍为初始密码，建议立即修改"
            if profile.get("must_change_password")
            else "已修改",
        },
    ]

    level_dist = [
        {"name": "本科", "value": counts["count_benke"]},
        {"name": "专科", "value": counts["count_zhuanke"]},
    ]
    non_985_211 = max(0, counts["count_211"] - counts["count_985"])
    tier_dist = [
        {"name": "985", "value": counts["count_985"]},
        {"name": "211（非985）", "value": non_985_211},
        {"name": "普通本科", "value": max(0, counts["count_benke"] - counts["count_211"])},
        {"name": "高职专科", "value": counts["count_zhuanke"]},
    ]

    return {
        "ok": True,
        "admin": {
            "username": admin["username"],
            "must_change_password": profile.get("must_change_password"),
        },
        "kpis": {
            "universities": counts["total"],
            "benke": counts["count_benke"],
            "zhuanke": counts["count_zhuanke"],
            "elite_985": counts["count_985"],
            "elite_211": counts["count_211"],
            "majors": major_total,
            "resources": content["resources"],
            "foundation_ok": foundation["ok_count"],
            "foundation_total": foundation["total"],
            "official_asset_types": official["total"],
            "official_asset_with_source": official["with_source"],
            "queries_today": queries["today"],
            "queries_week": queries["week"],
            "queries_total": queries["total"],
            "official_provinces": len(coverage),
            "official_rows": db_info["official_rows"],
            "baseline_rows": db_info["baseline_rows"],
            "db_size_kb": db_info["size_kb"],
            "pending_sync": len(pending),
        },
        "trend": repo.trend(14),
        "province_dist": repo.province_distribution(10),
        "level_dist": level_dist,
        "tier_dist": tier_dist,
        "checks": checks,
        "jobs": jobs,
        "coverage": coverage,
        "generated_at": datetime.now(UTC).isoformat(),
    }


@router.get("/meta")
def meta(admin: dict = Depends(auth.require_admin)):
    with session_scope() as s:
        provinces = [
            r[0]
            for r in s.execute(
                select(repo.AdmissionBaseline.province)
                .distinct()
                .order_by(repo.AdmissionBaseline.province)
            ).all()
        ]
        nature = [
            r[0]
            for r in s.execute(
                select(repo.University.nature)
                .distinct()
                .where(repo.University.nature != "")
                .order_by(repo.University.nature)
            ).all()
        ]
    return {
        "ok": True,
        "provinces": provinces,
        "subjects": ["物理类", "历史类", "综合"],
        "levels": ["本科", "专科"],
        "natures": nature,
        "tiers": repo.tier_order(),
        "official_coverage": repo.official_coverage(),
        "content": repo.get_json_setting("content_meta", {}),
        "admission": repo.get_json_setting("admission_meta", {}),
        "targets": TARGET_LABEL,
        "active_year": repo.active_year(),
        "years": [row["year"] for row in repo.year_summary()],
    }


# ---------------------------------------------------------------- 数据浏览


@router.get("/universities/identity-counts")
def university_identity_counts(admin: dict = Depends(auth.require_admin)):
    """院校 5 档身份视图计数（全部/军校/公安/司法/985211）。

    统一院校表单源，运行时从 UU 过滤计数，不硬编码。前端身份 tab 用此显示每档条数。
    """
    from services import unified_universities as UU

    rows = UU.all()
    return {
        "ok": True,
        "all": len(rows),
        "military": sum(1 for u in rows if u.get("is_military")),
        "police": sum(1 for u in rows if u.get("is_police")),
        "justice": sum(1 for u in rows if u.get("police_type") == "司法"),
        "elite": sum(1 for u in rows if u.get("in_elite_list")),
        "source": "unified_universities",
    }


def _pool_filter(
    rows: list[dict],
    q: str | None,
    province: str | None,
    level: str | None,
    nature: str | None,
    tier: str | None,
) -> list[dict]:
    """统一院校池的通用筛选：关键词/省份/层次/性质/院校层次。

    B11：身份视图全部改走统一池后，所有分支共用这一套筛选，保证
    「同一实体源、同一套筛选语义」。tier 取值 985/211/dfc 对应池内标志位。
    """
    if q:
        kw = q.strip()
        rows = [u for u in rows if kw in u.get("name", "") or kw in " ".join(u.get("aliases", []))]
    if province:
        rows = [u for u in rows if u.get("province") == province]
    if level:
        rows = [u for u in rows if u.get("level") == level]
    if nature:
        rows = [u for u in rows if u.get("nature") == nature]
    if tier == "985":
        rows = [u for u in rows if u.get("is_985")]
    elif tier == "211":
        rows = [u for u in rows if u.get("is_211")]
    elif tier == "dfc":
        rows = [u for u in rows if u.get("is_dfc") or u.get("in_elite_list")]
    return rows


@router.get("/universities")
def list_universities(
    q: str | None = None,
    province: str | None = None,
    level: str | None = None,
    tier: str | None = None,
    category: str | None = None,
    nature: str | None = None,
    identity: str | None = None,
    supervisor: str | None = None,
    page: int = 1,
    page_size: int = 20,
    admin: dict = Depends(auth.require_admin),
):
    page = max(1, page)
    page_size = max(1, min(page_size, 200))
    # 军校维度：军校不在教育部普通高校库（DB University 表），走统一院校服务。
    if identity == "military":
        from services import unified_universities as UU

        rows = _pool_filter(UU.military(), q, province, level, nature, tier)
        total = len(rows)
        chunk = rows[(page - 1) * page_size : page * page_size]
        items = [
            {
                "id": u.get("code", ""),
                "name": u.get("name", ""),
                "province": u.get("province", ""),
                "city": u.get("city", ""),
                "level": u.get("level", ""),
                "nature": u.get("nature", ""),
                "supervisor": u.get("belong", ""),
                "code": u.get("code", ""),
                "category": u.get("category", ""),
                "is_985": u.get("is_985", False),
                "is_211": u.get("is_211", False),
                "is_dfc": False,
                "website": u.get("website", ""),
                "identity_type": "military",
                "supervisor_category": u.get("supervisor_category", "军校"),
                "is_police": False,
                "police_type": "",
                "aliases": u.get("aliases", []),
                "source_url": u.get("source_url", ""),
            }
            for u in chunk
        ]
        return {
            "ok": True,
            "count": len(items),
            "total_matched": total,
            "offset": (page - 1) * page_size,
            "limit": page_size,
            "total": total,
            "count_benke": total,
            "count_zhuanke": 0,
            "count_985": sum(1 for u in rows if u.get("is_985")),
            "count_211": sum(1 for u in rows if u.get("is_211")),
            "universities": items,
            "data_source": "unified_universities/military",
            "page": page,
            "page_size": page_size,
            "pages": max(1, (total + page_size - 1) // page_size),
        }
    # 985/211 身份视图：统一院校池按 in_elite_list 过滤（与 UU.elite() 同口径）。
    if identity == "elite":
        from services import unified_universities as UU

        rows = _pool_filter(UU.elite(), q, province, level, nature, tier)
        total = len(rows)
        chunk = rows[(page - 1) * page_size : page * page_size]
        items = [
            {
                "id": u.get("code", ""),
                "name": u.get("name", ""),
                "province": u.get("province", ""),
                "city": u.get("city", ""),
                "level": u.get("level", ""),
                "nature": u.get("nature", ""),
                "supervisor": u.get("belong", ""),
                "code": u.get("code", ""),
                "category": u.get("category", ""),
                "is_985": u.get("is_985", False),
                "is_211": u.get("is_211", False),
                "is_dfc": u.get("is_dfc", False),
                "website": u.get("website", ""),
                "identity_type": u.get("identity_type", "national"),
                "supervisor_category": u.get("supervisor_category", ""),
                "is_police": bool(u.get("is_police")),
                "police_type": u.get("police_type", ""),
                "aliases": u.get("aliases", []),
                "source_url": u.get("source_url", ""),
            }
            for u in chunk
        ]
        return {
            "ok": True,
            "count": len(items),
            "total_matched": total,
            "total": total,
            "universities": items,
            "data_source": "unified_universities/elite",
            "page": page,
            "page_size": page_size,
            "pages": max(1, (total + page_size - 1) // page_size),
        }

    # B11：全部/公安/司法（含主管类别筛选）一律走统一院校池——
    # 同一实体源、同一套筛选；「全部」= 2893 行（含军校/公安），不再只显示 DB 名单 2868。
    if identity in ("", None, "police", "justice") or supervisor:
        from services import unified_universities as UU

        rows = UU.all()
        if identity == "police":
            rows = [u for u in rows if u.get("is_police")]
        elif identity == "justice":
            rows = [u for u in rows if u.get("police_type") == "司法"]
        if supervisor:
            rows = [u for u in rows if u.get("supervisor_category") == supervisor]
        rows = _pool_filter(rows, q, province, level, nature, tier)
        total = len(rows)
        chunk = rows[(page - 1) * page_size : page * page_size]
        items = [
            {
                "id": u.get("code", ""),
                "name": u.get("name", ""),
                "province": u.get("province", ""),
                "city": u.get("city", ""),
                "level": u.get("level", ""),
                "nature": u.get("nature", ""),
                "supervisor": u.get("belong", ""),
                "code": u.get("code", ""),
                "category": u.get("category", ""),
                "is_985": u.get("is_985", False),
                "is_211": u.get("is_211", False),
                "is_dfc": u.get("is_dfc", False),
                "website": u.get("website", ""),
                "identity_type": u.get("identity_type", "national"),
                "supervisor_category": u.get("supervisor_category", ""),
                "is_police": bool(u.get("is_police")),
                "police_type": u.get("police_type", ""),
                "aliases": u.get("aliases", []),
                "source_url": u.get("source_url", ""),
            }
            for u in chunk
        ]
        return {
            "ok": True,
            "count": len(items),
            "total_matched": total,
            "total": total,
            "count_benke": total,
            "count_zhuanke": 0,
            "universities": items,
            "data_source": "unified_universities/core-fields",
            "page": page,
            "page_size": page_size,
            "pages": max(1, (total + page_size - 1) // page_size),
        }

    result = repo.universities(
        province=province,
        tier=tier,
        category=category,
        level=level,
        q=q,
        nature=nature,
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    # B1：普通分支按 code join 统一池，补官网/主管类别/公安身份；DB 空值不覆盖统一池已核实值。
    from services import unified_universities as UU

    for item in result.get("universities", []):
        u = UU.by_code(item.get("code", "")) or {}
        if u.get("website"):
            item["website"] = u["website"]
        item["supervisor_category"] = u.get("supervisor_category", "")
        item["is_police"] = bool(u.get("is_police"))
        item["police_type"] = u.get("police_type", "")
        item["identity_type"] = u.get("identity_type", "national")
    return {
        **result,
        "page": page,
        "page_size": page_size,
        "pages": max(1, (result["total_matched"] + page_size - 1) // page_size),
    }


@router.get("/baselines")
def list_baselines(
    province: str | None = None,
    subject: str | None = None,
    year: int | None = None,
    admin: dict = Depends(auth.require_admin),
):
    active = repo.active_year()
    rows = repo.baseline_rows(province, subject, int(year) if year else active)
    return {
        "ok": True,
        "count": len(rows),
        "rows": rows,
        "year": int(year) if year else active,
        "active_year": active,
    }


# ---------------------------------------------------------------- 数据版本管理


@router.get("/versions")
def list_versions(dataset: str = "admission", admin: dict = Depends(auth.require_admin)):
    """数据版本总览：生效年份 + 各年份状态 + 待更新清单 + 最近变更。"""
    return DV.status(dataset)


@router.post("/versions/clone")
def clone_version(req: CloneRequest, admin: dict = Depends(auth.require_admin_ready)):
    """以某一年为蓝本创建新年度草稿（年度更新第一步）。"""
    result = DV.clone_year(
        req.from_year, req.to_year, dataset=req.dataset, operator=admin["username"], note=req.note
    )
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.post("/versions/{year}/validate")
def validate_version(
    year: int, dataset: str = "admission", admin: dict = Depends(auth.require_admin)
):
    """发布前校验（覆盖、数值、单调性、来源、同比波动）。"""
    return DV.validate_year(year, dataset)


@router.post("/versions/{year}/publish")
def publish_version(
    year: int, req: PublishRequest | None = None, admin: dict = Depends(auth.require_admin_ready)
):
    req = req or PublishRequest()
    result = DV.publish_year(year, dataset=req.dataset, operator=admin["username"], force=req.force)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.post("/versions/{year}/rollback")
def rollback_version(
    year: int, req: RollbackRequest | None = None, admin: dict = Depends(auth.require_admin_ready)
):
    req = req or RollbackRequest()
    result = DV.rollback(req.dataset, year, operator=admin["username"], reason=req.reason)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.get("/versions/{year}/pending")
def pending_updates(
    year: int | None = None, dataset: str = "admission", admin: dict = Depends(auth.require_admin)
):
    """待更新清单（沿用往年值的行，按省份聚合）。"""
    return DV.pending_updates(year, dataset)


@router.patch("/baselines/{row_id}")
def patch_baseline(
    row_id: int, req: BaselinePatch, admin: dict = Depends(auth.require_admin_ready)
):
    """单条基线补丁（单年数据修正），逐字段留痕。"""
    result = DV.patch_baseline(
        row_id,
        req.model_dump(exclude_none=True),
        operator=admin["username"],
        reason=req.reason,
        publish=req.publish,
    )
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.post("/baselines")
def create_baseline(req: BaselineCreate, admin: dict = Depends(auth.require_admin_ready)):
    """补录缺失的基线行。"""
    result = DV.create_baseline(req.model_dump(), operator=admin["username"], reason=req.reason)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.get("/changes")
def list_changes(
    dataset: str | None = None,
    year: int | None = None,
    limit: int = 50,
    admin: dict = Depends(auth.require_admin),
):
    return {"ok": True, "rows": DV.changes(dataset, year, limit)}


@router.post("/changes/{change_id}/undo")
def undo_change(change_id: int, admin: dict = Depends(auth.require_admin_ready)):
    result = DV.undo_change(change_id, operator=admin["username"])
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.get("/events")
def list_events(
    limit: int = 50, kind: str | None = None, admin: dict = Depends(auth.require_admin)
):
    return {"ok": True, "rows": repo.recent_events(limit, kind), "stats": repo.query_stats()}


@router.get("/jobs")
def list_jobs(limit: int = 20, admin: dict = Depends(auth.require_admin)):
    return {"ok": True, "rows": repo.recent_jobs(limit)}


# ---------------------------------------------------------------- 数据源与同步


@router.get("/sources")
def sources(admin: dict = Depends(auth.require_admin)):
    """数据源文件状态：大小、更新时间、行数、是否待同步。"""
    specs = [
        (
            "universities",
            "全国普通高校总表",
            os.path.join(seed_mod.DATA_DIR, "universities_national.json"),
        ),
        ("elite", "985/211 权威清单", os.path.join(seed_mod.DATA_DIR, "universities.json")),
        (
            "baseline",
            "31 省录取基线",
            os.path.join(seed_mod.DATA_DIR, "admission_real_baseline.json"),
        ),
        (
            "official",
            "11 省官方省控线",
            os.path.join(seed_mod.DATA_DIR, "admission_official_2024.json"),
        ),
        ("content", "专业图谱与资源", os.path.join(seed_mod.SHARED_DIR, "content.json")),
    ]
    sigs = _source_signatures()
    pending = _pending_sync(sigs)
    out = []
    for key, label, path in specs:
        if not os.path.exists(path):
            out.append(
                {
                    "key": key,
                    "label": label,
                    "path": path,
                    "exists": False,
                    "size_kb": 0,
                    "modified_at": None,
                    "rows": 0,
                }
            )
            continue
        rows = 0
        try:
            with open(path, encoding="utf-8") as f:
                doc = json.load(f)
            if key == "content":
                rows = len(doc.get("MAJORS", [])) + len(doc.get("RESOURCES", []))
            elif key == "baseline":
                rows = sum(
                    len(t) for subj in doc.get("tier_baseline", {}).values() for t in subj.values()
                )
            elif key in ("universities", "elite"):
                rows = len(doc.get("universities", []))
            else:
                rows = len(doc.get("batch_lines", {}))
        except Exception:
            rows = 0
        out.append(
            {
                "key": key,
                "label": label,
                "path": path,
                "exists": True,
                "size_kb": round(os.path.getsize(path) / 1024, 1),
                "modified_at": datetime.fromtimestamp(os.path.getmtime(path), UTC).isoformat(),
                "rows": rows,
            }
        )
    return {
        "ok": True,
        "files": out,
        "pending": pending,
        "targets": TARGET_LABEL,
        "signatures": sigs,
    }


@router.get("/sync/targets")
def sync_targets(admin: dict = Depends(auth.require_admin)):
    """同步目标清单（含 pipeline 类外部数据源任务）与各自最近一次执行记录。"""
    return DS.targets_catalog()


@router.post("/sync")
def sync(req: SyncRequest, admin: dict = Depends(auth.require_admin_ready)):
    """执行同步。seed 类直接播种；pipeline 类先跑 ingest/build 脚本再播种，逐个目标留痕。"""
    result = DS.run(req.targets, force=req.force, refresh=req.refresh, operator=admin["username"])
    if not result.get("ok") and not result.get("results"):
        raise HTTPException(status_code=400, detail=result.get("error") or "未指定有效同步目标")
    return result


# ---------------------------------------------------------------- 院校投档线导入（D1）

MAX_UPLOAD_BYTES = 20 * 1024 * 1024


@router.post("/school-lines/import")
async def import_school_lines(
    file: UploadFile = File(...),
    year: int | None = Form(None),
    province: str | None = Form(None),
    subject: str | None = Form(None),
    source_url: str = Form(""),
    mode: str = Form("merge"),
    dry_run: bool = Form(True),
    admin: dict = Depends(auth.require_admin_ready),
):
    """上传院校投档表（CSV/XLSX）：默认只返回匹配报告，`dry_run=false` 才写库。

    - 校名会与教育部 2868 所名单匹配，匹配不上的行不写库，进 `unmatched` 清单；
    - `mode=replace` 会删除同 (年份, 省, 科类) 下文件里没有的旧行，用于整省替换。
    """
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="文件为空")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="文件过大（上限 20MB），请拆分后上传")
    if mode not in ("merge", "replace"):
        raise HTTPException(status_code=400, detail="mode 只能是 merge 或 replace")

    defaults = {
        "year": year,
        "province": province,
        "subject": subject,
        "source_url": source_url,
        "data_source": "official" if source_url else "",
    }
    try:
        report = SL.import_table(
            raw,
            file.filename or "upload.csv",
            defaults,
            dry_run=dry_run,
            operator=admin["username"],
            mode=mode,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not report.get("ok"):
        raise HTTPException(status_code=400, detail=report.get("error") or "解析失败")
    return report


@router.get("/school-lines")
def admin_school_lines(
    province: str,
    subject: str,
    university: str | None = None,
    year: int | None = None,
    limit: int = 200,
    admin: dict = Depends(auth.require_admin),
):
    return SL.lines_for(
        province=province, subject=subject, university=university, year=year, limit=limit
    )


@router.get("/school-lines/coverage")
def admin_school_line_coverage(admin: dict = Depends(auth.require_admin)):
    return SL.coverage()


# ---------------------------------------------------------------- 自托管种子一键落库（S6）


class SeedImportRequest(BaseModel):
    dry_run: bool = True
    include: list[str] = Field(default_factory=lambda: ["estimated", "official"])


@router.get("/school-lines/seed-status")
def admin_school_line_seed_status(admin: dict = Depends(auth.require_admin)):
    """自托管种子可用性：仓库自带快照行数 + 官方可落库行数（只读）。"""
    return {"ok": True, **SL.seed_status()}


@router.post("/school-lines/import-seed")
def import_school_line_seed(
    req: SeedImportRequest | None = None, admin: dict = Depends(auth.require_admin_ready)
):
    """一键落库：把仓库自带的种子写进 school_lines（幂等，无需联网）。

    - ``estimated``：真实抓取快照 ``school_lines_estimated_real.json``（标 estimated_real）
    - ``official``：官方文件里的 985/211 入门投档（省考试院官方口径，标 official）

    ``dry_run=true``（默认）只返回可落库行数，不写库。
    """
    req = req or SeedImportRequest()
    include = [x for x in (req.include or []) if x in ("estimated", "official")]
    if not include:
        raise HTTPException(status_code=400, detail="include 只能是 estimated / official")
    try:
        report = SL.import_seed(commit=not req.dry_run, operator=admin["username"], include=include)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"落库失败：{exc}") from exc
    if not report.get("ok"):
        raise HTTPException(status_code=400, detail=report.get("error") or "落库失败")
    return report


# ---------------------------------------------------------------- 官方逐校投档线落库（S7-A）


class OfficialImportRequest(BaseModel):
    """官方原表落库请求：行数据 + 文件级默认值（来源链接必填）。"""

    rows: list[dict] = Field(default_factory=list)
    year: int | None = None
    province: str | None = None
    subject: str | None = None
    batch: str | None = None
    source_url: str = ""
    source_org: str = ""
    dry_run: bool = True


@router.get("/school-lines/official-status")
def admin_school_line_official_status(admin: dict = Depends(auth.require_admin)):
    """官方落地区（backend/data/official/）扫描结果：可落库行数 + 拒收明细（只读）。"""
    return {"ok": True, **SL.official_landing_rows()}


@router.post("/school-lines/import-official")
def import_school_line_official(
    req: OfficialImportRequest, admin: dict = Depends(auth.require_admin_ready)
):
    """官方原表落库（S7-A）。

    比普通校线导入更严：校名必须匹配教育部名单、分数位次不得越界，
    且**每行必须带官方来源链接**（`source_url`），否则整行拒收并给出原因——
    `official` 是最高的可信度标签，宁可少落，也不能把来路不明的行标成官方。
    """
    defaults = {
        k: v
        for k, v in {
            "year": req.year,
            "province": req.province,
            "subject": req.subject,
            "batch": req.batch,
            "source_url": req.source_url,
            "source_org": req.source_org,
        }.items()
        if v not in (None, "")
    }
    try:
        report = SL.import_official(
            rows=req.rows, defaults=defaults, dry_run=req.dry_run, operator=admin["username"]
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"官方落库失败：{exc}") from exc
    if not report.get("ok"):
        raise HTTPException(status_code=400, detail=report.get("error") or "官方落库失败")
    return report


@router.post("/school-lines/import-official-file")
async def import_school_line_official_file(
    file: UploadFile = File(...),
    year: int | None = Form(default=None),
    province: str | None = Form(default=None),
    subject: str | None = Form(default=None),
    batch: str | None = Form(default=None),
    source_url: str = Form(default=""),
    source_org: str = Form(default=""),
    dry_run: bool = Form(default=True),
    admin: dict = Depends(auth.require_admin_ready),
):
    """上传考试院原表（CSV/JSON）直接落为 official（S7-A）。来源链接必填。"""
    raw = await file.read()
    defaults = {
        k: v
        for k, v in {
            "year": year,
            "province": province,
            "subject": subject,
            "batch": batch,
            "source_url": source_url,
            "source_org": source_org,
        }.items()
        if v not in (None, "")
    }
    if not str(source_url or "").startswith(("http://", "https://")):
        raise HTTPException(
            status_code=400, detail="官方数据必须填写来源链接 source_url（省考试院原表地址）"
        )
    # S8-A：解析 → 强校验 → 落库 → 写溯源台账，全在一处（上传字节不落临时盘）
    try:
        report = SL.import_official_table(
            raw,
            file.filename or "",
            defaults,
            dry_run=dry_run,
            operator=admin["username"],
            register=True,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"官方落库失败：{exc}") from exc
    if not report.get("ok"):
        detail = report.get("error") or "解析失败"
        if report.get("detected_headers"):
            detail += f"；识别到的表头：{report['detected_headers'][:12]}"
        raise HTTPException(status_code=400, detail=detail)
    report["parsed_rows"] = report.get("parsed", 0)
    return report


@router.get("/school-lines/official-sources")
def admin_school_line_official_sources(admin: dict = Depends(auth.require_admin)):
    """官方文件溯源台账（S8-A）：每个落过库的文件对应哪条官方链接、多少行。"""
    return {"ok": True, **SL.official_registry()}


def _parse_official_upload(raw: bytes, filename: str) -> tuple[list[dict], dict]:
    """把上传的官方原表解析成行 + 文件级默认值（复用校线导入的表头识别）。"""
    lower = (filename or "").lower()
    if lower.endswith(".json"):
        try:
            doc = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            doc = json.loads(raw.decode("utf-8-sig", errors="replace"))
        if isinstance(doc, dict):
            return list(doc.get("rows") or []), dict(doc.get("meta") or {})
        return list(doc or []), {}
    parsed = SL.parse_table(raw, filename)
    if not parsed.get("ok"):
        return [], {"error": parsed.get("error", "表头无法识别")}
    mapping = parsed["mapping"]
    rows = [
        {field: (r[idx] if idx < len(r) else None) for field, idx in mapping.items()}
        for r in parsed["rows"]
    ]
    return rows, {}


# ---------------------------------------------------------------- 一分一段按省同步（S11）


class RankSyncRequest(BaseModel):
    """按省一键同步：province 必填；years 留空=该适配器登记的全部年份。"""

    province: str = Field(min_length=2, max_length=8)
    years: list[int] = Field(default_factory=list)
    dry_run: bool = False  # 只解析校验，不落盘不写库
    write_db: bool = True  # 落盘后同步写 rank_segments


@router.get("/rank-tables/provinces")
def admin_rank_provinces(admin: dict = Depends(auth.require_admin)):
    """31 省看板（含上次同步结果），管理端「按省一键同步」列表用。"""
    import rank_sync

    return {"ok": True, **rank_sync.overview()}


@router.post("/rank-tables/sync")
def admin_rank_sync(req: RankSyncRequest, admin: dict = Depends(auth.require_admin_ready)):
    """按省一键同步：抓取 → 强校验 → 落盘 → （可选）写 rank_segments。

    与 CLI ``python -m rank_sync <省>`` 走**同一条** ``parse(year)`` 路径，
    不存在「按钮能跑、脚本不能跑」的分裂。校验不过的年份整份拒收，
    返回里逐条给出失败原因；不写半份文件。
    """
    import rank_sync
    from rank_sync import common as RSC
    from services import rank_store

    rep = rank_sync.sync(req.province, years=req.years or None, dry_run=req.dry_run)
    if rep.get("error"):
        raise HTTPException(status_code=400, detail=rep["error"])
    db_rows = []
    if req.write_db and not req.dry_run:
        for r in rep["years"]:
            if not r.get("ok"):
                continue
            path = RSC.OUT_DIR / str(r["year"]) / f"{req.province}.json"
            try:
                db_rows.append(rank_store.import_file(path))
            except Exception as exc:  # noqa: BLE001 - 落库失败不影响已落盘的数据
                db_rows.append({"year": r["year"], "error": f"{type(exc).__name__}: {exc}"})
    rep["db"] = db_rows
    rep["operator"] = admin["username"]
    return rep


@router.get("/rank-tables/sync-status")
def admin_rank_sync_status(admin: dict = Depends(auth.require_admin)):
    """上次同步结果台账（逐省逐年，含失败原因）。"""
    import rank_sync

    return {"ok": True, **rank_sync.status()}


# ---------------------------------------------------------------- 年度采集台账（P0）


class AcquisitionUpdate(BaseModel):
    """采集进度登记：按 年|省|数据类 幂等更新一格。"""

    year: int = Field(ge=2000, le=2100)
    province: str = Field(min_length=2, max_length=8)
    category: str  # control_lines / school_lines / rank_table
    status: str  # pending / collected / ingested / na
    source_url: str = ""
    source_org: str = ""
    note: str = ""


@router.get("/acquisition")
def get_acquisition(admin: dict = Depends(auth.require_admin)):
    """采集台账矩阵：31 省 × 年份 × 数据类，登记状态 + 库内实测覆盖。"""
    return {"ok": True, **ACQ.matrix()}


@router.post("/acquisition")
def update_acquisition(req: AcquisitionUpdate, admin: dict = Depends(auth.require_admin_ready)):
    """登记/更新一格采集进度（录取季逐格补录，缺哪补哪）。"""
    result = ACQ.upsert(
        req.year,
        req.province,
        req.category,
        req.status,
        source_url=req.source_url,
        source_org=req.source_org,
        note=req.note,
        operator=admin["username"],
    )
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error") or "登记失败")
    return result


# ---------------------------------------------------------------- 源文件存证 + 人工处理队列


class ArtifactMark(BaseModel):
    status: str
    note: str = ""


@router.get("/source-archive")
def source_archive_list(
    province: str = Query(default=""),
    year: int | None = Query(default=None),
    status: str = Query(default=""),
    category: str = Query(default=""),
    admin: dict = Depends(auth.require_admin),
):
    """源文件待办列表：缺口行带可点考试院链接 + 已存证文件，供人工处理。"""
    return SA.list_artifacts(province=province, year=year, status=status, category=category)


@router.get("/source-archive/summary")
def source_archive_summary(admin: dict = Depends(auth.require_admin)):
    """待办概览：总数 / 待人工 / 已存证文件数。"""
    return SA.summary()


@router.post("/source-archive/scan")
def source_archive_scan(admin: dict = Depends(auth.require_admin_ready)):
    """扫描全国缺口并登记待办（幂等、不联网，从适配器注册事实补可点链接）。"""
    return SA.scan_gaps()


@router.post("/source-archive/{artifact_id}/fetch")
def source_archive_fetch(artifact_id: int, admin: dict = Depends(auth.require_admin_ready)):
    """受控抓取该待办的原始文件落库存证（单条隔离失败，不 OCR、不自动当数据）。"""
    res = SA.fetch_and_archive(artifact_id)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "抓取失败")
    return res


@router.post("/source-archive/{artifact_id}/status")
def source_archive_mark(
    artifact_id: int, req: ArtifactMark, admin: dict = Depends(auth.require_admin_ready)
):
    """人工回写处理状态与备注。"""
    res = SA.mark(artifact_id, status=req.status, note=req.note, operator=admin["username"])
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "更新失败")
    return res


@router.get("/source-archive/{artifact_id}/file")
def source_archive_file(artifact_id: int, admin: dict = Depends(auth.require_admin_flexible)):
    """下载已存证的原始文件（安全路径解析，拒绝目录穿越）。"""
    found = SA.file_for(artifact_id)
    if not found:
        raise HTTPException(status_code=404, detail="该待办无已存证文件或文件不存在")
    path, name = found
    return FileResponse(
        str(path),
        filename=name,
        media_type="application/octet-stream",
    )


# ---------------------------------------------------------------- 数据地基可见性（A0）


@router.get("/foundation")
def admin_foundation(admin: dict = Depends(auth.require_admin)):
    """G0–G4 九类地基真实覆盖（只读聚合，逐项隔离失败）。"""
    from services import foundation as FD

    return FD.overview()


@router.get("/todos")
def admin_todos(admin: dict = Depends(auth.require_admin)):
    """今日待办：只读聚合地基/身份/源文件/军校/同步/资产缺口，单源失败降级。"""
    from services import admin_todos as TODOS

    return TODOS.overview()


@router.get("/warehouse")
def admin_warehouse(admin: dict = Depends(auth.require_admin)):
    """落库状态审计（L0–L4）：DB 副本 vs JSON 真源行数对比（只读）。"""
    from services import warehouse as WH

    return WH.status()


class MajorCodePatch(BaseModel):
    codes: list[str] = []
    mapping_type: str = ""
    needs_verification: bool = False
    reason: str = ""


@router.get("/majors")
def admin_majors(admin: dict = Depends(auth.require_admin)):
    """专业库管理（D3）：212 专业逐条口径 + 覆盖统计，读权威表。"""
    from services import major_catalog as MC

    return MC.list_majors()


@router.post("/majors/{name}/code")
def admin_major_set_code(name: str, req: MajorCodePatch, admin: dict = Depends(auth.require_admin)):
    """管理端补码/修正专业口径：写权威表 + data_changes（无码不能清待核）。"""
    from services import major_catalog as MC

    result = MC.set_codes(
        name,
        codes=req.codes,
        mapping_type=req.mapping_type,
        needs_verification=req.needs_verification,
        reason=req.reason,
        operator=admin["username"],
    )
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "补码失败"))
    return result


# ---------------------------------------------------------------- D4：地基口径管理
GROUND_RULE_LABELS = {
    "exam_authorities": "考试院权威源",
    "special_admission": "特殊招生类型",
    "batch_taxonomy": "批次分类口径",
    "volunteer_limits": "志愿数上限",
    "volunteer_limits_official": "志愿数官方版",
    "control_lines": "省控线",
    "university_websites": "院校官网核验",
    "province_admission_sources": "省级投档源",
    "civil_service_official": "考公官方数据",
    "employment_reports": "就业报告",
    # 批次 1 数据字典：公安类别由 police_registry 权威源支撑，纳入可写口径
    "police_registry": "公安院校权威源",
}


@router.get("/ground-rules")
def admin_ground_rules(admin: dict = Depends(auth.require_admin)):
    """D4：地基口径只读清单（读权威表）：每个 namespace 的规模/来源/更新时间。"""
    from services import authoritative as AUTH

    rows = []
    for ns, label in GROUND_RULE_LABELS.items():
        doc = AUTH.doc(ns)
        size = len(doc) if isinstance(doc, dict) else 0
        meta = (doc or {}).get("meta", {}) if isinstance(doc, dict) else {}
        rows.append(
            {
                "namespace": ns,
                "label": label,
                "present": isinstance(doc, dict) and bool(doc),
                "size": size,
                "source": meta.get("source") or meta.get("source_url") or "",
            }
        )
    return {"ok": True, "total": len(rows), "rows": rows}


class GroundRulePatch(BaseModel):
    payload: dict
    reason: str = ""


@router.get("/ground-rules/{namespace}")
def admin_ground_rule_detail(namespace: str, admin: dict = Depends(auth.require_admin)):
    """D4：单个地基口径完整文档（供查看/编辑），读权威表。"""
    from services import authoritative as AUTH

    if namespace not in GROUND_RULE_LABELS:
        raise HTTPException(status_code=404, detail=f"未知地基口径：{namespace}")
    doc = AUTH.doc(namespace)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"{namespace} 尚未落库")
    return {
        "ok": True,
        "namespace": namespace,
        "label": GROUND_RULE_LABELS[namespace],
        "payload": doc,
    }


@router.post("/ground-rules/{namespace}")
def admin_ground_rule_save(
    namespace: str, req: GroundRulePatch, admin: dict = Depends(auth.require_admin)
):
    """D4：保存地基口径文档：写权威表 + data_changes 审计。"""
    from services import authoritative as AUTH

    if namespace not in GROUND_RULE_LABELS:
        raise HTTPException(status_code=404, detail=f"未知地基口径：{namespace}")
    # 保存后同步失效相关服务缓存，确保服务层读到最新权威数据
    from services import batch_taxonomy as BT
    from services import control_lines as CL
    from services import exam_authorities as EA
    from services import special_admission as SA
    from services import volunteer_limits as VL

    saved = AUTH.put(
        namespace,
        req.payload,
        operator=admin["username"],
        reason=req.reason or f"地基口径 {namespace} 维护",
        action="patch",
    )
    for invalidate in (
        SA.invalidate_cache,
        EA.invalidate_cache,
        BT.invalidate_cache,
        CL.invalidate_cache,
    ):
        with contextlib.suppress(Exception):
            invalidate()
    if hasattr(VL, "_CACHE"):
        VL._CACHE.clear()
    return saved


def _build_dictionary() -> list[dict]:
    """数据字典 6 类 26 项：值从权威源 / 源码常量实时读取，不臆造。

    与原型 dict 页的 DICT 定义一一对应。每项字段：
      key / name / value / ref / editable / source
    - editable=True 仅当有权威源 namespace 支撑（可用 ground-rules 通用写入 + 审计）；
    - editable=False 为代码级常量或展示型枚举，标注 source，不提供假编辑按钮。
    遵循施工图铁律 7：代码级配置不入库，业务口径值进权威源。
    """
    from services import permissions as PERM

    # 字典项 → 可写 namespace 映射：仅这些项提供编辑（复用 ground-rules 写入 + 审计）。
    # 有权威源支撑且写入端点已存在的项才 editable；其余为代码常量/派生展示，只读。
    EDITABLE_NS = {
        "exam.tier": "batch_taxonomy",
        "exam.volunteer_mode": "volunteer_limits",
        "edu.police_type": "police_registry",
    }

    # 阈值类：源码常量，只读镜像（决策：保留代码常量 + 字典只读，见施工图 §10 选项 B）
    safety, match_hi, reach_hi = A.SAFETY_RATIO, A.MATCH_HI, A.REACH_HI
    # 角色 / 状态枚举
    roles = "/".join(PERM.ROLES.keys())
    statuses = "draft/validated/published/archived"

    # 六类定义（顺序与原型一致）
    groups = [
        (
            "region",
            "行政区划",
            "省份、城市（原 acquisition.PROVINCES）",
            [
                (
                    "region.province",
                    "省份",
                    "31 省列表",
                    "采集/院校/基线",
                    False,
                    "acquisition.PROVINCES（代码常量）",
                ),
                (
                    "region.city",
                    "城市",
                    "按省下设",
                    "院校库",
                    False,
                    "unified_universities.city（派生展示）",
                ),
            ],
        ),
        (
            "edu",
            "院校属性",
            "层次、性质、主管类别、身份标志与编码口径",
            [
                (
                    "edu.level",
                    "层次",
                    "985/211/双一流/本科/专科",
                    "院校库/推荐",
                    False,
                    "unified_universities.meta（权威源）",
                ),
                (
                    "edu.nature",
                    "性质",
                    "公办/民办/中外合作",
                    "院校库",
                    False,
                    "unified_universities（派生展示）",
                ),
                (
                    "edu.supervisor",
                    "主管类别",
                    "教育部直属/省属/其他",
                    "院校库",
                    False,
                    "unified_universities.supervisor_category",
                ),
                (
                    "edu.identity_type",
                    "身份类型（源码取值）",
                    "national/merged_alias/virtual_group/military",
                    "院校管理",
                    False,
                    "unified_universities.identity_type",
                ),
                (
                    "edu.is_military",
                    "军校标志",
                    "true/false",
                    "院校视图·军校",
                    False,
                    "unified_universities.is_military",
                ),
                (
                    "edu.is_police",
                    "公安标志",
                    "true/false",
                    "院校视图·公安",
                    False,
                    "unified_universities.is_police",
                ),
                (
                    "edu.police_type",
                    "公安类别",
                    "公安/司法",
                    "院校视图·司法",
                    True,
                    "police_registry（权威源，可编辑）",
                ),
                (
                    "edu.supervisor_category",
                    "主管类别（源码取值）",
                    "教育部/地方/其他部委/其他/公安部/司法部/军校",
                    "院校管理",
                    False,
                    "unified_universities.supervisor_category",
                ),
                (
                    "edu.in_general_pool",
                    "普通批可投",
                    "true/false（军校均 false；公安口径待统一）",
                    "投档线匹配",
                    False,
                    "unified_universities.in_general_pool",
                ),
                (
                    "edu.code_space",
                    "编码口径",
                    "教育部标识码/MIL_* 虚拟码",
                    "院校主数据",
                    False,
                    "unified_universities.code",
                ),
            ],
        ),
        (
            "exam",
            "考试口径",
            "科类、批次、志愿模式、选科",
            [
                (
                    "exam.subject",
                    "科类",
                    "理科/文科/物理/历史",
                    "投档线/基线",
                    False,
                    "subject_registry（代码常量）",
                ),
                (
                    "exam.tier",
                    "批次",
                    "本科批/专科批/提前批",
                    "投档线",
                    True,
                    "batch_taxonomy（权威源，可编辑）",
                ),
                (
                    "exam.volunteer_mode",
                    "志愿模式",
                    "院校专业组/专业+院校/旧高考",
                    "志愿表",
                    True,
                    "volunteer_limits（权威源，可编辑）",
                ),
            ],
        ),
        (
            "biz",
            "业务判定",
            "原硬编码在 Python 的阈值",
            [
                (
                    "tier.safety",
                    "保底阈值",
                    str(safety),
                    "冲稳保判定",
                    False,
                    "admission.SAFETY_RATIO（代码常量，需发版修改）",
                ),
                (
                    "tier.match",
                    "稳妥阈值",
                    f"{match_hi:.2f}",
                    "冲稳保判定",
                    False,
                    "admission.MATCH_HI（代码常量，需发版修改）",
                ),
                (
                    "tier.reach",
                    "冲刺阈值",
                    f"{reach_hi:.2f}",
                    "冲稳保判定",
                    False,
                    "admission.REACH_HI（代码常量，需发版修改）",
                ),
                (
                    "match.method",
                    "匹配方式",
                    "exact/normalized/contains/fuzzy",
                    "投档线模块",
                    False,
                    "school_lines（代码常量）",
                ),
                ("evidence.grade", "证据等级", "A/B/C", "专业观点库", False, "opinion（代码常量）"),
            ],
        ),
        (
            "content",
            "内容分类",
            "观点方向、专业大类、资源分类",
            [
                (
                    "content.view",
                    "观点方向",
                    "推荐/慎报/视情况",
                    "专业观点库",
                    False,
                    "content.VIEWS（权威源）",
                ),
                (
                    "content.cat",
                    "专业大类",
                    "体制内/文科保底/理工硬核",
                    "八连问",
                    False,
                    "content.MAJORS（权威源）",
                ),
                (
                    "content.lic",
                    "许可",
                    "MIT/CC BY 4.0/…",
                    "开源资源",
                    False,
                    "content.RESOURCES（权威源）",
                ),
            ],
        ),
        (
            "sys",
            "系统枚举",
            "角色、状态、日志级别",
            [
                ("sys.role", "角色", roles, "RBAC", False, "permissions.ROLES（代码矩阵，不可改）"),
                ("sys.status", "状态", statuses, "发布管理", False, "data_versions 状态机"),
                (
                    "sys.loglevel",
                    "日志级别",
                    "error/warning/info",
                    "待办",
                    False,
                    "events（代码常量）",
                ),
            ],
        ),
    ]
    out = []
    for gkey, gname, gdesc, items in groups:
        rows = []
        for key, name, value, ref, editable, source in items:
            rows.append(
                {
                    "key": key,
                    "name": name,
                    "value": value,
                    "ref": ref,
                    "editable": editable,
                    "source": source,
                    "namespace": EDITABLE_NS.get(key, ""),
                }
            )
        out.append(
            {"group": gkey, "label": gname, "desc": gdesc, "items": rows, "count": len(rows)}
        )
    return out


@router.get("/dictionary")
def admin_dictionary(admin: dict = Depends(auth.require_admin)):
    """原型 dict 页：6 类 26 项数据字典只读聚合视图。

    可编辑项（editable=True）复用 POST /ground-rules/{namespace} 写入并留审计；
    代码级常量与展示型枚举只读，标注 source，不提供假编辑按钮。
    """
    groups = _build_dictionary()
    return {
        "ok": True,
        "groups": groups,
        "total_groups": len(groups),
        "total_items": sum(g["count"] for g in groups),
    }


@router.get("/military")
def admin_military(admin: dict = Depends(auth.require_admin)):
    """G3a 军校证据矩阵（v3）：三源实例 + 逐校 claims/resolution/links + 汇总。

    兼容旧字段（with_source/duplicate_names 等）供既有卡片展示；
    逐校证据链全部来自 military_registry.json v3，不臆造。
    """
    from services import military_graph as MG
    from services import special_admission as SP
    from services import unified_universities as UU

    mx = MG.matrix()
    cov = UU.coverage()
    # 旧版字段兼容：把矩阵行拍平成旧卡片需要的形态
    old_rows = []
    u_by_code = {u["code"]: u for u in UU.military()}
    for r in mx["military"]:
        u = u_by_code.get(r["code"], {})
        old_rows.append(
            {
                "code": r["code"],
                "name": r["name"],
                "city": u.get("city", ""),
                "aliases": r["aliases"],
                "is_985": bool(u.get("is_985")),
                "is_211": bool(u.get("is_211")),
                "in_general_pool": bool(u.get("in_general_pool")),
                "source_url": r["source_url"],
                "source_org": u.get("source_org", ""),
                "source_tier": r["source_tier"],
            }
        )
    return {
        **mx,
        # 兼容旧卡片/旧测试
        "total": mx["summary"]["total"],
        "with_source": mx["summary"]["link_complete"],
        "data_date": mx.get("data_date", ""),
        "duplicate_names": cov.get("military_duplicate_names", []),
        "non_general": cov.get("military_non_general", 0),
        "registry_url": mx.get("data_date")
        and next((s["url"] for s in mx["sources"] if s["role"] == "roster"), ""),
        "military_legacy": old_rows,
        "qualification_note": mx.get("qualification_note") or SP.qualification_for("军校"),
    }


class MilitaryEvidencePatch(BaseModel):
    url: str = ""  # 补某源实例 URL（空不改）
    role: str = ""  # 源 id，如 S_WX
    add_link: str = ""  # 补某校逐校链接
    winner_source_id: str = ""  # 改裁决 winner
    reason: str = ""


@router.post("/military/{code}/evidence")
def admin_military_evidence(
    code: str, req: MilitaryEvidencePatch, admin: dict = Depends(auth.require_admin)
):
    """管理操作：补链接/补源 URL/改裁决 winner（写回 registry v3，可审计）。"""
    from services import military_graph as MG

    result = MG.patch_evidence(
        code,
        url=req.url,
        role=req.role,
        add_link=req.add_link,
        winner_source_id=req.winner_source_id,
        reason=req.reason,
        operator=admin["username"],
    )
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "操作失败"))
    return result


@router.post("/military/{code}/archive")
def admin_military_archive(code: str, admin: dict = Depends(auth.require_admin)):
    """管理操作：触发该校逐校官方链接的源文件抓取存证（复用 source_archive）。"""
    from services import military_graph as MG
    from services import source_archive as SA

    row = next((m for m in MG._registry().get("military", []) if m["code"] == code), None)
    if not row:
        raise HTTPException(status_code=404, detail=f"未知军校 code：{code}")
    urls = [
        link["url"] for link in row.get("links", []) if str(link.get("url", "")).startswith("http")
    ]
    if not urls:
        raise HTTPException(status_code=400, detail="该校无可点官方链接，请先补链")
    saved = []
    for idx, url in enumerate(urls):
        try:
            # file_name 承载 code+序号做唯一键，避免不同院校共享链接被去重合并
            reg = SA.upsert(
                year=2026,
                province="",
                category="military",
                source_url=url,
                attachment_url=url,
                file_name=f"{code}-{idx}",
                reason="image_only_no_ocr",
                reason_detail=f"军校证据存证：{code} {row['name']}",
                note=f"{code} {row['name']}",
                operator=admin["username"],
            )
            if not reg.get("ok"):
                saved.append({"url": url, "ok": False, "error": reg.get("error", "登记失败")})
                continue
            r = SA.fetch_and_archive(reg["id"])
            saved.append(
                {
                    "url": url,
                    "ok": bool(r.get("ok")),
                    "artifact_id": reg["id"],
                    "sha256": r.get("sha256", ""),
                    "error": r.get("error", ""),
                }
            )
        except Exception as exc:  # noqa: BLE001 - 单条失败不影响其他
            saved.append({"url": url, "ok": False, "error": f"{type(exc).__name__}: {exc}"})
    return {"ok": True, "code": code, "archived": saved}


class MilitaryScoreIn(BaseModel):
    code: str
    year: int
    province: str
    candidate_type: str = "生长军官学员"
    subject_combo: str = ""
    max_score: int
    avg_score: int
    min_score: int
    control_line: int
    source_url: str
    source_tier: str = "official_transcribed"
    artifact_sha256: str = ""


@router.get("/military/scores")
def admin_military_scores(admin: dict = Depends(auth.require_admin)):
    """军校录取分核验：全部转录行 + 官方/参考分布 + 特控线校验。"""
    from services import military_scores as MS

    return {"ok": True, "rows": MS.all_scores(), "coverage": MS.coverage()}


@router.post("/military/scores")
def admin_add_military_score(req: MilitaryScoreIn, admin: dict = Depends(auth.require_admin)):
    """管理端补录一条军校分数；无官方来源 URL 拒收，不臆造。"""
    from services import military_scores as MS

    result = MS.add_score(
        code=req.code,
        year=req.year,
        province=req.province,
        candidate_type=req.candidate_type,
        subject_combo=req.subject_combo,
        max_score=req.max_score,
        avg_score=req.avg_score,
        min_score=req.min_score,
        control_line=req.control_line,
        source_url=req.source_url,
        source_tier=req.source_tier,
        artifact_sha256=req.artifact_sha256,
        operator=admin["username"],
    )
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "补录失败"))
    return result


@router.get("/core-fields")
def admin_core_fields(admin: dict = Depends(auth.require_admin)):
    """F0-F2 核心字段落库概览：官网分层覆盖 / 公安司法身份 / 主管类别分布 / 待核队列。

    只读聚合，复用 unified_universities.coverage / data_contract 契约 / source_archive 待办。
    """
    from services import data_contract as DC
    from services import source_archive as SA
    from services import unified_universities as UU

    cov = UU.coverage()
    try:
        pending = SA.list_artifacts(category="website", status="pending_manual")
        pending_total = pending.get("total", 0)
    except Exception:
        pending_total = 0
    return {
        "ok": True,
        "contract": DC.core_fields_contract(),
        "total": cov.get("total", 0),
        "website_filled": cov.get("website_filled", 0),
        "website_pending": max(0, cov.get("website_pending", 0)),
        "website_queue": pending_total,
        "police": cov.get("police", 0),
        "justice": cov.get("justice", 0),
        "supervisor_category_dist": cov.get("supervisor_category_dist", {}),
        "note": "官网只登记已核实来源；待核院校进 source_archive 人工队列，可点官方链接逐所补全。",
    }


@router.get("/police")
def admin_police(admin: dict = Depends(auth.require_admin)):
    """F1 公安院校核验：公安类/司法类逐所展示官网/主管类别/别名/资格提示。"""
    from services import police_graph as PG

    return PG.graph()


# ---------------------------------------------------------------- 官方资产核验（A1）


@router.get("/official-assets")
def admin_official_assets(admin: dict = Depends(auth.require_admin)):
    """考公/志愿数/就业/投档源四类官方数据的来源与规模（只读）。"""
    from services import official_assets as OA

    return OA.overview()


@router.post("/school-lines/import-pdf")
async def import_school_line_pdf(
    file: UploadFile = File(...),
    year: int | None = Form(default=None),
    province: str | None = Form(default=None),
    subject: str | None = Form(default=None),
    batch: str | None = Form(default=None),
    source_url: str = Form(default=""),
    source_org: str = Form(default=""),
    dry_run: bool = Form(default=True),
    admin: dict = Depends(auth.require_admin_ready),
):
    """上传考试院投档表 PDF/ZIP：解析 → 强校验 → 只预览（默认）或落为 official。

    与 `import-official-file` 同一套校验与溯源口径：来源链接必填，
    `dry_run=true` 只返回预览不写库；`dry_run=false` 才落库。
    """
    if not str(source_url or "").startswith(("http://", "https://")):
        raise HTTPException(
            status_code=400, detail="官方数据必须填写来源链接 source_url（省考试院原表地址）"
        )
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="文件为空")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="文件过大（上限 20MB），请拆分后上传")
    defaults = {
        k: v
        for k, v in {
            "year": year,
            "province": province,
            "subject": subject,
            "batch": batch,
            "source_url": source_url,
            "source_org": source_org,
        }.items()
        if v not in (None, "")
    }
    try:
        report = SL.import_pdf_table(
            raw, file.filename or "", defaults, dry_run=dry_run, operator=admin["username"]
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"PDF 解析落库失败：{exc}") from exc
    if not report.get("ok"):
        detail = report.get("error") or "解析失败"
        if report.get("detected_headers"):
            detail += f"；识别到的表头：{report['detected_headers'][:12]}"
        raise HTTPException(status_code=400, detail=detail)
    return report


# ---------------------------------------------------------------- 数据体检（P2）


@router.get("/data-quality")
def data_quality_report(admin: dict = Depends(auth.require_admin)):
    """一键体检：官方覆盖 / 溯源台账 / 落地区待办 / 位次交叉校验复检 / 跨年突变 / 种子一致性。"""
    return {"ok": True, **DQ.health_report()}


@router.get("/export/health-snapshot.json")
def export_health_snapshot(
    token: str | None = Query(default=None), admin: dict = Depends(auth.require_admin_flexible)
):
    """阶段三：把 data_quality 体检报告导出为可归档的「数据健康快照」JSON。

    带版本元数据与口径声明，便于留档/对比/审计；内容与 /api/admin/data-quality 同源，
    不重造体检逻辑。samples 仍保留在快照里（这是给运维归档用的完整报告，非用户侧 A2）。
    """
    from services import content as content_svc

    payload = {
        "ok": True,
        "snapshot_type": "xuefeng-data-health",
        "version": content_svc.APP_VERSION,
        "data_date": content_svc.DATA_DATE,
        "exported_at": datetime.now(UTC).isoformat(),
        "exported_by": admin.get("username", "unknown"),
        "caveat": "官方行须可点 source_url；estimated_real 永不标官方。快照为体检时点状态，非实时。",
        "report": DQ.health_report(),
    }
    data = json.dumps(payload, ensure_ascii=False, indent=2)
    filename = f"health-snapshot-{datetime.now().strftime('%Y%m%d')}.json"
    return StreamingResponse(
        iter([data.encode("utf-8")]),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------- 导出


@router.get("/export/universities.csv")
def export_universities(
    token: str | None = Query(default=None), admin: dict = Depends(auth.require_admin_flexible)
):
    result = repo.universities(limit=1000, offset=0)
    total = result["total_matched"]
    rows = []
    offset = 0
    while offset < total:
        batch = repo.universities(limit=1000, offset=offset)
        rows.extend(batch["universities"])
        offset += 1000
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "校名",
            "省份",
            "城市",
            "办学层次",
            "办学性质",
            "主管部门",
            "门类",
            "985",
            "211",
            "双一流",
            "标识码",
        ]
    )
    for u in rows:
        writer.writerow(
            [
                u["name"],
                u["province"],
                u["city"],
                u["level"],
                u["nature"],
                u["supervisor"],
                u["category"],
                "是" if u["is_985"] else "",
                "是" if u["is_211"] else "",
                "是" if u["is_dfc"] else "",
                u["code"],
            ]
        )
    data = "\ufeff" + buf.getvalue()
    filename = f"universities-{datetime.now().strftime('%Y%m%d')}.csv"
    return StreamingResponse(
        iter([data.encode("utf-8")]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export/baselines.csv")
def export_baselines(
    token: str | None = Query(default=None), admin: dict = Depends(auth.require_admin_flexible)
):
    rows = repo.baseline_rows()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "省份",
            "科类",
            "批次",
            "最低分",
            "最低位次",
            "数据来源",
            "官方线",
            "入门院校",
            "年份",
            "来源",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                r["province"],
                r["subject"],
                r["tier"],
                r["min_score"],
                r["min_rank"],
                r["data_source"],
                r["line"],
                r["school"],
                r["year"],
                r["source_url"],
            ]
        )
    data = "\ufeff" + buf.getvalue()
    filename = f"admission-baselines-{datetime.now().strftime('%Y%m%d')}.csv"
    return StreamingResponse(
        iter([data.encode("utf-8")]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/accounts")
def accounts(admin: dict = Depends(auth.require_admin)):
    with session_scope() as s:
        rows = s.scalars(select(AdminUser)).all()
        return {
            "ok": True,
            "rows": [
                {
                    "id": u.id,
                    "username": u.username,
                    "role": u.role,
                    "must_change_password": u.must_change_password,
                    "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
                    "created_at": u.created_at.isoformat() if u.created_at else None,
                }
                for u in rows
            ],
        }


# ---------------------------------------------------------------- 统一实体 API（批1）
# 三视图架构：所有可管理实体走同一套端点，配置来自 services/entity_registry.py。
# 薄封装：只读走注册表 loader，写/核验仍走各实体原有 service（真源纪律不变）。


class EntityEditRequest(BaseModel):
    payload: dict = Field(default_factory=dict)
    reason: str = ""


def _entity_write_dep(action_code: str):
    """统一实体写依赖：已改初始密码 + 角色具备对应操作权限。"""

    def _dep(admin: dict = Depends(auth.require_admin_ready)) -> dict:
        from services import permissions as PERM

        if not PERM.allows(admin.get("role", "admin"), "action", action_code):
            raise HTTPException(status_code=403, detail=f"无权执行 {action_code} 操作")
        return admin

    return _dep


def _dispatch_write(
    key: str, entity_id: str, req: EntityEditRequest, admin: dict, *, mode: str
) -> dict:
    """把统一写请求分发到实体原有 service；不支持写的实体明确拒绝。"""
    payload = req.payload or {}
    reason = req.reason or f"管理端 {mode} {key}/{entity_id}"
    operator = admin["username"]
    if key == "major":
        from services import major_catalog as MC

        if mode == "verify":
            return MC.set_codes(
                entity_id,
                codes=payload.get("codes", []),
                mapping_type=payload.get("mapping_type", ""),
                needs_verification=bool(payload.get("needs_verification", False)),
                reason=reason,
                operator=operator,
            )
        return MC.set_codes(
            entity_id,
            codes=payload.get("codes", []),
            mapping_type=payload.get("mapping_type", ""),
            needs_verification=bool(payload.get("needs_verification", True)),
            reason=reason,
            operator=operator,
        )
    if key == "military_claim":
        from services import military_graph as MG

        return MG.patch_evidence(
            entity_id,
            url=payload.get("url", ""),
            role=payload.get("role", ""),
            add_link=payload.get("add_link", ""),
            winner_source_id=payload.get("winner_source_id", ""),
            reason=reason,
            operator=operator,
        )
    # 内容对象写行级表（观点/问卷/资源/治理），写 data_changes 审计，不再写 blob。
    if key in ("opinion", "diagnose", "resource", "content_source"):
        from services import content as C
        from services import glossary as GL
        from services import school_graph as SG

        action = "verify" if mode == "verify" else "patch"
        with session_scope() as s:
            old_value = ""
            field = ""
            if key == "opinion":
                row = s.query(Major).filter(Major.name == str(entity_id)).first()
                if row is None:
                    return {"ok": False, "error": f"未找到 {key} 记录：{entity_id}"}
                updatable = (
                    "cat",
                    "view",
                    "reason",
                    "bias",
                    "verify",
                    "source_year",
                    "source_note",
                    "view_source",
                    "evidence_grade",
                    "source_url",
                    "reviewed_at",
                    "expires_at",
                )
                for k in updatable:
                    if k in payload:
                        old_value += f"{k}={getattr(row, k, '')};"
                        setattr(row, k, payload[k])
                        field = k
                if "tags" in payload:
                    row.tags = json.dumps(payload["tags"], ensure_ascii=False)
                dataset, entity = "majors", str(entity_id)
            elif key == "diagnose":
                row = s.get(Question, str(entity_id))
                if row is None:
                    return {"ok": False, "error": f"未找到 {key} 记录：{entity_id}"}
                for k in ("label", "type", "hint"):
                    if k in payload:
                        setattr(row, k, payload[k])
                        field = k
                if "options" in payload:
                    row.options = json.dumps(payload["options"], ensure_ascii=False)
                dataset, entity = "questions", str(entity_id)
            elif key == "resource":
                row = s.query(Resource).filter(Resource.name == str(entity_id)).first()
                if row is None:
                    return {"ok": False, "error": f"未找到 {key} 记录：{entity_id}"}
                for k in ("cat", "lic", "meta", "desc"):
                    if k in payload:
                        setattr(row, k, payload[k])
                        field = k
                if "links" in payload:
                    row.links = json.dumps(payload["links"], ensure_ascii=False)
                dataset, entity = "resources", str(entity_id)
            else:  # content_source
                val = payload.get("value", payload.get(entity_id, ""))
                if isinstance(val, (dict, list)):
                    val = json.dumps(val, ensure_ascii=False)
                row = s.get(ContentSource, str(entity_id))
                if row is None:
                    row = ContentSource(field=str(entity_id), value=str(val))
                    s.add(row)
                else:
                    row.value = str(val)
                field, dataset, entity = str(entity_id), "content_sources", str(entity_id)
                old_value = row.value
            s.add(
                DataChange(
                    dataset=dataset,
                    year=0,
                    action=action,
                    entity=entity,
                    field=field,
                    old_value=old_value[:500],
                    new_value=json.dumps(payload, ensure_ascii=False)[:500],
                    reason=reason,
                    operator=operator,
                )
            )
        # 统一缓存失效：content 重载 + 全部服务缓存清理，前端立即读到新值。
        # 见 services/cache.py——显式注册三大内容缓存 + 动态发现其余服务缓存，
        # 新增缓存只要提供 invalidate_cache() 即自动纳入，不再漏调。
        from services import cache as CACHE

        CACHE.register("services.content.reload_from_db", C.reload_from_db)
        CACHE.register("services.school_graph.invalidate_cache", SG.invalidate_cache)
        CACHE.register("services.glossary.invalidate_cache", GL.invalidate_cache)
        CACHE.invalidate_all()
        return {"ok": True, "dataset": dataset, "field": field, "entity": entity}
    return {"ok": False, "error": f"实体 {key} 不支持在线{mode}，请使用对应作业入口"}


@router.get("/entities")
def unified_entities(admin: dict = Depends(auth.require_admin)):
    """可管理实体清单（发现页/编辑器用）。"""
    from services import entity_registry as ER

    return {"ok": True, "entities": ER.list_entities(), "domains": ER.DOMAINS}


@router.get("/entities/{key}")
def unified_entity_list(
    key: str,
    q: str = "",
    page: int = 1,
    page_size: int = 20,
    admin: dict = Depends(auth.require_admin),
):
    """统一实体列表：q 关键字 + filters（额外查询参数）→ 分页。"""
    from services import entity_registry as ER

    return ER.load(key, q=q, page=page, page_size=page_size)


@router.get("/entities/{key}/{entity_id}")
def unified_entity_detail(key: str, entity_id: str, admin: dict = Depends(auth.require_admin)):
    """统一实体详情 + 血统摘要。"""
    from services import entity_registry as ER

    return ER.detail(key, entity_id)


@router.post("/entities/{key}/{entity_id}")
def unified_entity_edit(
    key: str,
    entity_id: str,
    req: EntityEditRequest,
    admin: dict = Depends(_entity_write_dep("edit")),
):
    """统一实体编辑：分发到原 service，写库 + data_changes 审计。"""
    from services import entity_registry as ER

    if not ER.get(key):
        raise HTTPException(status_code=404, detail=f"未知实体：{key}")
    result = _dispatch_write(key, entity_id, req, admin, mode="edit")
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "编辑失败"))
    return result


@router.post("/entities/{key}/{entity_id}/verify")
def unified_entity_verify(
    key: str,
    entity_id: str,
    req: EntityEditRequest,
    admin: dict = Depends(_entity_write_dep("verify")),
):
    """统一实体核验：分发到原 service；无来源/无有效值时被原 service 硬拒绝。"""
    from services import entity_registry as ER

    if not ER.get(key):
        raise HTTPException(status_code=404, detail=f"未知实体：{key}")
    result = _dispatch_write(key, entity_id, req, admin, mode="verify")
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "核验失败"))
    return result


# ---------------------------------------------------------------- B5 草稿关系 API
class DraftCreateRequest(BaseModel):
    items: list[dict] = Field(default_factory=list)
    entity_key: str = "school_line"
    source_url: str = ""
    source_tier: str = ""


class DraftDecisionRequest(BaseModel):
    reason: str = ""


@router.post("/drafts/preview")
async def draft_preview(
    file: UploadFile = File(...),
    year: int | None = Form(None),
    province: str | None = Form(None),
    subject: str | None = Form(None),
    source_url: str = Form(""),
    admin: dict = Depends(auth.require_admin_ready),
):
    """采集预览：只解析匹配，绝不写库。冲突行走「去补院校」重跑。"""
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="文件为空")
    if len(raw) > 20 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="文件过大（上限 20MB）")
    from services import draft_relations as DR

    defaults = {"year": year, "province": province, "subject": subject, "source_url": source_url}
    return DR.match_rows(raw, file.filename or "upload.csv", defaults)


def _draft_dep():
    """草稿操作：已改初始密码 + 具备 draft 操作码（auditor 只读被拒）。"""

    def _dep(admin: dict = Depends(auth.require_admin_ready)) -> dict:
        from services import permissions as PERM

        if not PERM.allows(admin.get("role", "admin"), "action", "draft"):
            raise HTTPException(status_code=403, detail="角色无权执行采集草稿操作")
        return admin

    return _dep


@router.post("/drafts")
def draft_create(req: DraftCreateRequest, admin: dict = Depends(_draft_dep())):
    """生成草稿关系（写 draft_relations，不写正式表）。"""
    from services import draft_relations as DR

    if not req.items:
        raise HTTPException(status_code=400, detail="items 不能为空")
    return DR.create_drafts(
        req.items,
        entity_key=req.entity_key,
        operator=admin["username"],
        source_url=req.source_url,
        source_tier=req.source_tier,
    )


@router.get("/drafts")
def draft_list(
    entity_key: str = "",
    entity_id: str = "",
    status: str = "draft",
    limit: int = 100,
    admin: dict = Depends(auth.require_admin),
):
    from services import draft_relations as DR

    return {
        "ok": True,
        "items": DR.list_drafts(
            entity_key=entity_key, entity_id=entity_id, status=status, limit=limit
        ),
    }


@router.post("/drafts/{draft_id}/confirm")
def draft_confirm(draft_id: int, req: DraftDecisionRequest, admin: dict = Depends(_draft_dep())):
    """核验通过：血统硬校验 → 写正式关系 + 审计。"""
    from services import draft_relations as DR

    result = DR.confirm(draft_id, operator=admin["username"], reason=req.reason)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "确认失败"))
    return result


@router.post("/drafts/{draft_id}/reject")
def draft_reject(draft_id: int, req: DraftDecisionRequest, admin: dict = Depends(_draft_dep())):
    from services import draft_relations as DR

    result = DR.reject(draft_id, operator=admin["username"], reason=req.reason)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "退回失败"))
    return result


@router.get("/health")
def admin_health(admin: dict = Depends(auth.require_admin)):
    """运行时健康：复用 observability.snapshot()，零成本。"""
    from services import observability as OBS

    snap = OBS.snapshot(recent=20)
    return {"ok": True, "health": snap}


@router.get("/audit-actions")
def admin_audit_actions(limit: int = 50, admin: dict = Depends(auth.require_admin)):
    """操作审计聚合：复用 data_changes / login_attempts / 访问日志，零新表。"""
    from services import admin_auth as AU
    from services import data_versions as DV
    from services import observability as OBS

    changes = DV.changes(limit=limit)
    attempts = AU.recent_attempts(limit=limit)
    recent = OBS.snapshot(recent=min(limit, 100)).get("recent", [])
    return {
        "ok": True,
        "data_changes": changes,
        "login_attempts": attempts,
        "access_recent": recent,
    }
