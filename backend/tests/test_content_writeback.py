"""内容对象写回行级表，前端 /api/majors 立即读到新值。

纪律：行级表是唯一权威源；后台写入 majors/resources/questions 表 + data_changes
审计；content.reload_from_db() 从表重载模块级导出，不改 JSON 种子文件。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient

import main
from tests.helpers import ready_headers

c = TestClient(main.app)


def test_content_writeback_via_unified_endpoint():
    h = ready_headers(c)
    target = "计算机科学与技术"

    # 读原值
    before = c.get("/api/majors").json()
    orig = next((m for m in before["majors"] if m["name"] == target), None)
    assert orig is not None
    original_reason = orig.get("reason", "")

    marker = "【B8验收临时标记】"
    try:
        # 改观点正文
        r = c.post(
            f"/api/admin/entities/opinion/{target}",
            json={"payload": {"reason": marker}, "reason": "B8 验收"},
            headers=h,
        )
        assert r.status_code == 200, r.text
        assert r.json().get("ok"), r.text

        # 前端接口立即读到新值
        after = c.get("/api/majors").json()
        changed = next(m for m in after["majors"] if m["name"] == target)
        assert changed["reason"] == marker
    finally:
        # 恢复原值，避免污染共享测试库
        c.post(
            f"/api/admin/entities/opinion/{target}",
            json={"payload": {"reason": original_reason}, "reason": "B8 恢复"},
            headers=h,
        )


def test_unsupported_write_rejected():
    h = ready_headers(c)
    # school_line 是只读对象，在线写应被明确拒绝
    r = c.post(
        "/api/admin/entities/school_line/2025",
        json={"payload": {"x": 1}, "reason": "test"},
        headers=h,
    )
    assert r.status_code == 400
    assert "不支持" in r.json().get("detail", "")
