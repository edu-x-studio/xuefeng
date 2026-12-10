"""数据板块注册表（B0 地基）：一个板块的全部治理属性只在这里声明一次。

为什么要有它：在 B0 之前，「一个板块是什么」被拆成至少六份互不认识的清单——
``coverage.DATASETS``（3 个）、``client_sync.TARGETS``（3 个）、
``data_versions`` 的 dataset 白名单（1 个）、``test_freshness`` 的集合（4+2 个）、
管理端导入页（只有校线）、前端常量。任何一处新增板块，其余五处都不会自动跟上，
于是出现「有采集工具、有数据，但没有覆盖/版本/门禁」的板块。

本模块只做声明：**不连库、不做 IO、不 import 服务层**。派生能力（覆盖矩阵、
同步目标、版本白名单、新鲜度门禁、管理端导入页）全部从 :data:`SPECS` 生成，
新增板块时只改这一处，其余门禁会逼着你补齐。

字段语义：
- ``coverage``：``slots`` = 按「省 × 年」网格统计（一分一段/校线/基线）；
  ``rows`` = 只统计行数与来源分布；``none`` = 空表或设计性豁免。
- ``year_field``：年份语义字段。``year`` 是观测年（2025 年录取线），
  ``source_year`` 是口径年（2026 年发布的 2025 报告），两者不可混用。
- ``freshness``：``gated`` 纳入新鲜度门禁（``MAX(source_year) >= 当前年-1``）；
  ``exempt:<原因>`` 设计性豁免，必须写原因，不允许静默跳过。
- ``importers``：允许的写入入口，形如 ``cli:脚本名`` / ``admin:路由``。
  它是「采集工具清单」的唯一真源，也是「管理端该给哪些板块出导入页」的依据。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from db.models import (
    AdmissionBaseline,
    CivilServiceStat,
    EmploymentPath,
    EmploymentReport,
    Major,
    MilitaryScore,
    RankSegment,
    SchoolGraphNode,
    SchoolLine,
    University,
    UniversityIdentity,
    VolunteerLimit,
)

SLOTS = "slots"
ROWS = "rows"
NONE = "none"


@dataclass(frozen=True)
class DatasetSpec:
    key: str
    label: str
    domain: str
    model: Any | None
    namespace: str | None = None
    year_field: str | None = None
    source_field: str | None = None
    coverage: str = ROWS
    versioned: bool = False
    importers: tuple[str, ...] = ()
    sync_key: str = ""
    freshness: str = ""
    year_semantics: str = ""  # 年份字段的业务含义（观测年 / 口径年 / 招录年度）
    note: str = ""


SPECS: tuple[DatasetSpec, ...] = (
    DatasetSpec(
        key="rank_segments",
        label="一分一段表",
        domain="录取",
        model=RankSegment,
        namespace="rank_tables",
        year_field="year",
        source_field="data_source",
        coverage=SLOTS,
        versioned=False,
        year_semantics="考试年度：该年一分一段表对应的夏季高考年份",
        importers=(
            "cli:scrape_rank_tables",
            "cli:import_rank_tables",
            "admin:rank-tables/sync",
            "client:rank_table",
        ),
        sync_key="rank_table",
        note="31 省适配器逐省抓取；官方原表为图片的省用第三方文本转录补齐",
    ),
    DatasetSpec(
        key="school_lines",
        label="院校投档线",
        domain="录取",
        model=SchoolLine,
        year_field="year",
        source_field="data_source",
        coverage=SLOTS,
        versioned=False,
        importers=(
            "cli:import_school_lines",
            "cli:import_official_table",
            "cli:import_province_batch",
            "cli:import_crawler_school_lines",
            "admin:school-lines/import",
            "admin:school-lines/import-official",
            "admin:school-lines/import-official-file",
            "admin:school-lines/import-pdf",
            "client:school_lines",
        ),
        sync_key="school_lines",
        note="唯一键含 group_code 不含 batch；跨批次冲突按 options.BATCH_PRIORITY 保留",
    ),
    DatasetSpec(
        key="admission_baselines",
        label="录取基线（省控线）",
        domain="录取",
        model=AdmissionBaseline,
        namespace="control_lines",
        year_field="year",
        source_field="data_source",
        coverage=SLOTS,
        versioned=True,
        year_semantics="考试年度：省控线所属高考年份（carried=true 表示沿用上一年）",
        importers=(
            "cli:import_control_lines",
            "cli:build_control_lines",
            "cli:ingest_gaokao_advisor",
            "admin:sync",
            "client:admission",
        ),
        sync_key="admission",
        freshness="gated",
        note="年度更新走 data_versions（克隆→校验→发布→回滚），carried 标记沿用行",
    ),
    DatasetSpec(
        key="majors",
        label="专业图谱",
        domain="专业",
        model=Major,
        namespace="major_catalog",
        year_field="source_year",
        source_field="data_source",
        coverage=ROWS,
        importers=("cli:build_major_catalog", "cli:expand_majors", "admin:entities/majors"),
        freshness="gated",
        note="每条要么带教育部官方代码，要么 needs_verification=true，不得两者皆无",
    ),
    DatasetSpec(
        key="employment_paths",
        label="就业路径",
        domain="就业",
        model=EmploymentPath,
        namespace="employment_paths",
        year_field="source_year",
        source_field="data_source",
        coverage=ROWS,
        importers=("cli:build_school_graph", "admin:entities"),
        freshness="gated",
    ),
    DatasetSpec(
        key="employment_reports",
        label="就业质量报告",
        domain="就业",
        model=EmploymentReport,
        namespace="employment_reports",
        year_field="report_year",
        source_field="data_source",
        coverage=ROWS,
        importers=("cli:discover_employment_reports", "cli:archive_employment_reports"),
        note="原件必须落 source_artifacts（sha256），无留档不得标官方",
    ),
    DatasetSpec(
        key="civil_service_stats",
        label="公考招录",
        domain="公考",
        model=CivilServiceStat,
        namespace="civil_service_official",
        year_field="source_year",
        source_field="data_source",
        coverage=ROWS,
        importers=("cli:import_civil_positions", "admin:entities"),
        freshness="gated",
        year_semantics="招录年度：2027 年度国考公告可在 2026 年发布，故 year 可大于 source_year",
        note="year 是招录年度，source_year 是数据口径年",
    ),
    DatasetSpec(
        key="universities",
        label="全国高校名单",
        domain="院校",
        model=University,
        namespace="universities_national",
        year_field=None,
        source_field="source",
        coverage=ROWS,
        importers=("cli:build_universities_national",),
        note="教育部名单静态官方源；2893 与 2868 的差额必须在 identity 层可解释",
    ),
    DatasetSpec(
        key="university_identities",
        label="院校统一身份",
        domain="院校",
        model=UniversityIdentity,
        namespace="unified_universities",
        year_field="source_year",
        source_field="data_source",
        coverage=ROWS,
        importers=("cli:build_unified_universities",),
        freshness="exempt:教育部全国高校名单是静态名单（截至 2024-06-20），不随年度重采",
        note="四套名单归一后的主数据，含军校/公安/聚合条目",
    ),
    DatasetSpec(
        key="school_graph_nodes",
        label="学校图谱",
        domain="院校",
        model=SchoolGraphNode,
        namespace=None,
        year_field=None,
        source_field=None,
        coverage=ROWS,
        importers=("cli:build_school_graph",),
        note="由院校主数据派生，无独立来源档位",
    ),
    DatasetSpec(
        key="military_scores",
        label="军校录取分数",
        domain="军校",
        model=MilitaryScore,
        namespace="military_scores",
        year_field="year",
        source_field=None,
        coverage=ROWS,
        importers=("admin:military/scores",),
        freshness="exempt:军校逐校分数表官方多为图片/PDF，未转录不臆造，按待核处理",
    ),
    DatasetSpec(
        key="volunteer_limits",
        label="志愿数上限",
        domain="政策",
        model=VolunteerLimit,
        namespace="volunteer_limits",
        year_field="year",
        source_field="data_source",
        coverage=ROWS,
        importers=("cli:build_volunteer_limits_official",),
        note="政策事实（每批次可填几个志愿），来源为各省规定汇总（第三方整理）",
    ),
)

SPEC_BY_KEY: dict[str, DatasetSpec] = {s.key: s for s in SPECS}


def spec(key: str) -> DatasetSpec:
    """按 key 取板块声明；未注册即抛错（新增表必须进注册表）。"""
    try:
        return SPEC_BY_KEY[key]
    except KeyError:
        raise KeyError(f"未注册的数据板块：{key}（请在 db/datasets.py 的 SPECS 中声明）") from None


def matrix_keys() -> tuple[str, ...]:
    """参与「省 × 年」覆盖矩阵的板块。"""
    return tuple(s.key for s in SPECS if s.coverage == SLOTS)


def breakdown_keys() -> tuple[str, ...]:
    """有来源字段、可以输出来源占比的板块。"""
    return tuple(s.key for s in SPECS if s.source_field)


def versioned_keys() -> tuple[str, ...]:
    """纳入年度版本管理（克隆/校验/发布/回滚）的板块。"""
    return tuple(s.key for s in SPECS if s.versioned)


def freshness_gated() -> dict[str, str]:
    """纳入新鲜度门禁的板块：key -> 说明。"""
    return {s.key: s.label for s in SPECS if s.freshness == "gated"}


def freshness_exempt() -> dict[str, str]:
    """设计性豁免的板块：key -> 原因（必须非空）。"""
    out: dict[str, str] = {}
    for s in SPECS:
        if s.freshness.startswith("exempt:"):
            out[s.key] = s.freshness.split(":", 1)[1].strip()
    return out


def sync_targets() -> dict[str, str]:
    """前端按需同步白名单：sync_key -> 中文说明（与 client_sync.TARGETS 同源）。"""
    return {s.sync_key: s.label for s in SPECS if s.sync_key}


def admin_importable() -> dict[str, tuple[str, ...]]:
    """管理端应提供导入入口的板块：key -> 路由列表。"""
    out: dict[str, tuple[str, ...]] = {}
    for s in SPECS:
        routes = tuple(i.split(":", 1)[1] for i in s.importers if i.startswith("admin:"))
        if routes:
            out[s.key] = routes
    return out


def cli_tools() -> dict[str, tuple[str, ...]]:
    """每个板块的 CLI 采集入口，供「采集工具清单」对账。"""
    out: dict[str, tuple[str, ...]] = {}
    for s in SPECS:
        tools = tuple(i.split(":", 1)[1] for i in s.importers if i.startswith("cli:"))
        if tools:
            out[s.key] = tools
    return out
