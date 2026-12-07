"""G3b 地基：专业口径主数据契约测试（回归守护）。

核心纪律：
- 212 专业全覆盖，标准专业有官方代码，类/合并/特殊/高职按类型区分；
- needs_verification 的专业绝不臆造代码（code_of 返回空）；
- 合并写法多码、等价判断正确；
- 代码以教育部本科专业目录为准（抽查已知代码）。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from services import major_catalog as M


def test_coverage():
    c = M.coverage()
    assert c["ok"] is True
    assert c["total"] == 212
    assert c["with_code"] >= 180
    assert c["needs_verification"] <= 12


def test_standard_codes():
    assert M.code_of("计算机科学与技术") == "080901"
    assert M.code_of("软件工程") == "080902"
    assert M.code_of("临床医学") == "100201K"
    assert M.code_of("法学") == "030101K"
    assert M.type_of("计算机科学与技术") == "standard"


def test_category_not_fabricated_as_standard():
    assert M.type_of("电子信息类") == "category"
    assert M.code_of("电子信息类") == "0807"  # 4 位专业类码，非具体专业
    assert len(M.code_of("电子信息类")) == 4


def test_group_multiple_codes():
    assert M.type_of("会计学/财务管理") == "group"
    assert set(M.codes_of("会计学/财务管理")) == {"120203K", "120204"}


def test_special_has_no_code():
    for name in ("军校", "警校/公安类", "公费师范生", "定向士官"):
        assert M.type_of(name) == "special"
        assert M.code_of(name) == ""
        assert M.get(name)["note"]


def test_needs_verification_never_fabricates():
    for name in M._load()["majors"]:
        if M.needs_verification(name):
            # 待核的要么完全无码（vocational/unmapped），要么是类级兜底
            assert M.type_of(name) in ("vocational", "unmapped", "category"), name


def test_equivalence():
    assert M.equivalent("会计学", "会计学/财务管理") is True
    assert M.equivalent("计算机科学与技术", "软件工程") is False
    assert M.equivalent("军校", "警校/公安类") is False  # 都无码，退化为名称不等
    assert M.equivalent("计算机科学与技术", "计算机科学与技术") is True


def test_all_product_majors_registered():
    import json

    content = json.load(
        open(os.path.join(os.path.dirname(__file__), "..", "..", "shared", "content.json"))
    )
    for m in content["MAJORS"]:
        assert M.get(m["name"]), f"专业未登记：{m['name']}"
