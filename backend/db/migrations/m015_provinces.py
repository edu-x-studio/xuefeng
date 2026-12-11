"""步骤 015：行政区划权威表（测试驳回项 #3/#4：省份入库）。

建表交给模型元数据（方言自适应），种子用 Core executemany 幂等写入：
行存在则更新 sort/active，不删除用户自定义行。初值来自 options.PROVINCES
——迁移与代码目录共用同一份常量，不再手抄第二张 31 省清单。
"""

from __future__ import annotations

from sqlalchemy import inspect, select

from ._common import create_all

VERSION = "015"
NAME = "provinces 行政区划权威表"
RESEED_HINTS: list[str] = []


def apply(engine, actions: list[str], reseed: list[str]) -> None:
    from db.database import session_scope
    from db.models import Province
    from services.options import PROVINCES

    if "provinces" not in inspect(engine).get_table_names():
        create_all(engine)
        actions.append("创建 provinces 表（行政区划权威源）")

    with session_scope() as s:
        existing = {row.name: row for row in s.scalars(select(Province)).all()}
        inserted = 0
        updated = 0
        for i, name in enumerate(PROVINCES, start=1):
            row = existing.get(name)
            if row is None:
                s.add(Province(name=name, sort=i, active=True))
                inserted += 1
            elif row.sort != i or not row.active:
                row.sort = i
                row.active = True
                updated += 1
        if inserted or updated:
            actions.append(f"provinces 播种：新增 {inserted} 行 / 校准 {updated} 行")
