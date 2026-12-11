"""B0 地基门禁：板块注册表是唯一真源，口径词表也只有一套。

这组用例守护三件事：
1. **板块不漏登记**——任何带 ``year`` / ``data_source`` 的数据表都必须在
   ``db.datasets.SPECS`` 里声明，否则「有数据、没治理」的老毛病会复发；
2. **词表不分叉**——``data_contract.split_tier`` 是唯一判定；
   ``coverage.BREAKDOWN_TIERS`` 必须就是 ``DISPLAY_TIERS``，
   服务层不得再自带第二张「原始值 → 档位」映射表；
3. **派生清单同源**——覆盖矩阵、同步目标、新鲜度门禁、管理端导入页
   都从注册表算出来，不允许各自写死。
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from db import datasets as DS
from db.database import Base
from services import client_sync
from services import coverage as COV
from services import data_contract as DC

BACKEND = Path(__file__).resolve().parents[1]

# 非「业务板块」的基础设施表：审计、版本、账号、会话、配置、日志
INFRA_TABLES = {
    "provinces",
    "admin_users",
    "login_attempts",
    "settings",
    "sync_jobs",
    "query_events",
    "data_versions",
    "data_changes",
    "draft_relations",
    "approvals",
    "todo_tasks",
    "foundation_kv",
    "authoritative_docs",
    "source_artifacts",
    "migration_meta",
    "content_sources",
    "resources",
    "questions",
    "glossary_nodes",
    "glossary_edges",
    "military_claims",
    "military_sources",
    "elite_universities",
}


def _data_tables() -> set[str]:
    out: set[str] = set()
    for mapper in Base.registry.mappers:
        model = mapper.class_
        cols = {c.name for c in model.__table__.columns}
        if "year" in cols or "data_source" in cols or "source_year" in cols:
            out.add(model.__tablename__)
    return out - INFRA_TABLES


def test_every_data_table_is_registered():
    """带年份/来源字段的表必须进注册表——这是「板块不漏」的硬约束。"""
    missing = _data_tables() - set(DS.SPEC_BY_KEY)
    assert not missing, f"以下数据表未在 db/datasets.py 声明：{sorted(missing)}"


def test_registry_declarations_match_models():
    """声明与模型必须真的一致：年份/来源字段列存在、命名空间有落点。"""
    for declared in DS.SPECS:
        assert declared.model is not None, f"{declared.key} 未绑定模型（无表资产必须落表）"
        cols = {c.name for c in declared.model.__table__.columns}
        if declared.year_field:
            assert declared.year_field in cols, f"{declared.key}.{declared.year_field} 列不存在"
        if declared.source_field:
            assert declared.source_field in cols, f"{declared.key}.{declared.source_field} 列不存在"
        assert declared.label and declared.domain, f"{declared.key} 缺中文标签/域"


def test_registry_keys_are_unique():
    keys = [s.key for s in DS.SPECS]
    assert len(keys) == len(set(keys))


def test_breakdown_tiers_come_from_contract():
    """覆盖矩阵的档位必须就是契约的展示档位，不允许第二份定义。"""
    assert COV.BREAKDOWN_TIERS == DC.DISPLAY_TIERS
    src = (BACKEND / "services" / "coverage.py").read_text(encoding="utf-8")
    assert "_SOURCE_TIER" not in src, "coverage 又自带了一张来源映射表"


def test_split_tier_agrees_with_normalize():
    """同一取值在两个出口同判定：split_tier 只能细分 estimated，不能改别的档。"""
    for raw in DC._ALIASES:  # noqa: SLF001 - 门禁就是要扫全量别名
        tier = DC.split_tier(raw)
        assert tier in DC.DISPLAY_TIERS, f"{raw} → {tier} 不在展示档位里"
        if DC.normalize(raw) != "estimated":
            assert tier == DC.normalize(raw), f"{raw} 两处判定不一致"


def test_unknown_only_for_unregistered_values():
    assert DC.split_tier("third_party_text") == "third_party_transcribed"  # 历史拼写
    assert DC.split_tier("never_seen_before") == "unknown"
    assert DC.split_tier("") == "unknown"
    assert DC.split_tier(None) == "unknown"
    # 空值绝不能悄悄算成 estimated 之外的事实层
    assert DC.is_fact("") is False


def test_derived_lists_are_generated_not_hardcoded():
    assert set(COV.DATASETS) == set(DS.matrix_keys())
    assert set(COV.BREAKDOWN_DATASETS) == set(DS.breakdown_keys())
    assert DS.sync_targets() == client_sync.TARGETS
    assert set(DS.versioned_keys()) <= set(DS.SPEC_BY_KEY)


def test_registry_covers_required_capabilities():
    """每个板块至少要能被覆盖统计看见；同步/版本/导入按需声明但必须有入口。"""
    for declared in DS.SPECS:
        assert declared.coverage in (DS.SLOTS, DS.ROWS, DS.NONE)
        assert declared.importers, f"{declared.key} 没有任何写入入口声明"
    # 「有采集工具却没覆盖」这种断层不允许再出现
    assert len(DS.breakdown_keys()) >= 6


def test_no_second_tier_table_in_services():
    """AST 扫服务层：禁止再出现「原始值→档位」的字典字面量（词表分叉的根因）。"""
    banned = re.compile(r"third_party_(text|transcribed)")
    offenders: list[str] = []
    for path in (BACKEND / "services").rglob("*.py"):
        if path.name in {"data_contract.py", "equiv_score.py"}:  # 契约与展示文案
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Dict):
                continue
            keys = [
                k.value
                for k in node.keys
                if isinstance(k, ast.Constant) and isinstance(k.value, str)
            ]
            if any(banned.fullmatch(k) for k in keys):
                offenders.append(f"{path.name}:{node.lineno}")
    assert not offenders, f"服务层出现第二张来源映射表：{offenders}"


@pytest.mark.parametrize("key", list(DS.SPEC_BY_KEY))
def test_summary_entry_shape(key):
    summary = COV.summary()[key]
    assert summary["label"]
    assert summary["mode"] in ("slots", "rows", "none")
    if summary["mode"] == "slots":
        assert summary["covered"] + summary["missing"] == summary["slots"]
    else:
        assert summary["rows"] >= 0
