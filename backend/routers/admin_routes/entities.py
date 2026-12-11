"""管理端 entities 域路由（G5 从 admin.py 拆分）。"""

from typing import Any

from schemas import EntityPage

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
    ProvinceUpsert,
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


@router.post("/provinces")
def admin_province_upsert(
    req: ProvinceUpsert, admin: dict = Depends(require_action("edit"))
) -> dict[str, Any]:
    """行政区划维护（#4）：新增/改名/调整顺序，写权威表 + data_changes 审计。

    只改 provinces 表；services.options.provinces() 从库读，前端下拉与字典随之更新。
    """
    from db.models import Province
    from services import audit as AUD
    from services import options as OPT

    name = req.name.strip()
    if not name or len(name) > 32:
        raise HTTPException(status_code=400, detail="省份名非法（1–32 字符）")
    with session_scope() as s:
        row = s.get(Province, name)
        if row is None:
            row = Province(name=name, sort=int(req.sort or 999), active=bool(req.active))
            s.add(row)
            old = ""
        else:
            old = f"sort={row.sort},active={row.active}"
            row.sort = int(req.sort or row.sort)
            row.active = bool(req.active)
        AUD.record_change(
            s,
            dataset="provinces",
            action="province_upsert",
            entity="province",
            field=name,
            old_value=old,
            new_value=f"sort={row.sort},active={row.active}",
            reason=req.reason or "行政区划维护",
            operator=admin["username"],
        )
    OPT.invalidate_cache()
    return {"ok": True, "name": name, "sort": row.sort, "active": row.active}


@router.delete("/provinces")
def admin_province_delete(
    name: str,
    reason: str = "",
    admin: dict = Depends(require_action("edit")),
) -> dict[str, Any]:
    """删除自定义省份（种子 31 省不许删，避免把基础数据删空）。"""
    from db.models import Province
    from services import audit as AUD
    from services import options as OPT

    name = name.strip()
    if name in OPT.PROVINCES:
        raise HTTPException(status_code=400, detail="种子省份不可删除，请改为禁用")
    with session_scope() as s:
        row = s.get(Province, name)
        if row is None:
            raise HTTPException(status_code=404, detail=f"未知省份：{name}")
        s.delete(row)
        AUD.record_change(
            s,
            dataset="provinces",
            action="province_upsert",
            entity="province",
            field=name,
            old_value=f"sort={row.sort},active={row.active}",
            new_value="",
            reason=reason or "删除自定义省份",
            operator=admin["username"],
        )
    OPT.invalidate_cache()
    return {"ok": True, "name": name}


@router.get("/foundation")
def admin_foundation(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """G0–G4 九类地基真实覆盖（只读聚合，逐项隔离失败）。"""
    from services import foundation as FD

    return FD.overview()


@router.get("/warehouse")
def admin_warehouse(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """落库状态审计（L0–L4）：DB 副本 vs JSON 真源行数对比（只读）。"""
    from services import warehouse as WH

    return WH.status()


@router.get("/majors")
def admin_majors(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """专业库管理（D3）：212 专业逐条口径 + 覆盖统计，读权威表。"""
    from services import major_catalog as MC

    return MC.list_majors()


@router.post("/majors/{name}/code")
def admin_major_set_code(
    name: str, req: MajorCodePatch, admin: dict = Depends(require_action("edit"))
) -> dict[str, Any]:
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


@router.get("/ground-rules")
def admin_ground_rules(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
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


@router.get("/ground-rules/{namespace}")
def admin_ground_rule_detail(
    namespace: str, admin: dict = Depends(auth.require_admin)
) -> dict[str, Any]:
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
    namespace: str, req: GroundRulePatch, admin: dict = Depends(require_action("edit"))
) -> dict[str, Any]:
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


@router.get("/dictionary")
def admin_dictionary(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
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
def admin_military(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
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


@router.post("/military/{code}/evidence")
def admin_military_evidence(
    code: str, req: MilitaryEvidencePatch, admin: dict = Depends(require_action("edit"))
) -> dict[str, Any]:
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
def admin_military_archive(
    code: str, admin: dict = Depends(require_action("edit"))
) -> dict[str, Any]:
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


@router.get("/military/scores")
def admin_military_scores(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """军校录取分核验：全部转录行 + 官方/参考分布 + 特控线校验。"""
    from services import military_scores as MS

    return {"ok": True, "rows": MS.all_scores(), "coverage": MS.coverage()}


@router.post("/military/scores")
def admin_add_military_score(
    req: MilitaryScoreIn, admin: dict = Depends(require_action("edit"))
) -> dict[str, Any]:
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
def admin_core_fields(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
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
def admin_police(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """F1 公安院校核验：公安类/司法类逐所展示官网/主管类别/别名/资格提示。"""
    from services import police_graph as PG

    return PG.graph()


@router.get("/data-quality")
def data_quality_report(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """一键体检：官方覆盖 / 溯源台账 / 落地区待办 / 位次交叉校验复检 / 跨年突变 / 种子一致性。"""
    return {"ok": True, **DQ.health_report()}


@router.get("/entities")
def unified_entities(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """可管理实体清单（发现页/编辑器用）。"""
    from services import entity_registry as ER

    return {"ok": True, "entities": ER.list_entities(), "domains": ER.DOMAINS}


@router.get("/entities/_meta")
def unified_entities_meta(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """实体元数据单一来源（key/标签/域/动作/pk），供前端运行时与工具对齐。

    前端 ENTITY_UI 只保留列与筛选展示配置；actions/pk 必须从本端点读取，
    不再在前端维护第二份注册表。
    """
    from services import entity_registry as ER

    return {
        "ok": True,
        "domains": ER.DOMAINS,
        "entities": {
            key: {
                "label": meta.get("label", ""),
                "domain": meta.get("domain", ""),
                "domain_label": ER.DOMAINS.get(meta.get("domain", ""), meta.get("domain", "")),
                "pk": meta.get("pk", ""),
                "actions": list(meta.get("actions", [])),
            }
            for key, meta in ER.ENTITIES.items()
        },
    }


@router.get(
    "/entities/{key}",
    response_model=EntityPage,
    response_model_exclude_unset=True,
)
def unified_entity_list(
    key: str,
    request: Request,
    q: str = "",
    page: int = 1,
    page_size: int = 20,
    admin: dict = Depends(auth.require_admin),
) -> dict[str, Any]:
    """统一实体列表：q 关键字 + filters（额外查询参数）→ 分页。

    G11-B1：前端工作台的年份/省份/专业上下文通过额外 query 参数下发
    （如 ?year=2025&province=北京），必须透传给 ER.load(filters=...)，
    否则筛选只到 URL、不进结果集。
    """
    from services import entity_registry as ER

    reserved = {"q", "page", "page_size"}
    filters = {k: v for k, v in request.query_params.items() if k not in reserved}
    return ER.load(key, q=q, page=page, page_size=page_size, filters=filters)


@router.get("/entities/{key}/{entity_id}")
def unified_entity_detail(
    key: str, entity_id: str, admin: dict = Depends(auth.require_admin)
) -> dict[str, Any]:
    """统一实体详情 + 血统摘要。"""
    from services import entity_registry as ER

    return ER.detail(key, entity_id)


@router.post("/entities/{key}/{entity_id}")
def unified_entity_edit(
    key: str,
    entity_id: str,
    req: EntityEditRequest,
    admin: dict = Depends(_entity_write_dep("edit")),
) -> dict[str, Any]:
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
) -> dict[str, Any]:
    """统一实体核验：分发到原 service；无来源/无有效值时被原 service 硬拒绝。"""
    from services import entity_registry as ER

    if not ER.get(key):
        raise HTTPException(status_code=404, detail=f"未知实体：{key}")
    result = _dispatch_write(key, entity_id, req, admin, mode="verify")
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "核验失败"))
    return result
