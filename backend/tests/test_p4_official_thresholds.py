"""P4 契约测试：一分一段多栏解析 + 985/211 官方投档反查。"""
import re

from rank_sync.common import parse_html_column_pairs
from services import elite_threshold as ET


def test_parse_html_column_pairs_two_tracks():
    """河北式并排双栏（分数|物理人数|物理累计|历史人数|历史累计）拆双轨。"""
    html = """
    <table>
    <tr><td>分数档次</td><td>物理</td><td>物理</td><td>历史</td><td>历史</td></tr>
    <tr><td>700</td><td>2</td><td>36</td><td></td><td></td></tr>
    <tr><td>699</td><td>10</td><td>46</td><td></td><td></td></tr>
    <tr><td>698</td><td>6</td><td>52</td><td>5</td><td>36</td></tr>
    <tr><td>697</td><td>14</td><td>66</td><td>8</td><td>44</td></tr>
    </table>
    """
    tracks = parse_html_column_pairs(html, {"物理类": (1, 2), "历史类": (3, 4)})
    assert "_rejected" not in tracks
    assert tracks["物理类"]["rows"] == [[700, 2, 36], [699, 10, 46],
                                         [698, 6, 52], [697, 14, 66]]
    assert tracks["历史类"]["rows"] == [[698, 5, 36], [697, 8, 44]]


def test_parse_html_column_pairs_rejects_broken_chain():
    """累计链断裂的轨整条拒收，不落半份。"""
    html = """
    <table>
    <tr><td>600</td><td>10</td><td>10</td></tr>
    <tr><td>599</td><td>5</td><td>99</td></tr>  <!-- 10+5 != 99 -->
    </table>
    """
    tracks = parse_html_column_pairs(html, {"综合": (1, 2)})
    assert "综合" not in tracks
    assert any("累计断裂" in r for r in tracks.get("_rejected", []))


def test_elite_threshold_no_official_data_returns_none():
    """没有 P3 官方行的省/科类必须回退 None（不臆造门槛）。"""
    assert ET.threshold_from_official("西藏", "物理类") is None


def test_elite_threshold_min_samples_guard():
    """样本门槛可用参数收紧：样本不足时该层次不启用。"""
    # 无论哪个省，把 min_samples 提到极大值都应全部不启用
    assert ET.threshold_from_official("广东", "物理类", min_samples=10**9) is None
    assert ET.threshold_from_official("河南", "历史类", min_samples=10**9) is None


def test_elite_threshold_real_guangdong():
    """广东 P3 落库后，985/211 官方反查应产出合法门槛（若测试库已播种该省）。"""
    got = ET.threshold_from_official("广东", "物理类")
    if got is None:
        return  # 全新测试库未落广东官方行时跳过实体断言
    for tier in ("985", "211"):
        if tier in got:
            d = got[tier]
            assert 0 < d["min_score"] <= 750
            assert 0 < d["min_rank"] <= 2_000_000
            assert d["sample"] >= ET.MIN_SAMPLES
            assert d["source_year"] > 0
