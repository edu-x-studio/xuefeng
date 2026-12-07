"""公开 API content 域路由（G5 从 main.py 拆分）。"""

from typing import Any

from fastapi import APIRouter

from services import admission as A
from services import content as C

from ._common import (  # noqa: F401
    ClientSyncRequest,
    VerifyBatchRequest,
    VerifyRequest,
)

router = APIRouter()


@router.get("/api/content")
def get_content() -> dict[str, Any]:
    return {
        "APP_VERSION": C.APP_VERSION,
        "DATA_DATE": C.DATA_DATE,
        "QUESTIONS": C.QUESTIONS,
        "content_source": C.CONTENT_SOURCE,
        "admission_data_source": A.data_source(),
    }


@router.get("/api/content/bundle")
def get_content_bundle() -> dict[str, Any]:
    """前端内容聚合端点：一次返回前端 ensureContent() 所需全部字段。

    数据全部来自行级表（content 模块从 majors/resources/questions/content_sources
    装配；school_graph/glossary 服务从各自行级表装配），用于替代前端打包的
    3 个 JSON。字段与前端 buildData() 对齐，MAJORS 为 list（与种子同形）。
    """
    from services import glossary as GL
    from services import school_graph as SG

    return {
        "ok": True,
        "APP_VERSION": C.APP_VERSION,
        "DATA_DATE": C.DATA_DATE,
        "QUESTIONS": C.QUESTIONS,
        "MAJORS": C.MAJORS,
        "RESOURCES": C.RESOURCES,
        "CONTENT_SOURCE": C.CONTENT_SOURCE,
        "SCHOOL_GRAPH": SG.all(),
        "GLOSSARY": GL.all(),
    }


@router.get("/api/majors")
def get_majors(cat: str = "all") -> dict[str, Any]:
    majors = C.MAJORS if cat == "all" else [m for m in C.MAJORS if m["cat"] == cat]
    return {"count": len(majors), "majors": majors}


@router.get("/api/resources")
def get_resources(cat: str = "all") -> dict[str, Any]:
    res = C.RESOURCES if cat == "all" else [r for r in C.RESOURCES if r["cat"] == cat]
    return {"count": len(res), "resources": res}
