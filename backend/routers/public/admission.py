"""公开 API admission 域路由（G5 从 main.py 拆分）。"""

from typing import Any

from fastapi import APIRouter, HTTPException

from db import repository as repo
from services import admission as A
from services import control_lines as CL
from services import rank_tables as RT
from services import volunteer_limits as VL

from ._common import (  # noqa: F401
    ClientSyncRequest,
    VerifyBatchRequest,
    VerifyRequest,
)

router = APIRouter()


@router.get("/api/admission/control-line-years")
def control_line_years() -> dict[str, Any]:
    """近五年官方省控线：可用年份、覆盖省份、来源链接（年度罗盘入口）。"""
    return CL.available_years()


@router.get("/api/admission/control-lines")
def control_lines(year: int, province: str | None = None) -> dict[str, Any]:
    """近五年官方省控线按年查询（年度罗盘）。

    year：必填，2022–2026 之一；province：可选，限定单省。
    数据来自阳光高考逐年官方主表，含 source_url 可追溯，不含一分一段位次。
    """
    return CL.get_control_lines(year, province)


@router.get("/api/rank-tables")
def rank_tables_overview() -> dict[str, Any]:
    """一分一段表覆盖概览：年份 × 省份 × 科类（官方成绩分段统计，按年落盘）。"""
    return {"years": RT.years()}


@router.get("/api/rank-tables/provinces")
def rank_tables_provinces() -> dict[str, Any]:
    """31 省看板：适配器是否就绪 / 已落盘年份 / 上次同步结果（管理端一键同步的数据源）。"""
    import rank_sync

    return rank_sync.overview()


@router.get("/api/rank-tables/{year}/{province}")
def rank_table_doc(year: int, province: str) -> dict[str, Any]:
    """单年单省完整一分一段表（含 source_url 溯源与顶部分数备注）。"""
    d = RT.doc(year, province)
    if not d:
        raise HTTPException(404, f"无 {province} {year} 年一分一段数据")
    return d


@router.get("/api/rank-tables/lookup")
def rank_table_lookup(year: int, province: str, subject: str, score: int) -> dict[str, Any]:
    """分数 -> 位次（cum_ben=本科档累计、cum_zhuan=专科档累计，两档口径不同）。"""
    r = RT.lookup(year, province, subject, score)
    if not r:
        raise HTTPException(404, "无匹配数据（年份/省份/科类/分数超出覆盖）")
    return r


@router.get("/api/admission/volunteer-limit")
def volunteer_limit(province: str) -> dict[str, Any]:
    """各省高考志愿个数上限（S10-B）：本科批/专科批配额 + 建议的 冲/稳/保 分布。

    数据来源阳光高考及各省考试院 2025 年规定，仅作填报参考；每年可能调整，
    正式填报以本省教育考试院当年规定为准。
    """
    r = VL.recommended_split(province)
    if not r:
        raise HTTPException(404, f"暂无 {province} 的志愿上限数据")
    return {"ok": True, "province": province, **r}


@router.get("/api/admission/search")
def admission_search(
    province: str, subject: str, user_rank: int, limit: int = 20
) -> dict[str, Any]:
    err = A.validate_user_rank(user_rank)
    if err:
        raise HTTPException(status_code=400, detail=err)
    result = A.search(province, subject, user_rank, limit)
    if not result["ok"]:
        raise HTTPException(status_code=404, detail=result["error"])
    repo.record_event("search", province=province, subject=subject, user_rank=user_rank)
    return result
