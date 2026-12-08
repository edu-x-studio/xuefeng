"""后台管理全量对齐验收（B0–B5）。

覆盖：4 个原裸奔端点的 UI 接线、字段断链修复、军校证据矩阵 v3、
军校录取分结构与纪律、体检/地基审计项。只读断言，不写入真源。
"""

from __future__ import annotations

import json
import pathlib

import pytest
from fastapi.testclient import TestClient

from main import app
from tests.helpers import ready_headers

ROOT = pathlib.Path(__file__).resolve().parents[1]
ADMIN = ROOT / "admin"


def _admin(ready: bool = False):
    c = TestClient(app)
    if ready:
        return c, ready_headers(c)
    t = c.post("/api/admin/login", json={"username": "admin", "password": "xuefeng@2026"}).json()[
        "token"
    ]
    return c, {"Authorization": f"Bearer {t}"}


def _admin_src() -> str:
    """后台全部前端源码拼接（含 main.js 与 pages/*）。

    G11-B7 删掉了 foundation.js / lines.js（无引用的旧文件，内容早已并入
    identity.js / rank-sync.js）。断言「端点在某处被接线」而不是「在某个固定文件里」，
    页面拆分/改名就不会再把这条门禁打成假红；接线本身仍被锁住。
    """
    parts = [(ADMIN / "src/main.js").read_text(encoding="utf-8")]
    parts += [p.read_text(encoding="utf-8") for p in sorted((ADMIN / "src/pages").glob("*.js"))]
    return "\n".join(parts)


# ---------------------------------------------------------------- A 类：裸奔端点已接线


def test_a1_police_endpoint_wired_in_ui():
    """公安核验端点已在后台 UI 有调用（现属院校身份核验页 identity.js）。"""
    js = _admin_src()
    assert "/api/admin/police" in js
    assert "loadPolice" in js


def test_a2_accounts_page_wired():
    accounts_js = ADMIN / "src/pages/accounts.js"
    assert accounts_js.exists()
    js = accounts_js.read_text()
    assert "/api/admin/accounts" in js
    assert "/api/admin/login-attempts" in js
    main = (ADMIN / "src/main.js").read_text()
    assert 'key: "accounts"' in main
    assert "useAccounts" in main


def test_a3_accounts_endpoints_ok():
    c, h = _admin()
    acc = c.get("/api/admin/accounts", headers=h)
    assert acc.status_code == 200 and acc.json()["ok"]
    att = c.get("/api/admin/login-attempts", headers=h)
    assert att.status_code == 200 and "rows" in att.json()


def test_a4_rank_sync_status_wired():
    """一分一段同步状态已接线（现属 rank-sync.js）。"""
    js = _admin_src()
    assert "/api/admin/rank-tables/sync-status" in js
    c, h = _admin()
    r = c.get("/api/admin/rank-tables/sync-status", headers=h)
    assert r.status_code == 200 and r.json()["ok"]


def test_a5_csv_exports_already_wired():
    """两个 CSV 导出本来已对齐（动态拼接），回归锁定。"""
    html = (ADMIN / "index.html").read_text()
    assert "exportCsv('universities')" in html
    assert "exportCsv('baselines')" in html


# ---------------------------------------------------------------- B 类：字段断链


def test_b1_military_website_from_unified_pool():
    c, h = _admin()
    r = c.get(
        "/api/admin/universities", params={"identity": "military", "q": "国防科技"}, headers=h
    ).json()
    row = r["universities"][0]
    assert row["website"] == "https://www.nudt.edu.cn"  # 不再写死空串


def test_b2_core_fields_in_detail_and_filter():
    c, h = _admin()
    police = c.get(
        "/api/admin/universities", params={"identity": "police", "page_size": 3}, headers=h
    ).json()
    assert police["total"] == 36
    assert police["universities"][0]["supervisor_category"] == "公安部"
    military = c.get(
        "/api/admin/universities", params={"supervisor": "军校", "page_size": 3}, headers=h
    ).json()
    assert military["total"] == 22
    normal = c.get("/api/admin/universities", params={"q": "清华"}, headers=h).json()[
        "universities"
    ][0]
    assert "supervisor_category" in normal and "is_police" in normal


# ---------------------------------------------------------------- C 类：军校证据矩阵 v3


def test_c1_registry_is_v3_with_claims():
    d = json.loads((ROOT / "data/military_registry.json").read_text())
    assert d["meta"]["version"] == 3
    assert len(d["sources"]) == 3
    roles = {s["role"] for s in d["sources"]}
    assert roles == {"roster", "policy", "bulletin"}
    for m in d["military"]:
        assert m["claims"] and m["resolution"]
        assert isinstance(m["evidence_complete"], bool)


def test_c2_admin_military_matrix():
    c, h = _admin()
    r = c.get("/api/admin/military", headers=h).json()
    assert r["ok"] and r["version"] == 3
    assert r["summary"]["total"] == 22
    assert len(r["sources"]) == 3
    assert len(r["military"]) == 22
    assert "claims" in r["military"][0] and "evidence" in r["military"][0]


def test_c3_military_evidence_patch_rejects_fake_url():
    """无来源的写入被拒，不污染真源。"""
    c, h = _admin()
    r = c.post("/api/admin/military/MIL_NUDT/evidence", json={"add_link": "not-a-url"}, headers=h)
    assert r.status_code == 400


def test_c4_military_alias_still_normalizes():
    from services import unified_universities as UU

    u = UU.by_name("国防科学技术大学")
    assert u and u["name"] == "国防科技大学"


# ---------------------------------------------------------------- M4c：军校录取分


def test_scores_endpoint_empty_not_fabricated():
    c = TestClient(app)
    r = c.get("/api/military/scores").json()
    assert r["ok"] and "rows" in r and "coverage" in r


def test_scores_reject_missing_source():
    c, h = _admin()
    r = c.post(
        "/api/admin/military/scores",
        json={
            "code": "MIL_NUDT",
            "year": 2026,
            "province": "湖南",
            "max_score": 676,
            "avg_score": 650,
            "min_score": 637,
            "control_line": 481,
            "source_url": "",
        },
        headers=h,
    )
    assert r.status_code == 400


def test_scores_official_display_needs_sha256():
    from services import data_contract as DC

    assert not DC.can_be_official("official_transcribed", source_url="https://x.cn", sha256="")
    assert DC.can_be_official("official_transcribed", source_url="https://x.cn", sha256="abc")


# ---------------------------------------------------------------- D 类：审计闭环


def test_d1_health_has_military_check():
    from services import data_quality as DQ

    h = DQ.health_report()
    mc = h["military_check"]
    assert mc["registry_version"] == 3
    assert mc["total"] == 22
    assert "scores_total" in mc


def test_d2_foundation_exposes_military_evidence():
    from services import foundation as FD

    o = FD.overview()
    g3 = next(i for i in o["items"] if i["key"] == "special_admission")
    me = g3["data"]["military_evidence"]
    assert me["registry_version"] == 3 and me["total"] == 22
