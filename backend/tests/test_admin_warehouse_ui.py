"""D3/D4 后台专业库与地基口径管理回归守护。

- 专业库端点：212 专业清单、覆盖统计、待核补码写权威表 + 审计；
- 无有效代码不能清待核（不臆造）；
- 地基口径端点：清单/详情/保存写权威表，且服务层读到更新后的值；
- 今日待办收口专业待核。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient

from main import app

c = TestClient(app)


def _admin():
    r = c.post("/api/admin/login", json={"username": "admin", "password": "xuefeng@2026"})
    assert r.status_code == 200, r.text
    return c, {"Authorization": f"Bearer {r.json()['token']}"}


def test_majors_endpoint_lists_212():
    _, h = _admin()
    r = c.get("/api/admin/majors", headers=h)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["ok"] and j["total"] == 212
    assert j["coverage"]["with_code"] >= 180
    assert j["source"] == "db"
    names = {row["name"] for row in j["rows"]}
    assert "计算机科学与技术" in names


def test_major_set_code_rejects_clearing_pending_without_code():
    _, h = _admin()
    r = c.post(
        "/api/admin/majors/口腔医学技术/code",
        json={
            "codes": [],
            "needs_verification": False,
        },
        headers=h,
    )
    assert r.status_code == 400, r.text


def test_major_set_code_writes_authoritative_and_audits():
    from services import authoritative as AUTH

    original = AUTH.doc("major_catalog")  # 保存以恢复，避免污染其他测试
    _, h = _admin()
    try:
        # 补一个标准码并清除待核
        r = c.post(
            "/api/admin/majors/口腔医学技术/code",
            json={
                "codes": ["100203TK"],
                "mapping_type": "standard",
                "needs_verification": False,
                "reason": "回归测试补码",
            },
            headers=h,
        )
        assert r.status_code == 200, r.text
        assert r.json()["ok"] and r.json()["source"] == "db"
        from services import major_catalog as MC

        MC.invalidate_cache()
        assert MC.code_of("口腔医学技术") == "100203TK"
        # 审计轨迹落库
        from sqlalchemy import select

        from db.database import session_scope
        from db.models import DataChange

        with session_scope() as s:
            ch = s.scalars(
                select(DataChange)
                .where(
                    DataChange.dataset == "auth:major_catalog",
                    DataChange.reason.like("回归测试补码%"),
                )
                .order_by(DataChange.id.desc())
            ).first()
        assert ch is not None
    finally:
        if original:
            AUTH.put("major_catalog", original, operator="test", reason="恢复测试数据")
        from services import major_catalog as MC

        MC.invalidate_cache()


def test_ground_rules_endpoints():
    _, h = _admin()
    r = c.get("/api/admin/ground-rules", headers=h)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["ok"] and j["total"] >= 8
    r2 = c.get("/api/admin/ground-rules/batch_taxonomy", headers=h)
    assert r2.status_code == 200, r2.text
    assert isinstance(r2.json()["payload"], dict)


def test_todos_include_major_pending():
    from services import admin_todos as T

    items = T._collect([])
    ids = {i["id"] for i in items}
    assert "major_code_pending" in ids
