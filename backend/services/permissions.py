"""角色权限矩阵（代码内硬编码，不入库）。

设计纪律（瘦身复审后）：
- 本项目用户规模小（1-3 运营 + 1 管理员），权限矩阵写死在代码即可，
  不做动态权限表 / 管理 UI（那是企业 SaaS 做法，这里过度）。
- 三层：菜单可见（menu）/ 操作权限（action）/ 数据范围（data）。
- 前端按此裁剪菜单（体验），后端 require_perm 校验（安全）。
- 默认 admin 全权限，`*` 为通配。改权限 = 改代码 + 重新部署（可审计）。
"""

from __future__ import annotations

from fastapi import Depends, HTTPException

from services import admin_auth as auth

ROLES: dict[str, dict] = {
    # 管理员：全部
    "admin": {
        "menus": ["*"],
        "actions": ["*"],
        "data": ["*"],
    },
    # 运营：任务 + 实体，只做查看/编辑/核验，不碰系统作业
    "operator": {
        "menus": ["overview", "task", "entity"],
        "actions": ["view", "edit", "verify", "trace", "draft"],
        "data": ["*"],
    },
    # 数据员：任务 + 实体 + 系统数据作业，全部写操作
    "data_officer": {
        "menus": ["overview", "task", "entity", "system"],
        "actions": ["*"],
        "data": ["*"],
    },
    # 只读审计：全菜单可见，只能查看/导出，禁写
    "auditor": {
        "menus": ["*"],
        "actions": ["view", "trace", "export"],
        "data": ["*"],
    },
}


# 调用方用单数 scope（menu/action/data），矩阵键用复数（menus/actions/data），这里做映射
_SCOPE_KEY = {
    "menu": "menus",
    "action": "actions",
    "data": "data",
    "menus": "menus",
    "actions": "actions",
}


def perm_matrix(role: str) -> dict:
    return ROLES.get(role, {"menus": [], "actions": [], "data": []})


def allows(role: str, scope: str, code: str) -> bool:
    key = _SCOPE_KEY.get(scope, scope)
    granted = perm_matrix(role).get(key, [])
    if "*" in granted:
        return True
    return code in granted


def require_perm(scope: str, code: str):
    """FastAPI 依赖工厂：校验当前角色是否有某权限点。"""

    def _dep(admin: dict = Depends(auth.require_admin)) -> dict:
        role = admin.get("role", "admin")
        if not allows(role, scope, code):
            raise HTTPException(status_code=403, detail=f"角色 {role} 无权执行：{scope}.{code}")
        return admin

    return _dep


def visible_menus(role: str) -> list[str]:
    m = perm_matrix(role).get("menus", [])
    return ["*"] if "*" in m else list(m)
