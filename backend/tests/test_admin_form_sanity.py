"""后台表单与写库操作约束（S3）。"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
ADMIN = ROOT / "admin"


def test_province_and_code_are_selected_not_typed():
    html = (ADMIN / "index.html").read_text()
    assert 'v-model="lineForm.province"' in html
    assert 'v-model="officialForm.province"' in html
    assert 'v-model="scoreForm.code"' in html
    assert 'v-for="m in matrixRows"' in html
    assert 'v-for="p in scoreProvinces"' in html


def test_source_url_validity_gates_commit():
    html = (ADMIN / "index.html").read_text()
    assert ':disabled="!officialSourceValid"' in html
    assert ':disabled="!scoreSourceValid"' in html

    official = (ADMIN / "src/pages/official-intake.js").read_text()
    assert "officialSourceValid" in official
    military = (ADMIN / "src/pages/military-verify.js").read_text()
    assert "scoreSourceValid" in military


def test_write_copy_has_no_legacy_terms():
    for name in ("school-lines.js", "official-intake.js", "rank-sync.js"):
        text = (ADMIN / "src/pages" / name).read_text()
        assert "仅预览" not in text
        assert "落库完成" not in text
    html = (ADMIN / "index.html").read_text()
    assert "关闭「仅预览」" not in html
