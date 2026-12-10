"""幂等播种：把 JSON 数据源灌入数据库。

设计要点：
  - 以源文件 SHA-256 作为签名，签名未变则跳过，避免每次启动重复写库；
  - 同一 (省, 科类, 批次) 只保留一行，官方值覆盖估算值并标注 data_source；
  - 所有写入可重复执行（upsert），不会产生重复数据。
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
from datetime import UTC, datetime

from sqlalchemy import select

from services.config import settings

from ..database import session_scope
from ..models import (
    AdminUser,
    AdmissionBaseline,
    CivilServiceStat,
    ContentSource,
    EliteUniversity,
    EmploymentPath,
    EmploymentReport,
    FoundationKv,
    GlossaryEdge,
    GlossaryNode,
    Major,
    MilitaryClaim,
    MilitaryScore,
    MilitarySource,
    Question,
    RankSegment,
    Resource,
    SchoolGraphNode,
    Setting,
    University,
    UniversityIdentity,
    VolunteerLimit,
)

DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data"))

SHARED_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "shared"))

TARGETS = (
    "authoritative",  # D0：功能数据权威源文档（须最先灌库，其余服务读此表）
    "universities",
    "admission",
    # 校线（estimated_real 自托管种子 14019 行）：切库/新库必须一起落，
    # 否则「切换成功、校线全空」，页面表现为查不到任何投档线。
    "school_lines",
    "content",
    "employment",
    "civil_service",
    "admin",
    # L0–L4 新增地基真源落库目标
    "identity",
    "major_catalog",
    "military",
    "military_scores",
    "foundation_kv",
    "rank_segments",
    # B3/B5：官方省控线历史年份、志愿数上限（原仅存 JSON）
    "control_lines",
    "volunteer_limits",
    # L2：内容行级表（原前端 shared/*.json 落库，替代 blob）
    "questions",
    "content_source",
    "school_graph",
    "glossary",
)

DEFAULT_ADMIN_USER = settings.admin_user

DEFAULT_ADMIN_PASSWORD = settings.admin_password

_SIG_CACHE: dict[tuple, str] = {}


def _read_json(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _file_stamp(path: str):
    try:
        st = os.stat(path)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def _signature(*paths: str) -> str:
    """源文件签名（SHA-256 前 32 位），用于「文件没变就跳过播种」。

    按 (路径, mtime, size) 缓存：管理端看板一次要算 5 个文件的签名，
    每次都整读 2MB+ JSON 会让 /api/admin/sources 慢到 1s 以上。
    """
    stamps = tuple((p, _file_stamp(p)) for p in paths)
    cached = _SIG_CACHE.get(stamps)
    if cached is not None:
        return cached
    h = hashlib.sha256()
    for p, stamp in stamps:
        if stamp is not None:
            with open(p, "rb") as f:
                h.update(f.read())
    value = h.hexdigest()[:32]
    if len(_SIG_CACHE) > 64:  # 文件状态变化会累积键，简单限容
        _SIG_CACHE.clear()
    _SIG_CACHE[stamps] = value
    return value


def _dir_signature(root: str) -> str:
    """目录签名：按 (相对路径, size, mtime) 聚合，避免整读 94 个 JSON（2MB+）。"""
    h = hashlib.sha256()
    for dirpath, _dirs, files in os.walk(root):
        for name in sorted(files):
            if not name.endswith(".json"):
                continue
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root)
            h.update(rel.encode("utf-8"))
            h.update(str(_file_stamp(full)).encode("utf-8"))
    return h.hexdigest()[:32]


def _get_setting(session, key: str) -> str | None:
    row = session.get(Setting, key)
    return row.value if row else None


def _set_setting(session, key: str, value: str) -> None:
    row = session.get(Setting, key)
    if row:
        row.value = value
    else:
        session.add(Setting(key=key, value=value))


def _empty_stat() -> dict:
    return {"total": 0, "inserted": 0, "updated": 0, "skipped": 0}


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    """PBKDF2-HMAC-SHA256（20 万次迭代）。"""
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return dk.hex(), salt


def verify_password(password: str, password_hash: str, salt: str) -> bool:
    calc, _ = hash_password(password, salt)
    return secrets.compare_digest(calc, password_hash)


__all__ = [
    "AdminUser",
    "AdmissionBaseline",
    "CivilServiceStat",
    "ContentSource",
    "DATA_DIR",
    "DEFAULT_ADMIN_PASSWORD",
    "DEFAULT_ADMIN_USER",
    "EliteUniversity",
    "EmploymentPath",
    "EmploymentReport",
    "FoundationKv",
    "GlossaryEdge",
    "GlossaryNode",
    "Major",
    "MilitaryClaim",
    "MilitaryScore",
    "MilitarySource",
    "Question",
    "RankSegment",
    "Resource",
    "SHARED_DIR",
    "SchoolGraphNode",
    "Setting",
    "TARGETS",
    "UTC",
    "University",
    "UniversityIdentity",
    "VolunteerLimit",
    "_SIG_CACHE",
    "_dir_signature",
    "_empty_stat",
    "_file_stamp",
    "_get_setting",
    "_read_json",
    "_set_setting",
    "_signature",
    "datetime",
    "hash_password",
    "hashlib",
    "json",
    "os",
    "secrets",
    "select",
    "session_scope",
    "settings",
    "time",
    "verify_password",
]
