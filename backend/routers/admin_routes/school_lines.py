"""管理端 school_lines 域路由（G5 从 admin.py 拆分）。"""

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


@router.post("/school-lines/import")
async def import_school_lines(
    file: UploadFile = File(...),
    year: int | None = Form(None),
    province: str | None = Form(None),
    subject: str | None = Form(None),
    source_url: str = Form(""),
    mode: str = Form("merge"),
    dry_run: bool = Form(True),
    admin: dict = Depends(require_action("edit", ready=True)),
) -> dict[str, Any]:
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
) -> dict[str, Any]:
    return SL.lines_for(
        province=province, subject=subject, university=university, year=year, limit=limit
    )


@router.get("/school-lines/coverage")
def admin_school_line_coverage(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    return SL.coverage()


@router.get("/school-lines/seed-status")
def admin_school_line_seed_status(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """自托管种子可用性：仓库自带快照行数 + 官方可落库行数（只读）。"""
    return {"ok": True, **SL.seed_status()}


@router.post("/school-lines/import-seed")
def import_school_line_seed(
    req: SeedImportRequest | None = None, admin: dict = Depends(require_action("edit", ready=True))
) -> dict[str, Any]:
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


@router.get("/school-lines/official-status")
def admin_school_line_official_status(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """官方落地区（backend/data/official/）扫描结果：可落库行数 + 拒收明细（只读）。"""
    return {"ok": True, **SL.official_landing_rows()}


@router.post("/school-lines/import-official")
def import_school_line_official(
    req: OfficialImportRequest, admin: dict = Depends(require_action("edit", ready=True))
) -> dict[str, Any]:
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
    admin: dict = Depends(require_action("edit", ready=True)),
) -> dict[str, Any]:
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
def admin_school_line_official_sources(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """官方文件溯源台账（S8-A）：每个落过库的文件对应哪条官方链接、多少行。"""
    return {"ok": True, **SL.official_registry()}


@router.get("/official-assets")
def admin_official_assets(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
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
    admin: dict = Depends(require_action("edit", ready=True)),
) -> dict[str, Any]:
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
