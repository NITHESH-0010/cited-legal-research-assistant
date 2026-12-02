"""Unit and integration tests for Day 2 retrieval components."""

import pytest

from src.retrieval.config import DPDP_ACT, IT_ACT
from src.retrieval.query_utils import (
    build_cited_by_map,
    detect_act_filter,
    detect_out_of_corpus_act,
    is_definition_query,
    parse_direct_mentions,
)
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
    assert parse_direct_mentions("section 3") == ["3"]
    assert parse_direct_mentions("section 3A") == ["3A"]
    assert parse_direct_mentions("what is personal data?") == []


def test_detect_act_filter():
    assert detect_act_filter("Section 66A of the IT Act") == IT_ACT
    assert detect_act_filter("section 43A of the IT Act") == IT_ACT
    assert detect_act_filter("section 33 of DPDP") == DPDP_ACT
    assert detect_act_filter("section 33") is None
    assert detect_act_filter("Information Technology Act") == IT_ACT
    assert detect_act_filter("Digital Personal Data Protection Act") == DPDP_ACT
    assert detect_act_filter("section 2 definitions") is None
    assert detect_act_filter("section 2 definitions", act_flag="dpdp") == DPDP_ACT


def test_out_of_corpus_act_detector():
    assert detect_out_of_corpus_act("section 8 of the RTI Act") == "Right to Information Act"
    assert detect_out_of_corpus_act("section 420 IPC") == "Indian Penal Code"
    assert detect_out_of_corpus_act("section 43A of the IT Act") is None
    assert detect_out_of_corpus_act("section 33 of DPDP") is None


def test_definition_query_detector():
    assert is_definition_query("definition of personal data and data fiduciary") is True
    assert is_definition_query("what is a computer resource") is True
    assert is_definition_query("what does intermediary mean") is True
    assert is_definition_query("penalty for personal data breach") is False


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


def test_cited_by_reverse_map():
    sections = load_sections()
    cited_by = build_cited_by_map(sections)
    it_43_key = make_parent_key(IT_ACT, "43")
    assert it_43_key in cited_by
    assert make_parent_key(IT_ACT, "66") in cited_by[it_43_key]
    assert make_parent_key(IT_ACT, "69B") in cited_by[it_43_key]
    # Same-Act only: DPDP sections must never appear in IT Act cited_by
    for citing_key in cited_by[it_43_key]:
        assert citing_key.startswith(IT_ACT)


def test_get_context_output_shape_with_stub():
    from src.retrieval.search import LegalSearcher

    sections = load_sections()
    stub = object.__new__(LegalSearcher)
    stub.sections = sections
    stub.sections_by_key = {make_parent_key(s["act_name"], s["section_number"]): s for s in sections}
    stub.cited_by = build_cited_by_map(sections)
    stub.query_prefix = ""

    # Stub search() for direct-lookup / hybrid shape without loading ML models
    s43 = stub.sections_by_key[make_parent_key(IT_ACT, "43")]
    s66 = stub.sections_by_key[make_parent_key(IT_ACT, "66")]
    stub.search = lambda q, top_k=8: {
        "query": q,
        "confidence_tier": "SOFT_LOW",
        "out_of_corpus_act": None,
        "best_vector_similarity": 0.64,
        "top_term_overlap": 0.25,
        "results": [stub._format_result(s43, "hybrid", 0.03, s43["text"][:200], 0.64)],
        "related_results": [{**stub._format_result(s66, "related", 0.0, s66["text"][:200], None), "related_to": f"{IT_ACT} Sec 43"}],
    }

    ctx = stub.get_context("someone broke into my laptop", k=8)
    assert ctx["low_confidence_tier"] in ("HARD", "SOFT", "OK")
    assert ctx["low_confidence_tier"] == "SOFT"
    assert len(ctx["sections"]) == 1
    assert len(ctx["related_sections"]) == 1
    for item in ctx["sections"] + ctx["related_sections"]:
        for key in ("act_name", "section_number", "text", "status", "status_note", "footnotes"):
            assert key in item


@pytest.mark.slow
def test_searcher_direct_hybrid_definitions_and_out_of_corpus():
    from src.retrieval.search import LegalSearcher

    searcher = LegalSearcher()

    # Direct lookup of in-force section
    r43a = searcher.search("section 43A of the IT Act")
    assert r43a["low_confidence"] is False
    assert r43a["results"][0]["match_type"] == "direct"
    assert r43a["results"][0]["section_number"] == "43A"

    # Section 3 must NOT return 3A
    r3 = searcher.search("section 3 of the IT Act")
    assert [r["section_number"] for r in r3["results"]] == ["3"]

    # Bare section 33 returns both IT Act and DPDP Act
    r33 = searcher.search("section 33")
    assert {r["act_name"] for r in r33["results"]} == {IT_ACT, DPDP_ACT}

    # Out-of-corpus Act returns empty results and low_confidence=True
    r_rti = searcher.search("section 8 of the RTI Act")
    assert r_rti["results"] == []
    assert r_rti["out_of_corpus_act"] == "Right to Information Act"
    assert r_rti["low_confidence"] is True

    # Definition queries include Sec 2 in top 3 with match_type="definition"
    r_def = searcher.search("definition of personal data and data fiduciary")
    assert any(r["section_number"] == "2" and r["match_type"] == "definition" for r in r_def["results"][:3])

    # Out-of-scope query triggers low_confidence
    roos = searcher.search("how do I bake a chocolate cake at home?")
    assert roos["low_confidence"] is True
