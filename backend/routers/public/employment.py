"""公开 API employment 域路由（G5 从 main.py 拆分）。"""

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from db import repository as repo
from services import civil_service as CS
from services import employment as EM
from services import military_scores as MSCORES

from ._common import (  # noqa: F401
    ClientSyncRequest,
    VerifyBatchRequest,
    VerifyRequest,
)

router = APIRouter()


@router.get("/api/employment/jobs")
def employment_jobs(major: str = Query(..., min_length=1, max_length=64)) -> dict[str, Any]:
    """查就业：某专业的职业族 + 岗位清单（精确匹配 major）。"""
    return EM.jobs_of(major)


@router.get("/api/employment/families")
def employment_families() -> dict[str, Any]:
    """查就业：全部职业族 + 收录专业数（供筛选器）。"""
    return EM.families()


@router.get("/api/employment/majors")
def employment_majors(
    job: str = Query(..., min_length=1, max_length=64), limit: int = Query(50, ge=1, le=200)
) -> dict[str, Any]:
    """查就业反向：某岗位可来自哪些专业（子串匹配岗位名）。"""
    return EM.majors_of(job, limit=limit)


@router.get("/api/employment/paths")
def employment_paths() -> dict[str, Any]:
    """查就业全量映射：供图谱页一次加载按 major 建 map（避免 N+1 请求）。"""
    return EM.paths()


@router.get("/api/civil-service/overview")
def civil_overview(exam: str = Query("国考", max_length=16)) -> dict[str, Any]:
    """查考公：国考招录总览（各年度招录/报名/报录比，可溯源）。"""
    r = CS.overview(exam)
    if not r["ok"]:
        raise HTTPException(404, r["error"])
    repo.record_event("civil_service")
    return r


@router.get("/api/civil-service/by-major")
def civil_by_major(major: str = Query(..., min_length=1, max_length=64)) -> dict[str, Any]:
    """查考公：具体专业 → 所属招录大类的招录规模（业绩粒度诚实标注）。"""
    r = CS.by_major(major)
    if not r["ok"]:
        raise HTTPException(404, r["error"])
    repo.record_event("civil_service", major_name=major)
    return r


@router.get("/api/civil-service/ranking")
def civil_ranking(
    scope: str = Query("major", pattern="^(major|position|summary)$"),
    year: int = Query(2026, ge=2000, le=2100),
    limit: int = Query(20, ge=1, le=100),
) -> dict[str, Any]:
    """查考公：按招录人数排行（热门专业大类 / 地区 / 职位）。"""
    r = CS.ranking(scope, year, limit)
    if not r["ok"]:
        raise HTTPException(404, r["error"])
    repo.record_event("civil_service", subject=scope)
    return r


@router.get("/api/military/scores")
def military_scores(year: str = "", province: str = "", candidate_type: str = "") -> dict[str, Any]:
    """军校录取分（生长军官学员×选考科目×最高/平均/最低/特控线）。

    无官方原表时为空并显示待核；每条带契约档与特控线交叉校验结果。
    """
    return {
        "ok": True,
        "rows": MSCORES.query(year, province, candidate_type),
        "coverage": MSCORES.coverage(),
    }
