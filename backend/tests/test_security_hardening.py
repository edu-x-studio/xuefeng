"""安全收口（G10-B7）。

三条历史缺口，各自有真实后果：
1. **角色取自令牌**：管理员被降权后，旧令牌仍按 admin 放行到过期（默认 12h）——越权窗口。
   现在角色以库为准，令牌只证明"你是谁"。
2. **导出带 ?token=**：URL 会进访问日志与 Referer。能力保留（浏览器直接下载无法带 header），
   但响应加 Referrer-Policy: no-referrer + Cache-Control: no-store。
3. **默认口令**：compose 曾默认 xuefeng@2026。现在 compose 强制显式设置，且启动时告警、
   /api/health 暴露 security.default_password 供监控。
"""

from __future__ import annotations

import pathlib

from fastapi.testclient import TestClient
from sqlalchemy import select

import main
from db.database import session_scope
from db.models import AdminUser
from services import admin_auth as AUTH
from tests.helpers import READY_PWD, READY_USER, ensure_ready_admin

c = TestClient(main.app)


def test_role_comes_from_db_not_token():
    """令牌里的 role 不再生效：库里降权后立即按新角色判定。"""
    ensure_ready_admin()
    with session_scope() as s:
        user = s.scalar(select(AdminUser).where(AdminUser.username == READY_USER))
        assert user is not None
        stamp = AUTH.password_stamp(user)
    # 令牌必须带 pwd 版本戳，否则会被判为"改密前的老令牌"
    token = AUTH.create_token(READY_USER, role="admin", pwd=stamp)
    authenticator = AUTH.require_admin
    admin = authenticator(authorization=f"Bearer {token['token']}")
    assert admin["role"] == "admin"

    with session_scope() as s:
        user = s.scalar(select(AdminUser).where(AdminUser.username == READY_USER))
        assert user is not None
        user.role = "auditor"
    try:
        demoted = authenticator(authorization=f"Bearer {token['token']}")
        assert demoted["role"] == "auditor", "角色仍取自令牌，降权未即时生效"
    finally:
        with session_scope() as s:
            user = s.scalar(select(AdminUser).where(AdminUser.username == READY_USER))
            assert user is not None
            user.role = "admin"


def test_export_download_forbids_referrer_leak():
    ensure_ready_admin()
    token = c.post("/api/admin/login", json={"username": READY_USER, "password": READY_PWD}).json()[
        "token"
    ]
    resp = c.get(f"/api/admin/export/universities.csv?token={token}")
    assert resp.status_code == 200, resp.text[:200]
    assert resp.headers.get("Referrer-Policy") == "no-referrer"
    assert resp.headers.get("Cache-Control") == "no-store"


def test_health_exposes_default_password_flag():
    payload = c.get("/api/health").json()
    assert "security" in payload
    assert isinstance(payload["security"]["default_password"], bool)


def test_compose_refuses_default_password():
    """compose 不得再提供明文默认口令（必须显式设置）。"""
    text = (pathlib.Path(__file__).resolve().parents[2] / "docker-compose.yml").read_text(
        encoding="utf-8"
    )
    import re

    assert "XUEFENG_ADMIN_PASSWORD:?" in text, "compose 未强制显式设置管理员口令"
    assert not re.search(r"XUEFENG_ADMIN_PASSWORD:\s*\$\{[^}]*:-", text), (
        "compose 给管理员口令留了默认值（弱口令风险）"
    )
