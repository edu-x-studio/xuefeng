"""统一配置层（G1）：全部环境变量的唯一真源。

设计纪律：
- 所有 ``XUEFENG_*`` 环境变量只在本模块读取，业务代码一律用 ``settings.<字段>``；
- 默认值与历史散落读取点逐字保持一致（行为等价迁移，改配置不改语义）；
- 布尔/整数/列表解析集中在此，带类型与校验；
- ``settings`` 为 import 期单例；``reload_settings()`` 供测试在改环境变量后刷新。

分组：Database / Auth / Cors / Observability / ClientSync / Feature。
环境变量优先级的语义不变：环境变量 > 管理端 db_config.json > 默认 SQLite
（后两者的优先级逻辑仍由 db/database.py 负责，本模块只提供 env 值）。
"""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_TRUE = {"1", "true", "yes", "on"}


def _as_bool(raw: str, default: bool) -> bool:
    """宽松布尔解析：兼容历史各处的 1/true/yes 判定。"""
    s = (raw or "").strip().lower()
    if not s:
        return default
    return s in _TRUE


class Settings(BaseSettings):
    """服务端全部配置。环境变量名即字段名（大写 XUEFENG_ 前缀）。"""

    model_config = SettingsConfigDict(
        env_prefix="XUEFENG_",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Database ---
    db_path: str = Field(
        default="", description="SQLite 文件路径；空表示用默认 backend/data/xuefeng.db"
    )
    database_url: str = Field(default="", description="完整 SQLAlchemy 连接串；设置后优先级最高")

    # --- Auth ---
    admin_user: str = Field(default="admin", description="管理员初始账号")
    admin_password: str = Field(default="xuefeng@2026", description="管理员初始口令")
    auth_secret: str = Field(default="", description="令牌签名密钥；空则自动生成并存入 Setting 表")
    token_ttl: int = Field(default=43200, ge=1, description="令牌有效期（秒）")
    login_max_fails: int = Field(default=5, ge=1, description="登录失败锁定阈值")
    login_window: int = Field(default=300, ge=1, description="失败统计窗口（秒）")
    login_lock: int = Field(default=900, ge=1, description="锁定时长（秒）")

    # --- 启动策略 ---
    allow_degraded_db: bool = Field(
        default=False,
        description="迁移失败时仍允许启动（仅排障用；默认 fail-fast，带病启动比启动失败更难查）",
    )

    # --- Cors / 部署 ---
    cors_origins: str = Field(default="", description="CORS 白名单，逗号分隔；* 放行全部")
    disable_admin: bool = Field(default=False, description="关闭管理端（公开 demo 部署）")

    # --- Observability ---
    slow_ms: int = Field(default=800, ge=1, description="慢请求阈值（毫秒）")
    access_log: bool = Field(default=True, description="访问日志开关")
    metrics_token: str = Field(
        default="",
        description="设置后 /metrics 需 Authorization: Bearer <token>；公网部署必须设置",
    )

    # --- ClientSync ---
    client_sync: bool = Field(default=True, description="客户端同步开关")
    client_sync_window: int = Field(default=60, ge=1, description="同步限流窗口（秒）")
    client_sync_max: int = Field(default=6, ge=1, description="每窗口最大同步次数")
    client_sync_timeout: int = Field(default=300, ge=1, description="单次同步超时（秒）")

    # --- 测试 ---
    network_test: bool = Field(default=False, description="开启需要真实外网的回归测试")

    @field_validator(
        "disable_admin",
        "access_log",
        "client_sync",
        "network_test",
        "allow_degraded_db",
        mode="before",
    )
    @classmethod
    def _coerce_bool(cls, v: Any) -> bool:
        if isinstance(v, bool):
            return v
        if v is None:
            return False
        return _as_bool(str(v), False)

    # --- 派生属性（保持与各读取点原逻辑一致）---

    @property
    def cors_origin_list(self) -> list[str]:
        """CORS 白名单：空则用默认本地开发端口列表（与迁移前 main.py 一致）。"""
        raw = self.cors_origins.strip()
        if raw == "*":
            return ["*"]
        if raw:
            return [o.strip() for o in raw.split(",") if o.strip()]
        return [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://172.0.100.168:5173",
            "http://172.0.100.88:5173",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
            "http://172.0.100.168:8000",
            "http://172.0.100.88:8000",
            "http://localhost:8080",
            "http://127.0.0.1:8080",
        ]

    def db_path_or_default(self, default: str) -> str:
        """保留 database.py 的``环境变量 > 默认``语义。"""
        return self.db_path.strip() or os.environ.get("XUEFENG_DB_PATH", default) or default


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


class _SettingsProxy:
    """延迟代理：每次属性访问读取当前环境变量。

    之所以不用 import 期固化单例：测试广泛用 monkeypatch.setenv + importlib.reload
    来切换配置（CORS、DB_PATH 等）。若单例固化在 import 期，reload 子模块后仍读到
    旧值，破坏既有测试契约。代理把「读取时机」推迟到每次属性访问，行为与历史
    ``os.environ.get()`` 逐次读取完全等价。

    ``get_settings()`` 仍提供带缓存的版本，供高频路径显式使用。
    """

    def __getattr__(self, name: str) -> Any:
        return getattr(Settings(), name)


# 模块级动态配置入口：兼容 `settings.<字段>` 用法，且 monkeypatch 即时生效
settings: Settings = _SettingsProxy()  # type: ignore[assignment]


def reload_settings() -> Settings:
    """显式重建（清空 get_settings 缓存）；代理模式下主要供类型/调试使用。"""
    get_settings.cache_clear()
    return Settings()
