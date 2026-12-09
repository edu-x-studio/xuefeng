"""统一实体写路径（G10-B4）。

从 ``routers/admin_routes/_common.py::_dispatch_write`` 迁出：那段 130 行的 if/elif
在 HTTP 层直接 ``s.add()`` 写 ORM + 拼审计，属于"路由知道太多"。迁移后：

- 路由只做鉴权、参数校验、把 payload 交下来；
- 写规则、审计、缓存失效都在服务层，可被脚本/任务复用、可单测；
- 缓存失效改由 ``run_after_commit`` 触发（提交成功后才清），消除
  "先失效、后用未提交数据回填旧值" 的窗口。

对外契约不变：返回 ``{"ok": bool, ...}``，不支持的实体明确拒绝。
"""

from __future__ import annotations

import json
from typing import Any

from db.database import run_after_commit, session_scope
from db.models import ContentSource, Major, Question, Resource

from . import audit

# 每个实体允许在线写的字段（payload 键）。UI-3：前端 admin/src/registry/fields.js
# 的 EDIT_SPEC 必须与此完全一致——多一个就是假控件，少一个就是能力没露出来。
# tests/test_g11_ui3_fields.py 双向校验。
WRITABLE_FIELDS: dict[str, tuple[str, ...]] = {
    "major": ("codes", "mapping_type", "needs_verification"),
    "military_claim": ("url", "role", "add_link", "winner_source_id"),
    "volunteer": ("mode", "undergrad", "junior"),
    "exam_authority": ("authority", "home"),
    "opinion": (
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
        "tags",
    ),
    "diagnose": ("label", "type", "hint", "options"),
    "resource": ("cat", "lic", "meta", "desc", "links"),
    "content_source": ("value",),
}


def _invalidate_caches() -> None:
    """提交成功后清理缓存：content 重载 + 全部服务缓存。"""
    from services import cache as CACHE
    from services import content as C
    from services import glossary as GL
    from services import school_graph as SG

    CACHE.register("services.content.reload_from_db", C.reload_from_db)
    CACHE.register("services.school_graph.invalidate_cache", SG.invalidate_cache)
    CACHE.register("services.glossary.invalidate_cache", GL.invalidate_cache)
    CACHE.invalidate_all()


def dispatch(
    key: str,
    entity_id: str,
    payload: dict[str, Any],
    *,
    operator: str,
    reason: str,
    mode: str,
) -> dict[str, Any]:
    """把统一写请求分发到实体原有 service；不支持写的实体明确拒绝。"""
    if key == "major":
        from services import major_catalog as MC

        # verify 语义：核验后默认仍需复核=False；edit 语义保持"仍需复核"
        needs = payload.get("needs_verification", mode != "verify")
        return MC.set_codes(
            entity_id,
            codes=payload.get("codes", []),
            mapping_type=payload.get("mapping_type", ""),
            needs_verification=bool(needs),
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

    if key == "volunteer":
        # G11-B3：志愿数上限是逐省地基口径（权威 doc），行内字段真实可编辑。
        # 注意 volunteer_limits._load() 优先读 volunteer_limits_official（官方版），
        # 必须写「当前生效」的 namespace，否则写普通版读不到（真源分裂陷阱）。
        from services import authoritative as AUTH
        from services import volunteer_limits as VL

        namespace = "volunteer_limits_official" if VL.is_official_source() else "volunteer_limits"
        doc = AUTH.doc(namespace) or {}
        provinces = dict(doc.get("provinces") or {})
        province = str(entity_id)
        cur = dict(provinces.get(province) or {})
        updated = False
        for field in ("mode", "undergrad", "junior"):
            if field in payload:
                value = payload[field]
                cur[field] = int(value) if field in ("undergrad", "junior") else str(value)
                updated = True
        if not updated and province not in provinces:
            return {"ok": False, "error": f"未找到志愿数记录：{province}，且无字段可写"}
        provinces[province] = cur
        new_doc = dict(doc)
        new_doc["provinces"] = provinces
        saved = AUTH.put(
            namespace,
            new_doc,
            operator=operator,
            reason=reason or f"志愿数上限 {province} 维护",
            action="patch",
        )
        if hasattr(VL, "_CACHE"):
            VL._CACHE.clear()
        return {
            "ok": True,
            "dataset": f"auth:{namespace}",
            "field": "provinces",
            "entity": province,
            **saved,
        }

    if key == "exam_authority":
        # G11-B3：考试院来源是地基口径（权威 doc），逐省编辑后写回 + 失效缓存。
        # payload: {authority?, home?}，entity_id = 省份名（与注册表 pk 一致）
        from services import authoritative as AUTH
        from services import exam_authorities as EA

        doc = AUTH.doc("exam_authorities") or {}
        provinces = dict(doc.get("provinces") or {})
        province = str(entity_id)
        cur = dict(provinces.get(province) or {})
        updated = False
        for field in ("authority", "home"):
            if field in payload:
                cur[field] = str(payload[field])
                updated = True
        if not updated and province not in provinces:
            return {"ok": False, "error": f"未找到考试院来源：{province}，且无字段可写"}
        provinces[province] = cur
        new_doc = dict(doc)
        new_doc["provinces"] = provinces
        saved = AUTH.put(
            "exam_authorities",
            new_doc,
            operator=operator,
            reason=reason or f"考试院来源 {province} 维护",
            action="patch",
        )
        EA.invalidate_cache()
        return {
            "ok": True,
            "dataset": "auth:exam_authorities",
            "field": "provinces",
            "entity": province,
            **saved,
        }

    if key not in ("opinion", "diagnose", "resource", "content_source"):
        return {"ok": False, "error": f"实体 {key} 不支持在线{mode}，请使用对应作业入口"}

    action = "verify" if mode == "verify" else "patch"
    with session_scope() as s:
        record = _apply_row_write(s, key, str(entity_id), payload)
        if record is None:
            return {"ok": False, "error": f"未找到 {key} 记录：{entity_id}"}
        dataset, field, old_value = record
        audit.record_change(
            s,
            dataset=dataset,
            action=action,
            entity=str(entity_id),
            field=field,
            old_value=old_value,
            new_value=json.dumps(payload, ensure_ascii=False),
            reason=reason,
            operator=operator,
        )
        # 提交后再清缓存（见模块 docstring）
        run_after_commit(s, _invalidate_caches)
    return {"ok": True, "dataset": dataset, "field": field, "entity": str(entity_id)}


def _apply_row_write(
    s: Any, key: str, entity_id: str, payload: dict[str, Any]
) -> tuple[str, str, str] | None:
    """按实体类型写行级表，返回 (dataset, field, old_value)；找不到行返回 None。"""
    old_value = ""
    field = ""

    if key == "opinion":
        row = s.query(Major).filter(Major.name == entity_id).first()
        if row is None:
            return None
        for name in [f for f in WRITABLE_FIELDS["opinion"] if f != "tags"]:
            if name in payload:
                old_value += f"{name}={getattr(row, name, '')};"
                setattr(row, name, payload[name])
                field = name
        if "tags" in payload:
            row.tags = json.dumps(payload["tags"], ensure_ascii=False)
        return "majors", field, old_value

    if key == "diagnose":
        row = s.get(Question, entity_id)
        if row is None:
            return None
        for name in [f for f in WRITABLE_FIELDS["diagnose"] if f != "options"]:
            if name in payload:
                setattr(row, name, payload[name])
                field = name
        if "options" in payload:
            row.options = json.dumps(payload["options"], ensure_ascii=False)
        return "questions", field, old_value

    if key == "resource":
        row = s.query(Resource).filter(Resource.name == entity_id).first()
        if row is None:
            return None
        for name in [f for f in WRITABLE_FIELDS["resource"] if f != "links"]:
            if name in payload:
                setattr(row, name, payload[name])
                field = name
        if "links" in payload:
            row.links = json.dumps(payload["links"], ensure_ascii=False)
        return "resources", field, old_value

    # content_source
    value = payload.get("value", payload.get(entity_id, ""))
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False)
    row = s.get(ContentSource, entity_id)
    if row is None:
        row = ContentSource(field=entity_id, value=str(value))
        s.add(row)
        return "content_sources", entity_id, ""
    old_value = row.value
    row.value = str(value)
    return "content_sources", entity_id, old_value
