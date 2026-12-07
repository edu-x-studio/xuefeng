"""P2 院校名单契约：锁定教育部官方名单的数量与来源标注（不改数据，只守契约）。"""

import json
import os

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name):
    with open(os.path.join(BACKEND, "data", name), encoding="utf-8") as f:
        return json.load(f)


class TestNationalList:
    def test_count_locked(self):
        d = _load("universities_national.json")
        assert d["meta"]["count"] == 2868
        assert len(d["universities"]) == 2868

    def test_official_source_moe(self):
        d = _load("universities_national.json")
        assert "教育部" in d["meta"]["source"]
        assert "moe.gov.cn" in d["meta"]["source_url"]

    def test_benke_zhuanke_split(self):
        m = _load("universities_national.json")["meta"]
        assert m["count_benke"] + m["count_zhuanke"] == m["count"]
        assert m["count_benke"] == 1308 and m["count_zhuanke"] == 1560


class TestEliteList:
    def test_count_locked(self):
        d = _load("universities.json")
        us = d["universities"]
        assert len(us) == 112
        assert sum(1 for u in us if u.get("is_985")) == 39
        assert sum(1 for u in us if u.get("is_211")) == 112

    def test_985_includes_national_defense(self):
        us = _load("universities.json")["universities"]
        names = [u["name"] for u in us if u.get("is_985")]
        assert any("国防" in n for n in names), "985 清单应含国防科技大学（39 所口径）"


class TestSourcesDoc:
    def test_sources_marks_official(self):
        with open(os.path.join(BACKEND, "data", "SOURCES.md"), encoding="utf-8") as f:
            text = f.read()
        assert "universities_national.json" in text
        assert "universities.json" in text
        assert "教育部" in text
