"""后台低认知负荷静态约束（S0）。

锁定：导航按任务分组、主标签不暴露内部编号、写库按钮文案统一。
"""
from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
ADMIN = ROOT / "admin"


def _main():
    return (ADMIN / "src/main.js").read_text()


def _html():
    return (ADMIN / "index.html").read_text()


def test_nav_is_grouped_by_task():
    """B3：导航按业务对象组织（总览 / 业务管理 / 系统），保持单一职责。"""
    js = _main()
    assert "const navGroups" in js
    assert "navGroups.flatMap" in js
    for label in ("总览", "业务管理", "系统"):
        assert f'label: "{label}"' in js


def test_nav_labels_hide_internal_codes():
    js = _main()
    labels = re.findall(r'label: "([^"]+)"', js)
    forbidden = ("G0", "G3a", "P0", "D1", "S6", "S7", "S11", "A0", "B0", "M4c")
    leaked = [label for label in labels if any(code in label for code in forbidden)]
    assert not leaked, f"内部编号泄漏到导航标签：{leaked}"


def test_template_renders_nav_groups():
    html = _html()
    assert 'v-for="g in navGroups"' in html
    assert 'class="nav-group-label"' in html
    assert "['nav-item'" in html


def test_button_copy_is_unified():
    html = _html()
    for stale in ("上传并预览", "确认导入（写库）", "确认落库（写库）",
                  "一键落库（写库）", "dry-run", "committed", "预览（未写库）"):
        assert stale not in html, f"仍存在旧按钮文案：{stale}"
    assert "确认写库" in html
    assert "预览" in html
