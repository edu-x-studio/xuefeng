"""U6：就业报告 sha256 留档回归（离线，mock 下载）。"""

import json
import sys
from pathlib import Path
from unittest.mock import patch

import scripts.archive_employment_reports as AR

DATA = Path(__file__).resolve().parents[1] / "data"


def _doc():
    return {
        "meta": {"data_date": "2026-12-06"},
        "reports": [
            {
                "university": "甲大学",
                "report_year": 2024,
                "source_url": "https://a.example/r1.html",
                "report_title": "甲大学报告",
                "paths": [],
            },
            {
                "university": "乙大学",
                "report_year": 2024,
                "source_url": "https://b.example/r2.html",
                "report_title": "乙大学报告",
                "paths": [],
            },
        ],
    }


def test_run_dry_run_does_not_write(monkeypatch, tmp_path):
    target = tmp_path / "reports.json"
    doc = _doc()
    target.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(AR, "REPORTS_JSON", str(target))
    with patch.object(AR, "_fetch", return_value=(b"x", "")) as f:
        stat = AR.run(commit=False)
    assert stat["preview"] == 2 and stat["archived"] == 0
    f.assert_not_called()
    assert json.loads(target.read_text(encoding="utf-8")) == doc  # 未改写


def test_run_commit_archives_and_writes_sha256(monkeypatch, tmp_path):
    target = tmp_path / "reports.json"
    target.write_text(json.dumps(_doc(), ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(AR, "REPORTS_JSON", str(target))

    def fake_fetch(url, timeout=25):
        return (url.encode(), "")

    fake_sa = type(
        "S",
        (),
        {
            "archive_bytes": staticmethod(
                lambda **kw: {"sha256": "abc123", "rel_path": "2024/x.bin"}
            )
        },
    )
    with (
        patch.object(AR, "_fetch", side_effect=fake_fetch),
        patch("services.source_archive.archive_bytes", fake_sa.archive_bytes),
    ):
        stat = AR.run(commit=True)
    assert stat["archived"] == 2 and stat["failed"] == 0
    out = json.loads(target.read_text(encoding="utf-8"))
    for r in out["reports"]:
        assert r["sha256"] == "abc123" and r["archive_path"] == "2024/x.bin"
        assert r["archived_at"]


def test_run_isolates_single_failure(monkeypatch, tmp_path):
    target = tmp_path / "reports.json"
    target.write_text(json.dumps(_doc(), ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(AR, "REPORTS_JSON", str(target))

    def fake_fetch(url, timeout=25):
        if "b.example" in url:
            return None, "连接超时"
        return (b"ok", "")

    fake_sa = type(
        "S",
        (),
        {
            "archive_bytes": staticmethod(
                lambda **kw: {"sha256": "def456", "rel_path": "2024/y.bin"}
            )
        },
    )
    with (
        patch.object(AR, "_fetch", side_effect=fake_fetch),
        patch("services.source_archive.archive_bytes", fake_sa.archive_bytes),
    ):
        stat = AR.run(commit=True)
    assert stat["archived"] == 1 and stat["failed"] == 1
    assert any(e["error"] == "连接超时" for e in stat["errors"])


def test_report_dict_exposes_sha256():
    from db.models import EmploymentReport
    from services.employment import _report_to_dict

    row = EmploymentReport(
        university="甲大学",
        major="计算机",
        family="电子信息",
        jobs="[]",
        source_url="https://a.example/r1.html",
        report_year=2024,
        sha256="a" * 64,
        archive_path="2024/a.bin",
    )
    d = _report_to_dict(row)
    assert d["sha256"] == "a" * 64 and d["archive_path"] == "2024/a.bin"
