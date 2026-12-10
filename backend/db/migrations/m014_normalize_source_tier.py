"""步骤 014：一分一段来源取值归一（third_party_text → third_party_transcribed）。

背景（B2，2026-12-10）：17649 行（17%）的一分一段写的是 ``third_party_text``，
而契约与其它板块用的是 ``third_party_transcribed``。同一个语义两种拼写，直接后果是
``coverage.source_breakdown`` 把它判成 ``unknown``——前端抽屉把 17% 的数据显示成
「来源未知」。B0 已把分档收敛到 ``data_contract.split_tier``（旧拼写也能正确归类），
本步骤再把**存量数据**改成规范拼写，让库内取值与词表一致，不再依赖别名兜底。

纪律：
- 只改这一个取值，不动其它任何列；
- 幂等：第二次执行命中 0 行；
- 变更留痕：写一条 ``data_changes``（field=data_source，action=migrate），
  让「谁把这批数据的来源标签改了」在审计里看得见，而不是悄悄 UPDATE。
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import inspect, text

from ._common import table_exists

VERSION = "014"
NAME = "一分一段来源取值归一（third_party_text）"
RESEED_HINTS: list[str] = []

OLD = "third_party_text"
NEW = "third_party_transcribed"
TABLE = "rank_segments"


def _log_change(engine, count: int) -> None:
    """在 data_changes 留一条可追溯的迁移记录（尽力而为，失败不影响迁移）。"""
    try:
        insp = inspect(engine)
        if not table_exists(insp, "data_changes"):
            return
        cols = {c["name"] for c in insp.get_columns("data_changes")}
        payload = {
            "year": 0,
            "dataset": "rank_segments",
            "row_id": 0,
            "field": "data_source",
            "action": "migrate",
            "old_value": OLD,
            "new_value": NEW,
            "reason": f"B2 来源取值归一：{count} 行 {OLD} → {NEW}",
            "operator": "migration:014",
            "created_at": datetime.now(UTC).replace(tzinfo=None),
        }
        payload = {k: v for k, v in payload.items() if k in cols}
        keys = ", ".join(payload)
        marks = ", ".join(f":{k}" for k in payload)
        with engine.begin() as conn:
            conn.execute(text(f"INSERT INTO data_changes ({keys}) VALUES ({marks})"), payload)
    except Exception:  # noqa: BLE001 - 审计失败不能让迁移失败
        pass


def apply(engine, actions: list[str], reseed: list[str]) -> None:
    insp = inspect(engine)
    if not table_exists(insp, TABLE):
        return
    with engine.begin() as conn:
        count = conn.execute(
            text(f"SELECT COUNT(*) FROM {TABLE} WHERE data_source = :old"), {"old": OLD}
        ).scalar_one()
    if not count:
        return
    with engine.begin() as conn:
        conn.execute(
            text(f"UPDATE {TABLE} SET data_source = :new WHERE data_source = :old"),
            {"new": NEW, "old": OLD},
        )
    _log_change(engine, int(count))
    actions.append(f"{TABLE}.data_source {OLD} → {NEW}（{count} 行，已记 data_changes）")
