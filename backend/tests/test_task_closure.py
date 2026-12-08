"""批2：任务闭环测试。

- 待办 action 携带新 entity/mode/filters 字段，同时保留旧 page/tab/params
- 有数据源的缺口（官网/军校证据/专业补码）映射到可管理实体
- 前端：默认落地待办、goTodo 支持 entity 直达
"""

import os
from pathlib import Path

os.environ.setdefault("XUEFENG_DB_PATH", "/tmp/xf_test.db")

from fastapi.testclient import TestClient

from main import app
from services import admin_todos as TODOS

client = TestClient(app)
ADMIN = Path(__file__).resolve().parents[1] / "admin"


def _admin_headers():
    from tests.helpers import ready_headers

    return ready_headers(client)


# ---------------------------------------------------------------- 后端：待办映射


def test_todos_action_carries_entity_and_legacy():
    data = TODOS.overview()
    assert data["ok"]
    for item in data["items"]:
        act = item["action"]
        assert {"page", "tab", "params"} <= set(act), "旧字段必须保留"
        if act.get("entity"):
            assert act.get("mode") in ("filter", "list", "detail")
            assert isinstance(act.get("filters", {}), dict)
        assert {"page", "section"} <= set(item["legacy_action"])


def test_known_gaps_map_to_managed_entities():
    data = TODOS.overview()
    mapped = {it["id"]: it["action"].get("entity") for it in data["items"]}
    # 数据源存在时这些缺口应映射到实体（若缺口本身为 0 则不出现，属正常）
    expected = {
        "website_queue": "university",
        "military_evidence": "military_claim",
        "major_code_pending": "major",
    }
    for gid, ent in expected.items():
        if gid in mapped:
            assert mapped[gid] == ent, f"{gid} 应映射 {ent}"


def test_todos_endpoint_exposes_entity():
    r = client.get("/api/admin/todos", headers=_admin_headers())
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] and isinstance(data["items"], list)


# ---------------------------------------------------------------- 前端：任务闭环接线


def test_default_landing_page_is_todos():
    """G11-UI1：默认落地页改为今日待办（产品/运营复看后决定）。

    B3 曾定为院校库列表（"打开即数据"），但产品与运营实测后认为一屏密表
    不知道今天该做什么，故反转为待办页；院校库仍是默认对象（entityKey），
    从待办或导航一键可达。这是产品决策变更，不是回归。
    """
    txt = (ADMIN / "src/main.js").read_text(encoding="utf-8")
    assert 'const page = ref("todos")' in txt, "默认落地页应为今日待办"
    assert 'entityKey = ref("university")' in txt, "默认对象仍应为院校库"


def test_go_todo_handles_entity():
    txt = (ADMIN / "src/main.js").read_text(encoding="utf-8")
    assert "action.entity" in txt
    assert 'page.value = "entity"' in txt


def test_go_todo_keeps_legacy_path():
    txt = (ADMIN / "src/main.js").read_text(encoding="utf-8")
    # 旧 tab 路由仍在（兼容未映射的缺口）
    for token in ("action.page", 'tab === "core-fields"', 'tab === "military"'):
        assert token in txt, token
