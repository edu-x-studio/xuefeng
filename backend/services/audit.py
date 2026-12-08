"""审计写入的唯一出口（G10-B4）。

历史问题：``DataChange(...)`` 在 5 个文件里手写了 13 处，字段截断口径（500 字符）、
``year`` 默认值、``entity`` 是否 str 化各写各的。审计是"事后追责"的唯一凭据，
口径分裂等于审计不可比。

约定：
- 一律 ``record_change(session, ...)``，自带截断与 str 归一；
- 与业务写在同一事务里（同 session），业务回滚则审计一并回滚——不出现"记录说改了、
  数据其实没改"的假审计。
"""

from __future__ import annotations

from typing import Any

from db.models import DataChange

MAX_FIELD_CHARS = 500


def record_change(
    session: Any,
    *,
    dataset: str,
    action: str,
    entity: str,
    field: str,
    new_value: Any = "",
    old_value: Any = "",
    reason: str = "",
    operator: str = "",
    year: int = 0,
) -> DataChange:
    """写入一条变更审计（调用方负责 commit）。"""
    row = DataChange(
        dataset=dataset,
        year=int(year or 0),
        action=action,
        entity=str(entity),
        field=str(field),
        old_value=str(old_value if old_value is not None else "")[:MAX_FIELD_CHARS],
        new_value=str(new_value if new_value is not None else "")[:MAX_FIELD_CHARS],
        reason=reason,
        operator=operator,
    )
    session.add(row)
    return row
