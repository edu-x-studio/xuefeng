"""公开 API meta 域路由（G5 从 main.py 拆分）。"""

from typing import Any

from fastapi import APIRouter, Query, Response

from services import data_lineage as DL
from services import exam_authorities as EA
from services import options as OPT
from services import university_stats as US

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


@router.get("/api/meta/options")
def meta_options() -> dict[str, Any]:
    """静态资源目录（S13）：省份 / 层次 / 科类 / 批次 / 年份。

    管理端与前端下拉统一从这里取，避免各页再抄一份省份列表。
    年份分成 ``data_years``（库里真实版本年）与 ``ingest_years``（允许接入区间）。
    """
    catalog = OPT.catalog()
    return {"ok": True, **catalog}


@router.get("/api/stats/universities")
def university_stats(response: Response) -> dict[str, Any]:
    """对外院校规模（S13）：唯一统计出口的公开投影。

    同时给两个口径，避免再被问「到底是 2868 还是 2893」：

    - ``national_count``：教育部《全国普通高等学校名单》规模（2868）；
    - ``total``：含军校、聚合条目、合并别名的全量（2893）。

    页面文案用「2868 所普通高校（另含 22 所军校）」，不要只写一个数。
    """
    stats = US.summary()
    response.headers["Cache-Control"] = "public, max-age=60"
    return {
        "ok": True,
        "total": stats["total"],
        "national_count": stats["national_count"],
        "military": stats["military"],
        "is_985": stats["is_985"],
        "is_211": stats["is_211"],
        "benke": stats["benke"],
        "zhuanke": stats["zhuanke"],
        "province_count": len(US.by_province()),
        "degraded": stats["degraded"],
        "source": "unified_universities",
    }
