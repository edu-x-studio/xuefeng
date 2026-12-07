"""同分去向（S1）：按位次区间查「和你同分的人实际去了哪些学校」。

设计原则
--------
- **零新数据源**：直接复用 ``school_lines`` 表（D1 已导入的逐校投档线），
  位次落在 ``[rank - delta, rank + delta]`` 的院校即为「同分去向」候选。
- **不编造**：库里没有该省数据就明确返回「暂无」，不让前端假装精确。
- **可溯源**：每行带 ``data_source`` / ``source_year`` / ``source_url``，
  ``estimated_real`` 的行前端必须标注「估算」。
- **口径说明**：投档线是「院校最低投档位次」，代表该校录取末位考生，
  ≠「某个具体专业的录取位次」；不同年份考生规模不同，跨年比较仅供结构参考。
"""

from __future__ import annotations

from sqlalchemy import select

from db.database import session_scope
from db.models import SchoolLine
from services import subject_registry as _SR

SUBJECT_ALIASES = _SR.ALIASES  # 兼容导出（G3c 收归 registry）

# 与 school_lines / admission 保持一致的位次上限
MAX_USER_RANK = 2_000_000


def _resolve_year(session, province: str, subject: str, year: int | None) -> int | None:
    """确定查询年份：显式指定优先；否则取该省/科类最新有数据的年份。"""
    if year:
        return int(year)
    row = session.execute(
        select(SchoolLine.year)
        .where(SchoolLine.province == province, SchoolLine.subject == subject)
        .order_by(SchoolLine.year.desc())
        .limit(1)
    ).first()
    return int(row[0]) if row else None


def schools_near_rank(
    province: str,
    subject: str,
    rank: int,
    year: int | None = None,
    delta: int = 3000,
    limit: int = 30,
) -> dict:
    """查同位次区间院校投档线，按与用户位次的接近度排序。

    返回::

        {"ok": True, "province", "subject", "user_rank", "year", "delta",
         "count", "rows": [{university, min_score, min_rank, gap_rank,
                            band, batch, group_code, line_year,
                            data_source, source_url}],
         "notes": [...]}

    ``band`` 为相对用户位次的档位：ahead（院校位次更靠前=冲刺）/ near（同档=稳妥）/
    behind（院校位次更靠后=保底）。位次越小越靠前。
    """
    try:
        rank = int(rank)
    except (TypeError, ValueError):
        return {"ok": False, "error": "位次必须是整数"}
    if rank < 1 or rank > MAX_USER_RANK:
        return {"ok": False, "error": f"位次必须是 1 ~ {MAX_USER_RANK:,} 的整数"}
    delta = max(500, min(int(delta), 50000))
    limit = max(1, min(int(limit), 100))
    # 科类口径归一化：前端/内容侧用「综合/未改革」，投档线表用「综合」。
    # 与 admission.SUBJECT_ALIASES 保持一致，避免综合改革省份查不到数据。
    subject = SUBJECT_ALIASES.get(subject, subject)

    with session_scope() as s:
        resolved_year = _resolve_year(s, province, subject, year)
        if resolved_year is None:
            return {
                "ok": False,
                "error": f"暂无 {province} / {subject} 的院校投档线数据，"
                "可在管理端「校线导入」上传该省考试院投档表后再查",
            }
        lo, hi = max(1, rank - delta), min(MAX_USER_RANK, rank + delta)
        # SQL 侧先用索引把区间行筛出来，再在 Python 侧按接近度排序（避免全表拉取）
        rows = (
            s.execute(
                select(SchoolLine).where(
                    SchoolLine.year == resolved_year,
                    SchoolLine.province == province,
                    SchoolLine.subject == subject,
                    SchoolLine.min_rank >= lo,
                    SchoolLine.min_rank <= hi,
                )
            )
            .scalars()
            .all()
        )

    if not rows:
        return {
            "ok": False,
            "error": f"{province} {resolved_year} 年 {subject} 在 ±{delta} 位次区间内暂无院校，"
            "可尝试调大位次范围（delta）",
        }

    def band_of(min_rank: int) -> str:
        # 院校末位位次比用户更靠前（数值更小）→ 冲刺；更靠后 → 保底
        if min_rank < rank:
            return "ahead"
        if min_rank > rank:
            return "behind"
        return "near"

    out = []
    for r in rows:
        out.append(
            {
                "university": r.university,
                "min_score": int(r.min_score or 0),
                "min_rank": int(r.min_rank or 0),
                "gap_rank": int(r.min_rank or 0) - rank,
                "band": band_of(int(r.min_rank or 0)),
                "batch": r.batch or "",
                "group_code": r.group_code or "",
                "line_year": int(r.year or 0),
                "data_source": r.data_source or "estimated",
                "source_url": r.source_url or "",
            }
        )
    out.sort(key=lambda x: (abs(x["gap_rank"]), x["min_rank"]))
    out = out[:limit]

    official = sum(1 for x in out if x["data_source"] == "official")
    # P3：official 行中带可点来源链接的数量/占比（前端可提示「N 条官方可核实」）
    official_with_source = sum(1 for x in out if x["data_source"] == "official" and x["source_url"])
    return {
        "ok": True,
        "province": province,
        "subject": subject,
        "user_rank": rank,
        "year": resolved_year,
        "delta": delta,
        "count": len(out),
        "matched_total": len(rows),
        "official": official,
        "official_with_source": official_with_source,  # P3：官方且可点来源的条数
        "rows": out,
        "notes": [
            "投档线为「院校最低投档位次」，代表录取末位考生，不等于具体专业的录取位次。",
            "data_source=estimated_real 的行为公开数据推算口径，标注为「估算」；official 为考试院官方投档表。",
            "不同年份考生规模不同，跨年位次比较仅供结构参考，正式填报以当年省考试院数据为准。",
        ],
    }


def coverage() -> dict:
    """同分去向可用性：哪些省/年份有投档线（供前端提示与看板）。"""
    with session_scope() as s:
        rows = s.execute(select(SchoolLine.year, SchoolLine.province, SchoolLine.subject)).all()
    by_year: dict[int, set[str]] = {}
    provinces: set[str] = set()
    for y, p, _sub in rows:
        by_year.setdefault(int(y), set()).add(p)
        provinces.add(p)
    return {
        "ok": True,
        "provinces": sorted(provinces),
        "years": [
            {"year": y, "provinces": sorted(ps)} for y, ps in sorted(by_year.items(), reverse=True)
        ],
    }
