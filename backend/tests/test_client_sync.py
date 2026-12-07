"""前端按需同步入口（受控）测试：开关 / 白名单 / 限流 / 审计 / 三类引擎复用。"""

import os
import re

import pytest
from fastapi import HTTPException

import services.client_sync as CS


def test_main_import_aliases_unique():
    """守护：main.py 的 `import ... as X` 别名不可重复。

    曾因 client_sync 与 civil_service 都用别名 CS，后者覆盖前者，
    导致考公接口在运行时全挂（typecheck 与单测均无法发现）。
    """
    main_path = os.path.join(os.path.dirname(__file__), "..", "main.py")
    src = open(main_path, encoding="utf-8").read()
    aliases = re.findall(r"^from\s+\S+\s+import\s+\S+\s+as\s+(\w+)", src, re.M)
    dup = {a for a in aliases if aliases.count(a) > 1}
    assert not dup, f"main.py 存在重复 import 别名（会互相覆盖）：{dup}"


class FakeRequest:
    def __init__(self, ip="1.2.3.4", headers=None):
        self.client = type("C", (), {"host": ip})()
        self.headers = headers or {}


@pytest.fixture(autouse=True)
def _clean_state():
    """每个用例重置限流窗口与开关，避免互相污染。"""
    CS._HITS.clear()
    orig = CS.ENABLED
    yield
    CS.ENABLED = orig
    CS._HITS.clear()


def test_catalog_shape():
    cat = CS.catalog()
    assert cat["ok"] is True
    keys = {t["key"] for t in cat["targets"]}
    assert keys == {"rank_table", "school_lines", "admission"}
    assert cat["rate_limit"]["max"] >= 1


def test_disabled_returns_403():
    CS.ENABLED = False
    with pytest.raises(HTTPException) as e:
        CS.run("admission", ip="1.1.1.1")
    assert e.value.status_code == 403
    assert "未开启" in e.value.detail


def test_unknown_target_rejected():
    with pytest.raises(HTTPException) as e:
        CS.run("drop_all", ip="1.1.1.1")
    assert e.value.status_code == 400


def test_rank_table_requires_province():
    with pytest.raises(HTTPException) as e:
        CS.run("rank_table", ip="1.1.1.1")
    assert e.value.status_code == 400
    assert "省份" in e.value.detail


def test_rank_table_unknown_province_rejected():
    with pytest.raises(HTTPException) as e:
        CS.run("rank_table", province="不存在的省", ip="1.1.1.1")
    assert e.value.status_code == 400


def test_rank_table_bad_year_rejected():
    with pytest.raises(HTTPException) as e:
        CS.run("rank_table", province="河南", year=1999, ip="1.1.1.1")
    assert e.value.status_code == 400


def test_rate_limit_per_ip(monkeypatch):
    """超过单 IP 窗口次数应 429（打桩同步引擎，只验证限流闸门）。"""
    monkeypatch.setattr(CS, "_sync_admission", lambda ip: {"ok": True, "message": "ok"})
    monkeypatch.setattr(CS, "_audit", lambda *a, **k: None)
    ip = "9.9.9.9"
    for _ in range(CS.MAX_PER_WINDOW):
        assert CS.run("admission", ip=ip)["ok"] is True
    with pytest.raises(HTTPException) as e:
        CS.run("admission", ip=ip)
    assert e.value.status_code == 429


def test_client_ip_from_xff():
    r = FakeRequest(ip="10.0.0.1", headers={"x-forwarded-for": "203.0.113.5, 10.0.0.1"})
    assert CS._client_ip(r) == "203.0.113.5"
    assert CS._client_ip(FakeRequest(ip="10.0.0.1")) == "10.0.0.1"


def test_school_lines_reuses_seed(monkeypatch):
    """校线同步复用 import_seed（打桩验证调用，不真写库）。"""
    called = {}

    def fake_import_seed(commit, operator):
        called.update(commit=commit, operator=operator)
        return {"ok": True, "inserted": 3, "updated": 1, "unchanged": 0}

    import services.school_lines as SL

    monkeypatch.setattr(SL, "import_seed", fake_import_seed)
    monkeypatch.setattr(CS, "_audit", lambda *a, **k: None)
    rep = CS.run("school_lines", ip="5.5.5.5")
    assert rep["ok"] is True
    assert called["commit"] is True
    assert "5.5.5.5" in called["operator"]


def test_admission_reuses_data_sync(monkeypatch):
    """录取数据复用 data_sync.run（打桩验证调用）。"""
    called = {}

    def fake_run(targets, force, operator):
        called.update(targets=targets, force=force, operator=operator)
        return {
            "ok": True,
            "results": {
                "admission": {
                    "ok": True,
                    "totals": {"total": 10, "inserted": 2, "updated": 8},
                    "message": "录取基线已更新",
                }
            },
        }

    import services.data_sync as DS

    monkeypatch.setattr(DS, "run", fake_run)
    monkeypatch.setattr(CS, "_audit", lambda *a, **k: None)
    rep = CS.run("admission", ip="6.6.6.6")
    assert rep["ok"] is True
    assert called["targets"] == ["admission"]
    assert called["force"] is True
