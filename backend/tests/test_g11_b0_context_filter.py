"""G11-B0-1 门禁：业务上下文筛选必须进入后端查询（真请求，非源码断言）。

背景：unified_entity_list 只声明 q/page/page_size，前端发的 year/province 等
presetFilters 参数从未传给 ER.load(filters=...)，筛选只到 URL、不进结果集。
本测试用真库真请求断言：给一个不可能命中的年份，total 必须变成 0。
"""

import os

os.environ.setdefault("XUEFENG_DB_PATH", "/tmp/xf_test.db")

from fastapi.testclient import TestClient

from main import app
from tests.g11_helpers import role_headers

client = TestClient(app)


def test_year_filter_must_reach_query():
    headers = role_headers("admin")
    base = client.get(
        "/api/admin/entities/control_line?page=1&page_size=200", headers=headers
    )
    assert base.status_code == 200, base.text
    base_total = base.json()["total"]
    assert base_total > 0, "前置：control_line 必须有数据，否则测试无意义"

    filtered = client.get(
        "/api/admin/entities/control_line?page=1&page_size=200&year=9999",
        headers=headers,
    )
    assert filtered.status_code == 200, filtered.text
    assert filtered.json()["total"] == 0, (
        f"year=9999 应过滤为 0 条，实际仍为 {filtered.json()['total']} 条——"
        "filters 没有透传到 ER.load"
    )


def test_province_filter_must_reach_query():
    headers = role_headers("admin")
    base = client.get(
        "/api/admin/entities/control_line?page=1&page_size=200", headers=headers
    )
    assert base.json()["total"] > 0

    filtered = client.get(
        "/api/admin/entities/control_line?page=1&page_size=200"
        "&province=__NO_SUCH_PROVINCE__",
        headers=headers,
    )
    assert filtered.json()["total"] == 0, (
        "province 不可能值应过滤为 0 条，说明 filters 进入查询"
    )
