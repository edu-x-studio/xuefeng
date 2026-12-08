"""管理端 sources 域路由（G5 从 admin.py 拆分）。"""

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


@router.get("/sources")
def sources(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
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


@router.get("/acquisition")
def get_acquisition(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """采集台账矩阵：31 省 × 年份 × 数据类，登记状态 + 库内实测覆盖。"""
    return {"ok": True, **ACQ.matrix()}


@router.post("/acquisition")
def update_acquisition(
    req: AcquisitionUpdate, admin: dict = Depends(require_action("edit", ready=True))
) -> dict[str, Any]:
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


@router.get("/source-archive")
def source_archive_list(
    province: str = Query(default=""),
    year: int | None = Query(default=None),
    status: str = Query(default=""),
    category: str = Query(default=""),
    admin: dict = Depends(auth.require_admin),
) -> dict[str, Any]:
    """源文件待办列表：缺口行带可点考试院链接 + 已存证文件，供人工处理。"""
    return SA.list_artifacts(province=province, year=year, status=status, category=category)


@router.get("/source-archive/summary")
def source_archive_summary(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """待办概览：总数 / 待人工 / 已存证文件数。"""
    return SA.summary()


@router.post("/source-archive/scan")
def source_archive_scan(
    admin: dict = Depends(require_action("edit", ready=True)),
) -> dict[str, Any]:
    """扫描全国缺口并登记待办（幂等、不联网，从适配器注册事实补可点链接）。"""
    return SA.scan_gaps()


@router.post("/source-archive/{artifact_id}/fetch")
def source_archive_fetch(
    artifact_id: int, admin: dict = Depends(require_action("edit", ready=True))
) -> dict[str, Any]:
    """受控抓取该待办的原始文件落库存证（单条隔离失败，不 OCR、不自动当数据）。"""
    res = SA.fetch_and_archive(artifact_id)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "抓取失败")
    return res


@router.post("/source-archive/{artifact_id}/status")
def source_archive_mark(
    artifact_id: int, req: ArtifactMark, admin: dict = Depends(require_action("edit", ready=True))
) -> dict[str, Any]:
    """人工回写处理状态与备注。"""
    res = SA.mark(artifact_id, status=req.status, note=req.note, operator=admin["username"])
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "更新失败")
    return res


@router.get("/source-archive/{artifact_id}/file")
def source_archive_file(
    artifact_id: int, admin: dict = Depends(auth.require_admin_flexible)
) -> FileResponse:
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
