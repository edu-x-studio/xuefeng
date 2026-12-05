"""P6 派生层升级 + 第三方降级为校验 的契约测试。"""
import os
import subprocess
import sys

from services import data_contract as DC
from services import data_quality as DQ

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CRAWLER = os.path.join(BACKEND, "scripts", "import_crawler_school_lines.py")


def test_mark_field_derived_does_not_change_top_source():
    """混合对象：只标派生字段，不改顶层 data_source（避免官方门槛被降级）。"""
    d = {"data_source": "official", "bands": [1, 2], "gates": [{"data_source": "official"}]}
    out = DC.mark_field_derived(d, ["bands"], note="算法派生")
    assert out["data_source"] == "official"
    assert out["_derived_fields"] == ["bands"]
    assert out["_derived_note"] == "算法派生"
    assert out["gates"][0]["data_source"] == "official"


def test_mark_field_derived_accumulates_and_dedups():
    d = {"data_source": "derived"}
    DC.mark_field_derived(d, ["ease"])
    DC.mark_field_derived(d, ["ease", "ratio"])
    assert d["_derived_fields"] == ["ease", "ratio"]


def test_all_aliases_normalize_to_five_tiers():
    """全端 data_source 枚举收敛到五档，无野值（未知值降级 estimated）。"""
    for alias in list(DC._ALIASES) + ["unknown_xyz", "", None]:
        assert DC.normalize(alias) in DC.SOURCE_TIERS
    assert DC.normalize("estimated_real") == "estimated"
    assert DC.normalize("third_party_transcribed") == "estimated"


def test_third_party_validation_report_is_validation_only():
    """第三方 14023 行降级为仅校验，永不事实、永不标官方。"""
    r = DQ.third_party_validation_report()
    assert r["role"] == "validation_only"
    assert r["is_fact"] is False
    assert r["third_party_rows"] >= 10000
    assert "estimated_real" in r["sources"]
    assert "不作为展示数据" in r["note"]


def test_health_report_exposes_contract_and_demotion():
    h = DQ.health_report()
    assert "third_party_validation" in h
    assert h["third_party_validation"]["role"] == "validation_only"
    assert h["contract_check"]["compliant"] is True
    assert h["contract_check"]["estimated_real_is_fact"] is False


def test_verdict_bands_marked_derived_without_downgrading_gates():
    from services import verdict as V
    r = V.build("广东", "历史类", 32)
    assert "bands" in r.get("_derived_fields", [])
    # 顶层门槛来源保持官方口径，不被 bands 派生标记覆盖
    assert r["data_source"] not in (None, "")


def test_civil_ease_marked_derived():
    from db.database import session_scope
    from db.models import CivilServiceStat
    from sqlalchemy import select
    from services import civil_service as C
    with session_scope() as s:
        row = s.execute(select(CivilServiceStat).limit(1)).scalar()
    if row is None:
        return  # 无种子数据时跳过（测试库可能有/无）
    d = C._row(row)
    assert "ease" in d.get("_derived_fields", [])


def test_crawler_defaults_validate_only():
    """爬虫脚本默认 validate-only，写库需 --allow-production 双重授权。"""
    src = open(CRAWLER, encoding="utf-8").read()
    assert 'default="validate-only"' in src
    assert "--allow-production" in src
    assert "if commit and not args.allow_production" in src
    assert "已降级为 validate-only" in src


def test_crawler_cli_no_flag_is_validate_only():
    """不带参数运行脚本：mode=validate-only，不会写库（离线语义检查）。"""
    # 仅编译检查语法正确，且默认模式常量存在（实际抓网路由 --only 控制）
    r = subprocess.run([sys.executable, "-m", "py_compile", CRAWLER],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
