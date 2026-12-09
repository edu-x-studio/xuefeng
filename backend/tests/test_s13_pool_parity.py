"""S13-B3 门禁：公开院校接口与管理端院校列表必须同池。

背景：公开 `/api/universities` 读旧表（2868），管理端身份视图读统一池（2893），
同一产品对外两套数字。本测试锁定两者都走 `university_pool`：

- 三处 total 相等（公开接口 / 管理端列表 / 统计出口）；
- 本科 + 专科 == total，不再出现 `count_zhuanke: 0` 的假计数；
- 院校 `id` 统一为 code（与身份视图一致）；
- 推荐池（pool_only）排除虚拟集团与军校，避免同名重复。
"""

import os
import sys

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import main
from services import university_pool as UP
from services import university_stats as US
from tests.helpers import ready_headers

c = TestClient(main.app)


def test_public_total_matches_stats():
    payload = c.get("/api/universities", params={"limit": 1}).json()
    assert payload["total_matched"] == US.summary()["total"] == 2893


def test_admin_total_matches_public():
    payload = c.get(
        "/api/admin/universities",
        params={"page_size": 1},
        headers=ready_headers(c),
    ).json()
    assert payload["total_matched"] == US.summary()["total"]
    assert payload["total"] == payload["total_matched"]


def test_counts_add_up_on_both_endpoints():
    public = c.get("/api/universities", params={"limit": 1}).json()
    admin = c.get(
        "/api/admin/universities", params={"page_size": 1}, headers=ready_headers(c)
    ).json()
    for payload in (public, admin):
        assert payload["count_benke"] + payload["count_zhuanke"] == payload["total_matched"]
        assert payload["count_benke"] == 1333
        assert payload["count_zhuanke"] == 1560
        assert payload["count_985"] == 39
        assert payload["count_211"] == 115


def test_public_item_id_is_code():
    payload = c.get("/api/universities", params={"q": "清华大学", "limit": 5}).json()
    row = payload["universities"][0]
    assert row["name"] == "清华大学"
    assert row["id"] == row["code"]
    assert isinstance(row["id"], str)


def test_public_filters_still_work():
    prov = c.get("/api/universities", params={"province": "河南", "limit": 1}).json()
    assert prov["total_matched"] == 174

    benke = c.get("/api/universities", params={"level": "本科", "limit": 1}).json()
    assert benke["total_matched"] == 1333

    elite = c.get("/api/universities", params={"tier": "985", "limit": 1}).json()
    assert elite["total_matched"] == 39

    # 档次筛选必须与 count_211 同规则（排除聚合条目），否则筛选数与计数对不上
    two11 = c.get("/api/universities", params={"tier": "211", "limit": 1}).json()
    assert two11["total_matched"] == 115 == two11["count_211"]


def test_pool_only_excludes_virtual_group_and_military():
    pool = UP.query(pool_only=True, limit=None)
    names = {row["name"] for row in pool["universities"]}
    assert "中国地质大学" not in names
    assert "中国石油大学" not in names
    assert "国防科技大学" not in names
    assert "中国地质大学（北京）" in names
    # 池 = 教育部名单规模：2893 − 22 军校 − 2 聚合条目 − 1 合并别名
    assert pool["total_matched"] == 2868 == US.summary()["national_count"]


def test_admin_military_view_matches_pool_counts():
    payload = c.get(
        "/api/admin/universities",
        params={"identity": "military", "page_size": 1},
        headers=ready_headers(c),
    ).json()
    assert payload["total_matched"] == 22
    assert payload["count_benke"] == 22
    assert payload["count_zhuanke"] == 0


def test_admin_police_view_uses_same_filter():
    payload = c.get(
        "/api/admin/universities",
        params={"identity": "police", "page_size": 1},
        headers=ready_headers(c),
    ).json()
    assert payload["total_matched"] == UP.query(identity="police", page_size=1)["total_matched"]
