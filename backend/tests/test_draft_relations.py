"""B5 验收：草稿关系状态机 + 血统硬校验 + 预览不写库。

铁律：预览绝不写库；草稿与正式数据物理隔离；
无来源 / 无 sha 的草稿 confirm 必须被硬拒绝。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest

from db.database import init_db, session_scope
from db.models import DraftRelation


@pytest.fixture(autouse=True)
def clean_drafts():
    init_db(seed=True)
    with session_scope() as s:
        s.query(DraftRelation).delete()
        # confirm 会写正式 SchoolLine（draft_confirm），测试后清除，避免污染覆盖类断言
        from db.models import SchoolLine

        s.query(SchoolLine).filter(SchoolLine.match_method == "draft_confirm").delete()
    yield
    with session_scope() as s:
        s.query(DraftRelation).delete()
        from db.models import SchoolLine

        s.query(SchoolLine).filter(SchoolLine.match_method == "draft_confirm").delete()


def _count():
    with session_scope() as s:
        return s.query(DraftRelation).count()


def test_match_rows_does_not_write():
    from services import draft_relations as DR

    before = _count()
    # 用极简 CSV：只有表头 + 一行，预览不写库
    csv = "院校名称,年份,省份,科类,最低分,最低位次\n国防科技大学,2025,河南,理科,658,1200\n".encode()
    r = DR.match_rows(csv, "test.csv", {})
    assert r.get("ok") and r.get("dry_run") is True
    assert _count() == before, "预览不得写库"


def test_create_then_confirm_without_source_rejected():
    from services import draft_relations as DR

    r = DR.create_drafts(
        [
            {
                "university": "国防科技大学",
                "province": "河南",
                "year": 2025,
                "min_score": 658,
                "min_rank": 1200,
                "subject": "理科",
            }
        ],
        operator="test",
    )
    assert r["ok"] and r["created"] == 1
    assert _count() == 1
    c = DR.confirm(r["ids"][0], operator="test")
    assert not c["ok"] and "来源" in c["error"]


def test_confirm_with_official_source():
    from services import draft_relations as DR

    r = DR.create_drafts(
        [
            {
                "university": "国防科技大学",
                "province": "山东",
                "year": 2025,
                "min_score": 645,
                "min_rank": 1830,
                "subject": "综合",
                "source_url": "https://www.sdzk.cn/original.xlsx",
            }
        ],
        operator="test",
    )
    c = DR.confirm(r["ids"][0], operator="test")
    assert c["ok"] and c["status"] == "confirmed"
    drafts = DR.list_drafts(status="draft")
    assert all(d["id"] != r["ids"][0] for d in drafts)


def test_reject_keeps_no_formal_write():
    from services import draft_relations as DR

    r = DR.create_drafts([{"university": "X", "year": 2025, "province": "河南"}], operator="test")
    out = DR.reject(r["ids"][0], operator="test", reason="重复")
    assert out["ok"] and out["status"] == "rejected"
    assert _count() == 1  # 草稿仍在，只是状态变了


def test_endpoints_registered():
    from routers import admin as A

    paths = {r.path for r in A.router.routes}
    for p in (
        "/api/admin/drafts/preview",
        "/api/admin/drafts",
        "/api/admin/drafts/{draft_id}/confirm",
        "/api/admin/drafts/{draft_id}/reject",
    ):
        assert p in paths, f"缺端点 {p}"


def test_todo_card_for_drafts():
    """B7：草稿待核进今日待办，action 直达对象详情待核区。"""
    from db.database import session_scope
    from db.models import DraftRelation
    from services import admin_todos as T

    # 造一条草稿
    with session_scope() as s:
        s.add(
            DraftRelation(
                entity_key="school_line",
                entity_id="91002",
                province="河南",
                year=2025,
                status="draft",
                operator="test",
            )
        )
    try:
        ov = T.overview()
        card = next((i for i in ov["items"] if i["id"] == "draft_relations"), None)
        assert card is not None, "缺草稿待核卡片"
        assert card["action"].get("mode") == "drafts"
        assert card["action"].get("entity") == "school_line"
    finally:
        with session_scope() as s:
            s.query(DraftRelation).delete()
