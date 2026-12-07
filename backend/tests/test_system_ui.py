"""批3 前端接线：系统视图（健康+审计+权限裁剪）静态校验。"""

from pathlib import Path

ADMIN = Path(__file__).resolve().parents[1] / "admin"


def test_system_composable_exists():
    p = ADMIN / "src/composables/useSystem.js"
    assert p.exists()
    txt = p.read_text(encoding="utf-8")
    for token in ("/api/admin/health", "/api/admin/audit-actions", "loadAll", "uptime"):
        assert token in txt, token


def test_main_wires_system():
    txt = (ADMIN / "src/main.js").read_text(encoding="utf-8")
    assert "useSystem" in txt
    assert "...sys" in txt
    assert "sys.loadAll()" in txt


def test_index_mounts_system_panels():
    txt = (ADMIN / "index.html").read_text(encoding="utf-8")
    for token in ("uptime(health", "操作审计", "audit && audit.data_changes"):
        assert token in txt, token


def test_permissions_module_wired_to_api():
    router = (ADMIN.parent / "routers/admin.py").read_text(encoding="utf-8")
    assert "_entity_write_dep" in router
    assert "PERM.allows" in router
