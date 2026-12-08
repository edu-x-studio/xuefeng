"""今日待办聚合（只读）。

把散落在地基、核心字段、源文件、军校、同步台账里的缺口收口成统一待办。
纪律：
- 只聚合，不写任何真源；
- 单个数据源失败不影响其他待办；
- action.page 先兼容旧 key，S2 拆页后由前端别名继续路由。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

_LEVEL_ORDER = {"error": 0, "warning": 1, "info": 2}
_GROUP_ORDER = [
    ("foundation", "地基异常"),
    ("identity", "院校身份"),
    ("source", "源文件"),
    ("military", "军校数据"),
    ("sync", "同步台账"),
    ("official", "官方资产"),
    ("draft", "待核草稿"),
]


def _item(
    *,
    id: str,
    group: str,
    level: str,
    title: str,
    detail: str,
    count: int,
    page: str,
    tab: str = "",
    params: dict | None = None,
    entity: str = "",
    mode: str = "filter",
    filters: dict | None = None,
) -> dict:
    """构造待办卡片。

    action 同时携带新旧两套字段：
    - 新：entity/mode/filters → 前端打开统一实体编辑器的筛选态（任务闭环）；
    - 旧：page/tab/params → 兼容尚未迁移的入口与旧测试。
    """
    action = {"page": page, "tab": tab, "params": params or {}}
    if entity:
        action.update({"entity": entity, "mode": mode, "filters": filters or {}})
    return {
        "id": id,
        "group": group,
        "level": level,
        "title": title,
        "detail": detail,
        "count": int(count or 0),
        "action": action,
        "legacy_action": {"page": page, "section": tab or id},
    }


def _collect(errors: list[dict]) -> list[dict]:
    items: list[dict] = []

    # 1. 九类地基异常
    try:
        from services import foundation as FD

        overview = FD.overview()
        bad = [x for x in overview.get("items", []) if not x.get("ok")]
        if bad:
            items.append(
                _item(
                    id="foundation_abnormal",
                    group="foundation",
                    level="error",
                    title=f"{len(bad)} 类地基异常",
                    detail="；".join(
                        str(x.get("label") or x.get("key") or "未命名") for x in bad[:6]
                    ),
                    count=len(bad),
                    page="foundation",
                    tab="foundation",
                )
            )
    except Exception as exc:  # noqa: BLE001
        errors.append({"source": "foundation", "error": str(exc)})

    # 2. 官网待人工核实（复用 core-fields 同一口径）
    try:
        from services import source_archive as SA
        from services import unified_universities as UU

        cov = UU.coverage()
        try:
            pending_artifacts = SA.list_artifacts(category="website", status="pending_manual")
            queue = pending_artifacts.get("total", 0)
        except Exception:  # noqa: BLE001
            queue = 0
        count = max(int(queue or 0), int(cov.get("website_pending") or 0))
        if count:
            items.append(
                _item(
                    id="website_queue",
                    group="identity",
                    level="warning",
                    title=f"{count} 所院校官网待人工核实",
                    detail="取不到官方官网的院校已登记人工队列，不填第三方站点。",
                    count=count,
                    page="foundation",
                    tab="core-fields",
                    params={"status": "pending"},
                    entity="university",
                    mode="filter",
                    filters={"q": ""},
                )
            )
    except Exception as exc:  # noqa: BLE001
        errors.append({"source": "core-fields", "error": str(exc)})

    # 3. 源文件人工处理队列
    try:
        from services import source_archive as SA

        summary = SA.summary()
        pending = int(summary.get("pending") or 0)
        if pending:
            items.append(
                _item(
                    id="source_archive",
                    group="source",
                    level="warning",
                    title=f"{pending} 个源文件待人工处理",
                    detail="图片型/扫描件原件已归档，需人工核对来源和处理状态。",
                    count=pending,
                    page="source-archive",
                    tab="files",
                    params={"status": "pending_manual"},
                )
            )
    except Exception as exc:  # noqa: BLE001
        errors.append({"source": "source-archive", "error": str(exc)})

    # 4. 军校三源发布源待补链
    try:
        from services import military_graph as MG

        mx = MG.matrix()
        summary = mx.get("summary") or {}
        pending = int(summary.get("pending_manual") or 0) + int(summary.get("sources_pending") or 0)
        if pending:
            items.append(
                _item(
                    id="military_evidence",
                    group="military",
                    level="warning",
                    title=f"{pending} 项军校证据待补",
                    detail="发布源 URL/截图存证未齐，不冒充三源一致；逐校 claims 可在矩阵中补链。",
                    count=pending,
                    page="foundation",
                    tab="military",
                    params={"status": "pending_manual"},
                    entity="military_claim",
                    mode="filter",
                    filters={"q": ""},
                )
            )
    except Exception as exc:  # noqa: BLE001
        errors.append({"source": "military", "error": str(exc)})

    # 5. 军校录取分特控线偏差
    try:
        from services import military_scores as MS

        rows = MS.all_scores()
        bad = [r for r in rows if (r.get("control_line_check") or {}).get("status") == "mismatch"]
        if bad:
            items.append(
                _item(
                    id="military_score_mismatch",
                    group="military",
                    level="warning",
                    title=f"{len(bad)} 条军校分数特控线偏差",
                    detail="特控线与省考试院参考值偏差过大，需人工核对原件后修正。",
                    count=len(bad),
                    page="foundation",
                    tab="mil-scores",
                )
            )
    except Exception as exc:  # noqa: BLE001
        errors.append({"source": "military-scores", "error": str(exc)})

    # 6. 一分一段同步失败
    try:
        import rank_sync

        status = rank_sync.status()
        failed = []
        for province, row in (status.get("provinces") or {}).items():
            bad_years = [y for y in (row.get("years") or []) if not y.get("ok")]
            if not row.get("ok") or bad_years:
                failed.append({"province": province, "failed": len(bad_years)})
        if failed:
            items.append(
                _item(
                    id="rank_sync_failed",
                    group="sync",
                    level="warning",
                    title=f"{len(failed)} 省一分一段同步有失败",
                    detail="失败年份已在同步台账留痕；扫描件/OCR 一律不自动入库。",
                    count=len(failed),
                    page="lines",
                    tab="rank-sync",
                    params={"status": "failed"},
                )
            )
    except Exception as exc:  # noqa: BLE001
        errors.append({"source": "rank-sync", "error": str(exc)})

    # 7. 官方资产缺来源
    try:
        from services import official_assets as OA

        ov = OA.overview()
        missing = [
            a for a in ov.get("assets", []) if not a.get("error") and not a.get("source_url")
        ]
        if missing:
            items.append(
                _item(
                    id="official_asset_source",
                    group="official",
                    level="info",
                    title=f"{len(missing)} 类官方资产缺可点来源",
                    detail="资产规模已统计，但来源链接缺失，暂不能一键追溯到官方页面。",
                    count=len(missing),
                    page="official-assets",
                    tab="assets",
                )
            )
    except Exception as exc:  # noqa: BLE001
        errors.append({"source": "official-assets", "error": str(exc)})

    # 8. 落库缺口：真源有数据但 DB 副本为空（L0–L4 落库审计）
    try:
        from services import warehouse as WH

        st = WH.status()
        empty = [
            u
            for u in st.get("units", [])
            if u.get("status") == "empty" and (u.get("json_count") or 0) > 0
        ]
        if empty:
            items.append(
                _item(
                    id="warehouse_empty",
                    group="foundation",
                    level="warning",
                    title=f"{len(empty)} 类真源未落库",
                    detail="；".join(u["label"] for u in empty) + "。到系统同步页执行落库。",
                    count=len(empty),
                    page="release",
                    tab="warehouse",
                )
            )
    except Exception as exc:  # noqa: BLE001
        errors.append({"source": "warehouse", "error": str(exc)})

    # 9. 专业口径待核补码
    try:
        from services import major_catalog as MC

        cov = MC.coverage()
        pending = int(cov.get("needs_verification") or 0)
        if pending:
            items.append(
                _item(
                    id="major_code_pending",
                    group="foundation",
                    level="info",
                    title=f"{pending} 个专业待核官方代码",
                    detail="专业口径库已定位待核专业，逐条补码写入权威库后自动消除。",
                    count=pending,
                    page="majors",
                    tab="majors",
                    entity="major",
                    mode="filter",
                    filters={"q": ""},
                )
            )
    except Exception as exc:  # noqa: BLE001
        errors.append({"source": "major_catalog", "error": str(exc)})

    # B7：采集草稿待核队列 → 直达对象详情待核区
    try:
        from db.database import session_scope
        from db.models import DraftRelation

        with session_scope() as s:
            pending = s.query(DraftRelation).filter(DraftRelation.status == "draft").count()
        if pending:
            items.append(
                _item(
                    id="draft_relations",
                    group="draft",
                    level="warning",
                    title=f"{pending} 条采集草稿待核",
                    detail="采集产出的关系草稿带 source_url + sha256，核验通过才转正式关系。",
                    count=pending,
                    page="entity",
                    tab="drafts",
                    entity="school_line",
                    mode="drafts",
                    filters={"status": "draft"},
                )
            )
    except Exception as exc:  # noqa: BLE001
        errors.append({"source": "draft_relations", "error": str(exc)})

    items.sort(key=lambda x: (_LEVEL_ORDER.get(x["level"], 9), x["id"]))
    return items


def overview() -> dict:
    errors: list[dict] = []
    items = _collect(errors)
    # G11-B5：合并人对任务的状态（认领/完成/退回）。计算项仍动态生成，
    # 任务状态由 todo_tasks 表承载，计算项消失后不残留假待办。
    try:
        from services import todo_tasks as TT

        states = TT.states()
        for item in items:
            state = states.get(item["id"])
            if state:
                item["task_state"] = state
    except Exception:  # noqa: BLE001 - 任务状态不可用时退化为纯计算视图
        pass
    counts = {"error": 0, "warning": 0, "info": 0}
    for item in items:
        counts[item["level"]] = counts.get(item["level"], 0) + 1

    group_counts: dict[str, int] = {}
    for item in items:
        group_counts[item["group"]] = group_counts.get(item["group"], 0) + 1
    groups = [
        {"key": key, "label": label, "count": group_counts.get(key, 0)}
        for key, label in _GROUP_ORDER
        if group_counts.get(key, 0)
    ]

    return {
        "ok": True,
        "generated_at": datetime.now(timezone(timedelta(hours=8))).isoformat(),
        "summary": {
            "total": len(items),
            "critical": counts["error"],
            "warning": counts["warning"],
            "info": counts["info"],
        },
        "groups": groups,
        "items": items,
        "errors": errors,
    }
