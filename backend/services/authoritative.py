"""权威源读写层：DB 是功能数据的唯一权威源。

设计纪律（本轮架构翻转的核心）：
- 地基口径 JSON 文件降级为**构建期种子**，仅在 seed 灌库时读取一次；
- 服务层 ``_load()`` 只读本模块从 `authoritative_docs` 表取回的完整文档；
- 后台管理写操作经本模块写 DB，并记 `data_changes` 审计轨迹；
- 不再有"服务层直接 open(data/*.json)"作为功能数据源的路径。

这样保证：断网可用（全在本地 DB）、可核验、可回滚、可审计，且所有服务
对外函数签名与 coverage 口径保持不变（读的是同一份完整文档）。
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime

# namespace → 构建期种子文件名（相对 backend/data）；seed 用。
SEEDS: dict[str, str] = {
    "major_catalog": "major_catalog.json",
    "unified_universities": "unified_universities.json",
    "military_registry": "military_registry.json",
    "military_scores": "military_scores.json",
    "exam_authorities": "exam_authorities.json",
    "special_admission": "special_admission_types.json",
    "batch_taxonomy": "batch_taxonomy.json",
    "volunteer_limits": "volunteer_limits.json",
    "volunteer_limits_official": "volunteer_limits_official.json",
    "control_lines": "admission_control_lines_2022_2026.json",
    "university_websites": "university_websites.json",
    "province_admission_sources": "province_admission_sources.json",
    "civil_service_official": "civil_service_official.json",
    "employment_reports": "employment_reports.json",
    "content": "../shared/content.json",  # 观点/资源/问答（前后端共用内容源）
}

DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data"))
SHARED_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "shared"))


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def doc(namespace: str) -> dict | None:
    """运行时读取：从 DB 权威表取完整文档。DB 是唯一权威源，不回退 JSON 文件。"""
    from db.database import session_scope
    from db.models import AuthoritativeDoc
    try:
        with session_scope() as s:
            row = s.get(AuthoritativeDoc, namespace)
            if row is None:
                return None
            return json.loads(row.payload)
    except Exception:  # noqa: BLE001 - 无库/建表前返回 None，由调用方给空结构
        return None


def exists(namespace: str) -> bool:
    return doc(namespace) is not None


def namespaces() -> list[str]:
    from db.database import session_scope
    from db.models import AuthoritativeDoc
    from sqlalchemy import select
    try:
        with session_scope() as s:
            return list(s.scalars(select(AuthoritativeDoc.namespace)).all())
    except Exception:  # noqa: BLE001
        return []


def put(namespace: str, payload: dict, *, operator: str = "system",
        reason: str = "", action: str = "patch") -> dict:
    """后台写入：写权威表 + data_changes 审计。JSON 种子文件不再被写回。"""
    from db.database import session_scope
    from db.models import AuthoritativeDoc, DataChange
    text = json.dumps(payload, ensure_ascii=False)
    with session_scope() as s:
        row = s.get(AuthoritativeDoc, namespace)
        old = row.payload if row else ""
        if row is None:
            row = AuthoritativeDoc(namespace=namespace)
            s.add(row)
        row.payload = text
        row.sha256 = _sha(text)
        row.source_file = SEEDS.get(namespace, "")
        s.add(DataChange(
            dataset=f"auth:{namespace}", year=0, action=action,
            entity=namespace, field="payload",
            old_value=_sha(old)[:16], new_value=row.sha256[:16],
            reason=reason or f"{namespace} 权威源更新", operator=operator,
        ))
    return {"ok": True, "namespace": namespace, "sha256": row.sha256}


def seed_into(session, force: bool = False) -> dict:
    """构建期播种（接受外部 session）：把种子 JSON 灌入权威表（幂等）。

    - 已有 namespace 且非 force：跳过（保留后台写库后的权威数据，不被种子覆盖）；
    - force：以种子覆盖（用于重建 / 回滚到构建期状态）。
    仅此函数读 JSON 文件——它是种子入口，不是功能数据源。
    """
    from db.models import AuthoritativeDoc
    from sqlalchemy import select
    stat = {"ok": True, "inserted": 0, "updated": 0, "skipped": 0, "total": 0, "errors": []}
    existing = {r.namespace: r for r in session.scalars(select(AuthoritativeDoc)).all()}
    for ns, fname in SEEDS.items():
        # content 的种子在 shared/ 目录，其余在 data/ 目录
        path = os.path.join(SHARED_DIR, "content.json") if ns == "content" \
            else os.path.join(DATA_DIR, fname)
        stat["total"] += 1
        if not os.path.isfile(path):
            stat["skipped"] += 1
            continue
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = f.read()
            json.loads(raw)  # 校验合法
        except Exception as exc:  # noqa: BLE001
            stat["errors"].append({"namespace": ns, "error": str(exc)})
            continue
        h = _sha(raw)
        row = existing.get(ns)
        if row is None:
            session.add(AuthoritativeDoc(namespace=ns, payload=raw, source_file=fname, sha256=h))
            stat["inserted"] += 1
        elif force and row.sha256 != h:
            row.payload, row.sha256, row.source_file = raw, h, fname
            stat["updated"] += 1
        else:
            stat["skipped"] += 1
    return stat


def seed_all(force: bool = False) -> dict:
    """后台端点用：自开 session 调用 seed_into。"""
    from db.database import session_scope
    with session_scope() as s:
        return seed_into(s, force=force)
