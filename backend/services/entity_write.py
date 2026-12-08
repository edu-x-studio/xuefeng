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
        for name in (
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
        ):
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
        for name in ("label", "type", "hint"):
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
        for name in ("cat", "lic", "meta", "desc"):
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
