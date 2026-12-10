"""源文件存证 + 人工处理队列契约测试。

核心纪律（回归守护）：
- 缺口行必须有可点链接，绝不允许「源文件抓到就丢弃、人工无入口」重演；
- 存证文件不自动变成数据、不提升可信度，状态恒为待人工；
- 幂等 upsert、路径穿越防护、单条抓取失败隔离。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from sqlalchemy import select

from db.database import session_scope
from db.models import SourceArtifact
from services import source_archive as SA


@pytest.fixture
def clean_artifacts():
    with session_scope() as s:
        s.query(SourceArtifact).delete(synchronize_session=False)
    yield
    with session_scope() as s:
        s.query(SourceArtifact).delete(synchronize_session=False)


def test_statuses_and_reasons_complete():
    assert {"pending_manual", "in_review", "resolved", "discarded"} <= set(SA.STATUSES)
    assert "image_only_no_ocr" in SA.REASONS
    assert "source_not_published" in SA.REASONS


def test_classify_reason():
    assert SA._classify_reason("只挂扫描件 PDF，不 OCR") == "image_only_no_ocr"
    assert SA._classify_reason("官方站 HTTPS 沙箱不通") == "site_unreachable"
    assert SA._classify_reason("第三方 eol 页无表格") == "third_party_unavailable"
    assert SA._classify_reason("该年未登记") == "source_not_published"


def test_upsert_requires_clickable_link(clean_artifacts):
    r = SA.upsert(year=2025, province="测试", source_url="", attachment_url="")
    assert r["ok"] is False
    assert "链接" in r["error"]


def test_upsert_idempotent(clean_artifacts):
    kw = {
        "year": 2025,
        "province": "浙江",
        "category": "rank_table",
        "source_url": "https://www.zjzs.net/notice.html",
        "reason_detail": "仅图片",
    }
    a = SA.upsert(**kw)
    b = SA.upsert(**kw)
    assert a["ok"] and b["ok"]
    assert a["created"] is True
    assert b["created"] is False
    assert a["id"] == b["id"]


def test_archive_bytes_then_file_and_mark(clean_artifacts, tmp_path, monkeypatch):
    monkeypatch.setattr(SA, "ARCHIVE_DIR", tmp_path / "archive")
    blob = b"%PDF-1.4 fake scan"
    r = SA.archive_bytes(
        blob=blob,
        year=2025,
        province="上海",
        category="rank_table",
        source_url="https://www.shmeea.edu.cn/page/x.html",
        attachment_url="https://www.shmeea.edu.cn/download/scan.pdf",
        file_name="scan.pdf",
        reason="image_only_no_ocr",
    )
    assert r["ok"] and r["sha256"]
    # 存证文件落盘存在，且状态仍为待人工（不自动当数据）
    found = SA.file_for(r["id"])
    assert found and found[0].is_file()
    item = SA.list_artifacts(province="上海")["items"][0]
    assert item["has_file"] is True
    assert item["status"] == "pending_manual"
    # 人工回写状态
    assert SA.mark(r["id"], status="resolved", note="已OCR")["ok"] is True
    item2 = SA.list_artifacts(province="上海")["items"][0]
    assert item2["status"] == "resolved"
    assert item2["note"] == "已OCR"


def test_file_for_rejects_missing(clean_artifacts):
    assert SA.file_for(999999) is None


def test_scan_gaps_produces_clickable_links(clean_artifacts):
    r = SA.scan_gaps()
    assert r["ok"] is True
    items = SA.list_artifacts()["items"]
    assert items, "扫描应产生缺口待办"
    # 每条待办都必须至少有一个可点链接（核心纪律）
    for it in items:
        assert it["source_url"] or it["attachment_url"], (
            f"{it['province']} {it['year']} 缺口行缺可点链接"
        )
    # 幂等：再扫一遍不新增
    r2 = SA.scan_gaps()
    assert r2["created"] == 0


# ---------------------------------------------------------------- 幂等键（MySQL 键长上限）


def test_dedupe_key_is_filled_automatically_and_is_stable(clean_artifacts):
    """写入时自动算 sha256 幂等键：调用方不需要（也不可能）手工传。"""
    from db.models import artifact_dedupe_key

    r = SA.upsert(
        year=2025,
        province="浙江",
        category="rank_table",
        source_url="https://www.zjzs.net/n.html",
        attachment_url="https://www.zjzs.net/a/一分一段表.pdf",
        file_name="一分一段表.pdf",
    )
    with session_scope() as s:
        row = s.get(SourceArtifact, r["id"])
        assert len(row.dedupe_key) == 64 and row.dedupe_key.isalnum()
        assert row.dedupe_key == artifact_dedupe_key(row.attachment_url, row.file_name)


def test_dedupe_key_follows_updates(clean_artifacts):
    """行内改了 file_name / attachment_url，键必须跟着重算，否则唯一键会锁死旧身份。

    ``upsert`` 的查找键本身就是这五个字段，所以「改附件」在服务层表现为新增行；
    真正会改这两列的是人工回填（拿到文件后补 file_name / 直链）。用 ORM 直接改
    来验证 before_update 监听器：少了它，键会停留在旧值，去重判断全部错位。
    """
    from db.models import artifact_dedupe_key

    r = SA.upsert(
        year=2025,
        province="浙江",
        source_url="https://www.zjzs.net/n.html",
    )
    with session_scope() as s:
        before = s.get(SourceArtifact, r["id"]).dedupe_key
    with session_scope() as s:
        row = s.get(SourceArtifact, r["id"])
        row.attachment_url = "https://www.zjzs.net/b.pdf"
        row.file_name = "b.pdf"
    with session_scope() as s:
        row = s.get(SourceArtifact, r["id"])
        assert row.dedupe_key != before, "改了附件与文件名，幂等键没重算"
        assert row.dedupe_key == artifact_dedupe_key("https://www.zjzs.net/b.pdf", "b.pdf")


def test_unique_key_actually_bites(clean_artifacts):
    """唯一键必须真生效：同附件同文件名插两次 → IntegrityError。

    这条防的是「幂等键恒为空串」这类假实现：那样唯一键形同虚设，
    去重只能靠上层的 SELECT，并发时仍会写重复行。
    """
    from sqlalchemy.exc import IntegrityError

    SA.upsert(
        year=2025,
        province="浙江",
        source_url="https://www.zjzs.net/n.html",
        attachment_url="https://www.zjzs.net/a.pdf",
        file_name="a.pdf",
    )
    with pytest.raises(IntegrityError), session_scope() as s:
        s.add(
            SourceArtifact(
                year=2025,
                province="浙江",
                category="rank_table",
                attachment_url="https://www.zjzs.net/a.pdf",
                file_name="a.pdf",
            )
        )
