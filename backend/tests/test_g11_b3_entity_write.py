"""G11-B3 门禁：声明可写的地基口径实体能真实写回权威源 + 审计 + 缓存失效。

务实范围（以代码事实为准）：
- exam_authority / volunteer 是逐条地基口径（权威 doc），行内字段真实可编辑；
- school_line / rank / major_group / equiv / university 是聚合或占位视图，
  由 import/权威池作业维护，**保持只读**——不给聚合行伪造在线编辑。
"""

import os

os.environ.setdefault("XUEFENG_DB_PATH", "/tmp/xf_test.db")

from fastapi.testclient import TestClient
from sqlalchemy import select

from db.database import session_scope
from db.models import DataChange
from main import app
from services import entity_registry as ER
from services import entity_write as EW
from tests.g11_helpers import role_headers

client = TestClient(app)


def test_exam_authority_write_roundtrip_and_audit():
    headers = role_headers("admin")
    # 用真实省名，避免污染：先取一个已有省
    from services import exam_authorities as EA

    provinces = EA.provinces()
    assert provinces, "前置：考试院来源应有省份"
    province = provinces[0]
    marker = "G11回归考试院"

    resp = client.post(
        f"/api/admin/entities/exam_authority/{province}",
        json={"payload": {"authority": marker}, "reason": "G11-B3 回归"},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json().get("ok") is True, resp.text
    # 读得到：load 返回分页 dict
    page = ER.load("exam_authority", q=province, page_size=200)
    hit = [r for r in page.get("items", []) if r.get("province") == province]
    assert hit and hit[0]["authority"] == marker, f"写后读不到：{hit}"
    # 有审计
    with session_scope() as s:
        changes = s.scalars(
            select(DataChange).where(DataChange.dataset == "auth:exam_authorities")
        ).all()
        assert any(c.operator == "g11_admin" or c.reason == "G11-B3 回归" for c in changes)


def test_volunteer_write_roundtrip_and_cache_invalidate():
    headers = role_headers("admin")
    from services import volunteer_limits as VL

    provinces = list((VL._load() or {}).get("provinces", {}).keys())
    assert provinces, "前置：志愿数应有省份"
    province = provinces[0]

    resp = client.post(
        f"/api/admin/entities/volunteer/{province}",
        json={"payload": {"undergrad": 999}, "reason": "G11-B3 回归"},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json().get("ok") is True, resp.text
    # 读得到（走 service，验证缓存已失效）
    got = VL.get(province)
    assert got and int(got.get("undergrad", 0)) == 999, f"写后读不到：{got}"


def test_aggregate_views_stay_readonly():
    """聚合/占位视图不声明 edit——不给用户伪造在线编辑按钮。"""
    for key in ("school_line", "rank", "major_group", "equiv", "university"):
        assert "edit" not in ER.ENTITIES[key]["actions"], (
            f"{key} 是聚合/占位视图，不应声明可编辑"
        )
        result = EW.dispatch(key, "x", {}, operator="g11", reason="probe", mode="edit")
        assert "不支持在线" in result.get("error", ""), (
            f"{key} 应保持只读（由 import/权威池作业维护），实际：{result}"
        )
