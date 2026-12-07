"""G3d 地基：批次口径映射契约测试（回归守护）。

核心纪律：
- 产品 tier 的二次解释显式化，展示真实官方口径文案；
- 合并本科批省用特招线/本科批线，不用"≈原一本线"；
- 综合改革省（山东）无二本档；京津沪不分一本二本；
- 未合并批次省用本科一批/二批。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from services import batch_taxonomy as B


def test_coverage():
    c = B.coverage()
    assert c["ok"] is True
    assert c["official_batch_types"] >= 7
    # 河南走 _default（传统批次），其余三省有专门口径分组
    assert {"广东", "山东", "北京"} <= set(c["special_provinces"])


def test_merged_bachelor_province():
    m = B.mapping_for("广东", "普通一本")
    assert m["official"] == "特殊类型招生控制线"
    assert "原一本参考" in m["label"]
    assert m["is_secondary_interpretation"] is True
    assert B.mapping_for("广东", "普通二本")["official"] == "本科批"


def test_comprehensive_no_erben():
    m = B.mapping_for("山东", "普通二本")
    assert m["available"] is False
    assert B.mapping_for("山东", "普通一本")["official"] == "普通类一段线"
    assert B.mapping_for("山东", "专科")["official"] == "普通类二段线"


def test_beijing_shanghai_no_split():
    for prov in ("北京", "上海", "天津"):
        assert "不分一本二本" in B.label_for(prov, "普通一本")
        assert "不分一本二本" in B.label_for(prov, "普通二本")


def test_traditional_province():
    assert B.label_for("河南", "普通一本") == "本科一批线"
    assert B.label_for("河南", "普通二本") == "本科二批线"
    assert B.label_for("河南", "专科") == "专科批线"


def test_no_vague_approximation_in_labels():
    """所有 label 不得出现"≈"这类模糊近似号。"""
    for prov in ("广东", "江苏", "山东", "北京", "河南"):
        for tier in ("普通一本", "普通二本", "专科"):
            label = B.label_for(prov, tier)
            assert "≈" not in label and "~" not in label, (prov, tier, label)
