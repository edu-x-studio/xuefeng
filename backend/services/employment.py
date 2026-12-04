"""查就业（S2）：专业 → 职业族 → 岗位映射查询。

设计原则
--------
- **按 major 关联**：employment_paths 表只存映射，不复制 content.json 的专业主数据；
  专业是否存在由调用方（图谱页）保证，本服务只回答「映射了什么」。
- **不编造**：evidence 为空的行在播种阶段就被跳过；未收录的专业明确返回 ok=False。
- **可溯源**：每条路径带 evidence / source_year / data_source=estimated，
  前端须标注「通用职业分类推导，非官方逐专业就业统计」。
- **反向可查**：majors_of(job) 支持「按就业查专业」，jobs 存 JSON 数组在 Python 侧匹配。
"""
from __future__ import annotations

import json

from sqlalchemy import select

from db.database import session_scope
from db.models import EmploymentPath


def _row_to_dict(r: EmploymentPath) -> dict:
    try:
        jobs = json.loads(r.jobs or "[]")
    except (ValueError, TypeError):
        jobs = []
    if not isinstance(jobs, list):
        jobs = []
    return {
        "major": r.major,
        "family": r.family,
        "jobs": jobs,
        "evidence": r.evidence or "",
        "source_year": int(r.source_year or 0),
        "data_source": r.data_source or "estimated",
    }


def jobs_of(major: str) -> dict:
    """给定专业名，返回其职业族 + 岗位清单（精确匹配，不做模糊以免误配）。"""
    major = (major or "").strip()
    if not major:
        return {"ok": False, "error": "专业名不能为空"}
    with session_scope() as s:
        rows = s.execute(
            select(EmploymentPath).where(EmploymentPath.major == major)
        ).scalars().all()
    if not rows:
        return {
            "ok": False,
            "error": f"暂无「{major}」的就业出口数据（当前仅收录已整理映射的专业）",
            "major": major,
        }
    paths = [_row_to_dict(r) for r in rows]
    return {
        "ok": True,
        "major": major,
        "count": len(paths),
        "families": paths,
        "notes": [
            "岗位为通用职业分类推导（教育部专业目录 + 公开招聘岗位通行称谓），非官方逐专业就业统计。",
            "同一专业可对应多个职业族；source_year 为口径整理年份，data_source=estimated 表示估算口径。",
            "实际就业受个人能力、地域、行业周期影响，此映射仅作方向参考。",
        ],
    }


def families() -> dict:
    """全部职业族 + 收录的专业数（供前端「按就业查」筛选器）。"""
    with session_scope() as s:
        rows = s.execute(select(EmploymentPath.family, EmploymentPath.major)).all()
    by_family: dict[str, set[str]] = {}
    for fam, major in rows:
        by_family.setdefault(fam, set()).add(major)
    out = [
        {"family": fam, "major_count": len(ms)}
        for fam, ms in sorted(by_family.items(), key=lambda x: (-len(x[1]), x[0]))
    ]
    return {"ok": True, "count": len(out), "families": out}


def majors_of(job: str, limit: int = 50) -> dict:
    """反向查：哪些专业的就业出口包含该岗位（子串匹配岗位名）。"""
    job = (job or "").strip()
    if not job:
        return {"ok": False, "error": "岗位名不能为空"}
    with session_scope() as s:
        rows = s.execute(select(EmploymentPath)).scalars().all()
    hits = []
    for r in rows:
        d = _row_to_dict(r)
        if any(job in j or j in job for j in d["jobs"]):
            hits.append({"major": d["major"], "family": d["family"],
                         "jobs": d["jobs"], "source_year": d["source_year"]})
    # 精确命中优先，再按职业族/专业名排序
    hits.sort(key=lambda x: (0 if any(j == job for j in x["jobs"]) else 1,
                             x["family"], x["major"]))
    total = len(hits)
    return {"ok": True, "job": job, "count": min(total, limit), "matched_total": total,
            "majors": hits[:limit]}


def paths() -> dict:
    """全量映射（供图谱页一次加载按 major 建 map，避免 N+1 请求）。"""
    with session_scope() as s:
        rows = s.execute(select(EmploymentPath)).scalars().all()
    out = [_row_to_dict(r) for r in rows]
    out.sort(key=lambda x: (x["major"], x["family"]))
    majors = sorted({x["major"] for x in out})
    return {
        "ok": True,
        "count": len(out),
        "major_count": len(majors),
        "majors": majors,
        "paths": out,
    }
