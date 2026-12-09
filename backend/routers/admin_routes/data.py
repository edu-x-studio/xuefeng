"""管理端 data 域路由（G5 从 admin.py 拆分）。"""

from typing import Any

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


@router.get("/baselines")
def list_baselines(
    province: str | None = None,
    subject: str | None = None,
    year: int | None = None,
    admin: dict = Depends(auth.require_admin),
) -> dict[str, Any]:
    active = repo.active_year()
    rows = repo.baseline_rows(province, subject, int(year) if year else active)
    return {
        "ok": True,
        "count": len(rows),
        "rows": rows,
        "year": int(year) if year else active,
        "active_year": active,
    }


@router.get("/versions")
def list_versions(
    dataset: str = "admission", admin: dict = Depends(auth.require_admin)
) -> dict[str, Any]:
    """数据版本总览：生效年份 + 各年份状态 + 待更新清单 + 最近变更。"""
    return DV.status(dataset)


@router.post("/versions/clone")
def clone_version(
    req: CloneRequest, admin: dict = Depends(require_action("publish", ready=True))
) -> dict[str, Any]:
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
) -> dict[str, Any]:
    """发布前校验（覆盖、数值、单调性、来源、同比波动）。"""
    return DV.validate_year(year, dataset)


@router.post("/versions/{year}/publish")
def publish_version(
    year: int,
    req: PublishRequest | None = None,
    admin: dict = Depends(require_action("publish", ready=True)),
) -> dict[str, Any]:
    """旧直连发布入口已封死。

    非管理员必须走 /approvals/prepare；管理员使用 /publish-direct，
    由界面弹框明确确认后执行。保留路由是为了让旧脚本收到可操作的 410，
    而不是静默改变生效版本。
    """
    raise HTTPException(
        status_code=410,
        detail="直连发布已封死：请使用复核审批，或由管理员在版本页确认后直接发布",
    )


@router.post("/versions/{year}/publish-direct")
def publish_version_direct(
    year: int,
    req: PublishRequest | None = None,
    admin: dict = Depends(require_action("publish", ready=True)),
) -> dict[str, Any]:
    """管理员确认后直接发布；仅 admin 角色可用，数据员仍必须走复核。"""
    if admin.get("role") != "admin":
        raise HTTPException(status_code=403, detail="直接发布仅限管理员；其他角色请提交复核")
    req = req or PublishRequest()
    result = DV.publish_year(year, dataset=req.dataset, operator=admin["username"], force=req.force)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.post("/versions/{year}/rollback")
def rollback_version(
    year: int,
    req: RollbackRequest | None = None,
    admin: dict = Depends(require_action("publish", ready=True)),
) -> dict[str, Any]:
    """旧直连回滚入口已封死；回滚统一走复核审批。"""
    raise HTTPException(
        status_code=410,
        detail="直连回滚已封死：请在复核审批页提交回滚",
    )


@router.get("/versions/{year}/pending")
def pending_updates(
    year: int | None = None, dataset: str = "admission", admin: dict = Depends(auth.require_admin)
) -> dict[str, Any]:
    """待更新清单（沿用往年值的行，按省份聚合）。"""
    return DV.pending_updates(year, dataset)


@router.patch("/baselines/{row_id}")
def patch_baseline(
    row_id: int, req: BaselinePatch, admin: dict = Depends(require_action("edit", ready=True))
) -> dict[str, Any]:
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
def create_baseline(
    req: BaselineCreate, admin: dict = Depends(require_action("edit", ready=True))
) -> dict[str, Any]:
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
) -> dict[str, Any]:
    return {"ok": True, "rows": DV.changes(dataset, year, limit)}


@router.post("/changes/{change_id}/undo")
def undo_change(
    change_id: int, admin: dict = Depends(require_action("edit", ready=True))
) -> dict[str, Any]:
    result = DV.undo_change(change_id, operator=admin["username"])
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.get("/events")
def list_events(
    limit: int = 50, kind: str | None = None, admin: dict = Depends(auth.require_admin)
) -> dict[str, Any]:
    return {"ok": True, "rows": repo.recent_events(limit, kind), "stats": repo.query_stats()}


@router.get("/sync/targets")
def sync_targets(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """同步目标清单（含 pipeline 类外部数据源任务）与各自最近一次执行记录。"""
    return DS.targets_catalog()


@router.post("/sync")
def sync(
    req: SyncRequest, admin: dict = Depends(require_action("sync", ready=True))
) -> dict[str, Any]:
    """执行同步（同步版，兼容既有调用）。seed 直接播种；pipeline 先跑脚本再播种。"""
    result = DS.run(req.targets, force=req.force, refresh=req.refresh, operator=admin["username"])
    if not result.get("ok") and not result.get("results"):
        raise HTTPException(status_code=400, detail=result.get("error") or "未指定有效同步目标")
    return result


@router.post("/sync/async")
def sync_async(
    req: SyncRequest, admin: dict = Depends(require_action("sync", ready=True))
) -> dict[str, Any]:
    """G11-B5：异步同步——立即返回 job_id，后台线程执行，用 /jobs/{id} 查进度。"""
    from services import jobs as JOBS

    return JOBS.submit_sync(
        req.targets, force=req.force, refresh=req.refresh, operator=admin["username"]
    )


@router.post("/approvals/prepare")
def prepare_approval(
    req: dict, admin: dict = Depends(require_action("approve", ready=True))
) -> dict[str, Any]:
    """G11-B6：提议高风险操作（publish/rollback），生成待确认审批。"""
    from services import approvals as AP

    body = req or {}
    return AP.prepare(str(body.get("action", "")), body, admin["username"])


@router.get("/approvals")
def list_approvals(
    limit: int = 50, admin: dict = Depends(require_action("approve", ready=True))
) -> dict[str, Any]:
    """G11-B6：审批列表。"""
    from services import approvals as AP

    return AP.list_approvals(limit)


@router.post("/approvals/{approval_id}/confirm")
def confirm_approval(
    approval_id: int, admin: dict = Depends(require_action("approve", ready=True))
) -> dict[str, Any]:
    """G11-B6：第二人确认并执行；禁止自操作自确认（409）。"""
    from services import approvals as AP

    return AP.confirm(approval_id, admin["username"])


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
) -> dict[str, Any]:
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


@router.get("/universities/identity-counts")
def university_identity_counts(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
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
