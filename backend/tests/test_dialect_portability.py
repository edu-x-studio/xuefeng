"""跨方言可移植性门禁。

背景（2026-12-09）：管理端把数据库从 SQLite 切到 PostgreSQL 时「页面提示成功，
但新库一行数据都没有」。根因有两条，都是 SQLite 的宽松掩盖出来的：

1. ``ensure_seeded()`` 吞掉播种异常返回 ``{"error": ...}``，``apply_config``
   却只把「抛异常」当失败，于是照样判 ``ok=True`` 并落盘配置——服务被钉在空库上。
2. SQLite 不校验 ``VARCHAR(n)`` 长度，PG 会直接抛 ``StringDataRightTruncation``。
   ``data_source="third_party_transcribed"``（23 字符）写进 ``String(16)``、
   ``source_tier="official_transcribed"``（20 字符）写进 ``String(16)``，
   在 SQLite 上跑了一整年都没人发现。

本文件的三道锁：
- **失败必须失败**：播种返回 error 时 apply 必须回滚、不落盘；
- **值宽必须装得下**：全量播种后逐个 ``String(N)`` 列审计实际最大长度；
- **驱动必须随镜像发**：否则部署态根本无从切换（容器里没法 pip install）。
"""

from __future__ import annotations

import os
import shutil
import tempfile

import pytest
from sqlalchemy import String, create_engine, inspect, text

import db.seed as seed_mod
from db import models  # noqa: F401  注册模型
from db.database import get_database_url_override, reset_engine, set_database_url
from services import db_config as DBC
from tests.helpers import ready_headers  # noqa: F401

TMP_ROOT = os.path.join(os.path.dirname(__file__), ".bk_tmp")


def _mk_tmp_dir(tag: str) -> str:
    os.makedirs(TMP_ROOT, exist_ok=True)
    return tempfile.mkdtemp(prefix=f"dialect_{tag}_", dir=TMP_ROOT)


class _Restore:
    """用例结束后还原生效连接串与落盘配置路径。"""

    def __init__(self, config_path: str):
        self.config_path = config_path
        self.prev_override = get_database_url_override()
        self.prev_cfg = DBC.CONFIG_PATH

    def __enter__(self):
        DBC.CONFIG_PATH = self.config_path
        return self

    def __exit__(self, *exc):
        set_database_url(self.prev_override)
        reset_engine()
        DBC.CONFIG_PATH = self.prev_cfg
        shutil.rmtree(os.path.dirname(self.config_path), ignore_errors=True)
        return False


# ---------------------------------------------------------------- 锁 1：失败必须失败


def test_apply_reports_seed_error_as_failure(monkeypatch):
    """播种返回 error 时：必须判失败、回滚连接、且不落盘配置。

    这正是 PG 上的真实形态——SQLite 全量播种成功，PG 因列宽溢出在
    civil_service_stats 处抛错，错误被 ensure_seeded 吞成 {"error": ...}。
    """
    tmp = _mk_tmp_dir("seedfail")
    config_path = os.path.join(tmp, "db_config.json")
    target = os.path.join(tmp, "seedfail.db")
    with _Restore(config_path):
        before = get_database_url_override()
        monkeypatch.setattr(
            seed_mod,
            "ensure_seeded",
            lambda *a, **kw: {"error": "DataError: value too long for type character varying(16)"},
        )
        r = DBC.apply_config({"dialect": "sqlite", "path": target}, seed=True)
        assert r["ok"] is False, r
        assert r["stage"] == "seed", r
        assert "varying(16)" in r["error"]
        assert get_database_url_override() == before  # 已回滚，没把服务钉在坏库上
        assert not os.path.exists(config_path)  # 失败不落盘，重启不会回到空库


def test_apply_reports_empty_database_as_failure(monkeypatch):
    """播种「没报错但一行没落」同样是失败：空库上线比报错更难查。"""
    tmp = _mk_tmp_dir("empty")
    config_path = os.path.join(tmp, "db_config.json")
    target = os.path.join(tmp, "empty.db")
    with _Restore(config_path):
        before = get_database_url_override()
        monkeypatch.setattr(seed_mod, "ensure_seeded", lambda *a, **kw: {"duration_ms": 1})
        r = DBC.apply_config({"dialect": "sqlite", "path": target}, seed=True)
        assert r["ok"] is False, r
        assert r["stage"] == "seed", r
        assert get_database_url_override() == before
        assert not os.path.exists(config_path)


def test_apply_refuses_when_env_locks_database(monkeypatch):
    """环境变量指定了数据库时，页面上的切换不可能生效——必须明说，不能假成功。"""
    monkeypatch.setenv("XUEFENG_DATABASE_URL", "postgresql+psycopg://u:p@h:5432/d")
    tmp = _mk_tmp_dir("envlock")
    config_path = os.path.join(tmp, "db_config.json")
    with _Restore(config_path):
        r = DBC.apply_config(
            {"dialect": "sqlite", "path": os.path.join(tmp, "envlock.db")}, seed=False
        )
        assert r["ok"] is False, r
        assert r["stage"] == "env_locked", r
        assert "XUEFENG_DATABASE_URL" in (r.get("hint") or "") + (r.get("error") or "")


# ---------------------------------------------------------------- 锁 2：值宽必须装得下


def _string_widths() -> dict[str, dict[str, int]]:
    """从 ORM 元数据取每个表的 String(N) 列（只取有长度上限的）。"""
    out: dict[str, dict[str, int]] = {}
    for table in models.Base.metadata.sorted_tables:
        cols = {}
        for col in table.columns:
            if isinstance(col.type, String) and getattr(col.type, "length", None):
                cols[col.name] = int(col.type.length)
        if cols:
            out[table.name] = cols
    return out


@pytest.fixture(scope="module")
def fully_seeded_db():
    """在独立临时库上跑一次全量播种，供宽度审计复用（约 50s，只跑一次）。"""
    tmp = _mk_tmp_dir("width")
    path = os.path.join(tmp, "seeded.db")
    prev = get_database_url_override()
    set_database_url(f"sqlite:///{path}")
    reset_engine()
    try:
        from db.database import init_db

        boot = init_db(seed=True)
        assert "error" not in boot, boot
        yield path
    finally:
        set_database_url(prev)
        reset_engine()
        shutil.rmtree(tmp, ignore_errors=True)


def test_seeded_values_fit_declared_string_width(fully_seeded_db):
    """每个 String(N) 列的实际最长值必须 <= N。

    SQLite 不校验长度，PG/MySQL 校验；不锁这条，任何新数据源标签只要超过列宽，
    就会在切换数据库或迁移到 PG 时才炸，而且是「整批播种回滚 + 空库」。
    """
    widths = _string_widths()
    con = create_engine(f"sqlite:///{fully_seeded_db}")
    overflow: list[str] = []
    with con.connect() as conn:
        for table, cols in sorted(widths.items()):
            existing = {c["name"] for c in inspect(con).get_columns(table)}
            for col, limit in cols.items():
                if col not in existing:
                    continue
                longest, sample = conn.execute(
                    text(
                        f'SELECT MAX(LENGTH("{col}")), '
                        f'(SELECT "{col}" FROM "{table}" '
                        f'ORDER BY LENGTH("{col}") DESC LIMIT 1) FROM "{table}"'
                    )
                ).fetchone()
                if longest and int(longest) > limit:
                    overflow.append(f"{table}.{col}: {longest} > {limit}，样例 {sample!r}")
    con.dispose()
    assert not overflow, "以下列在 PostgreSQL 上会直接报 StringDataRightTruncation：\n" + "\n".join(
        overflow
    )


def test_seed_pipeline_covers_school_lines(fully_seeded_db):
    """新库/切库必须把校线一起落库（14019 行）。

    历史上 ``school_lines`` 不在 ``TARGETS`` 里，切库后「院校有、校线全空」，
    页面表现为查不到任何投档线，而接口仍然 200——比报错更难发现。
    """
    from db.seeds._common import TARGETS
    from services import school_lines as SL

    assert "school_lines" in TARGETS, "播种目标缺少 school_lines：切库后校线会全空"
    expected = len(SL.read_seed().get("rows") or [])
    con = create_engine(f"sqlite:///{fully_seeded_db}")
    with con.connect() as conn:
        got = conn.execute(text("SELECT COUNT(*) FROM school_lines")).scalar()
    con.dispose()
    assert got == expected and got > 0, f"校线落库不全：{got} != {expected}"


# ---------------------------------------------------------------- 锁 3：驱动必须随镜像发


def _declared_lines(name: str) -> list[str]:
    """只读 requirements.txt 的真依赖行（注释与空行剔除）。"""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(here, name)
    if not os.path.exists(path):
        return []
    lines: list[str] = []
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.split("#", 1)[0].strip()
            if line:
                lines.append(line.lower())
    return lines


def test_postgres_driver_is_a_runtime_dependency():
    """管理端把 PG 列为推荐生产库，镜像就必须自带驱动——容器里没有 pip install 的机会。

    只认 requirements.txt 里的真依赖行：注释里写「pip install psycopg」不算
    （历史版本正是只写在注释里，于是镜像根本没有驱动，页面还让用户去容器里装）。
    也不能靠 requirements.lock 兜底——锁文件里有 pin，不代表清单声明了它。
    """
    declared = _declared_lines("requirements.txt")
    assert any(line.startswith("psycopg") for line in declared), (
        "requirements.txt 缺少 psycopg 依赖行：部署态无法切换到 PostgreSQL"
    )


def test_locked_postgres_driver_matches_declared_range():
    """锁文件必须给 psycopg 精确 pin，否则镜像里装的版本会漂移。"""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    locked = [
        line.split("==", 1)[1].strip()
        for line in _declared_lines("requirements.lock")
        if line.startswith("psycopg==")
    ]
    assert locked, "requirements.lock 缺少 psycopg 的精确版本"
    assert locked[0].split(".post", 1)[0][0].isdigit()
