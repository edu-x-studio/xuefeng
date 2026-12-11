"""内容服务（前端与后端共用）。

架构：运行时权威源是**行级表**（majors / resources / questions / content_sources /
settings），shared/content.json 仅为构建期种子。因本模块在 main 的 init_db 之前被
import，模块级首次读取用种子引导（表尚未建立）；init_db 后由 main 调用
reload_from_db() 切换到行级表，之后运行时全部读表，不再读 blob 或 JSON 文件。
"""

import json
import os

_SHARED = os.path.join(os.path.dirname(__file__), "..", "..", "shared", "content.json")


def _seed_fallback() -> dict:
    """仅 import 期引导：表尚未建立时读一次种子文件（写回 JSON 禁止）。"""
    with open(os.path.abspath(_SHARED), encoding="utf-8") as f:
        return json.load(f)


def _rows_from_tables() -> dict | None:
    """从行级表装配完整内容文档（与种子同形）。表未建/未播种返回 None。"""
    try:
        from sqlalchemy import select

        from db.database import session_scope
        from db.models import ContentSource, Major, Question, Resource, Setting

        with session_scope() as s:
            # 按自增 id 排序 = 种子 JSON 的原始顺序（seed 按 JSON 顺序 insert）
            majors = s.scalars(select(Major).order_by(Major.id)).all()
            if not majors:
                return None
            resources = s.scalars(select(Resource).order_by(Resource.id)).all()
            questions = s.scalars(select(Question).order_by(Question.sort_order, Question.id)).all()
            sources = s.scalars(select(ContentSource)).all()
            meta_row = s.get(Setting, "content_meta")
            meta = json.loads(meta_row.value) if meta_row else {}

        majors_out = [
            {
                "name": m.name,
                "cat": m.cat,
                "view": m.view,
                "tags": json.loads(m.tags or "[]"),
                "reason": m.reason,
                "bias": m.bias,
                "verify": m.verify,
                "source_year": m.source_year or 0,
                "source_note": m.source_note or "",
                "view_source": m.view_source or "",
                "evidence_grade": m.evidence_grade or "",
                "source_url": m.source_url or "",
                "reviewed_at": m.reviewed_at or "",
                "expires_at": m.expires_at or "",
            }
            for m in majors
        ]
        resources_out = [
            {
                "name": r.name,
                "cat": r.cat,
                "lic": r.lic,
                "meta": r.meta,
                "desc": r.desc,
                "links": json.loads(r.links or "[]"),
            }
            for r in resources
        ]
        # 八连问「高考省份」题的选项必须跟行政区划权威源联动，
        # 不用 content.json 播种时手抄的那份（测试驳回项 #3）。
        from services import options as OPT

        province_options = OPT.provinces()
        questions_out = [
            {
                "id": q.id,
                "label": q.label,
                "type": q.type,
                "options": (
                    province_options if q.id == "province" else json.loads(q.options or "[]")
                ),
                "hint": q.hint,
            }
            for q in questions
        ]
        source_out = {}
        for row in sources:
            try:
                source_out[row.field] = json.loads(row.value)
            except (ValueError, TypeError):
                source_out[row.field] = row.value
        return {
            "APP_VERSION": meta.get("APP_VERSION", "2.0.0"),
            "DATA_DATE": meta.get("DATA_DATE", ""),
            "MAJORS": majors_out,
            "RESOURCES": resources_out,
            "QUESTIONS": questions_out,
            "CONTENT_SOURCE": source_out,
        }
    except Exception:  # noqa: BLE001 - 建表前/无库，交给种子引导
        return None


def load_content() -> dict:
    """import 期引导：优先行级表，未就绪时用种子文件。"""
    return _rows_from_tables() or _seed_fallback()


def _apply(doc: dict) -> None:
    global CONTENT, MAJORS, RESOURCES, QUESTIONS, APP_VERSION, DATA_DATE, CONTENT_SOURCE
    CONTENT = doc
    MAJORS = doc.get("MAJORS", [])
    RESOURCES = doc.get("RESOURCES", [])
    QUESTIONS = doc.get("QUESTIONS", [])
    APP_VERSION = doc.get("APP_VERSION", "2.0.0")
    DATA_DATE = doc.get("DATA_DATE", "")
    CONTENT_SOURCE = doc.get("CONTENT_SOURCE", {})


CONTENT: dict = {}
MAJORS: list = []
RESOURCES: list = []
QUESTIONS: list = []
APP_VERSION: str = "2.0.0"
DATA_DATE: str = ""
CONTENT_SOURCE: dict = {}
_apply(load_content())

# 视图标签映射
VIEW_LABEL = {"recommend": "推荐", "caution": "慎选", "avoid": "避坑"}


def reload_from_db() -> dict:
    """init_db 后调用：强制从行级表重载（DB 是唯一运行时源，不读 blob）。"""
    doc = _rows_from_tables()
    if doc is None:
        return {"ok": False, "reason": "行级表尚未播种"}
    _apply(doc)
    return {
        "ok": True,
        "majors": len(MAJORS),
        "resources": len(RESOURCES),
        "questions": len(QUESTIONS),
    }


# ---------------------------------------------------------------- 内容治理（S1）

from datetime import UTC, date, datetime  # noqa: E402  (置于常量之后)


def evidence_grade_of(major: dict) -> str:
    """观点证据分级（A/B/C）：与数据侧 data_source 同为置信度的一维。"""
    return major.get("evidence_grade", "") or ""


def pending_reviews(today: str | None = None) -> int:
    """待复核观点数：缺证据分级 / 缺观点来源 / 复核过期 / 未登记复核日期。

    每年高考季前需把待复核清单清零——这是差异化资产（观点表）的最小治理护栏，
    防止「分数年年更新、观点原地不动」导致的静默失真。
    """
    today = today or date.today().isoformat()
    n = 0
    for m in MAJORS:
        if not m.get("evidence_grade"):
            n += 1
            continue
        if not m.get("view_source"):
            n += 1
            continue
        exp = m.get("expires_at")
        if exp and exp < today:
            n += 1
            continue
        if not m.get("reviewed_at"):
            n += 1
    return n


def validate_content() -> dict:
    """内容治理校验：与 ``admission_baselines`` 同口径的轻量版本。

    content 不在 DB 表里（单一 JSON 数据源），故独立于 data_versions 表实现，
    但产出同形（ok/errors/warnings/stats）的结果，便于管理端复用。
    """
    errors: list[dict] = []
    warnings: list[dict] = []
    today = date.today().isoformat()
    missing_grade = [m["name"] for m in MAJORS if not m.get("evidence_grade")]
    if missing_grade:
        errors.append(
            {
                "code": "EVIDENCE_GRADE",
                "message": f"{len(missing_grade)} 个专业缺 evidence_grade",
                "sample": missing_grade[:12],
            }
        )
    missing_src = [m["name"] for m in MAJORS if not m.get("view_source")]
    if missing_src:
        errors.append(
            {
                "code": "VIEW_SOURCE",
                "message": f"{len(missing_src)} 个专业缺 view_source",
                "sample": missing_src[:12],
            }
        )
    expired = [m["name"] for m in MAJORS if m.get("expires_at") and m["expires_at"] < today]
    if expired:
        warnings.append(
            {
                "code": "REVIEW_EXPIRED",
                "message": f"{len(expired)} 个专业复核已过期（expires_at 早于今天）",
                "sample": expired[:12],
            }
        )
    not_reviewed = [m["name"] for m in MAJORS if not m.get("reviewed_at")]
    if not_reviewed:
        warnings.append(
            {
                "code": "NOT_REVIEWED",
                "message": f"{len(not_reviewed)} 个专业未登记复核日期",
                "sample": not_reviewed[:12],
            }
        )
    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "stats": {"majors": len(MAJORS), "pending": pending_reviews(today)},
        "validated_at": datetime.now(UTC).isoformat(),
    }
