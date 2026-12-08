"""G11-B6 门禁：后台备份 + 双人复核（真请求）。

- 备份：创建 → 清单可见 → quick_check 校验通过 → 下载 → 路径穿越被拒。
- 审批：publish 提议 → 自确认 409 → 第二人确认执行；auditor 不能提议。
"""

import os

os.environ.setdefault("XUEFENG_DB_PATH", "/tmp/xf_b6_test.db")

from fastapi.testclient import TestClient

from main import app
from tests.g11_helpers import role_headers

client = TestClient(app)


def test_backup_create_list_verify_download():
    admin = role_headers("admin")
    created = client.post("/api/admin/backups", json={"keep": 3}, headers=admin)
    assert created.status_code == 200, created.text
    body = created.json()
    assert body.get("ok") and body.get("backup"), body
    name = os.path.basename(body["backup"])

    listed = client.get("/api/admin/backups", headers=admin)
    assert listed.status_code == 200, listed.text
    assert any(r["name"] == name for r in listed.json()["rows"])

    verified = client.post("/api/admin/backups/verify", json={"name": name}, headers=admin)
    assert verified.status_code == 200, verified.text
    assert verified.json()["ok"] is True, verified.text

    dl = client.get(f"/api/admin/backups/download?name={name}", headers=admin)
    assert dl.status_code == 200, dl.status_code
    assert len(dl.content) > 0

    # 路径穿越被拒
    bad = client.get("/api/admin/backups/download?name=../../etc/passwd", headers=admin)
    assert bad.status_code in (400, 404), bad.status_code


def test_approval_self_confirm_rejected_second_person_ok():
    a1 = role_headers("admin")  # g11_admin
    # 造第二个管理员，用不同 username
    from sqlalchemy import select

    from db.database import session_scope
    from db.models import AdminUser
    from db.seed import hash_password
    from services import admin_auth as AUTH

    name2 = "g11_approver2"
    with session_scope() as s:
        row = s.scalar(select(AdminUser).where(AdminUser.username == name2))
        if row is None:
            h, salt = hash_password("Approve#2026")
            s.add(
                AdminUser(
                    username=name2,
                    password_hash=h,
                    salt=salt,
                    role="admin",
                    active=True,
                    must_change_password=False,
                )
            )
    with session_scope() as s:
        u = s.scalar(select(AdminUser).where(AdminUser.username == name2))
        stamp = AUTH.password_stamp(u)
    a2 = {"Authorization": f"Bearer {AUTH.create_token(name2, 'admin', pwd=stamp)['token']}"}

    prepared = client.post(
        "/api/admin/approvals/prepare", json={"action": "publish", "year": 2025}, headers=a1
    )
    assert prepared.status_code == 200, prepared.text
    aid = prepared.json()["id"]

    # 提议人自确认被拒
    self_confirm = client.post(f"/api/admin/approvals/{aid}/confirm", headers=a1)
    assert self_confirm.status_code == 409, self_confirm.text

    # 第二人确认（即使业务执行失败，审批也应从 pending 变为终态）
    second = client.post(f"/api/admin/approvals/{aid}/confirm", headers=a2)
    assert second.status_code == 200, second.text
    assert "result" in second.json()

    rows = client.get("/api/admin/approvals", headers=a1).json()["rows"]
    target = next(r for r in rows if r["id"] == aid)
    assert target["status"] in ("done", "rejected")
    assert target["confirmed_by"] == name2


def test_auditor_cannot_prepare_approval():
    auditor = role_headers("auditor")
    resp = client.post(
        "/api/admin/approvals/prepare", json={"action": "publish", "year": 2025}, headers=auditor
    )
    assert resp.status_code == 403, f"auditor 提议应 403，实际 {resp.status_code}"
