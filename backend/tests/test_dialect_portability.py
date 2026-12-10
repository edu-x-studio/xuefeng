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


# ---------------------------------------------------------------- 锁 2b：MySQL 索引键上限


MYSQL_KEY_LIMIT = 3072  # InnoDB DYNAMIC/COMPRESSED 行格式；utf8mb4 每字符按 4 字节
MYSQL_BYTES_PER_CHAR = 4


def _key_entries(table):
    """表的全部「键」：唯一约束 + 普通索引。"""
    from sqlalchemy import UniqueConstraint

    for con in table.constraints:
        if isinstance(con, UniqueConstraint) and list(con.columns):
            yield con.name or "(uniq)", list(con.columns)
    for ix in table.indexes:
        yield ix.name or "(ix)", list(ix.columns)


def _key_bytes_mysql(columns) -> tuple[int, list[str]]:
    """按 MySQL utf8mb4 估算索引键字节数。"""
    from sqlalchemy import String, Text

    total = 0
    parts: list[str] = []
    for col in columns:
        ty = col.type
        if isinstance(ty, Text):
            # MySQL 不允许 TEXT/BLOB 直接进索引（除非带前缀长度），这里按超限处理
            total += MYSQL_KEY_LIMIT + 1
            parts.append(f"{col.name}=TEXT")
        elif isinstance(ty, String):
            width = int(getattr(ty, "length", 0) or 255)
            total += width * MYSQL_BYTES_PER_CHAR
            parts.append(f"{col.name}={width}")
        else:
            total += 8
            parts.append(f"{col.name}=num")
    return total, parts


def test_mysql_index_keys_fit_innodb_limit():
    """唯一键/索引键必须 <= 3072 字节（utf8mb4），否则 MySQL 建表直接 1071。

    这是 SQLite 与 PG 都不会报的一类：SQLite 没有键长上限，PG 的 btree 上限
    （2704 字节）按字节算、且 512+255 字符的 utf8 组合仍能通过。于是同一个模型
    在两种库上都跑得好好的，**只有切到 MySQL 时才以「Specified key was too long;
    max key length is 3072 bytes」整批建表失败**——而失败又被错误响应吞掉。

    实测事故（2026-12-10）：`source_artifacts` 唯一键
    (year, province 32, category 32, attachment_url 512, file_name 255)
    = 8 + 128 + 128 + 2048 + 1020 = 3332 字节 → 1071。
    """
    over: list[str] = []
    for table in models.Base.metadata.sorted_tables:
        for name, columns in _key_entries(table):
            total, parts = _key_bytes_mysql(columns)
            if total > MYSQL_KEY_LIMIT:
                over.append(
                    f"{table.name}.{name}: {total} > {MYSQL_KEY_LIMIT} 字节（{' + '.join(parts)}）"
                )
    assert not over, (
        "以下键在 MySQL(utf8mb4) 上会以 1071 'Specified key was too long' 建表失败，"
        "切库会整批回滚：\n" + "\n".join(over)
    )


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


@pytest.mark.parametrize(
    ("dialect", "package"),
    [("postgresql", "psycopg"), ("mysql", "pymysql"), ("mariadb", "pymysql")],
)
def test_recommended_dialect_driver_is_a_runtime_dependency(dialect, package):
    """管理端把 PG/MySQL 列为可选生产库，镜像就必须自带驱动。

    容器里没有 ``pip install`` 的机会：缺驱动时页面只能报「本机未安装该数据库
    驱动」，用户看到的就是「数据库切换无法完成」。

    只认 requirements.txt 里的真依赖行：注释里写「pip install psycopg / pymysql」
    不算（历史版本正是只写在注释里，于是镜像根本没有驱动）；也不能靠
    requirements.lock 兜底——锁文件里有 pin，不代表清单声明了它。

    SQL Server 不在其中：pyodbc 还需要系统 ODBC Driver，镜像层面另有依赖，
    故仍走「页面提示安装」这条路径。
    """
    declared = _declared_lines("requirements.txt")
    assert any(line.startswith(package) for line in declared), (
        f"requirements.txt 缺少 {package} 依赖行：部署态无法切换到 {dialect}"
    )


@pytest.mark.parametrize("package", ["psycopg", "pymysql"])
def test_locked_driver_matches_declared_range(package):
    """锁文件必须给驱动精确 pin，否则镜像里装的版本会漂移。"""
    locked = [
        line.split("==", 1)[1].strip()
        for line in _declared_lines("requirements.lock")
        if line.startswith(f"{package}==")
    ]
    assert locked, f"requirements.lock 缺少 {package} 的精确版本"
    assert locked[0].split(".post", 1)[0][0].isdigit()


def test_mysql_driver_is_importable_for_the_admin_ui():
    """UI 宣称支持 MySQL，就得真能 import 到驱动（拼 URL 时要按它选 drivername）。"""
    import importlib.util

    assert importlib.util.find_spec("pymysql") is not None, (
        "pymysql 未安装：管理端选 MySQL 会直接停在 connect 阶段"
    )


# ---------------------------------------------------------------- 锁 2c：老库升级路径


def test_m012_upgrades_old_artifact_table_in_place():
    """老库（旧唯一键、无 dedupe_key）升级：回填幂等键 + 新唯一索引生效 + 幂等。

    老库不能只靠 ``create_all``——它不会给已存在的表补列/补索引。这条用例直接
    造一张「旧形状」表，验证 m012 真的把结构补上，且第二次执行不再重复建。
    """
    from sqlalchemy import inspect as _inspect
    from sqlalchemy import text as _text

    from db.migrations import m012_artifact_dedupe_key as M

    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(
            _text(
                "CREATE TABLE source_artifacts ("
                " id INTEGER PRIMARY KEY AUTOINCREMENT,"
                " year INTEGER NOT NULL, province VARCHAR(32) NOT NULL,"
                " category VARCHAR(32) NOT NULL, source_url VARCHAR(512) DEFAULT '',"
                " attachment_url VARCHAR(512) DEFAULT '', file_name VARCHAR(255) DEFAULT '',"
                " status VARCHAR(16) DEFAULT 'pending_manual')"
            )
        )
        conn.execute(
            _text(
                "CREATE UNIQUE INDEX uq_source_artifact ON source_artifacts"
                " (year, province, category, attachment_url, file_name)"
            )
        )
        for url, name in (("https://a/1.pdf", "1.pdf"), ("", "")):
            conn.execute(
                _text(
                    "INSERT INTO source_artifacts (year, province, category,"
                    " attachment_url, file_name, status)"
                    " VALUES (2025, '浙江', 'rank_table', :u, :n, 'pending_manual')"
                ),
                {"u": url, "n": name},
            )

    actions: list[str] = []
    M.apply(engine, actions, [])

    insp = _inspect(engine)
    assert "dedupe_key" in {c["name"] for c in insp.get_columns("source_artifacts")}
    assert "uq_source_artifact_key" in {i["name"] for i in insp.get_indexes("source_artifacts")}
    with engine.connect() as conn:
        keys = [
            r[0] for r in conn.execute(_text("SELECT dedupe_key FROM source_artifacts ORDER BY id"))
        ]
    assert len(keys) == 2 and all(len(k) == 64 for k in keys), f"回填失败：{keys}"
    assert len(set(keys)) == 2, "不同附件必须得到不同幂等键"
    # SQLite 不支持 DROP CONSTRAINT：必须如实说「保留」，不能谎报删除
    assert any("保留旧唯一键" in a for a in actions), actions

    again: list[str] = []
    M.apply(engine, again, [])
    assert not any("建唯一索引" in a or "新增 dedupe_key" in a for a in again), again


# ---------------------------------------------------------------- 锁 2d：裸 SQL 不得方言专有


_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_DIALECT_ONLY_SQL: tuple[tuple[str, str], ...] = (
    ("ON CONFLICT", "MySQL/MariaDB 不支持 ON CONFLICT（那是 SQLite/PostgreSQL 语法）"),
    ("ON DUPLICATE KEY", "SQLite/PostgreSQL 不支持 ON DUPLICATE KEY"),
    ("RETURNING", "MySQL 不支持 RETURNING"),
    ("ILIKE", "MySQL 不支持 ILIKE（PostgreSQL 专有）"),
    ("AUTOINCREMENT", "MySQL 的自增写法是 AUTO_INCREMENT"),
    ("IF NOT EXISTS", "MySQL 不支持 CREATE TABLE/INDEX IF NOT EXISTS"),
)


def _flatten_str(node) -> str:
    """把 ``"a" + f"b{c}" + "d"`` 这类拼接里的常量片段连起来。

    只取 ``args[0]`` 的 Constant 会漏掉字符串拼接——变异测试里
    ``text("CREATE INDEX IF NOT EXISTS " + name)`` 正是这样绕过门禁的。
    """
    import ast

    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(_flatten_str(v) for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _flatten_str(node.left) + _flatten_str(node.right)
    return ""


def _text_literals() -> list[tuple[str, int, str]]:
    """收集源码里 ``text(...)`` 调用的字符串字面量（含 f-string 的常量片段）。"""
    import ast

    out: list[tuple[str, int, str]] = []
    for path in _source_files():
        with open(path, encoding="utf-8") as f:
            src = f.read()
        if "text(" not in src:
            continue
        tree = ast.parse(src, filename=path)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            name = getattr(fn, "id", None) or getattr(fn, "attr", None)
            if name != "text" or not node.args:
                continue
            joined = _flatten_str(node.args[0])
            if joined:
                out.append((os.path.relpath(path, _ROOT), node.lineno, joined))
    return out


def _source_files():
    for base in ("db", "services", "routers"):
        for dirpath, dirnames, filenames in os.walk(os.path.join(_ROOT, base)):
            dirnames[:] = [d for d in dirnames if d not in {"tests", ".venv", "__pycache__"}]
            for name in filenames:
                if name.endswith(".py"):
                    yield os.path.join(dirpath, name)
    yield os.path.join(_ROOT, "main.py")


def test_bare_sql_has_no_dialect_only_constructs():
    """裸 SQL 里不得出现方言专有构造。

    只跑 SQLite 的开发环境发现不了：``ON CONFLICT ... DO UPDATE``（迁移台账的 upsert）、
    ``CREATE INDEX IF NOT EXISTS``（m009/m010 旧 DDL）在 MySQL 上都是语法错误，
    表现为「切库时建表/迁移整批失败」，而错误又被错误响应吞掉。

    已知例外（本门禁不覆盖）：m001 里 ``sqlite_master`` 与 ``DROP INDEX IF EXISTS``
    位于 ``if dialect == "sqlite"`` 分支内，属受控分支，不是无条件语句。
    """
    bad: list[str] = []
    for path, lineno, sql in _text_literals():
        for token, why in _DIALECT_ONLY_SQL:
            if token in sql.upper():
                bad.append(f"{path}:{lineno} 出现 {token} —— {why}")
        # TEXT/BLOB 在 MySQL 上不能带 DEFAULT（error 1101）
        compact = " ".join(sql.upper().split())
        if "TEXT" in compact and "DEFAULT" in compact:
            fragment = compact[compact.index("TEXT") : compact.index("TEXT") + 80]
            if "DEFAULT" in fragment:
                bad.append(f"{path}:{lineno} TEXT 列带 DEFAULT（MySQL error 1101）：{fragment}")
    assert not bad, "裸 SQL 含方言专有写法，切 MySQL 会整批失败：\n" + "\n".join(bad)


def test_migration_meta_ddl_is_mysql_safe():
    """迁移台账表结构必须由 SQLAlchemy 生成，且 TEXT 列不带默认值。

    MySQL 不允许 ``TEXT/BLOB ... DEFAULT``（error 1101）。这张表**每条迁移都要先建**，
    所以它一旦不合方言，切 MySQL 是「第一步就整批失败」。旧实现手写
    ``name TEXT NOT NULL DEFAULT ''``，正好踩中；现在改由 Table 定义 + 方言生成 DDL。
    """
    from sqlalchemy import Text
    from sqlalchemy.dialects import mysql
    from sqlalchemy.schema import CreateTable

    from db.migrations._common import _META

    for col in _META.columns:
        if isinstance(col.type, Text):
            assert col.server_default is None, (
                f"{col.name} 是 TEXT 却带 server_default：MySQL 会报 1101"
            )
    ddl = str(CreateTable(_META).compile(dialect=mysql.dialect()))
    assert "AUTOINCREMENT" not in ddl.upper()
    assert "TEXT NOT NULL DEFAULT" not in ddl.upper()
