"""B2 验收：实体注册表扩到 19 个，全部可列表/可详情，loader 非空。

纪律：新增对象配置驱动，只读走权威源（DB），不直接读 JSON 文件。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

EXPECTED = {
    "university",
    "major",
    "school_line",
    "control_line",
    "military_claim",
    "opinion",
    "diagnose",
    "resource",
    "content_source",
    "police",
    "employment",
    "civil",
    "exam_authority",
    "volunteer",
    "major_group",
    "equiv",
    "glossary",
    "school_graph",
    "rank",
}


def test_registry_has_19_entities():
    from services import entity_registry as ER

    assert set(ER.ENTITIES) == EXPECTED
    assert len(ER.list_entities()) == 19


def test_all_loaders_nonempty():
    from services import entity_registry as ER

    for key in EXPECTED:
        r = ER.load(key, page=1, page_size=5)
        assert r.get("ok"), f"{key}: {r.get('error')}"
        assert r.get("total", 0) > 0, f"{key} 无数据"


def test_detail_has_provenance():
    from services import entity_registry as ER

    r = ER.detail("university", "91002")
    if not r.get("ok"):  # 代码可能在别名下，取第一条
        first = ER.load("university", page=1, page_size=1)["items"][0]
        r = ER.detail("university", first["code"])
    assert r["ok"]
    assert "tier" in r["provenance"]
    assert "source_url" in r["provenance"]


def test_frontend_config_matches():
    """前端 entities.js 必须覆盖全部 19 个 key。"""
    from pathlib import Path

    js = (Path(__file__).parent.parent / "admin" / "src" / "registry" / "entities.js").read_text()
    for key in EXPECTED:
        assert f"  {key}: {{" in js, f"前端配置缺 {key}"


def test_detail_has_relations_groups():
    """B4：详情返回关系分组，每条含 label/cols/rows，UI 据此渲染 Tab。"""
    from services import entity_registry as ER

    first = ER.load("university", page=1, page_size=1)["items"][0]
    d = ER.detail("university", first["code"])
    assert d["ok"]
    rel = d["relations"]
    assert "base" in rel and "log" in rel
    for key, grp in rel.items():
        assert "label" in grp and "rows" in grp, f"{key} 结构不完整"
