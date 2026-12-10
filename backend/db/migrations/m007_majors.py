"""步骤 007：majors 口径列（G3b）+ 内容治理列。

原 migrate() 第 250-311 行两个 majors 块合并为同域一步：
- G3b：code/codes/mapping_type/needs_verification + 失效 content/major_catalog 签名
- 内容治理：source_year/source_note/view_source/evidence_grade/source_url/reviewed_at/expires_at
  + 失效 content 签名
幂等守卫：列已存在则跳过；seed 失效解耦到 RESEED_HINTS，由编排层统一处理。
"""

from __future__ import annotations

from sqlalchemy import inspect, text

from ._common import column_names, table_exists

VERSION = "007"
NAME = "majors 口径与内容治理列"
G3B_RESEED = ["content", "major_catalog"]
GOV_RESEED = ["content"]


def apply(engine, actions: list[str], reseed: list[str]) -> None:
    insp = inspect(engine)
    if not table_exists(insp, "majors"):
        return
    cols = column_names(insp, "majors")

    g3b = ("code", "codes", "mapping_type", "needs_verification")
    for col, ddl, label in (
        (
            "code",
            "ALTER TABLE majors ADD COLUMN code VARCHAR(16) DEFAULT ''",
            "code（G3b 专业口径）",
        ),
        # TEXT 不能带 DEFAULT（MySQL error 1101），加完列再回填
        ("codes", "ALTER TABLE majors ADD COLUMN codes TEXT", "codes（G3b 专业口径）"),
        (
            "mapping_type",
            "ALTER TABLE majors ADD COLUMN mapping_type VARCHAR(16) DEFAULT 'unmapped'",
            "mapping_type（G3b 专业口径）",
        ),
        (
            "needs_verification",
            "ALTER TABLE majors ADD COLUMN needs_verification BOOLEAN DEFAULT 0",
            "needs_verification（G3b 专业口径）",
        ),
    ):
        if col not in cols:
            with engine.begin() as conn:
                conn.execute(text(ddl))
                if col == "codes":
                    conn.execute(text("UPDATE majors SET codes = '[]' WHERE codes IS NULL"))
            actions.append(f"majors 增加 {label} 列")
    if any(c not in cols for c in g3b):
        reseed.extend(G3B_RESEED)

    gov = (
        "source_year",
        "source_note",
        "view_source",
        "evidence_grade",
        "source_url",
        "reviewed_at",
        "expires_at",
    )
    for col, ddl in (
        ("source_year", "ALTER TABLE majors ADD COLUMN source_year INTEGER DEFAULT 0"),
        ("source_note", "ALTER TABLE majors ADD COLUMN source_note TEXT"),
        ("view_source", "ALTER TABLE majors ADD COLUMN view_source VARCHAR(255) DEFAULT ''"),
        ("evidence_grade", "ALTER TABLE majors ADD COLUMN evidence_grade VARCHAR(8) DEFAULT ''"),
        ("source_url", "ALTER TABLE majors ADD COLUMN source_url VARCHAR(255) DEFAULT ''"),
        ("reviewed_at", "ALTER TABLE majors ADD COLUMN reviewed_at VARCHAR(32) DEFAULT ''"),
        ("expires_at", "ALTER TABLE majors ADD COLUMN expires_at VARCHAR(32) DEFAULT ''"),
    ):
        if col not in cols:
            with engine.begin() as conn:
                conn.execute(text(ddl))
                if col == "source_note":
                    conn.execute(
                        text("UPDATE majors SET source_note = '' WHERE source_note IS NULL")
                    )
            actions.append(f"majors 增加 {col} 列（内容治理）")
    if any(c not in cols for c in gov):
        reseed.extend(GOV_RESEED)
