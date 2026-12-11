"""统一缓存失效注册表（G3）。

背景：各服务各自维护模块级缓存与 ``invalidate_cache()``（12 处），admin 写回时
手工串联调用（C.reload_from_db + SG.invalidate_cache + GL.invalidate_cache），
新增缓存极易漏调，导致"后台改了、前端读到旧值"的静默漂移。

本模块提供统一入口 :func:`invalidate_all`：
- **动态发现**：遍历已 import 的 ``services.*`` 模块，调用其 ``invalidate_cache()``；
  零侵入（无需改 12 个服务文件），新服务只要遵循命名约定即自动纳入。
- **显式注册**：也支持 :func:`register` 注册自定义失效函数（如 content 的 reload）。
- **容错**：单个失效函数抛错不影响其他，错误收集到返回值供调用方观察。

测试可直接 ``invalidate_all()`` 一键清空所有缓存，消除测试间状态污染。
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from typing import Any

_registry: dict[str, Callable[[], Any]] = {}


def register(name: str, fn: Callable[[], Any]) -> None:
    """显式注册一个缓存失效函数（同名覆盖，便于测试替换）。"""
    _registry[name] = fn


def unregister(name: str) -> None:
    _registry.pop(name, None)


def registered_names() -> list[str]:
    return sorted(_registry)


# 已知持有缓存的服务模块：主动 import 以保证统一失效不依赖"碰巧已加载"
_CACHED_MODULES = (
    "admission",
    "batch_taxonomy",
    "control_lines",
    "equiv_score",
    "exam_authorities",
    "glossary",
    "major_catalog",
    "major_groups",
    "options",  # 省份从 provinces 表读；切库/建库后必须失效，不能永久固化 fallback 常量
    "school_graph",
    "school_lines",
    "special_admission",
    "unified_universities",
)


def _discover() -> dict[str, Callable[[], Any]]:
    """发现所有 services.* 模块中的 invalidate_cache（含主动加载已知缓存模块）。"""
    import importlib

    for name in _CACHED_MODULES:
        try:
            importlib.import_module(f"services.{name}")
        except Exception:  # noqa: BLE001 - 单个模块加载失败不影响发现其余
            continue
    found: dict[str, Callable[[], Any]] = {}
    for mod_name, mod in list(sys.modules.items()):
        if not (mod_name.startswith("services.") or mod_name == "services"):
            continue
        fn = getattr(mod, "invalidate_cache", None)
        if callable(fn):
            found[mod_name] = fn

    # G10：db.repository 有自己的 30s TTL 缓存（阈值/计数），但不在 services.* 命名空间，
    # 动态发现扫不到 → 后台改完院校/招生数据后，公开接口最多 30s 仍读旧值。
    # 这里显式纳入，命名不一致（invalidate）故不能用统一前缀约定。
    try:
        from db import repository as _repo

        if callable(getattr(_repo, "invalidate", None)):
            found["db.repository"] = _repo.invalidate
    except Exception:  # noqa: BLE001 - 未初始化/循环导入时不影响其余缓存
        pass
    return found


def invalidate_all(*, include_discovery: bool = True) -> dict[str, Any]:
    """清理全部缓存。

    Returns:
        ``{"ok": bool, "cleared": [...], "errors": {name: err}}``
    """
    targets = dict(_registry)
    if include_discovery:
        for name, fn in _discover().items():
            targets.setdefault(name, fn)

    cleared: list[str] = []
    errors: dict[str, str] = {}
    for name, fn in targets.items():
        try:
            fn()
            cleared.append(name)
        except Exception as exc:  # noqa: BLE001 - 清理失败不应中断其余缓存
            errors[name] = f"{type(exc).__name__}: {exc}"
    return {"ok": not errors, "cleared": sorted(cleared), "errors": errors}
