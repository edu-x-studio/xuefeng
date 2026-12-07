"""G3a 军校对齐回归：22 所现役名 + 官方来源 + 别名归一 + 后台核验。

背景：旧数据 14 条含 2 对旧名重复（第二/海军军医、第四/空军军医）、
国防科大用旧名、缺 11 所、全部无来源。本测试锁定修复后的口径，防止回退。
"""

import json
import os

from fastapi.testclient import TestClient
from sqlalchemy import select

from db.database import session_scope
from db.models import AdminUser
from main import app
from services import school_lines as SL
from services import unified_universities as UU

DATA = os.path.join(os.path.dirname(__file__), "..", "data")


def _headers():
    from services.admin_auth import create_token, password_stamp

    with session_scope() as s:
        u = s.scalar(select(AdminUser).limit(1))
        stamp = password_stamp(u)
    return {"Authorization": f"Bearer {create_token(u.username, u.role, pwd=stamp)['token']}"}


def test_registry_official_source():
    with open(os.path.join(DATA, "military_registry.json"), encoding="utf-8") as f:
        reg = json.load(f)
    assert reg["meta"]["source_tier"] == "official_transcribed"
    assert str(reg["meta"]["source_url"]).startswith("https://")
    assert "gaokao.chsi.com.cn" in reg["meta"]["source_url"]  # 教育部阳光高考
    assert len(reg["military"]) == 22


def test_military_no_duplicate_no_old_names():
    cov = UU.coverage()
    assert cov["military"] == 22
    assert cov["military_duplicate_names"] == []
    assert cov["military_with_source"] == 22
    assert cov["military_non_general"] == 22
    names = {u["name"] for u in UU.military()}
    for old in ["国防科学技术大学", "第二军医大学", "第四军医大学"]:
        assert old not in names


def test_985_211_inherited_to_canonical():
    by = {u["name"]: u for u in UU.military()}
    assert by["国防科技大学"]["is_985"] is True
    assert by["海军军医大学"]["is_211"] is True
    assert by["空军军医大学"]["is_211"] is True


def test_alias_normalization_before_contains():
    assert UU.canonical_military_name("国防科学技术大学") == "国防科技大学"
    assert UU.canonical_military_name("二医大") == "海军军医大学"
    assert SL.match_university("信息工程大学")[0] == "网络空间部队信息工程大学"
    assert SL.match_university("国防科学技术大学") == ("国防科技大学", "military", 1.0)


def test_admin_military_endpoint():
    c = TestClient(app)
    r = c.get("/api/admin/military", headers=_headers())
    assert r.status_code == 200
    j = r.json()
    assert j["total"] == 22 and j["with_source"] == 22
    assert j["duplicate_names"] == []
    assert j["data_date"] == "2026"
    assert j["qualification_note"]  # 资格提示非空
    assert all(m["source_url"].startswith("http") for m in j["military"])


def test_admin_universities_military_filter():
    c = TestClient(app)
    r = c.get("/api/admin/universities?identity=military&page_size=30", headers=_headers())
    assert r.status_code == 200
    j = r.json()
    assert j["total_matched"] == 22
    assert j["data_source"] == "unified_universities/military"
    assert all(x["identity_type"] == "military" for x in j["universities"])
