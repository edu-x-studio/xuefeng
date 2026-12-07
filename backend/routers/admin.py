"""管理端 API 聚合器：路由已按业务域拆分到 routers/admin_routes/ 子包（G5）。
对外契约不变：仍导出 router（含全部 /api/admin/* 路由），并 re-export _build_dictionary。
"""

from .admin_routes import (  # noqa: F401
    auth,
    data,
    drafts,
    entities,
    export,
    rank,
    school_lines,
    sources,
    system,
)
from .admin_routes._common import _build_dictionary, router  # noqa: F401
