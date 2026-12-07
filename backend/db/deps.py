"""数据访问依赖注入（G3）：FastAPI 请求级会话。

设计纪律：
- 提供 :func:`get_session` 供路由通过 ``Depends(get_session)`` 注入会话；
- 同一请求内多次注入返回**同一 Session 实例**（请求级复用），避免跨服务调用
  各开各的事务；
- 请求结束时统一 commit / rollback / close，由依赖生成器保证；
- 存量服务函数用 ``session_scope()`` 自开会话（约 100 处）**保持不变**——本模块
  提供的是渐进迁移能力，不强制一次性改写；新代码与改造过的路由优先用它。

与 G4 的配合：测试通过 ``app.dependency_overrides[get_session]`` 可注入独立库会话。
"""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy.orm import Session

from .database import get_session_factory


def get_session() -> Iterator[Session]:
    """FastAPI 依赖：请求级 Session，正常提交、异常回滚、结束关闭。

    用法::

        @router.get("/x")
        def x(session: Session = Depends(get_session)):
            ...
    """
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
