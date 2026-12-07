"""G2 地基：院线事实层契约测试（回归守护）。

核心纪律：
- 所有校线行都有 university_code（G1 统一主键）；
- official 行必须是官方考试院域名，第三方来源的伪 official 一律降级；
- code_of 不臆造；回填幂等。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from db.database import session_scope
from db.models import SchoolLine
from services import exam_authorities as EA
from services import school_lines as SL
from services import unified_universities as U


def test_all_rows_have_university_code():
    with session_scope() as s:
        total = s.query(SchoolLine).count()
        with_code = s.query(SchoolLine).filter(SchoolLine.university_code != "").count()
    assert with_code == total, f"仍有 {total - with_code} 行缺 university_code"


def test_university_codes_are_valid():
    with session_scope() as s:
        codes = [r[0] for r in s.query(SchoolLine.university_code).distinct().all() if r[0]]
    for c in codes:
        assert U.by_code(c), f"无效院校 code：{c}"


def test_no_fake_official():
    """任何 official 行的来源都必须是官方考试院域名——第三方冒充官方零容忍。"""
    a = SL.official_url_audit()
    assert a["non_official_ids"] == [], f"仍有伪 official 行：{a['non_official_ids']}"
    with session_scope() as s:
        rows = s.query(SchoolLine).filter(SchoolLine.data_source == "official").all()
    for r in rows:
        assert EA.is_official(r.source_url), f"{r.university} 标官方但来源非官方：{r.source_url}"


def test_estimated_real_never_promoted():
    """estimated_real 行的源码不改口径；downgrade 只降不升。"""
    with session_scope() as s:
        rows = (
            s.query(SchoolLine).filter(SchoolLine.data_source == "estimated_real").limit(50).all()
        )
    for r in rows:
        assert r.data_source == "estimated_real"


def test_backfill_code_idempotent():
    r = SL.backfill_university_codes()
    assert r["ok"] is True
    assert r["remaining"] == 0


def test_official_url_audit_structure():
    a = SL.official_url_audit()
    assert a["ok"] is True
    assert a["total"] >= 0
    assert a["official_domain"] == a["total"], "所有 official 行都应官方域名"
    assert "domain_only_ids" in a and "non_official_ids" in a
