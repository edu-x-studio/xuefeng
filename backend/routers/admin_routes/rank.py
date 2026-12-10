"""管理端 rank 域路由（G5 从 admin.py 拆分）。"""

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


@router.get("/rank-tables/provinces")
def admin_rank_provinces(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """31 省看板（含上次同步结果），管理端「按省一键同步」列表用。"""
    import rank_sync

    return {"ok": True, **rank_sync.overview()}


@router.post("/rank-tables/sync")
def admin_rank_sync(
    req: RankSyncRequest, admin: dict = Depends(require_action("sync", ready=True))
) -> dict[str, Any]:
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
def admin_rank_sync_status(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """上次同步结果台账（逐省逐年，含失败原因）。"""
    import rank_sync

    return {"ok": True, **rank_sync.status()}


@router.get("/data-coverage/debug")
def admin_data_coverage_debug(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """覆盖调试：数据库覆盖事实 + 磁盘采集辅助；磁盘存在不代表已落库。"""
    from services import coverage as COV

    return COV.debug()
