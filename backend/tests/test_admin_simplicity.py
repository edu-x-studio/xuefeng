"""后台低认知负荷静态约束（S0 → B13-R）。

锁定：导航按业务模块分组（非数据库表）、页面标题自明身份、
零功能丢失（32 个旧入口全部可达）、写库按钮文案统一。
"""

from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
ADMIN = ROOT / "admin"

# B13-R 六个业务域组（导航 = 业务模块，数据库表只做页内 Tab）
B13_GROUPS = ("总览", "录取数据", "院校与专业", "特殊招生", "内容生产", "治理与系统")

# G11-B7：公安院校并入「院校管理」身份筛选，导航从 18 项收敛为 17 项。
# police 实体仍经 ENTITY_TAB_OWNER 可达（零功能丢失），只是不再有独立导航。
B13_NAV_KEYS = (
    "dashboard",
    "todos",
    "score",
    "school-lines",
    "source-archive",
    "release",
    "universities",
    "majors-wb",
    "military-verify",
    "identity",
    "graph-wb",
    "content-wb",
    "dictionary",
    "foundation-health",
    "accounts",
    "approvals",  # UI-2D：复核审批（发布/回滚的第二人入口）
    "events",
    "settings",
)

# 零功能丢失：B11 时代的 32 个导航入口，B13-R 后必须逐一可达
# （出现在 main.js 源码中：要么仍是导航 key，要么进了工作台 Tab 配置/别名映射）
# 实体类入口以裸 key 收编进工作台 Tab 配置 / ENTITY_TAB_OWNER 映射
LEGACY_ENTRY_KEYS = (
    "dashboard",
    "todos",
    "universities",
    "school_line",
    "control_line",
    "rank",
    "equiv",
    "major_group",
    "volunteer",
    "major",
    "opinion",
    "employment",
    "civil",
    "military_claim",
    "police",
    "exam_authority",
    "glossary",
    "school_graph",
    "resource",
    "content_source",
    "diagnose",
    "school-lines",
    "rank-sync",
    "source-archive",
    "release",
    "foundation-health",
    "identity",
    "military-verify",
    "events",
    "dictionary",
    "accounts",
    "settings",
)
# 原导航 entity:<key> 形式的实体（18 个），必须全部被工作台 Tab 配置或专属页收编
LEGACY_ENTITY_KEYS = (
    "school_line",
    "control_line",
    "rank",
    "equiv",
    "major_group",
    "volunteer",
    "major",
    "opinion",
    "employment",
    "civil",
    "military_claim",
    "police",
    "exam_authority",
    "glossary",
    "school_graph",
    "resource",
    "content_source",
    "diagnose",
)


def _main():
    return (ADMIN / "src/main.js").read_text()


def _html():
    return (ADMIN / "index.html").read_text()


def _editor():
    return (ADMIN / "src/components/EntityEditor.js").read_text()


def test_nav_is_grouped_by_business_module():
    """B13-R：导航按业务模块分组，不再是数据库表清单。

    6 组：总览 / 录取数据 / 院校与专业 / 特殊招生 / 内容生产 / 治理与系统；
    每组 ≤5 项，总计 18 项（G11-B7 公安并入院校管理后为 17；
    UI-2D 新增「复核审批」，双人复核必须有人能点到，故回到 18）。
    """
    js = _main()
    assert "const navGroups" in js
    # G11-B1：navItems 改为按角色权限裁剪的 computed（visibleNavGroups）
    assert "visibleNavGroups.value.flatMap" in js
    assert "menuAllowed" in js, "导航必须按角色权限裁剪"
    for label in B13_GROUPS:
        assert f'label: "{label}"' in js, f"缺少业务模块分组：{label}"
    blocks = re.findall(r'key: "[a-z-]+", label: "[^"]+", items: \[(.*?)\],\n\s*\}', js, re.S)
    counts = [b.count("key: ") for b in blocks]
    assert len(blocks) == len(B13_GROUPS), f"业务组数应为 {len(B13_GROUPS)}，实际 {len(blocks)}"
    # 上限 6：治理与系统组在 UI-2D 收了「复核审批」（菜单码 system，
    # 只有 admin/data_officer 有 approve 权限，放别的组会让只读角色点进空页）。
    assert max(counts) <= 6, f"存在超过 6 项的导航分组：{counts}"
    assert sum(counts) == len(B13_NAV_KEYS), (
        f"导航总条目应为 {len(B13_NAV_KEYS)}，实际 {sum(counts)}"
    )
    for key in B13_NAV_KEYS:
        assert f'key: "{key}"' in js, f"缺少导航条目：{key}"


def test_legacy_entries_all_reachable():
    """零功能丢失：B11 时代 32 个入口在 B13-R 后逐一可达（含工作台 Tab 收编与别名）。

    - 17 个 entity:<key> 实体：裸 key 必须出现在工作台 Tab 配置（SCORE_TABS 等）
      或 ENTITY_TAB_OWNER 映射中，且 go() 保留 entity: 前缀路由；
    - 其余页面类入口：原 key 仍在 main.js（导航项或 PAGE_ALIASES）。
    """
    js = _main()
    missing = [k for k in LEGACY_ENTRY_KEYS if f'"{k}"' not in js]
    assert not missing, f"以下旧入口在 B13-R 后不可达（零功能丢失契约）：{missing}"
    assert 'key.startsWith("entity:")' in js, "go() 丢失 entity:<key> 旧入口路由"
    assert "ENTITY_TAB_OWNER" in js, "缺少旧实体入口 → 工作台映射表"


def test_no_generic_entity_title():
    """B13-R：页面标题自明身份，全站禁用「实体工作台」标题复读。

    EntityEditor 标题改为 prop 注入（工作台名 · 当前 Tab）。
    """
    editor = _editor()
    assert "实体工作台" not in editor, "EntityEditor 标题仍硬编码「实体工作台」"
    assert "heading" in editor, "EntityEditor 缺少 heading prop"
    html = _html()
    assert ">实体工作台<" not in html, "index.html 仍存在「实体工作台」标题节点"


def test_score_workbench_context_whitelist():
    """B13-R：分数线工作台上下文字段必须按实体白名单映射，防误过滤清空列表。"""
    js = _main()
    assert "SCORE_TABS" in js, "缺少分数线工作台 Tab 配置"
    assert "fields:" in js, "工作台 Tab 配置缺少上下文字段白名单"
    assert "presetFilters" in _editor(), "EntityEditor 未接入预置筛选"


def test_nav_no_isnew_noise():
    """B11：开发期「新」徽标全部清零，避免红点制造视觉噪音。"""
    js = _main()
    assert "isNew" not in js


def test_nav_labels_hide_internal_codes():
    js = _main()
    labels = re.findall(r'label: "([^"]+)"', js)
    forbidden = ("G0", "G3a", "P0", "D1", "S6", "S7", "S11", "A0", "B0", "M4c")
    leaked = [label for label in labels if any(code in label for code in forbidden)]
    assert not leaked, f"内部编号泄漏到导航标签：{leaked}"


def test_template_renders_nav_groups():
    html = _html()
    # G11-B1：模板渲染的是角色裁剪后的 visibleNavGroups，不是原始全量 navGroups
    assert 'v-for="g in visibleNavGroups"' in html
    assert 'class="nav-group-label"' in html
    assert "['nav-item'" in html


def test_button_copy_is_unified():
    html = _html()
    for stale in (
        "上传并预览",
        "确认导入（写库）",
        "确认落库（写库）",
        "一键落库（写库）",
        "dry-run",
        "committed",
        "预览（未写库）",
    ):
        assert stale not in html, f"仍存在旧按钮文案：{stale}"
    assert "确认写库" in html
    assert "预览" in html
