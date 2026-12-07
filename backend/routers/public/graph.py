"""公开 API graph 域路由（G5 从 main.py 拆分）。"""

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from db import repository as repo
from services import major_groups as MG
from services import military_graph as MGRAPH
from services import police_graph as PGRAPH

from ._common import (  # noqa: F401
    ClientSyncRequest,
    VerifyBatchRequest,
    VerifyRequest,
)

router = APIRouter()


@router.get("/api/major-groups/universities")
def major_group_universities(
    province: str | None = None,
    level: str | None = None,
    only_985: bool = False,
    only_211: bool = False,
    q: str | None = None,
    limit: int = Query(30, ge=1, le=100),
) -> dict[str, Any]:
    """院校选择器：按省 / 本科专科 / 985·211 / 关键字筛选（含类别与类别来源）。"""
    return MG.list_universities(
        province=province, level=level, only_985=only_985, only_211=only_211, q=q, limit=limit
    )


@router.get("/api/major-groups")
def major_groups(university: str, subject: str = "物理类") -> dict[str, Any]:
    """推导某院校的「院校专业组」结构：按专业选科要求聚组，返回是否可报。

    数据为规则推导（estimated），非官方公布的专业组划分。
    """
    r = MG.groups_for(university=university, subject=subject)
    if not r["ok"]:
        raise HTTPException(status_code=404, detail=r["error"])
    repo.record_event(
        "major_groups",
        province=r["university"].get("province") or "",
        subject=r["student_subject"],
        major_name=university,
        best_tier=f"{r['eligible_groups']}/{r['total_groups']}",
    )
    return r


@router.get("/api/military/graph")
def military_graph() -> dict[str, Any]:
    """军校图谱：按军种分组的 22 所招生军校（阳光高考/考试院/公众号三源核实）。

    每所带官方详情页/来源链接、别名、985/211 身份、资格提示；提前批特殊口径，
    位次仅供参考，不做"你能上军校"的断言。
    """
    return MGRAPH.graph()


@router.get("/api/police/graph")
def police_graph() -> dict[str, Any]:
    """公安院校图谱：公安类（公安联考）+ 司法类（司法联考）分组。

    公安属教育部名单用真实标识码，官网/详情链接可点可审计；更名旧名作别名；
    资格提示来自特殊招生配置，不做"能当警察"的断言。
    """
    return PGRAPH.graph()
