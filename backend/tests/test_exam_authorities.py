"""G0 地基：考试院权威源注册中心契约测试（回归守护）。

核心纪律：
- 31 省全部登记，官方域名全部合法；
- 第三方镜像（eol.cn / gk100.com）永不标 official；
- 适配器第三方 SITE 经 resolving() 换成官方入口；
- 依据教育部官方发布的 31 省考试机构网址清单。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from services import exam_authorities as EA


def test_31_provinces_registered():
    provs = EA.provinces()
    assert len(provs) == 31
    for p in ("北京", "河南", "广东", "浙江", "新疆", "西藏", "福建"):
        assert p in provs


def test_all_official_domains_valid():
    c = EA.coverage()
    assert c["ok"] is True
    assert c["total"] == 31
    assert c["official_ok"] == 31, "所有省的官方入口都应是合法官方域名"
    for p in EA.provinces():
        assert EA.is_official(EA.home(p)), f"{p} 官方入口未通过域名校验：{EA.home(p)}"


def test_third_party_never_official():
    for url in (
        "https://gaokao.eol.cn/he_nan/dongtai/",
        "https://www.gk100.com/",
        "https://gaokao.chsi.com.cn/",
        "http://www.eol.cn/foo",
    ):
        assert EA.is_official(url) is False, url


def test_mirror_provinces_flagged():
    c = EA.coverage()
    assert c["mirror_count"] == 11
    for p in (
        "福建",
        "甘肃",
        "贵州",
        "海南",
        "河北",
        "河南",
        "江苏",
        "四川",
        "天津",
        "云南",
        "新疆",
    ):
        assert p in c["mirror_provinces"]
        info = EA.source_for(p)
        assert info["official_is_official"] is True
        assert info["mirror_is_official"] is False


def test_resolving_replaces_third_party_with_official():
    r = EA.resolving("河南", "https://gaokao.eol.cn/he_nan/dongtai/")
    assert r["is_official"] is True
    assert r["replaced"] is True
    assert "haeea.cn" in r["source_url"]
    assert "eol.cn" in r["mirror_url"]


def test_resolving_keeps_already_official():
    r = EA.resolving("广东", "https://eea.gd.gov.cn/zwgk/sjfb/")
    assert r["is_official"] is True
    assert r["replaced"] is False


def test_source_archive_gaps_use_official_links():
    """缺口扫描的 source_url 必须是官方，哪怕适配器 SITE 是第三方。"""
    from db.database import session_scope
    from db.models import SourceArtifact
    from services import source_archive as SA

    with session_scope() as s:
        s.query(SourceArtifact).delete(synchronize_session=False)
    try:
        r = SA.scan_gaps()
        assert r["ok"] is True
        with session_scope() as s:
            rows = s.query(SourceArtifact).all()
        off = sum(1 for x in rows if EA.is_official(x.source_url or ""))
        [x for x in rows if (x.source_url and not EA.is_official(x.source_url))]
        # 福建/河南等历史第三方源的缺口行，链接都应已换成官方
        assert off > 0
        assert all("eol.cn" not in (x.source_url or "") for x in rows)
        assert all("gk100.com" not in (x.source_url or "") for x in rows)
    finally:
        with session_scope() as s:
            s.query(SourceArtifact).delete(synchronize_session=False)


def test_coverage_matrix_links_official():
    from services import data_lineage as DL

    r = DL.coverage()
    found = 0
    for row in r["matrix"]:
        for prov, cell in row["provinces"].items():
            u = cell.get("source_url")
            if u:
                found += 1
                if cell.get("source_is_official"):
                    assert EA.is_official(u), f"标记官方的链接非官方：{prov} {u}"
                assert "eol.cn" not in u and "gk100.com" not in u, f"缺口链接是第三方：{prov} {u}"
    assert found > 0
