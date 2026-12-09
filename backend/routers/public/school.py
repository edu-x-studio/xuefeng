"""公开 API school 域路由（G5 从 main.py 拆分）。"""

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from db import repository as repo
from schemas import UniversityPage
from services import admission as A
from services import same_rank as SR
from services import school_lines as SL

from ._common import (  # noqa: F401
    ClientSyncRequest,
    VerifyBatchRequest,
    VerifyRequest,
)

router = APIRouter()


@router.get(
    "/api/universities",
    response_model=UniversityPage,
    response_model_exclude_unset=True,
)
def universities(
    province: str | None = None,
    tier: str | None = None,
    category: str | None = None,
    level: str | None = None,
    q: str | None = None,
    nature: str | None = None,
    limit: int = 500,
    offset: int = 0,
) -> dict[str, Any]:
    """全国院校检索（统一身份文档 2893 所：本科 1333 + 专科 1560）。

    2893 = 教育部名单 2868 + 军校 22 + 聚合条目 2 + 合并别名 1；条目 ``id`` 即院校 ``code``。
    可按 省(province)/层次(tier: 985|211|dfc)/门类(category)/办学层次(level: 本科|专科)/
    办学性质(nature)/校名(q) 筛选；分页 limit/offset，total_matched 为过滤后总数。
    """
    result = A.universities(
        province=province,
        tier=tier,
        category=category,
        level=level,
        q=q,
        nature=nature,
        limit=limit,
        offset=offset,
    )
    if not result["ok"]:
        raise HTTPException(status_code=404, detail=result["error"])
    return result


@router.get("/api/school-lines")
def school_lines(
    province: str,
    subject: str,
    university: str | None = None,
    year: int | None = None,
    limit: int = Query(100, ge=1, le=1000),
) -> dict[str, Any]:
    """院校投档线查询：某省/科类下逐校（可到专业组）的最低分与最低位次。

    数据来自管理端导入的各省投档表；未导入时返回空列表（前端应回退到层次估算）。
    """
    return SL.lines_for(
        province=province, subject=subject, university=university, year=year, limit=limit
    )


@router.get("/api/school-lines/coverage")
def school_lines_coverage() -> dict[str, Any]:
    """院校投档线覆盖概况：按年份统计行数、覆盖省份与院校数。"""
    return SL.coverage()


@router.get("/api/same-rank/schools")
def same_rank_schools(
    province: str,
    subject: str,
    rank: int = Query(..., gt=0, le=A.MAX_USER_RANK),
    year: int = Query(None, ge=2000, le=2100),
    delta: int = Query(3000, ge=500, le=50000),
    limit: int = Query(30, ge=1, le=100),
) -> dict[str, Any]:
    """同分去向：按位次区间查「同分考生实际去了哪些院校」（复用投档线，零新数据源）。

    年份缺省取该省最新有数据的年份；每行标注 official / estimated_real 口径。
    """
    r = SR.schools_near_rank(province, subject, rank, year=year, delta=delta, limit=limit)
    if not r["ok"]:
        raise HTTPException(404, r["error"])
    repo.record_event("same_rank", province=province, subject=subject, user_rank=rank)
    return r


@router.get("/api/same-rank/coverage")
def same_rank_coverage() -> dict[str, Any]:
    """同分去向可用性：哪些省/年份有逐校投档线。"""
    return SR.coverage()
