"""轻量 schema 迁移（不引入 Alembic，保持零配置）。

历史库的 admission_baselines 唯一键为 (province, subject, tier)，
无法并存多年数据；本模块把该表按新结构重建，并把年份回填到当前生效年份，
已发布的历史数据不会丢失。

迁移是幂等的：结构已是新版本时直接跳过。
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import inspect, text

from .database import Base, get_engine

# 新结构的列顺序（用于 INSERT ... SELECT，避免依赖物理顺序）
BASELINE_COLUMNS = [
    "id",
    "year",
    "source_year",
    "province",
    "subject",
    "tier",
    "min_score",
    "min_rank",
    "data_source",
    "line",
    "school",
    "carried",
    "source_url",
    "updated_at",
]


def _default_year() -> int:
    return datetime.now(UTC).year


def _table_exists(insp, name: str) -> bool:
    return name in insp.get_table_names()


def _baseline_has_year_key(insp) -> bool:
    for con in insp.get_unique_constraints("admission_baselines") or []:
        cols = set(con.get("column_names") or [])
        if cols and "year" in cols:
            return True
    return False


def _column_names(insp, table: str) -> set[str]:
    return {c["name"] for c in insp.get_columns(table)}


def migrate() -> dict:
    """执行必要迁移，返回动作说明（供启动日志/管理端展示）。"""
    engine = get_engine()
    insp = inspect(engine)
    actions: list[str] = []

    if _table_exists(insp, "admission_baselines") and not _baseline_has_year_key(insp):
        # 历史库把「版本年份」和「出处年份」混在同一个 year 列里：
        # 统一取最大年份作为版本年份，原 year 退化为 source_year（官方线常滞后一年）。
        with engine.begin() as conn:
            max_year = conn.execute(text("SELECT MAX(year) FROM admission_baselines")).scalar()
        fallback_year = int(max_year) if max_year else _default_year()
        with engine.begin() as conn:
            conn.execute(
                text("ALTER TABLE admission_baselines RENAME TO admission_baselines_legacy")
            )
            # 旧索引会跟随表改名而保留，必须先清理，否则新结构建同名索引会冲突
            if engine.dialect.name == "sqlite":
                names = [
                    r[0]
                    for r in conn.execute(
                        text(
                            "SELECT name FROM sqlite_master WHERE type='index' "
                            "AND tbl_name='admission_baselines_legacy' AND sql IS NOT NULL"
                        )
                    ).all()
                ]
                for name in names:
                    conn.execute(text(f'DROP INDEX IF EXISTS "{name}"'))
        # 用新结构建表（create_all 只建缺失的表）
        from . import models  # noqa: F401

        Base.metadata.create_all(engine)
        legacy_cols = _column_names(inspect(engine), "admission_baselines_legacy")

        def expr(name: str, fallback: str) -> str:
            return f"COALESCE({name}, {fallback})" if name in legacy_cols else fallback

        cols_sql = ", ".join(BASELINE_COLUMNS)
        # year 统一为版本年份；原 year 退化为 source_year
        year_expr = str(fallback_year)
        source_expr = (
            f"COALESCE(NULLIF(source_year, 0), COALESCE(NULLIF(year, 0), {fallback_year}))"
            if "source_year" in legacy_cols
            else (
                f"COALESCE(NULLIF(year, 0), {fallback_year})"
                if "year" in legacy_cols
                else str(fallback_year)
            )
        )
        select_cols = ", ".join(
            [
                "id",
                year_expr,
                source_expr,
                expr("province", "''"),
                expr("subject", "''"),
                expr("tier", "''"),
                expr("min_score", "0"),
                expr("min_rank", "0"),
                expr("data_source", "'estimated'"),
                expr("line", "''"),
                expr("school", "''"),
                "0",
                expr("source_url", "''"),
                expr("updated_at", "CURRENT_TIMESTAMP"),
            ]
        )
        with engine.begin() as conn:
            conn.execute(
                text(
                    f"INSERT INTO admission_baselines ({cols_sql}) SELECT {select_cols} "
                    "FROM admission_baselines_legacy"
                )
            )
            conn.execute(text("DROP TABLE admission_baselines_legacy"))
            # 让播种重新执行一遍，补齐 carried / source_year 等新字段语义
            conn.execute(text("DELETE FROM settings WHERE key = 'seed_sig:admission'"))
        actions.append(
            f"admission_baselines 已重建为按年份共存结构（版本年份 {fallback_year}，"
            "原年份保留为 source_year）"
        )

    from . import models  # noqa: F401

    Base.metadata.create_all(engine)
    insp = inspect(engine)

    if _table_exists(insp, "admission_baselines"):
        cols = _column_names(insp, "admission_baselines")
        for col, ddl, label in (
            (
                "carried",
                "ALTER TABLE admission_baselines ADD COLUMN carried BOOLEAN DEFAULT 0",
                "carried",
            ),
            (
                "source_year",
                f"ALTER TABLE admission_baselines ADD COLUMN source_year INTEGER DEFAULT {_default_year()}",
                "source_year",
            ),
            (
                "year",
                f"ALTER TABLE admission_baselines ADD COLUMN year INTEGER DEFAULT {_default_year()}",
                "year",
            ),
        ):
            if col not in cols:
                with engine.begin() as conn:
                    conn.execute(text(ddl))
                actions.append(f"admission_baselines 增加 {label} 列")

    # 管理端安全加固（D2）：登录失败计数 / 锁定截止 / 密码变更时间。
    # 老库没有这些列时补上；password_changed_at 为 NULL 的账号按「从未改密」处理。
    if _table_exists(insp, "admin_users"):
        cols = _column_names(insp, "admin_users")
        for col, ddl, label in (
            (
                "failed_attempts",
                "ALTER TABLE admin_users ADD COLUMN failed_attempts INTEGER DEFAULT 0",
                "failed_attempts",
            ),
            (
                "locked_until",
                "ALTER TABLE admin_users ADD COLUMN locked_until DATETIME",
                "locked_until",
            ),
            (
                "password_changed_at",
                "ALTER TABLE admin_users ADD COLUMN password_changed_at DATETIME",
                "password_changed_at",
            ),
        ):
            if col not in cols:
                with engine.begin() as conn:
                    conn.execute(text(ddl))
                actions.append(f"admin_users 增加 {label} 列")

    # 源文件存证队列（数据权威性兑现期）：老库缺列时补齐，create_all 会建缺失的表。
    # 用轻量补丁而非重建——本表不承担历史唯一键冲突风险。
    if _table_exists(insp, "source_artifacts"):
        cols = _column_names(insp, "source_artifacts")
        for col, ddl in (
            (
                "source_url",
                "ALTER TABLE source_artifacts ADD COLUMN source_url VARCHAR(512) DEFAULT ''",
            ),
            (
                "attachment_url",
                "ALTER TABLE source_artifacts ADD COLUMN attachment_url VARCHAR(512) DEFAULT ''",
            ),
            (
                "rel_path",
                "ALTER TABLE source_artifacts ADD COLUMN rel_path VARCHAR(512) DEFAULT ''",
            ),
            (
                "reason_detail",
                "ALTER TABLE source_artifacts ADD COLUMN reason_detail TEXT DEFAULT ''",
            ),
        ):
            if col not in cols:
                with engine.begin() as conn:
                    conn.execute(text(ddl))
                actions.append(f"source_artifacts 增加 {col} 列")

    # G2 地基：院校投档线加统一院校主键 university_code（G1 unified_universities）。
    # 老库缺列时补齐；回填在 service 导入时按需进行，迁移只负责结构。
    if _table_exists(insp, "school_lines"):
        cols = _column_names(insp, "school_lines")
        if "university_code" not in cols:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "ALTER TABLE school_lines ADD COLUMN university_code VARCHAR(32) DEFAULT ''"
                    )
                )
            actions.append("school_lines 增加 university_code 列")

    # U6：就业报告原件 sha256 留档（报告级）。老库缺列时补齐。
    if _table_exists(insp, "employment_reports"):
        cols = _column_names(insp, "employment_reports")
        for col, ddl in (
            ("sha256", "ALTER TABLE employment_reports ADD COLUMN sha256 VARCHAR(64) DEFAULT ''"),
            (
                "archive_path",
                "ALTER TABLE employment_reports ADD COLUMN archive_path VARCHAR(512) DEFAULT ''",
            ),
        ):
            if col not in cols:
                with engine.begin() as conn:
                    conn.execute(text(ddl))
                actions.append(f"employment_reports 增加 {col} 列")

    # L0：专业图谱补 G3b 官方口径列（来自 major_catalog.json）。老库缺列时补齐。
    if _table_exists(insp, "majors"):
        cols = _column_names(insp, "majors")
        for col, ddl in (
            ("code", "ALTER TABLE majors ADD COLUMN code VARCHAR(16) DEFAULT ''"),
            ("codes", "ALTER TABLE majors ADD COLUMN codes TEXT DEFAULT '[]'"),
            (
                "mapping_type",
                "ALTER TABLE majors ADD COLUMN mapping_type VARCHAR(16) DEFAULT 'unmapped'",
            ),
            (
                "needs_verification",
                "ALTER TABLE majors ADD COLUMN needs_verification BOOLEAN DEFAULT 0",
            ),
        ):
            if col not in cols:
                with engine.begin() as conn:
                    conn.execute(text(ddl))
                actions.append(f"majors 增加 {col} 列（G3b 专业口径）")
        # 补列后要求重播种 content + major_catalog，把口径写回库
        if any(c not in cols for c in ("code", "codes", "mapping_type", "needs_verification")):
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "DELETE FROM settings WHERE key IN ('seed_sig:content', 'seed_sig:major_catalog')"
                    )
                )

    # 内容治理列（原 content.json::MAJORS 字段落库）。老库缺列时补齐。
    if _table_exists(insp, "majors"):
        cols = _column_names(insp, "majors")
        for col, ddl in (
            ("source_year", "ALTER TABLE majors ADD COLUMN source_year INTEGER DEFAULT 0"),
            ("source_note", "ALTER TABLE majors ADD COLUMN source_note TEXT DEFAULT ''"),
            ("view_source", "ALTER TABLE majors ADD COLUMN view_source VARCHAR(255) DEFAULT ''"),
            (
                "evidence_grade",
                "ALTER TABLE majors ADD COLUMN evidence_grade VARCHAR(8) DEFAULT ''",
            ),
            ("source_url", "ALTER TABLE majors ADD COLUMN source_url VARCHAR(255) DEFAULT ''"),
            ("reviewed_at", "ALTER TABLE majors ADD COLUMN reviewed_at VARCHAR(32) DEFAULT ''"),
            ("expires_at", "ALTER TABLE majors ADD COLUMN expires_at VARCHAR(32) DEFAULT ''"),
        ):
            if col not in cols:
                with engine.begin() as conn:
                    conn.execute(text(ddl))
                actions.append(f"majors 增加 {col} 列（内容治理）")
        # 补列后要求重播种 content，把治理字段写回库
        if any(
            c not in cols
            for c in (
                "source_year",
                "source_note",
                "view_source",
                "evidence_grade",
                "source_url",
                "reviewed_at",
                "expires_at",
            )
        ):
            with engine.begin() as conn:
                conn.execute(text("DELETE FROM settings WHERE key = 'seed_sig:content'"))

    return {"ok": True, "actions": actions, "migrated": bool(actions)}
