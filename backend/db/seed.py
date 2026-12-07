"""种子模块兼容层（G6）：实现已拆到 db/seeds/ 子包，保持 from db import seed 零变化。"""

from .seeds import *  # noqa: F401,F403
from .seeds import (
    _SIG_CACHE,  # noqa: F401
    _dir_signature,  # noqa: F401
    _empty_stat,  # noqa: F401
    _file_stamp,  # noqa: F401
    _get_setting,  # noqa: F401
    _official_ctrl_line,  # noqa: F401
    _read_json,  # noqa: F401
    _rows_checksum,  # noqa: F401
    _run,  # noqa: F401
    _set_setting,  # noqa: F401
    _signature,  # noqa: F401
    _sync_employment_reports,  # noqa: F401
)
