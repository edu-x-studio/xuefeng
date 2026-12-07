"""后台管理对齐最新实现（A0–A3）回归测试。

覆盖：地基聚合、官方资产聚合、PDF 上传端点注册、看板新口径。
只读为主；PDF 端点仅验证鉴权与路由存在（真实解析依赖具体考试院文件，不在此造数据）。
"""

from fastapi.testclient import TestClient

import main
from tests.helpers import ready_headers

c = TestClient(main.app)


def _h():
    return ready_headers(c)


def test_foundation_requires_auth():
    assert c.get("/api/admin/foundation").status_code == 401


def test_foundation_overview():
    r = c.get("/api/admin/foundation", headers=_h())
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["ok"] is True
    assert j["total"] == 9
    assert j["ok_count"] == 9
    keys = {i["key"] for i in j["items"]}
    assert {
        "exam_authorities",
        "unified_universities",
        "special_admission",
        "major_catalog",
        "subject_registry",
        "batch_taxonomy",
        "freshness",
        "data_contract",
        "data_lineage",
    } <= keys
    # 关键数字与真实地基一致（防止看板与数据脱节回潮）
    uni = next(i for i in j["items"] if i["key"] == "unified_universities")["data"]
    assert uni["total"] >= 2868 and uni["elite_985"] == 39
    assert uni["military"] >= 10  # U2：军校地基扩编后至少 10 所
    major = next(i for i in j["items"] if i["key"] == "major_catalog")["data"]
    assert major["total"] == 212


def test_official_assets_overview():
    r = c.get("/api/admin/official-assets", headers=_h())
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["ok"] is True and j["total"] == 4
    by_key = {a["key"]: a for a in j["assets"]}
    assert {"civil_service", "volunteer_limits", "employment", "province_admission_sources"} <= set(
        by_key
    )
    # 四类资产均带可点来源链接
    assert j["with_source"] == 4
    assert by_key["civil_service"]["rows"] == 4
    assert by_key["volunteer_limits"]["rows"] == 30
    assert by_key["employment"]["rows"] == 23


def test_import_pdf_endpoint_requires_auth():
    # 上传端点必须受鉴权保护（未登录返回 401，不是 404/422）
    r = c.post("/api/admin/school-lines/import-pdf")
    assert r.status_code == 401


def test_overview_uses_real_foundation_numbers():
    r = c.get("/api/admin/overview", headers=_h())
    assert r.status_code == 200, r.text
    j = r.json()
    k = j["kpis"]
    assert k["majors"] == 212  # 不再是旧口径 38
    assert k["foundation_ok"] == 9 and k["foundation_total"] == 9
    assert k["official_asset_types"] == 4 and k["official_asset_with_source"] == 4
    check_keys = {ch["key"] for ch in j["checks"]}
    assert {"foundation", "official_assets", "contract"} <= check_keys
