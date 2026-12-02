"""Unit and integration tests for Day 2 retrieval components."""

import pytest

from src.retrieval.search import DPDP_ACT, IT_ACT, LegalSearcher, detect_act_filter, parse_direct_mentions
from src.retrieval.units import build_units, load_sections, make_parent_key


def test_direct_lookup_parser():
    assert parse_direct_mentions("section 43A") == ["43A"]
    assert parse_direct_mentions("sec. 66") == ["66"]
    assert parse_direct_mentions("s. 8(1)(j)") == ["8"]
    assert parse_direct_mentions("Section 66A of the IT Act") == ["66A"]
    assert parse_direct_mentions("section 33 of DPDP") == ["33"]
    assert parse_direct_mentions("First Schedule") == ["First Schedule"]
    assert parse_direct_mentions("what is in the Schedule?") == ["Schedule"]
    assert parse_direct_mentions("sections 66 and 66A") == ["66", "66A"]
    assert parse_direct_mentions("what is personal data?") == []


def test_detect_act_filter():
    assert detect_act_filter("Section 66A of the IT Act") == IT_ACT
    assert detect_act_filter("section 33 of DPDP") == DPDP_ACT
    assert detect_act_filter("Information Technology Act") == IT_ACT
    assert detect_act_filter("Digital Personal Data Protection Act") == DPDP_ACT
    assert detect_act_filter("section 2 definitions") is None
    assert detect_act_filter("section 2 definitions", act_flag="dpdp") == DPDP_ACT


def test_units_map_to_real_sections_and_preserve_text():
    sections = load_sections()
    units = build_units(sections)
    assert len(units) >= len(sections)

    sec_map = {make_parent_key(s["act_name"], s["section_number"]): s for s in sections}
    grouped: dict[str, list[str]] = {}
    for u in units:
        assert u["parent_key"] in sec_map, f"Orphan unit: {u['unit_id']}"
        grouped.setdefault(u["parent_key"], []).append(u["unit_text"])

    assert len(grouped) == len(sections)
    for pkey, slices in grouped.items():
        rejoined = "".join(slices)
        assert rejoined == sec_map[pkey]["text"], f"Text mismatch in {pkey}"


@pytest.mark.slow
def test_searcher_direct_hybrid_and_low_confidence():
    searcher = LegalSearcher()

    # Direct lookup of in-force section
    r43a = searcher.search("section 43A")
    assert r43a["low_confidence"] is False
    assert r43a["results"][0]["match_type"] == "direct"
    assert r43a["results"][0]["section_number"] == "43A"

    # Direct lookup of omitted section returns it with status="omitted"
    r66a = searcher.search("Section 66A of the IT Act")
    assert r66a["results"][0]["match_type"] == "direct"
    assert r66a["results"][0]["status"] == "omitted"

    # Out-of-scope query triggers low_confidence
    roos = searcher.search("how do I bake a chocolate cake at home?")
    assert roos["low_confidence"] is True
