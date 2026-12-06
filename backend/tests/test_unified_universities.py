"""G1 地基：统一院校主数据契约测试（回归守护）。

核心纪律：
- code 唯一且齐全（2873 所 = 2868 国家名单 + 5 特例）；
- 三套名单归一，985 口径统一为 39（含国防科大）；
- 军校有稳定虚拟 code、in_national_list=False；
- code_of 不臆造（匹配不到返回空）。
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from services import unified_universities as U


def test_coverage_numbers():
    c = U.coverage()
    assert c["ok"] is True
    assert c["total"] == c["unique_codes"]
    assert c["total"] >= 2868          # U2：军校扩编后总数增长
    # F1：海南警察学院（教发函2025-303）属教育部名单，national 由 2868 增至 2869
    assert c["national"] >= 2868
    assert any(u["code"] == "4146014944" and u["in_national_list"] for u in U.all())
    assert c["special"] >= 5
    assert c["military"] >= 10         # U2：军校地基 3 → 14 所


def test_985_count_unified():
    # 结果页说 39 所，主数据也必须是 39（含国防科大），不再 38 vs 39 分裂
    assert len(U.elite("985")) == 39
    assert U.coverage()["elite_985"] == 39


def test_military_has_stable_code():
    # G3a 修复：22 所现役名，旧名只作别名，不再作为独立院校
    mil = U.military()
    names = {u["name"] for u in mil}
    assert len(mil) == 22
    assert "国防科技大学" in names
    assert "国防科学技术大学" not in names  # 旧名已归一
    for u in mil:
        assert u["code"].startswith("MIL_")
        assert u["in_national_list"] is False
        assert u["is_military"] is True
        assert u.get("in_general_pool") is False
        assert str(u.get("source_url", "")).startswith("http")  # 官方名单来源必填


def test_military_old_names_are_aliases():
    assert U.canonical_military_name("国防科学技术大学") == "国防科技大学"
    assert U.canonical_military_name("第二军医大学") == "海军军医大学"
    assert U.canonical_military_name("信息工程大学") == "网络空间部队信息工程大学"
    assert U.canonical_military_name("北京大学") == ""
    # 旧名查 code 归一到现役名的稳定码
    assert U.code_of("国防科学技术大学") == U.code_of("国防科技大学") == "MIL_NUDT"


def test_national_universities_have_moe_code():
    for u in U.all():
        if u["in_national_list"]:
            assert u["code"].isdigit() and len(u["code"]) == 10, u["name"]


def test_code_lookup():
    pku = U.by_name("北京大学")
    assert pku and pku["code"] == "4111010001"
    assert U.by_code("4111010001")["name"] == "北京大学"
    assert U.code_of("国防科学技术大学") == "MIL_NUDT"


def test_code_of_never_fabricates():
    assert U.code_of("某某不存在的大学xyz") == ""
    assert U.code_of("") == ""


def test_normalize_name():
    assert U.normalize_name(" 北京 大学 ") == "北京大学"
    assert U.by_name(" 北京大学 ")["code"] == "4111010001"
