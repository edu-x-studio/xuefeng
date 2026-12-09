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
from typing import Any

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
    # B1：全对象后台补齐的权威源 namespace（文件已存在，之前未纳入）
    "police_registry": "police_registry.json",  # 公安院校库
    "employment_paths": "employment_paths.json",  # 就业职业映射
    "rank_tables": "rank_tables/",  # 一分一段（目录型，只存索引）
}

# 内容类（content/school_graph/domain_glossary）已改行级表，不再作为 blob 种子。
SHARED_SEEDS: set[str] = set()
# 目录型种子：只把目录结构摘要（年份/省份清单）灌入权威表，明细仍按文件读取
DIR_SEEDS = {"rank_tables"}

DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data"))
SHARED_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "shared"))


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def doc(namespace: str, session=None) -> dict | None:
    """运行时读取：从 DB 权威表取完整文档。DB 是唯一权威源，不回退 JSON 文件。

    ``session`` 用于**同一事务内**读取（批量播种时必需）：种子在一个事务里先灌
    authoritative 再灌业务表，此时另开连接看不到未提交数据，会退化成「每行一次
    空查询 + 一次提交」——14019 行校线因此慢了 60 秒（2026-12-09 切库实测）。
    """
    import json as _json

    from db.models import AuthoritativeDoc

    if session is not None:
        row = session.get(AuthoritativeDoc, namespace)
        return _json.loads(row.payload) if row is not None else None

    from db.database import session_scope

    try:
        with session_scope() as s:
            row = s.get(AuthoritativeDoc, namespace)
            if row is None:
                return None
            return _json.loads(row.payload)
    except Exception:  # noqa: BLE001 - 无库/建表前返回 None，由调用方给空结构
        return None


def exists(namespace: str) -> bool:
    return doc(namespace) is not None


def namespaces() -> list[str]:
    from sqlalchemy import select

    from db.database import session_scope
    from db.models import AuthoritativeDoc

    try:
        with session_scope() as s:
            return list(s.scalars(select(AuthoritativeDoc.namespace)).all())
    except Exception:  # noqa: BLE001
        return []


def put(
    namespace: str,
    payload: dict,
    *,
    operator: str = "system",
    reason: str = "",
    action: str = "patch",
) -> dict:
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
        s.add(
            DataChange(
                dataset=f"auth:{namespace}",
                year=0,
                action=action,
                entity=namespace,
                field="payload",
                old_value=_sha(old)[:16],
                new_value=row.sha256[:16],
                reason=reason or f"{namespace} 权威源更新",
                operator=operator,
            )
        )
    return {"ok": True, "namespace": namespace, "sha256": row.sha256}


def seed_into(session, force: bool = False) -> dict:
    """构建期播种（接受外部 session）：把种子 JSON 灌入权威表（幂等）。

    - 已有 namespace 且非 force：跳过（保留后台写库后的权威数据，不被种子覆盖）；
    - force：以种子覆盖（用于重建 / 回滚到构建期状态）。
    仅此函数读 JSON 文件——它是种子入口，不是功能数据源。
    """
    from sqlalchemy import select

    from db.models import AuthoritativeDoc

    stat: dict[str, Any] = {
        "ok": True,
        "inserted": 0,
        "updated": 0,
        "skipped": 0,
        "total": 0,
        "errors": [],
    }
    existing = {r.namespace: r for r in session.scalars(select(AuthoritativeDoc)).all()}
    for ns, fname in SEEDS.items():
        stat["total"] += 1
        # 目录型：只把「年份/省份」索引摘要灌入权威表，避免 2MB 明细入表单文档
        if ns in DIR_SEEDS:
            index = _dir_index(fname)
            if not index:
                stat["skipped"] += 1
                continue
            raw = json.dumps(index, ensure_ascii=False, sort_keys=True)
            json.loads(raw)
        else:
            # shared/ 目录下的种子（content/school_graph/domain_glossary），其余在 data/
            base = SHARED_DIR if ns in SHARED_SEEDS else DATA_DIR
            leaf = os.path.basename(fname)
            path = os.path.join(base, leaf)
            if not os.path.isfile(path):
                stat["skipped"] += 1
                continue
            try:
                with open(path, encoding="utf-8") as f:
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


def _dir_index(fname: str) -> dict:
    """目录型种子摘要：返回 {years:[...], provinces:[...], files:N}。

    明细（逐省 JSON）仍按既有 rank_tables 端点读取，权威表只承载索引，
    保证「DB 是权威源」不被 2MB 大文件破坏，也不改变对外 coverage 口径。
    """
    path = os.path.join(DATA_DIR, fname.rstrip("/"))
    if not os.path.isdir(path):
        return {}
    years, provinces, files = set(), set(), 0
    for root, _dirs, names in os.walk(path):
        for name in names:
            if not name.endswith(".json") or name.startswith("_"):
                continue
            files += 1
            provinces.add(os.path.splitext(name)[0])
            rel = os.path.relpath(root, path).split(os.sep)
            for part in rel:
                if part.isdigit():
                    years.add(int(part))
    return {
        "years": sorted(years),
        "provinces": sorted(provinces),
        "files": files,
        "source_dir": fname,
    }


def seed_all(force: bool = False) -> dict:
    """后台端点用：自开 session 调用 seed_into。"""
    from db.database import session_scope

    with session_scope() as s:
        return seed_into(s, force=force)


# ---------------------------------------------------------------------------
# 迁移辅助：删除已改为行级表的内容 blob namespace（手动触发，不自动执行）
# ---------------------------------------------------------------------------
LEGACY_CONTENT_NAMESPACES = ("content", "school_graph", "domain_glossary")


def purge_legacy_namespaces() -> dict:
    """删除历史库中残留的内容 blob namespace。

    这些内容已改由行级表（majors/resources/questions/content_sources/
    school_graph_nodes/glossary_nodes）承载，blob 不再被读取。本函数供管理端
    或迁移脚本**手动**调用，避免升级时意外删数据。幂等。
    """

    from db.database import session_scope
    from db.models import AuthoritativeDoc

    deleted = []
    with session_scope() as s:
        for ns in LEGACY_CONTENT_NAMESPACES:
            row = s.get(AuthoritativeDoc, ns)
            if row is not None:
                s.delete(row)
                deleted.append(ns)
    return {"ok": True, "deleted": deleted}
