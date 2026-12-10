"""W3 校线导入冲突预检：同键不同批次必须可读、可审计，不能再静默覆盖或撞唯一约束。"""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from db.database import session_scope
from db.models import DataChange, SchoolLine
from services import school_lines as SL

YEAR = 2097
PROVINCE = "河南"
SUBJECT = "物理类"


def _row(batch: str, score: int = 690):
    return {
        "year": YEAR,
        "province": PROVINCE,
        "subject": SUBJECT,
        "batch": batch,
        "university": "清华大学",
        "group_code": "01",
        "min_score": score,
        "min_rank": 120,
        "source_url": "https://www.haeea.cn/notice",
    }


@pytest.fixture(autouse=True)
def _clean():
    def clean():
        with session_scope() as s:
            s.query(SchoolLine).filter(SchoolLine.year == YEAR).delete()
            s.query(DataChange).filter(DataChange.year == YEAR).delete()

    clean()
    yield
    clean()
    SL.invalidate_cache()


def test_precheck_reports_same_key_different_batches():
    report = SL.precheck_conflicts([_row("本科一批"), _row("本科二批", 650)])
    assert report["summary"]["conflicted"] == 1
    conflict = report["conflicts"][0]
    assert set(conflict["batches"]) == {"本科一批", "本科二批"}
    assert conflict["key"]["university"] == "清华大学"
    assert len(conflict["rows"]) == 2


def test_dry_run_never_writes_conflict_rows():
    with session_scope() as s:
        before = s.query(SchoolLine).filter(SchoolLine.year == YEAR).count()

    report = SL.import_official([_row("本科一批"), _row("本科二批", 650)], dry_run=True)

    assert report["ok"] is True
    assert report["dry_run"] is True
    assert report["conflict_summary"]["conflicted"] == 1
    with session_scope() as s:
        assert s.query(SchoolLine).filter(SchoolLine.year == YEAR).count() == before


def test_commit_keeps_priority_batch_and_writes_audit():
    report = SL.import_official([_row("本科二批", 650), _row("本科一批")], dry_run=False)

    assert report["ok"] is True
    assert report["conflict_summary"]["conflicted"] == 1
    assert report["conflict_resolved"] == 1
    assert report["inserted"] == 1

    with session_scope() as s:
        row = s.query(SchoolLine).filter(SchoolLine.year == YEAR).one()
        assert row.batch == "本科一批"
        assert row.min_score == 690

        change = s.query(DataChange).filter(DataChange.year == YEAR).one()
        assert change.dataset == "school_lines"
        assert "本科二批" in change.old_value
        assert "本科一批" in change.new_value
        assert "批次优先级" in change.reason


def test_same_batch_duplicates_are_deduped_not_500():
    report = SL.import_official([_row("本科一批", 690), _row("本科一批", 688)], dry_run=False)

    assert report["ok"] is True
    assert report["inserted"] == 1
    assert report["conflict_summary"]["conflicted"] == 0
    assert report["conflict_summary"]["duplicates"] == 1
    with session_scope() as s:
        assert s.query(SchoolLine).filter(SchoolLine.year == YEAR).count() == 1
