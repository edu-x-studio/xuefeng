"""P0 数据契约单测：全端口径单一真源的纪律守护。"""

import pytest

from services import data_contract as DC


class TestNormalize:
    def test_five_canonical_tiers(self):
        for t in DC.SOURCE_TIERS:
            assert DC.normalize(t) == t

    @pytest.mark.parametrize(
        "alias",
        [
            "estimated_real",
            "real",
            "third_party_text",
            "third_party_snapshot",
            "school_line",
            "db",
            "third_party_transcribed",
        ],
    )
    def test_estimates_normalize_to_estimated(self, alias):
        assert DC.normalize(alias) == "estimated"

    @pytest.mark.parametrize(
        "alias",
        [
            "official",
            "official_table",
            "official_overlay",
            "static_official_moe",
        ],
    )
    def test_official_aliases(self, alias):
        assert DC.normalize(alias) == "official"

    def test_unknown_degrades_to_estimated(self):
        assert DC.normalize("some_random_source") == "estimated"
        assert DC.normalize("") == "estimated"


class TestIsFact:
    def test_official_is_fact(self):
        assert DC.is_fact("official") is True
        assert DC.is_fact("official_transcribed") is True

    def test_estimated_real_never_fact(self):
        # 施工图 P0 关键纪律
        assert DC.is_fact("estimated_real") is False
        assert DC.never_official("estimated_real") is True

    @pytest.mark.parametrize("tier", ["derived", "estimated", "demo", "real"])
    def test_non_fact_tiers(self, tier):
        assert DC.is_fact(tier) is False

    def test_official_alias_is_fact(self):
        assert DC.is_fact("static_official_moe") is True


class TestCanBeOfficial:
    def test_official_always(self):
        assert DC.can_be_official("official") is True

    def test_transcribed_needs_proof(self):
        assert DC.can_be_official("official_transcribed") is False
        assert DC.can_be_official("official_transcribed", source_url="https://x") is False
        assert (
            DC.can_be_official("official_transcribed", source_url="https://x", sha256="abc") is True
        )

    def test_estimated_never_official_even_with_proof(self):
        assert DC.can_be_official("estimated_real", source_url="https://x", sha256="abc") is False


class TestDisplayAndGrade:
    def test_display_label_no_undefined(self):
        for t in DC.SOURCE_TIERS:
            label = DC.display_label(t)
            assert label and label != "undefined"
        assert DC.display_label("random野值") == "估算/参考"

    def test_grade_maps_to_four_front_tiers(self):
        assert DC.grade("official") == "official"
        assert DC.grade("official_transcribed") == "official"
        assert DC.grade("estimated_real") == "estimated"
        assert DC.grade("derived") == "estimated"
        assert DC.grade("demo") == "demo"
        assert {DC.grade(t) for t in DC.SOURCE_TIERS} <= {
            "official",
            "real",
            "estimated",
            "demo",
        }


class TestMarkDerived:
    def test_marks_derived(self):
        d = {"ease": 0.8, "bands": [1, 2]}
        out = DC.mark_derived(d, ["ease", "bands"], note="算法资产")
        assert out is d
        assert d["data_source"] == "derived"
        assert d["_derived_fields"] == ["ease", "bands"]
        assert d["_derived_note"] == "算法资产"
        assert DC.is_fact(d["data_source"]) is False


class TestContract:
    def test_contract_payload(self):
        c = DC.contract()
        assert c["ok"] is True
        assert c["tiers"] == list(DC.SOURCE_TIERS)
        assert c["estimated_real_is_fact"] is False
        assert c["official_transcribed_needs_proof"] is True
