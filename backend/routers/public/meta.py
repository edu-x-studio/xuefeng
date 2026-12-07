"""公开 API meta 域路由（G5 从 main.py 拆分）。"""

from typing import Any

from fastapi import APIRouter, Query

from services import data_lineage as DL
from services import exam_authorities as EA

from ._common import (  # noqa: F401
    ClientSyncRequest,
    VerifyBatchRequest,
    VerifyRequest,
)

router = APIRouter()


@router.get("/api/data-lineage")
def data_lineage(
    province: str = Query("", max_length=32),
    subject: str = Query("", max_length=32),
    year: int | None = Query(None),
) -> dict[str, Any]:
    """A2 数据溯源明细：把管理端台账聚合成用户侧可看懂的一页。

    聚合 health 现成字段 + health_report 摘要，不重造轮子。
    province 过滤时下钻该省官方覆盖，并诚实标注「暂未导入官方投档表」。
    """
    return DL.lineage(province=province, subject=subject, year=year)


@router.get("/api/data-coverage")
def data_coverage() -> dict[str, Any]:
    """B2 数据覆盖矩阵：逐年 × 逐省的一分一段表/省控线覆盖 + 缺口诚实分类。

    只读聚合，不触发抓取；供关于页与管理端展示「哪些数据有、哪些没有、为什么」。
    """
    return DL.coverage()


@router.get("/api/exam-authorities")
def exam_authorities() -> dict[str, Any]:
    """G0 地基：31 省考试院权威源注册概况（官方域名合法性 + 第三方镜像标注）。"""
    return EA.coverage()
