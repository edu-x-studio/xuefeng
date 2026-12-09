"""院校列表响应模型（G10-B2）。

字段取自 ``db/repository.py::universities`` 与 ``services/admission.py`` JSON 兜底
两条路径的并集——两者键名一致，但 JSON 条目没有 ``id``。因此条目字段全部带默认值，
配合 ``response_model_exclude_unset`` 保证「库里有什么就回什么」，不凭空补键。
"""

from __future__ import annotations

from pydantic import BaseModel


class UniversityOut(BaseModel):
    """单所院校。

    S13-D4：``id`` 改为院校 ``code``（教育部标识码 / MIL_*），
    与身份视图一致；旧接口是整型自增，故保留 ``int`` 以兼容历史调用方。
    """

    id: str | int | None = None
    name: str
    province: str = ""
    city: str = ""
    level: str = ""
    nature: str = ""
    supervisor: str = ""
    code: str = ""
    category: str = ""
    is_985: bool = False
    is_211: bool = False
    is_dfc: bool = False
    website: str = ""


class UniversityPage(BaseModel):
    """院校分页结果：count 为本页条数，total_matched 为筛选后总数。"""

    ok: bool = True
    count: int = 0
    total_matched: int = 0
    offset: int = 0
    limit: int | None = None
    total: int = 0
    count_benke: int = 0
    count_zhuanke: int = 0
    count_985: int = 0
    count_211: int = 0
    universities: list[UniversityOut] = []
    data_source: str = ""
