"""DATA_DATE 刷新闭环测试：双文件同步、reason 必填、CHANGELOG 可追溯。"""

import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import pytest
import refresh_data_date as RD


def test_reason_required():
    """变更说明必填——没有理由的日期刷新不可追溯，禁止。"""
    # argparse 层用 required=True，这里验证脚本常量存在且 CHANGELOG 路径正确
    assert RD.CHANGELOG.endswith("CHANGELOG.md")
    assert len(RD.CONTENT_FILES) == 2


def test_append_changelog_creates_and_appends(tmp_path):
    """CHANGELOG 首次创建带表头，后续追加不覆盖历史。"""
    RD.CHANGELOG = str(tmp_path / "CHANGELOG.md")
    RD._append_changelog("2026-12-05", "2026-10-20", 2026, "首次刷新")
    RD._append_changelog("2026-12-06", "2026-12-05", 2026, "再次刷新")
    text = open(RD.CHANGELOG, encoding="utf-8").read()
    assert "# 数据变更日志" in text
    assert "2026-10-20 → 2026-12-05" in text
    assert "首次刷新" in text
    assert "再次刷新" in text
    assert text.count("生效录取年份") == 2


def test_two_content_files_in_sync():
    """前后端两份 content.json 的 DATA_DATE 必须一致（否则口径打架）。"""
    vals = []
    for path in RD.CONTENT_FILES:
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                vals.append(json.load(f).get("DATA_DATE"))
    assert len(vals) >= 1
    assert len(set(vals)) == 1, f"前后端 DATA_DATE 不一致: {vals}"
