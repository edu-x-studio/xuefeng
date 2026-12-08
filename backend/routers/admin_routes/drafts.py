"""管理端 drafts 域路由（G5 从 admin.py 拆分）。"""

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


@router.post("/drafts/preview")
async def draft_preview(
    file: UploadFile = File(...),
    year: int | None = Form(None),
    province: str | None = Form(None),
    subject: str | None = Form(None),
    source_url: str = Form(""),
    admin: dict = Depends(require_action("edit", ready=True)),
) -> dict[str, Any]:
    """采集预览：只解析匹配，绝不写库。冲突行走「去补院校」重跑。"""
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="文件为空")
    if len(raw) > 20 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="文件过大（上限 20MB）")
    from services import draft_relations as DR

    defaults = {"year": year, "province": province, "subject": subject, "source_url": source_url}
    return DR.match_rows(raw, file.filename or "upload.csv", defaults)


@router.post("/drafts")
def draft_create(req: DraftCreateRequest, admin: dict = Depends(_draft_dep())) -> dict[str, Any]:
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
) -> dict[str, Any]:
    from services import draft_relations as DR

    return {
        "ok": True,
        "items": DR.list_drafts(
            entity_key=entity_key, entity_id=entity_id, status=status, limit=limit
        ),
    }


@router.post("/drafts/{draft_id}/confirm")
def draft_confirm(
    draft_id: int, req: DraftDecisionRequest, admin: dict = Depends(_draft_dep())
) -> dict[str, Any]:
    """核验通过：血统硬校验 → 写正式关系 + 审计。"""
    from services import draft_relations as DR

    result = DR.confirm(draft_id, operator=admin["username"], reason=req.reason)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "确认失败"))
    return result


@router.post("/drafts/{draft_id}/reject")
def draft_reject(
    draft_id: int, req: DraftDecisionRequest, admin: dict = Depends(_draft_dep())
) -> dict[str, Any]:
    from services import draft_relations as DR

    result = DR.reject(draft_id, operator=admin["username"], reason=req.reason)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "退回失败"))
    return result
