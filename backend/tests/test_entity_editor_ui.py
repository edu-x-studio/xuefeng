"""批1 前端接线：实体工作台组件/配置/路由的静态校验（免构建后台）。

不启浏览器，用结构断言保证：
- 组件、注册表、composable 文件存在且语法关键字齐全
- index.html 挂载了 entity section 与组件标签
- main.js 注册组件、暴露 entityKey、导航含实体工作台
- EntityEditor 模板花括号/标签配对（粗校验）
"""

from pathlib import Path

ADMIN = Path(__file__).resolve().parents[1] / "admin"


def test_component_files_exist():
    assert (ADMIN / "src/registry/entities.js").exists()
    assert (ADMIN / "src/composables/useEntities.js").exists()
    assert (ADMIN / "src/components/EntityEditor.js").exists()


def test_registry_config_matches_backend_keys():
    txt = (ADMIN / "src/registry/entities.js").read_text(encoding="utf-8")
    for key in ("university", "major", "school_line", "control_line", "military_claim"):
        assert f"{key}:" in txt, key
    assert "columns:" in txt and "filters:" in txt
    assert "actions:" not in txt, "actions 已收敛到后端 _meta，前端不得再声明"


def test_entity_editor_exports_component():
    txt = (ADMIN / "src/components/EntityEditor.js").read_text(encoding="utf-8")
    assert "defineComponent" in txt
    assert "name: 'EntityEditor'" in txt
    assert "template:" in txt
    for action in ("openDetail", "openEdit", "submitEdit", "applyFilters"):
        assert action in txt, action


def test_entity_editor_template_balance():
    """模板花括号与 el-drawer/dialog 标签配对。"""
    import re

    txt = (ADMIN / "src/components/EntityEditor.js").read_text(encoding="utf-8")
    m = re.search(r"template:\s*`([\s\S]*?)`\s*,?\s*\}\)", txt)
    assert m, "未找到 template 字符串"
    tpl = m.group(1)
    assert tpl.count("{") == tpl.count("}"), "花括号不配对"
    for tag in ("el-table", "el-drawer", "el-dialog", "el-pagination"):
        assert f"<{tag}" in tpl and f"</{tag}>" in tpl, tag


def test_main_registers_editor():
    txt = (ADMIN / "src/main.js").read_text(encoding="utf-8")
    assert "EntityEditor" in txt
    assert "entityKey" in txt
    # B3：对象库用 entity:<key> 约定直达，不再有独立「实体工作台」入口
    assert 'key: "entity:university"' in txt or 'page.value = "entity"' in txt


def test_index_mounts_entity_section():
    txt = (ADMIN / "index.html").read_text(encoding="utf-8")
    assert "page === 'entity'" in txt
    assert "<entity-editor" in txt


def test_entity_switch_is_gone():
    """UI-3 产品决策：实体一直由侧栏导航与工作台 Tab 决定，页内「当前实体」下拉是重复入口。

    原断言 ``.entity-switch`` 必须存在，随该决策改为「必须不存在」，并换成编辑表单的样式。
    """
    txt = (ADMIN / "styles.css").read_text(encoding="utf-8")
    assert ".entity-switch" not in txt, "实体切换下拉的样式没删干净"
    assert ".field-form" in txt, "编辑表单样式缺失"


def test_import_wizard_wired():
    """B6：批量导入向导组件、草稿 composable、列表页按钮接线。"""
    editor = (ADMIN / "src/components/EntityEditor.js").read_text(encoding="utf-8")
    assert "ImportWizard" in editor
    assert "批量导入" in editor
    assert "@generated" in editor
    wizard = (ADMIN / "src/components/ImportWizard.js").read_text(encoding="utf-8")
    assert "选来源" in wizard and "预览匹配" in wizard and "生成草稿" in wizard
    drafts = (ADMIN / "src/composables/useDrafts.js").read_text(encoding="utf-8")
    assert "/api/admin/drafts/preview" in drafts
