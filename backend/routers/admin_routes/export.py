"""管理端 export 域路由（G5 从 admin.py 拆分）。"""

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
    router,
    seed_mod,
    select,
    session_scope,
)


@router.get("/export/health-snapshot.json")
def export_health_snapshot(
    token: str | None = Query(default=None), admin: dict = Depends(auth.require_admin_flexible)
) -> StreamingResponse:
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


@router.get("/export/universities.csv")
def export_universities(
    token: str | None = Query(default=None), admin: dict = Depends(auth.require_admin_flexible)
) -> StreamingResponse:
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
) -> StreamingResponse:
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
