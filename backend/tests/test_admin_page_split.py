"""后台大页拆分静态约束（S2）。

锁定：lines/foundation 已拆成任务型页面；旧 key 通过别名兼容。
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
ADMIN = ROOT / "admin"


def test_split_composables_exist_and_wired():
    pages = ADMIN / "src/pages"
    expected = {
        "school-lines.js": "/api/admin/school-lines/import",
        "rank-sync.js": "/api/admin/rank-tables/sync-status",
        "official-intake.js": "/api/admin/school-lines/official-sources",
        "foundation-health.js": "/api/admin/foundation",
        "identity.js": "/api/admin/police",
        "military-verify.js": "/api/admin/military",
        "lineage.js": "/api/data-lineage",
    }
    for name, endpoint in expected.items():
        text = (pages / name).read_text()
        assert endpoint in text, f"{name} 缺少 {endpoint}"


def test_main_uses_new_pages_with_aliases():
    """B13-R 更新：rank-sync 收编进分数线工作台（导航不再平铺，页面与别名保留可达）。

    - school-lines / release / foundation-health / identity / military-verify 仍是导航条目；
    - rank-sync 页面保留，经分数线工作台「一分一段按省同步」按钮与 PAGE_ALIASES 可达；
    - 旧 key 别名兼容不变。
    """
    js = (ADMIN / "src/main.js").read_text()
    for key in ("school-lines", "release", "foundation-health", "identity", "military-verify"):
        assert f'key: "{key}"' in js
    # rank-sync：导航移除但页面可达（工作台按钮 + 别名解析）
    assert 'key: "rank-sync"' not in js, "rank-sync 应从导航平铺移除（B13-R 收编）"
    html = (ADMIN / "index.html").read_text()
    assert "go('rank-sync')" in html, "分数线工作台缺少一分一段同步入口"
    assert '"rank-sync"' in js, "rank-sync 页面引用丢失"
    assert "PAGE_ALIASES" in js
    assert 'versions: "release"' in js
    assert 'lines: "school-lines"' in js
    assert 'foundation: "foundation-health"' in js


def test_template_conditions_for_split_pages():
    html = (ADMIN / "index.html").read_text()
    assert "['school-lines', 'rank-sync'].includes(page)" in html
    assert "page === 'release'" in html
    assert "['foundation-health', 'identity', 'military-verify'].includes(page)" in html
    assert "foundationTab" in html
    assert "militaryTab" in html
    assert "intakeTab" in html
