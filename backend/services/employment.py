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
from db.models import EmploymentPath, EmploymentReport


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
        "university": "",
        "source_url": "",
        "source_org": "",
        "metric": "",
    }


def _report_to_dict(r: EmploymentReport) -> dict:
    """P5：官方报告行（事实层），带高校官网 source_url，可点开核验。"""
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
        "source_year": int(r.report_year or 0),
        "data_source": r.data_source or "official",
        "university": r.university or "",
        "source_url": r.source_url or "",
        "source_org": r.source_org or "",
        "metric": r.metric or "",
        "report_title": r.report_title or "",
        # U6：原件 sha256 留档（有值时前端可标「离线可复核」）
        "sha256": getattr(r, "sha256", "") or "",
        "archive_path": getattr(r, "archive_path", "") or "",
    }


def _official_paths(major: str | None = None) -> list[dict]:
    """读取官方报告行；major 给定时只取该专业。"""
    from sqlalchemy import select

    with session_scope() as s:
        q = select(EmploymentReport)
        if major:
            q = q.where(EmploymentReport.major == major)
        rows = s.execute(q).scalars().all()
    return [_report_to_dict(r) for r in rows]


def jobs_of(major: str) -> dict:
    """给定专业名，返回其职业族 + 岗位清单（精确匹配，不做模糊以免误配）。"""
    major = (major or "").strip()
    if not major:
        return {"ok": False, "error": "专业名不能为空"}
    with session_scope() as s:
        rows = (
            s.execute(select(EmploymentPath).where(EmploymentPath.major == major)).scalars().all()
        )
    derived = [_row_to_dict(r) for r in rows]
    official = _official_paths(major)
    if not derived and not official:
        return {
            "ok": False,
            "error": f"暂无「{major}」的就业出口数据（当前仅收录已整理映射与高校官方报告覆盖的专业）",
            "major": major,
        }
    # 官方行在前、推导行在后并列展示（前端用徽章区分事实层/派生层），
    # 仅去掉完全重复的 (family, university) 官方行。保留推导岗位不丢失。
    merged = _merge_prefer_official(official + derived)
    notes = []
    if official:
        notes.append(
            f"其中 {len(official)} 条来自高校《就业质量报告》原文转录（行内标「官方」，可点开来源核验）。"
        )
    if derived:
        notes.append(
            "其余为通用职业分类推导（教育部专业目录 + 公开招聘岗位通行称谓），"
            "data_source=derived 表示算法派生，非官方逐专业就业统计。"
        )
    notes.append("实际就业受个人能力、地域、行业周期影响，以上仅作方向参考。")
    return {
        "ok": True,
        "major": major,
        "count": len(merged),
        "official_count": len(official),
        "families": merged,
        "notes": notes,
    }


def _merge_prefer_official(paths: list[dict], *, by_family: bool = False) -> list[dict]:
    """合并：官方报告行优先，通用推导行兜底；推导行之间绝不互相去重。

    - 默认（全量 paths）：保留所有官方行 + 所有推导行。同一 (major, family, university)
      的重复官方行才去掉；不同专业共享同一 family 是正常现象，不能删。
    - by_family=True（单专业 jobs_of）：某职业族一旦有官方报告覆盖，该族的通用
      推导行不再展示，避免同族两套口径并列（官方事实层优先于派生层）。
    """
    if not by_family:
        seen: set[tuple[str, str, str]] = set()
        out: list[dict] = []
        for p in paths:  # 官方行在前
            key = (p.get("major") or "", p.get("family") or "", p.get("university") or "")
            if key in seen:
                continue
            seen.add(key)
            out.append(p)
        return out
    # by_family：同族官方优先。但「全校/全校本科生」类汇总行只是方向佐证，
    # 不应顶掉具体专业的推导岗位（否则「计算机科学与技术」丢失算法工程师等）。
    official_families = {
        p.get("family")
        for p in paths
        if p["data_source"] == "official" and not p["major"].startswith("全校")
    }
    out = []
    seen_off = set()
    for p in paths:
        if p["data_source"] != "official" and p.get("family") in official_families:
            continue  # 该族有「具体专业」官方覆盖，推导行兜底让位
        fam_key = (p.get("family") or "", p.get("university") or "")
        if fam_key in seen_off:
            continue
        seen_off.add(fam_key)
        out.append(p)
    return out


def families() -> dict:
    """全部职业族 + 收录的专业数（供前端「按就业查」筛选器）。"""
    with session_scope() as s:
        rows = s.execute(select(EmploymentPath.family, EmploymentPath.major)).all()
    by_family: dict[str, set[str]] = {}
    for fam, major in rows:
        by_family.setdefault(fam, set()).add(major)
    for d in _official_paths():  # P5：官方报告行贡献的职业族/专业也计入
        by_family.setdefault(d["family"], set()).add(d["major"])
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
    all_paths = [_row_to_dict(r) for r in rows] + _official_paths()
    hits = []
    for d in all_paths:
        if any(job in j or j in job for j in d["jobs"]):
            hits.append(
                {
                    "major": d["major"],
                    "family": d["family"],
                    "jobs": d["jobs"],
                    "source_year": d["source_year"],
                    "data_source": d["data_source"],
                    "university": d.get("university", ""),
                    "source_url": d.get("source_url", ""),
                }
            )
    # 精确命中优先，再按职业族/专业名排序
    hits.sort(key=lambda x: (0 if any(j == job for j in x["jobs"]) else 1, x["family"], x["major"]))
    total = len(hits)
    return {
        "ok": True,
        "job": job,
        "count": min(total, limit),
        "matched_total": total,
        "majors": hits[:limit],
    }


def paths() -> dict:
    """全量映射（供图谱页一次加载按 major 建 map，避免 N+1 请求）。

    P5：合并高校官方报告行（事实层，带 source_url）与通用推导行（派生层）。
    官方行在前、同键去重，前端据 data_source 显示「官方」徽章与来源链接。
    """
    with session_scope() as s:
        rows = s.execute(select(EmploymentPath)).scalars().all()
    derived = [_row_to_dict(r) for r in rows]
    official = _official_paths()
    merged = _merge_prefer_official(official + derived)
    merged.sort(
        key=lambda x: (
            x["major"],
            0 if x["data_source"] == "official" else 1,
            x["family"],
            x.get("university", ""),
        )
    )
    majors = sorted({x["major"] for x in merged})
    return {
        "ok": True,
        "count": len(merged),
        "major_count": len(majors),
        "official_count": len(official),
        "official_universities": len({x["university"] for x in official}),
        "majors": majors,
        "paths": merged,
    }
