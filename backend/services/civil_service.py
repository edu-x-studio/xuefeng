"""查考公（S3）：国考招录数据查询。

设计原则
--------
- **口径诚实**：总览为官方公告数字（经权威媒体转述），专业大类为第三方基于官方
  职位表的二次统计；易考度是本项目按「可报岗位招录规模」自算的代理指标，
  不是真实录取概率，也不等于逐岗招报比——所有口径写进 notes 返回前端。
- **可溯源**：每行带 source_url / source_year / data_source，前端须可点开直达原文。
- **专业关联**：公开数据只有「专业大类」维度，没有 212 个具体专业的招录数。
  by_major 通过 major_to_category 映射把具体专业关联到所属大类；未收录的专业
  明确返回「暂无」，绝不假装精确。
- **不编造**：无数据返回 {"ok": False, "error": "暂无..."}。
"""

from __future__ import annotations

import json

from sqlalchemy import select

from db.database import session_scope
from db.models import CivilServiceStat
from db.seed import _get_setting
from services import data_contract as DC


def _row(r: CivilServiceStat) -> dict:
    # P0：data_source 经契约归一（third_party_transcribed → estimated），
    # 前端 credGrade 对 estimated 恒不标官方；ease 是派生代理指标，恒标 derived。
    source = r.data_source or "official"
    recruits = int(r.recruits or 0)
    applicants = int(r.applicants or 0)
    out = {
        "exam": r.exam,
        "year": int(r.year or 0),
        "scope": r.scope,
        "key": r.key,
        "positions": int(r.positions or 0),
        "recruits": recruits,
        "applicants": applicants,
        "ratio": int(r.ratio or 0),
        "ease": r.ease or "",
        "data_source": DC.normalize(source),
        "source_tier": source,  # 保留原始 tier 供审计
        "is_fact": DC.is_fact(source),
        "ease_is_derived": True,  # 兼容旧字段；P6 统一由 _derived_fields 表达
        "source_year": int(r.source_year or 0),
        "source_url": r.source_url or "",
        "note": r.note or "",
    }
    # P6：易考度是岗位充裕度代理，统一走契约标记，不改顶层 data_source。
    derived = ["ease"]
    notes = ["易考度为岗位充裕度代理指标，非真实录取概率"]
    # W4：逐岗官方 ratio 多为 0（官方未公布报录比），但报名/招录人数可算估算竞争比。
    if out["scope"] == "position" and applicants > 0 and recruits > 0:
        out["ratio_derived"] = round(applicants / recruits)
        derived.append("ratio_derived")
        notes.append("竞争比为按报名/招录人数估算，非官方报录比")
    return DC.mark_field_derived(out, derived, note="；".join(notes) + "。")


def _major_map() -> dict[str, str]:
    raw = None
    with session_scope() as s:
        raw = _get_setting(s, "civil_service_major_map")
    if not raw:
        return {}
    try:
        d = json.loads(raw)
        return d if isinstance(d, dict) else {}
    except (ValueError, TypeError):
        return {}


def _meta() -> dict:
    raw = None
    with session_scope() as s:
        raw = _get_setting(s, "civil_service_meta")
    if not raw:
        return {}
    try:
        d = json.loads(raw)
        return d if isinstance(d, dict) else {}
    except (ValueError, TypeError):
        return {}


def overview(exam: str = "国考") -> dict:
    """总览：各年度招录/报名/报录比，附来源与口径。"""
    with session_scope() as s:
        rows = (
            s.execute(
                select(CivilServiceStat)
                .where(CivilServiceStat.scope == "summary", CivilServiceStat.exam == exam)
                .order_by(CivilServiceStat.year.desc())
            )
            .scalars()
            .all()
        )
    if not rows:
        return {"ok": False, "error": f"暂无 {exam} 的招录总览数据"}
    meta = _meta()
    return {
        "ok": True,
        "exam": exam,
        "count": len(rows),
        "summaries": [_row(r) for r in rows],
        "basis": meta.get("basis", ""),
        "note": "总览为国家公务员局公布的官方招录/过审数字（每行 data_source=official，可点开核验）；正式报考以当年官方公告为准。",
    }


def by_major(major: str) -> dict:
    """给定具体专业名 → 所属招录大类的招录概览。

    先精确匹配专业大类；否则查 major_to_category 映射到大类；未命中返回暂无。
    """
    major = (major or "").strip()
    if not major:
        return {"ok": False, "error": "专业名不能为空"}

    with session_scope() as s:
        # 1) 精确匹配专业大类
        exact = (
            s.execute(
                select(CivilServiceStat)
                .where(CivilServiceStat.scope == "major", CivilServiceStat.key == major)
                .order_by(CivilServiceStat.year.desc())
            )
            .scalars()
            .first()
        )
        if exact is not None:
            return {
                "ok": True,
                "major": major,
                "matched_category": exact.key,
                "stats": [_row(exact)],
                "match_type": "exact",
                "notes": _notes(),
            }
        # 2) 通过映射表关联到招录大类
        cat_rows = (
            s.execute(select(CivilServiceStat).where(CivilServiceStat.scope == "major"))
            .scalars()
            .all()
        )
    mp = _major_map()
    category = mp.get(major)
    if category:
        hits = [_row(r) for r in cat_rows if r.key == category]
        if hits:
            return {
                "ok": True,
                "major": major,
                "matched_category": category,
                "stats": hits,
                "match_type": "category",
                "notes": _notes(),
            }
    # 3) 模糊：专业名包含大类关键字（如「应用经济学」→ 经济学类）
    fuzzy = [r for r in cat_rows if r.key and r.key.rstrip("类") in major]
    if fuzzy:
        return {
            "ok": True,
            "major": major,
            "matched_category": fuzzy[0].key,
            "stats": [_row(fuzzy[0])],
            "match_type": "fuzzy",
            "notes": _notes(),
        }
    return {
        "ok": False,
        "error": f"暂无「{major}」对应的国考招录大类统计（当前仅收录有公开统计的热门专业大类）",
        "major": major,
    }


def _notes() -> list[str]:
    meta = _meta()
    rule = meta.get("ease_rule", "")
    return [
        "专业大类招录数非国家公务员局发布的汇总：官方仅公布总量与逐岗位职位表，本行大类统计为第三方基于官方职位表的二次转录（data_source=third_party_transcribed，永不标官方）；拿到官方职位表可用 import_civil_positions.py 聚合成 official 行。",
        "公开数据仅到「专业大类」粒度，无 212 个具体专业的逐专业招录数；此处展示的是所属大类的招录规模。",
        rule or "易考度为岗位充裕度代理指标（derived），非真实录取概率。",
        "占比为该类可报岗位占全部职位的比例，同一岗位常接受多个专业类，各类别不可加总。",
        "正式报考以当年职位表与招录机关解释为准。",
    ]


def ranking(scope: str = "major", year: int = 2026, limit: int = 20) -> dict:
    """排行：按招录人数降序（scope=major/position/summary）。"""
    if scope not in ("major", "position", "summary"):
        return {"ok": False, "error": "scope 须为 major / position / summary"}
    limit = max(1, min(int(limit), 100))
    with session_scope() as s:
        rows = (
            s.execute(
                select(CivilServiceStat)
                .where(CivilServiceStat.scope == scope, CivilServiceStat.year == year)
                .order_by(CivilServiceStat.recruits.desc())
                .limit(limit)
            )
            .scalars()
            .all()
        )
    if not rows:
        return {"ok": False, "error": f"暂无 {year} 年 {scope} 的招录排行数据"}
    return {
        "ok": True,
        "scope": scope,
        "year": year,
        "count": len(rows),
        "rows": [_row(r) for r in rows],
        "note": "按招录人数降序；口径见每行 data_source / source_url。",
    }
