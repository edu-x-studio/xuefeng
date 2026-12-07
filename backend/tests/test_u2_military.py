"""U2：军校独立招生口径（G3a）回归。

纪律：军校走提前批特殊口径，精确匹配独立池、不混入教育部 2868 普通名单、
落库时带资格提示、不进普通推荐池。
"""

from services import school_lines as SL
from services import special_admission as SP
from services import unified_universities as UU


def test_military_pool_expanded():
    mil = UU.military()
    assert len(mil) >= 10
    codes = {u["code"] for u in mil}
    assert "MIL_NUDT" in codes and "MIL_ACE" in codes and "MIL_PAPEU" in codes
    assert all(not u.get("in_national_list") for u in mil)
    assert all(u.get("identity_type") == "military" for u in mil)


def test_match_university_military_precise_before_fuzzy():
    # 国防科大旧名精确归一到现役名，不能被模糊匹配成「中国科学技术大学」
    assert SL.match_university("国防科学技术大学") == ("国防科技大学", "military", 1.0)
    assert SL.match_university("国防科技大学") == ("国防科技大学", "military", 1.0)
    assert SL.match_university("海军工程大学") == ("海军工程大学", "military", 1.0)
    # 军校旧名不能被「包含」误命中普通院校（信息工程大学 ≠ 南京信息工程大学）
    assert SL.match_university("信息工程大学") == ("网络空间部队信息工程大学", "military", 1.0)
    # 普通院校不受影响
    assert SL.match_university("北京大学")[1] == "exact"
    assert SL.match_university("中国科学技术大学") == ("中国科学技术大学", "exact", 1.0)
    assert SL.match_university("南京信息工程大学") == ("南京信息工程大学", "exact", 1.0)


def test_validate_official_rows_admits_military_with_note():
    rows = [
        {
            "university": "海军工程大学",
            "province": "广东",
            "subject": "物理类",
            "year": 2024,
            "min_score": 600,
            "min_rank": 5000,
            "group_code": "军校",
            "batch": "本科提前批",
            "source_url": "https://eea.gd.gov.cn/ptgk/x.html",
        }
    ]
    res = SL.validate_official_rows(rows, {})
    assert len(res["accepted"]) == 1 and not res["rejected"]
    a = res["accepted"][0]
    assert a["match_method"] == "military"
    assert a.get("in_general_pool") is False
    assert ("政审" in a["note"] or "政治审查" in a["note"]) and "位次仅供参考" in a["note"]


def test_military_not_in_general_pool():
    general = UU.all()
    national_names = {u["name"] for u in general if u.get("in_national_list")}
    for mil in UU.military():
        assert mil["name"] not in national_names
    # 特殊招生口径：军校明确不进普通池
    assert SP.in_general_pool("军校") is False
