"""步骤 012：source_artifacts 幂等键改用定长哈希（MySQL 3072 字节键长上限）。

背景（2026-12-10）：管理端切到 MySQL 时整批失败。真因是唯一键
``(year, province, category, attachment_url 512, file_name 255)`` 在 utf8mb4 下
约 3332 字节，超过 InnoDB 的 3072 字节上限，``CREATE TABLE`` 直接 1071
``Specified key was too long``。SQLite 无键长上限、PG 的 btree 也放得下，
所以这个缺陷在两种库上跑一年都不暴露，**只会在切 MySQL 那一刻炸**。

改法：唯一键换成 ``(year, province, category, dedupe_key)``，``dedupe_key`` 是
``sha256(attachment_url + file_name)`` 的十六进制（64 字符 = 256 字节），
键长与业务列宽解耦，语义不变（同一附件 + 同一文件名 = 同一行）。

幂等守卫：
- 列已存在则不再 ADD；
- 只回填 ``dedupe_key = ''`` 的行（SQL 无跨方言 sha256，故在 Python 侧算）；
- 唯一索引已存在则不再建；
- 旧唯一键：PG/MySQL 显式 DROP，SQLite 不支持 DROP CONSTRAINT，保留（语义被新键覆盖）。
"""

from __future__ import annotations

from sqlalchemy import inspect, text

from ._common import column_names, table_exists

VERSION = "012"
NAME = "source_artifacts 幂等键（MySQL 键长上限）"
RESEED_HINTS: list[str] = []

TABLE = "source_artifacts"
OLD_KEY = "uq_source_artifact"
NEW_KEY = "uq_source_artifact_key"


def _index_names(insp) -> set[str]:
    names = {i["name"] for i in insp.get_indexes(TABLE) if i.get("name")}
    names |= {c["name"] for c in insp.get_unique_constraints(TABLE) if c.get("name")}
    return names


def _drop_old_key(engine, actions: list[str]) -> None:
    """删旧唯一键，**并按结果复核**。

    踩过的坑：PG 上 ``ALTER TABLE ... DROP CONSTRAINT IF EXISTS`` 对同名
    **索引**是静默 no-op（唯一约束与唯一索引在 PG 里是两种对象），于是日志写
    「已删除」而索引还在——比不删更糟。所以按存在形式选语句，删完重新探测。
    """
    insp = inspect(engine)
    uniq = {c["name"] for c in insp.get_unique_constraints(TABLE) if c.get("name")}
    idx = {i["name"] for i in insp.get_indexes(TABLE) if i.get("name")}
    if OLD_KEY not in uniq and OLD_KEY not in idx:
        return
    dialect = engine.dialect.name
    stmts: list[str] = []
    if dialect in ("mysql", "mariadb"):
        # MySQL 的唯一约束就是索引，DROP INDEX 两种形态都吃得下
        stmts.append(f"ALTER TABLE {TABLE} DROP INDEX {OLD_KEY}")
    elif dialect == "postgresql":
        if OLD_KEY in uniq:
            stmts.append(f"ALTER TABLE {TABLE} DROP CONSTRAINT {OLD_KEY}")
        if OLD_KEY in idx:  # 也可能是裸索引（不是约束）
            stmts.append(f"DROP INDEX IF EXISTS {OLD_KEY}")
    elif dialect == "mssql":
        stmts.append(f"ALTER TABLE {TABLE} DROP CONSTRAINT {OLD_KEY}")
    else:
        actions.append(f"{TABLE} 保留旧唯一键 {OLD_KEY}（{dialect} 不支持 DROP CONSTRAINT）")
        return
    with engine.begin() as conn:
        for sql in stmts:
            conn.execute(text(sql))
    insp = inspect(engine)
    left = {i["name"] for i in insp.get_indexes(TABLE)} | {
        c["name"] for c in insp.get_unique_constraints(TABLE)
    }
    if OLD_KEY in left:
        actions.append(f"{TABLE} 旧唯一键 {OLD_KEY} 仍未删除（{dialect}），需人工处理")
    else:
        actions.append(f"{TABLE} 删除旧唯一键 {OLD_KEY}（3072 字节键长隐患）")


def apply(engine, actions: list[str], reseed: list[str]) -> None:
    insp = inspect(engine)
    if not table_exists(insp, TABLE):
        return

    if "dedupe_key" not in column_names(insp, TABLE):
        with engine.begin() as conn:
            conn.execute(
                text(f"ALTER TABLE {TABLE} ADD COLUMN dedupe_key VARCHAR(64) NOT NULL DEFAULT ''")
            )
        actions.append(f"{TABLE} 新增 dedupe_key（幂等键，替代两列宽字段）")

    # 回填：sha256 在 SQL 里没有跨方言实现，只能逐行算
    from ..models import artifact_dedupe_key

    with engine.begin() as conn:
        rows = conn.execute(
            text(f"SELECT id, attachment_url, file_name FROM {TABLE} WHERE dedupe_key = ''")
        ).all()
        for rid, url, name in rows:
            conn.execute(
                text(f"UPDATE {TABLE} SET dedupe_key = :k WHERE id = :i"),
                {"k": artifact_dedupe_key(url or "", name or ""), "i": rid},
            )
    if rows:
        actions.append(f"{TABLE} 回填 dedupe_key {len(rows)} 行")

    insp = inspect(engine)  # 结构已变，重新取
    if NEW_KEY not in _index_names(insp):
        with engine.begin() as conn:
            conn.execute(
                text(
                    f"CREATE UNIQUE INDEX {NEW_KEY} ON {TABLE} "
                    "(year, province, category, dedupe_key)"
                )
            )
        actions.append(f"{TABLE} 建唯一索引 {NEW_KEY}")

    _drop_old_key(engine, actions)
