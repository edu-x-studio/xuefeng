"""步骤 001：admission_baselines 历史唯一键重建（按年共存结构）。

从原 migrate() 第 63-138 行原样抽取，逻辑零改动：
老库唯一键 (province, subject, tier) 无法并存多年，重建为含 year 的新结构，
原 year 退化为 source_year。幂等守卫：目标结构已具备 year 唯一键则跳过。
"""

from __future__ import annotations

from sqlalchemy import inspect, text

from ._common import baseline_has_year_key, create_all, default_year, table_exists

VERSION = "001"
NAME = "admission_baselines 历史唯一键重建（按年共存）"
RESEED_HINTS = ["admission"]  # 重建后需重播种，补齐 carried/source_year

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


def apply(engine, actions: list[str], reseed: list[str]) -> None:
    insp = inspect(engine)
    if not (table_exists(insp, "admission_baselines") and not baseline_has_year_key(insp)):
        return

    with engine.begin() as conn:
        max_year = conn.execute(text("SELECT MAX(year) FROM admission_baselines")).scalar()
    fallback_year = int(max_year) if max_year else default_year()
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE admission_baselines RENAME TO admission_baselines_legacy"))
        # 旧索引随表改名保留，必须先清理，否则新结构建同名索引冲突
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

    create_all(engine)
    legacy_cols = {c["name"] for c in inspect(engine).get_columns("admission_baselines_legacy")}

    def expr(name: str, fallback: str) -> str:
        return f"COALESCE({name}, {fallback})" if name in legacy_cols else fallback

    cols_sql = ", ".join(BASELINE_COLUMNS)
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
        # seed 签名失效解耦到 RESEED_HINTS，由编排层统一处理
    actions.append(
        f"admission_baselines 已重建为按年份共存结构（版本年份 {fallback_year}，"
        "原年份保留为 source_year）"
    )
    reseed.extend(RESEED_HINTS)
