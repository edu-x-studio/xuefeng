"""G3e 地基：时效基线（统一时间语义与标签）。

过去时间字段散乱：fetched_at（rank_tables）/ imported_at（acquisition）/
source_year（content/employment/civil）/ reviewed_at/expires_at（MAJORS），
且 DATA_DATE 语义是"仓库版本日"而非"数据实际时效"——全端无法统一表达"这数据哪天的、是否沿用"。

本模块定义统一四件套（对所有事实层数据）：
- observed_at：数据实际观测/发布日（源站数据所属时间）；
- ingested_at：入库/转录日；
- source_year：数据所属年份；
- carried：是否沿用往年值（官方线常见）。

并提供全端一致的展示：
- freshness_label()：如"2024 官方数据 / 2026 沿用"；
- is_stale()：超过采集窗口（每年 6 月–8 月）未更新则告警；
- normalize()：把任意来源的时间字段归一到四件套。
"""
from __future__ import annotations

from datetime import datetime, timezone

# 采集窗口：每年 6 月 1 日 – 8 月 31 日（高考数据发布季）
ACQUISITION_WINDOW = (6, 8)
STALE_MONTHS = 14  # 距 observed_at 超过 14 个月视为过期


def _year_of(value) -> int:
    s = str(value or "")
    for part in (s[:4],):
        if part.isdigit() and 2000 <= int(part) <= 2100:
            return int(part)
    return 0


def normalize(source_year=0, observed_at="", ingested_at="", carried=False, **kwargs) -> dict:
    """把任意来源的时间字段归一到四件套。

    兼容别名：fetched_at / imported_at → ingested_at；year → source_year（若无显式）。
    """
    obs = str(observed_at or kwargs.get("observed_at") or "")
    ing = (str(ingested_at or "") or str(kwargs.get("fetched_at") or "")
           or str(kwargs.get("imported_at") or ""))
    yr = int(source_year or 0) or _year_of(obs) or _year_of(ing)
    return {
        "source_year": yr,
        "observed_at": obs,
        "ingested_at": ing,
        "carried": bool(carried),
    }


def freshness_label(source_year=0, carried=False, data_source="", observed_at="", **kwargs) -> str:
    """面向用户的时效标签，全端一致。"""
    yr = int(source_year or 0) or _year_of(observed_at)
    if carried and yr:
        return f"{yr} 年数据（当年未更新，沿用）"
    if yr:
        if data_source == "official":
            return f"{yr} 年官方数据"
        return f"{yr} 年数据"
    return "时效未知"


def is_stale(observed_at: str = "", source_year: int = 0, now: datetime | None = None) -> bool:
    """是否过期：距观测日超过 STALE_MONTHS 个月。无观测日时按 source_year 粗判。"""
    now = now or datetime.now(timezone.utc)
    if observed_at:
        try:
            dt = datetime.fromisoformat(str(observed_at).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            months = (now.year - dt.year) * 12 + (now.month - dt.month)
            return months > STALE_MONTHS
        except Exception:
            pass
    yr = int(source_year or 0)
    if yr:
        return (now.year - yr) * 12 + now.month > STALE_MONTHS
    return False


def in_acquisition_window(now: datetime | None = None) -> bool:
    """当前是否处于年度采集窗口（6–8 月）。"""
    now = now or datetime.now(timezone.utc)
    return ACQUISITION_WINDOW[0] <= now.month <= ACQUISITION_WINDOW[1]


def coverage() -> dict:
    return {
        "ok": True,
        "fields": ["observed_at", "ingested_at", "source_year", "carried"],
        "stale_months": STALE_MONTHS,
        "acquisition_window": list(ACQUISITION_WINDOW),
    }
