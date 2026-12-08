"""管理端响应模型：统一实体列表与今日待办（G10-B2）。

两处都是"结构固定、行内容随实体变化"：
- 实体列表的 ``items`` 行字段由 ``ENTITY_UI`` 注册表决定（19 类实体各不相同），
  因此行类型保留 ``dict[str, Any]``，只钉住分页外壳；
- 待办条目的 ``action`` 同时携带新旧两套字段（前端迁移期），保留开放字典。

关键约束：未知实体时 ``ER.load`` 返回 ``{"ok": False, "error": ...}``（HTTP 200），
模型必须能容纳它，否则 response_model 校验会把它变成 500。
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class AccountCreate(BaseModel):
    """G11-B2：新建账号。"""

    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=8)
    role: str = "operator"


class AccountPatch(BaseModel):
    """G11-B2：停用/启用、改角色（均可选）。"""

    active: bool | None = None
    role: str | None = None


class AccountReset(BaseModel):
    """G11-B2：管理员重置他人密码。"""

    password: str = Field(min_length=8)


class EntityPage(BaseModel):
    """统一实体列表：分页外壳 + 开放行。"""

    ok: bool = True
    items: list[dict[str, Any]] = []
    total: int = 0
    page: int = 1
    pages: int = 1
    page_size: int = 20
    provenance: Any = None
    actions: Any = None
    pk: str = ""
    # 未知实体走同一端点，返回 200 + ok=False（前端据此提示），不能变成 500
    error: str | None = None


class TodoTaskState(BaseModel):
    """G11-B5：人对任务的状态（认领/完成/退回）。"""

    assignee: str = ""
    status: str = "open"
    result: str = ""
    comment: str = ""
    due_at: str | None = None
    updated_at: str | None = None


class TodoItem(BaseModel):
    """一条待办卡片。"""

    id: str
    group: str = ""
    level: str = "info"
    title: str = ""
    detail: str = ""
    count: int = 0
    action: dict[str, Any] = {}
    legacy_action: dict[str, Any] = {}
    task_state: TodoTaskState | None = None


class TodoSummary(BaseModel):
    total: int = 0
    critical: int = 0
    warning: int = 0
    info: int = 0


class TodoGroup(BaseModel):
    key: str
    label: str
    count: int = 0


class TodoBoard(BaseModel):
    """今日待办看板：三个队列 + 分组统计 + 采集错误。"""

    ok: bool = True
    generated_at: str = ""
    summary: TodoSummary = TodoSummary()
    groups: list[TodoGroup] = []
    items: list[TodoItem] = []
    errors: list[Any] = []
