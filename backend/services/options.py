"""S13：静态资源目录（省份/层次/批次/科类/年份）。

为什么要有这一层：省份此前在 `school_lines`、`acquisition`、`data_lineage` 各存
一份手写列表，值虽然一致，但加省/改名时要改三处，而且没有任何门禁拦得住漂移。
现在只在这里定义一次，其余模块引用；`test_s13_options.py` 用 AST 扫描锁死这一点。

年份要分两个概念（施工图 P1）：

- ``data_years``：库里真实存在的数据版本年（来自版本表）；
- ``ingest_years``：允许接入的年份区间（客户端同步参数校验用）。

二者混成一个常量，就会出现「界面能选 2030，但库里没有 2030 版本」的假选项。
"""

from __future__ import annotations

from typing import Any

# 31 个省级行政区（不含港澳台）：顺序即前端选择器展示顺序。
PROVINCES: list[str] = [
    "北京",
    "天津",
    "河北",
    "山西",
    "内蒙古",
    "辽宁",
    "吉林",
    "黑龙江",
    "上海",
    "江苏",
    "浙江",
    "安徽",
    "福建",
    "江西",
    "山东",
    "河南",
    "湖北",
    "湖南",
    "广东",
    "广西",
    "海南",
    "重庆",
    "四川",
    "贵州",
    "云南",
    "西藏",
    "陕西",
    "甘肃",
    "青海",
    "宁夏",
    "新疆",
]

LEVELS: tuple[str, ...] = ("本科", "专科")
INGEST_YEARS: tuple[int, int] = (2015, 2030)

# 校线同键跨批次的保留顺序：越靠前越优先（提前批/一批优先，空批次最后）。
BATCH_PRIORITY: tuple[str, ...] = (
    "本科提前批",
    "本科一批",
    "特殊类型招生控制线",
    "本科批",
    "普通类一段线",
    "本科二批",
    "普通类二段线",
    "专科批",
)
# 冲突键超过该数量时整份拒绝导入，要求人工确认后再落库。
SCHOOL_LINE_CONFLICT_LIMIT = 50


def batch_priority(batch: str) -> int:
    """批次优先级：越小越优先；未登记批次与空值排最后。"""
    value = str(batch or "").strip()
    if not value:
        return len(BATCH_PRIORITY) + 1
    try:
        return BATCH_PRIORITY.index(value)
    except ValueError:
        return len(BATCH_PRIORITY)


# 运行期省份从 provinces 表读（S13-D：行政区划入库），PROVINCES 只是建库种子初值。
# 延迟 import 避开 db.models ↔ services 的循环依赖；无库/空库时回落到常量，
# 保证 import 无副作用、健康检查未就绪时前端仍拿得到完整下拉。
_PROVINCE_CACHE: list[str] | None = None


def invalidate_cache() -> None:
    global _PROVINCE_CACHE
    _PROVINCE_CACHE = None


def provinces() -> list[str]:
    global _PROVINCE_CACHE
    if _PROVINCE_CACHE is not None:
        return list(_PROVINCE_CACHE)
    try:
        from sqlalchemy import inspect, select

        from db.database import _engine, session_scope
        from db.models import Province

        engine = _engine
        if engine is not None and "provinces" in inspect(engine).get_table_names():
            with session_scope() as s:
                rows = s.scalars(
                    select(Province.name).where(Province.active.is_(True)).order_by(Province.sort)
                ).all()
            if rows:
                _PROVINCE_CACHE = list(rows)
                return list(_PROVINCE_CACHE)
    except Exception:
        pass
    return list(PROVINCES)


def levels() -> list[str]:
    return list(LEVELS)


def subjects() -> list[str]:
    """内容口径科类标签（含未改革省份的「综合/未改革」）。"""
    from services import subject_registry as SR

    return [*SR.CANONICAL[:2], "综合/未改革"]


def batches() -> list[str]:
    """官方批次类型（来自 batch_taxonomy 权威文档，不再另抄一份）。"""
    from services import batch_taxonomy as BT

    doc = BT._load() or {}
    return list((doc.get("official_batch_types") or {}).keys())


def years() -> dict[str, Any]:
    """数据版本年与允许接入区间分开给，避免把两者当成同一个常量。"""
    try:
        from services import data_versions as DV

        data_years = sorted({int(v["year"]) for v in DV.list_versions()})
    except Exception:  # noqa: BLE001 - 版本表不可用时不阻断目录
        data_years = []
    start, stop = INGEST_YEARS
    return {
        "data_years": data_years,
        "ingest_years": list(range(start, stop + 1)),
    }


def catalog() -> dict[str, Any]:
    """一次返回全部静态选项，供前端与管理端下拉统一取数。"""
    return {
        "provinces": provinces(),
        "levels": levels(),
        "subjects": subjects(),
        "batches": batches(),
        "years": years(),
        "source": "options",
    }
