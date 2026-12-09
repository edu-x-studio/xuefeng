"""G11-B0-4 门禁：实体写「声明 ⊆ 实现」+ 前后端注册表对齐（真请求/真调用）。

背景：注册表 19 实体，声明可写 7 个（major/military_claim/opinion/diagnose/
resource/content_source/exam_authority），entity_write.dispatch 实际支持 6 个
（无 exam_authority）。本测试对每个声明可写的 key 真调一次 dispatch，断言不返回
「不支持在线」；并对前后端 actions/pk 逐 key 比对。
"""

import os
import re

os.environ.setdefault("XUEFENG_DB_PATH", "/tmp/xf_test.db")

from services import entity_registry as ER
from services import entity_write as EW

DECLARED = [k for k, v in ER.ENTITIES.items() if "edit" in v["actions"] or "verify" in v["actions"]]


def test_declared_writable_has_implementation():
    for key in DECLARED:
        result = EW.dispatch(
            key, "__parity_probe__", {}, operator="g11", reason="parity", mode="edit"
        )
        assert "不支持在线" not in result.get("error", ""), (
            f"实体 {key} 声明了 edit/verify，但 dispatch 未实现：{result}"
        )


def _frontend_entity_keys(text: str) -> set[str]:
    """ENTITY_UI 只保留展示配置；顶层 key 仍与后端实体集合对齐。"""
    return set(re.findall(r"^  ([a-z_]+): \{", text, re.M))


def test_frontend_has_no_second_action_registry():
    """actions 只能来自后端 /entities/_meta，前端不得再维护第二份。"""
    admin_src = os.path.join(os.path.dirname(__file__), "..", "admin", "src")
    with open(os.path.join(admin_src, "registry", "entities.js"), encoding="utf-8") as f:
        ui = f.read()
    assert not re.search(r"^\s*actions\s*:", ui, re.M), (
        "ENTITY_UI 仍声明 actions，形成第二份真源；请改为运行时读取 /entities/_meta"
    )
    assert _frontend_entity_keys(ui) == set(ER.ENTITIES), (
        f"前后端实体 key 不一致：仅前端 {_frontend_entity_keys(ui) - set(ER.ENTITIES)}，"
        f"仅后端 {set(ER.ENTITIES) - _frontend_entity_keys(ui)}"
    )


def test_frontend_runtime_consumes_backend_meta():
    """真源必须被运行时消费，而不只是测试读取。"""
    admin_src = os.path.join(os.path.dirname(__file__), "..", "admin", "src")
    with open(os.path.join(admin_src, "composables", "useEntities.js"), encoding="utf-8") as f:
        loader = f.read()
    with open(os.path.join(admin_src, "components", "EntityEditor.js"), encoding="utf-8") as f:
        editor = f.read()
    assert "/api/admin/entities/_meta" in loader, "前端未加载后端实体元数据"
    assert "entityMeta" in editor and "ui_actions" in editor, "编辑器未消费后端 actions"
    assert not re.search(r"ENTITY_UI\[[^\]]+\]\.actions|ui\.value\.actions", editor), (
        "编辑器仍从 ENTITY_UI 读取 actions"
    )
