"""L0–L4 落库与离线可用性回归守护。

- 全部新表建表 + 播种成功，行数与真源对齐；
- 专业口径 code 落库正确；
- 落库审计端点可用；
- 运行时端点零外网依赖（服务层无网络调用）；
- 屏蔽 socket 后，核心查询仍全部可用（离线可用铁证）。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def test_new_tables_seeded():
    from services import warehouse as WH

    st = WH.status()
    assert st["ok"] is True
    by_key = {u["key"]: u for u in st["units"]}
    # 身份/专业/军校证据/一分一段均已落库且与真源对齐
    assert (
        by_key["university_identities"]["db_count"]
        == by_key["university_identities"]["json_count"]
        > 0
    )
    assert by_key["major_catalog"]["db_count"] == by_key["major_catalog"]["json_count"] == 212
    assert by_key["military_sources"]["db_count"] == 3
    assert by_key["military_claims"]["db_count"] > 0
    assert by_key["foundation_kv"]["db_count"] > 0
    assert by_key["rank_segments"]["db_count"] > 0
    assert by_key["rank_segments"]["status"] == "ok"


def test_major_code_in_db():
    from sqlalchemy import select

    from db.database import session_scope
    from db.models import Major

    with session_scope() as s:
        row = s.scalar(select(Major).where(Major.name == "计算机科学与技术"))
    assert row is not None
    assert row.code == "080901"
    assert row.mapping_type == "standard"


def test_identity_core_fields_in_db():
    from sqlalchemy import select

    from db.database import session_scope
    from db.models import UniversityIdentity

    with session_scope() as s:
        mil = s.scalars(
            select(UniversityIdentity).where(UniversityIdentity.is_military.is_(True))
        ).all()
        police = s.scalars(
            select(UniversityIdentity).where(UniversityIdentity.is_police.is_(True))
        ).all()
    assert len(mil) >= 20
    assert len(police) >= 30
    assert any(u.code == "MIL_NUDT" for u in mil)


def test_warehouse_stats_db_source():
    from services import major_catalog as MC

    st = MC.warehouse_stats()
    assert st["ok"] is True
    assert st["source"] == "db"
    assert st["total"] == 212 and st["with_code"] >= 180


def test_admin_warehouse_endpoint():
    from fastapi.testclient import TestClient

    from main import app

    c = TestClient(app)
    r = c.post("/api/admin/login", json={"username": "admin", "password": "xuefeng@2026"})
    assert r.status_code == 200, r.text
    token = r.json()["token"]
    resp = c.get("/api/admin/warehouse", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200, resp.text
    assert "units" in resp.json() and "summary" in resp.json()


def test_offline_no_runtime_network():
    """服务层与路由层不得有运行时外网调用（采集脚本除外）。"""
    import ast

    root = os.path.join(os.path.dirname(__file__), "..")
    banned = {"requests", "httpx", "aiohttp"}
    offenders = []
    for sub in ("services", "routers"):
        d = os.path.join(root, sub)
        for name in os.listdir(d):
            if not name.endswith(".py"):
                continue
            path = os.path.join(d, name)
            tree = ast.parse(open(path, encoding="utf-8").read(), filename=path)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for a in node.names:
                        if a.name.split(".")[0] in banned:
                            offenders.append(f"{sub}/{name}:{a.name}")
                if (
                    isinstance(node, ast.ImportFrom)
                    and node.module
                    and node.module.split(".")[0] in banned
                ):
                    offenders.append(f"{sub}/{name}:{node.module}")
    assert not offenders, f"运行时出现外网依赖：{offenders}"


def test_offline_core_endpoints_with_network_blocked(monkeypatch):
    """屏蔽对外网络连接后核心查询端点仍可用——断网全功能可用的铁证。

    只拦截 AF_INET/AF_INET6 的 connect，不动 AF_UNIX（asyncio/TestClient 内部需要）。
    """
    import socket

    from fastapi.testclient import TestClient

    from main import app

    class Blocked(Exception):
        pass

    real_connect = socket.socket.connect

    def _guarded(self, address, *args, **kwargs):
        # 外部 TCP 连接一律阻断；本地回环与 Unix socket 放行（TestClient 内部用）
        if self.family in (socket.AF_INET, socket.AF_INET6):
            host = address[0] if isinstance(address, (tuple, list)) else address
            if str(host) not in ("127.0.0.1", "::1", "localhost"):
                raise Blocked(f"network disabled in offline test: {host}")
        return real_connect(self, address, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", _guarded)

    c = TestClient(app)
    for path in (
        "/api/health",
        "/api/majors",
        "/api/universities",
        "/api/military/graph",
        "/api/police/graph",
        "/api/major-groups/universities",
    ):
        resp = c.get(path)
        assert resp.status_code == 200, f"{path} -> {resp.status_code}: {resp.text[:200]}"


def test_new_seed_targets_registered():
    """L2/L3：新增 6 个落库目标已在后台同步目录注册且可触发。"""
    from services import data_sync as DS

    cat = DS.targets_catalog()
    for key in (
        "identity",
        "major_catalog",
        "military",
        "military_scores",
        "foundation_kv",
        "rank_segments",
    ):
        assert key in cat["seed_targets"], f"{key} 未注册为 seed 目标"
        assert key in cat["targets"], f"{key} 未进入同步目录"


def test_force_reseed_is_idempotent():
    """强制重灌幂等：第二次全部 skipped，不产生重复行（覆盖 null 字段归一 bug）。"""
    from services import data_sync as DS

    r = DS.run(["identity", "major_catalog"], force=True, operator="test")
    assert r.get("ok") is True, r
    for key in ("identity", "major_catalog"):
        res = r["results"][key]
        assert res.get("ok") is True, res
        assert res["totals"]["inserted"] == 0, f"{key} 重灌产生了重复插入"
