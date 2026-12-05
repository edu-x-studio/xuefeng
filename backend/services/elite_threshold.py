"""985/211 入门门槛：用官方投档表真实位次反查（P4，依赖 P3）。

旧口径：985/211 门槛写死在 ``admission_official_2024.json`` / seed 的 11 省值，
是「入门投档最低分 + 当年一分一段反查」的产物，但覆盖省份有限、年份固定。

新口径（本模块）：P3 把省考试院官方投档表落进 ``school_lines`` 后，直接按
``elite_universities`` 的 985/211 标记，从真实投档行里取「入门位次」——即该
层次院校投档位次的**最宽值**（max min_rank，末位考生位次最大者即门槛最低）。

纪律
----
- 只用 ``data_source=official`` 的行（P3 落库的考试院原表），第三方/估算一律不取；
- **样本门槛**：某省某科类某层次的 official 投档行 < ``MIN_SAMPLES`` 时不启用，
  回退旧口径——避免孤证把门槛带偏（如只有 1 所院校时 max 就是它自己）；
- 反查结果标 ``data_source=official``、``line=官方投档表反查``、带 source_year；
- 可回滚：删掉本模块的调用即可回到 seed 门槛。
"""
from __future__ import annotations

from sqlalchemy import select

from db.database import session_scope
from db.models import SchoolLine

# 启用反查的最小 official 投档行样本数（985/211 各自计）
MIN_SAMPLES = 10


def _elite_names() -> tuple[set[str], set[str]]:
    """从 elite_universities 取 985 / 211(非985) 院校名集合。"""
    try:
        from db.database import session_scope as ss
        from db.models import EliteUniversity
        with ss() as s:
            rows = s.execute(select(EliteUniversity)).scalars().all()
        names_985 = {r.name for r in rows if r.is_985}
        names_211 = {r.name for r in rows if r.is_211 and not r.is_985}
        return names_985, names_211
    except Exception:  # noqa: BLE001 - 表缺失/异常时返回空集，回退旧口径
        return set(), set()


def threshold_from_official(province: str, subject: str,
                            year: int | None = None,
                            min_samples: int = MIN_SAMPLES) -> dict | None:
    """返回 ``{"985": {...}, "211": {...}}`` 官方反查门槛，或 None（样本不足/无数据）。

    每项含 ``min_rank``（最宽投档位次=门槛）、``min_score``、``source_year``、
    ``sample``（参与统计的院校数）、``school``（门槛校）。
    """
    names_985, names_211 = _elite_names()
    if not names_985 and not names_211:
        return None
    with session_scope() as s:
        stmt = select(SchoolLine).where(
            SchoolLine.province == province, SchoolLine.subject == subject,
            SchoolLine.data_source == "official")
        if year:
            stmt = stmt.where(SchoolLine.year == year)
        rows = s.execute(stmt).scalars().all()
    if not rows:
        return None

    # 按层次分组：取每个院校的最低投档行（同校多专业组取位次最宽的作入门门槛）
    by_tier: dict[str, dict[str, SchoolLine]] = {"985": {}, "211": {}}
    for r in rows:
        tier = "985" if r.university in names_985 else (
            "211" if r.university in names_211 else None)
        if not tier:
            continue
        cur = by_tier[tier].get(r.university)
        # 位次越大越靠后=门槛越宽，作为该层次的「入门」代表
        if cur is None or int(r.min_rank or 0) > int(cur.min_rank or 0):
            by_tier[tier][r.university] = r

    out: dict[str, dict] = {}
    for tier, group in by_tier.items():
        if len(group) < min_samples:
            continue
        # 层次门槛 = 所有入门院校里位次最宽的那一所（末位考生位次最大）
        gate = max(group.values(), key=lambda r: int(r.min_rank or 0))
        out[tier] = {
            "min_rank": int(gate.min_rank or 0),
            "min_score": int(gate.min_score or 0),
            "source_year": int(gate.year or 0),
            "sample": len(group),
            "school": gate.university,
        }
    return out or None
