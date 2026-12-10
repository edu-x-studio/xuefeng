"""管理端 system 域路由（G5 从 admin.py 拆分）。"""

from typing import Any

from schemas import TodoBoard

from ._common import (  # noqa: F401
    ACQ,
    DBC,
    DQ,
    DS,
    DV,
    GROUND_RULE_LABELS,
    MAX_UPLOAD_BYTES,
    SA,
    SL,
    TARGET_LABEL,
    UTC,
    A,
    AcquisitionUpdate,
    AdminUser,
    APIRouter,
    ArtifactMark,
    BaselineCreate,
    BaselinePatch,
    BaseModel,
    ChangePasswordRequest,
    CloneRequest,
    ContentSource,
    DataChange,
    DbConfigRequest,
    Depends,
    DraftCreateRequest,
    DraftDecisionRequest,
    EntityEditRequest,
    Field,
    File,
    FileResponse,
    Form,
    GroundRulePatch,
    HTTPException,
    LoginRequest,
    Major,
    MajorCodePatch,
    MilitaryEvidencePatch,
    MilitaryScoreIn,
    OfficialImportRequest,
    PublishRequest,
    Query,
    Question,
    RankSyncRequest,
    Request,
    Resource,
    RollbackRequest,
    SeedImportRequest,
    StreamingResponse,
    SyncRequest,
    UploadFile,
    _build_dictionary,
    _dispatch_write,
    _draft_dep,
    _entity_write_dep,
    _parse_official_upload,
    _pending_sync,
    _pool_filter,
    _source_signatures,
    auth,
    contextlib,
    csv,
    datetime,
    io,
    json,
    os,
    repo,
    require_action,
    router,
    seed_mod,
    select,
    session_scope,
)


@router.get("/db-config")
def db_config_state(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """当前数据库配置（口令掩码）+ 各方言驱动可用性 + 上次应用结果。"""
    return DBC.state()


@router.post("/db-config/test")
def db_config_test(
    req: DbConfigRequest, admin: dict = Depends(require_action("db_config", ready=True))
) -> dict[str, Any]:
    """只试连：不改配置、不切换、不落盘。"""
    try:
        result = DBC.test_connection(req.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": result["ok"], **result}


@router.post("/db-config/apply")
def db_config_apply(
    req: DbConfigRequest, admin: dict = Depends(require_action("db_config", ready=True))
) -> dict[str, Any]:
    """试连 → 落盘配置 → 切换连接 → 建表迁移播种（立即初始化并落盘数据）。"""
    try:
        result = DBC.apply_config(
            req.model_dump(), seed=req.seed, username=admin.get("username", "")
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not result.get("ok"):
        # 连通性/初始化/播种失败都以 400 返回；把 hint 拼进 detail，
        # 前端 catch 只读 message。
        # 不再另塞 X-Db-Hint：HTTP header 只允许 US-ASCII，中文提示写进去会让
        # Starlette 在构造响应时抛 UnicodeEncodeError，错误响应自身变成 500
        # （2026-12-10 事故，门禁见 tests/test_error_header_encoding.py）。
        hint = result.get("hint") or ""
        detail = result.get("error") or "配置失败"
        if hint:
            detail = f"{detail}（{hint}）"
        raise HTTPException(status_code=400, detail=detail)
    return {"ok": True, "message": "数据库已切换并完成初始化播种", **result}


@router.post("/db-config/reset")
def db_config_reset(
    admin: dict = Depends(require_action("db_config", ready=True)),
) -> dict[str, Any]:
    """恢复默认 SQLite：清除落盘配置并重新初始化。"""
    result = DBC.reset_to_default(username=admin.get("username", ""))
    if not result.get("ok"):
        hint = result.get("hint") or ""
        detail = result.get("error") or "恢复默认失败"
        if hint:
            detail = f"{detail}（{hint}）"
        raise HTTPException(status_code=400, detail=detail)
    return {"ok": True, "message": "已恢复默认 SQLite 数据库", **result}


@router.get("/overview")
def overview(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    # S13-B2：院校口径统一取 university_stats，看板不再混用旧表计数。
    from services import university_stats as US

    stats = US.summary()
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
            # S13：不再写死 2868。ok 的判据是「身份文档在且可加和」，
            # 差额写进 detail 让人能自己对账，而不是靠一个魔法阈值。
            "status": "ok" if (not stats["degraded"] and stats["total"] > 0) else "warn",
            "detail": (
                f"{stats['total']} 所（教育部名单 {stats['national_count']} + 军校 "
                f"{stats['military']} + 聚合条目 {stats['virtual_group']}）；"
                f"本科 {stats['benke']} / 专科 {stats['zhuanke']}"
            ),
        },
        {
            "key": "elite",
            "label": "985/211 权威清单",
            "status": "ok"
            if stats["is_985"] > 0 and stats["is_211"] >= stats["is_985"]
            else "warn",
            "detail": (
                f"985 {stats['is_985']} 所 · 211 {stats['is_211']} 所"
                f"（含 985；已排除聚合条目重复计数）"
            ),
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
            "detail": "来源分为官方 / 官方转录 / 派生 / 估算 / 示例五档；"
            "估算类数据不按事实口径对外展示",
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
        {"name": "本科", "value": stats["benke"]},
        {"name": "专科", "value": stats["zhuanke"]},
    ]
    tier_dist = [
        {"name": "985", "value": stats["is_985"]},
        {"name": "211（非985）", "value": stats["is_211_non_985"]},
        {"name": "普通本科", "value": max(0, stats["benke"] - stats["is_211"])},
        {"name": "高职专科", "value": stats["zhuanke"]},
    ]

    return {
        "ok": True,
        "admin": {
            "username": admin["username"],
            "must_change_password": profile.get("must_change_password"),
        },
        "kpis": {
            "universities": stats["total"],
            "benke": stats["benke"],
            "zhuanke": stats["zhuanke"],
            "elite_985": stats["is_985"],
            "elite_211": stats["is_211"],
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
        "province_dist": US.province_distribution(10),
        "level_dist": level_dist,
        "tier_dist": tier_dist,
        "checks": checks,
        "jobs": jobs,
        "coverage": coverage,
        "generated_at": datetime.now(UTC).isoformat(),
    }


@router.get("/meta")
def meta(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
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


@router.get("/health")
def admin_health(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """运行时健康：复用 observability.snapshot()，零成本。"""
    from services import observability as OBS

    snap = OBS.snapshot(recent=20)
    return {"ok": True, "health": snap}


@router.get("/audit-actions")
def admin_audit_actions(
    limit: int = 50, admin: dict = Depends(auth.require_admin)
) -> dict[str, Any]:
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


@router.get("/todos", response_model=TodoBoard, response_model_exclude_unset=True)
def admin_todos(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """今日待办：聚合地基/身份/源文件缺口 + 人对任务的状态（G11-B5）。"""
    from services import admin_todos as TODOS

    return TODOS.overview()


@router.post("/todos/{todo_key}/claim")
def claim_todo(
    todo_key: str, req: dict, admin: dict = Depends(require_action("edit", ready=True))
) -> dict[str, Any]:
    """G11-B5：认领待办（assignee 来自请求，操作人来自登录态）。"""
    from services import todo_tasks as TT

    return TT.claim(todo_key, (req or {}).get("assignee", ""), admin["username"])


@router.post("/todos/{todo_key}/complete")
def complete_todo(
    todo_key: str,
    req: dict | None = None,
    admin: dict = Depends(require_action("edit", ready=True)),
) -> dict[str, Any]:
    """G11-B5：完成待办（结果留痕）。"""
    from services import todo_tasks as TT

    return TT.complete(todo_key, (req or {}).get("result", ""), admin["username"])


@router.post("/todos/{todo_key}/reopen")
def reopen_todo(
    todo_key: str,
    req: dict | None = None,
    admin: dict = Depends(require_action("edit", ready=True)),
) -> dict[str, Any]:
    """G11-B5：退回已完成任务。"""
    from services import todo_tasks as TT

    return TT.reopen(todo_key, (req or {}).get("reason", ""), admin["username"])


@router.post("/todos/{todo_key}/comment")
def comment_todo(
    todo_key: str, req: dict, admin: dict = Depends(require_action("edit", ready=True))
) -> dict[str, Any]:
    """G11-B5：备注待办。"""
    from services import todo_tasks as TT

    return TT.comment(todo_key, (req or {}).get("comment", ""), admin["username"])


@router.get("/jobs")
def list_jobs(limit: int = 20, admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    return {"ok": True, "rows": repo.recent_jobs(limit)}


@router.get("/jobs/{job_id}")
def job_detail(job_id: int, admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """G11-B5：异步作业进度查询（含 running/success/failed + 行数统计）。"""
    from services import jobs as JOBS

    return JOBS.job_status(job_id)


@router.get("/backups")
def list_backups(admin: dict = Depends(require_action("backup", ready=True))) -> dict[str, Any]:
    """G11-B6：备份清单。"""
    from services import backup as BK

    return BK.list_backups()


@router.post("/backups")
def create_backup(
    req: dict | None = None, admin: dict = Depends(require_action("backup", ready=True))
) -> dict[str, Any]:
    """G11-B6：SQLite 在线一致性备份（WAL checkpoint + 快照）。"""
    from services import backup as BK

    body = req or {}
    return BK.create(keep=int(body.get("keep", 7)), compress=bool(body.get("compress", False)))


@router.post("/backups/verify")
def verify_backup(
    req: dict, admin: dict = Depends(require_action("backup", ready=True))
) -> dict[str, Any]:
    """G11-B6：校验备份可打开（PRAGMA quick_check）。"""
    from services import backup as BK

    return BK.verify((req or {}).get("name", ""))


@router.get("/backups/download")
def download_backup(
    name: str, admin: dict = Depends(require_action("backup", ready=True))
) -> FileResponse:
    """G11-B6：下载备份文件（文件名白名单，防穿越）。"""
    from services import backup as BK

    path = BK.download_path(name)
    return FileResponse(path, filename=name, media_type="application/octet-stream")
