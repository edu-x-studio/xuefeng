"""响应契约模型（G10-B2）。

为什么单独建包
--------------
路由原来统一返回 ``dict[str, Any]``：OpenAPI 里是 ``additionalProperties: true``，
文档不可信、前端无法据此生成类型、字段改名无人拦截。

策略（先冻结、后收紧）
----------------------
1. 模型字段**逐一对齐当前真实返回**，不趁改动改字段名/层级；
2. 全部配合 ``response_model_exclude_unset=True`` 使用——返回里没有的键不会因模型
   默认值被"注入"，保证线上 payload 逐字不变；
3. 允许存在 ``dict[str, Any]`` 的嵌套（如 health.school_lines、实体行），这是本轮的
   有意保留：先把顶层契约立起来，嵌套结构在后续批次按需收紧。
"""

from __future__ import annotations

from schemas.admin import (
    AccountCreate,
    AccountPatch,
    AccountReset,
    EntityPage,
    TodoBoard,
    TodoGroup,
    TodoItem,
    TodoSummary,
    TodoTaskState,
)
from schemas.common import ErrorBody, ErrorOut, PageMeta
from schemas.health import HealthOut
from schemas.school import UniversityOut, UniversityPage

__all__ = [
    "AccountCreate",
    "AccountPatch",
    "AccountReset",
    "EntityPage",
    "ErrorBody",
    "ErrorOut",
    "HealthOut",
    "PageMeta",
    "TodoBoard",
    "TodoGroup",
    "TodoItem",
    "TodoSummary",
    "TodoTaskState",
    "UniversityOut",
    "UniversityPage",
]
