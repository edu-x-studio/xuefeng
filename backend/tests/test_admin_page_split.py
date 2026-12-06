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
    js = (ADMIN / "src/main.js").read_text()
    for key in ("school-lines", "rank-sync", "release", "foundation-health", "identity", "military-verify"):
        assert f'key: "{key}"' in js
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
