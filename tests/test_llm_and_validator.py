"""Fast unit tests for Day 3 LLM client, query rewriting, citation validator, and answer flow."""

import json
import re
from pathlib import Path

from src.llm.answer import UNVERIFIED_REFUSAL_TEXT, generate_answer
from src.llm.client import LLMClient
from src.llm.rewrite import rewrite_and_retrieve
from src.retrieval.config import DPDP_ACT, IT_ACT
from src.retrieval.query_utils import build_amended_by_map, build_cited_by_map
from src.retrieval.search import LegalSearcher
from src.retrieval.units import load_sections, make_parent_key
from src.validate.citations import validate_answer


def _sections_map():
    secs = load_sections()
    return {make_parent_key(s["act_name"], s["section_number"]): s for s in secs}, secs


def _eight_word_verbatim(text: str) -> str:
    # Extract an 8-word contiguous slice directly from real section text
    words = text.split()
    for i in range(len(words) - 8):
        chunk = " ".join(words[i : i + 8])
        if "[" not in chunk and "]" not in chunk and len(chunk) > 25:
            return chunk
    return " ".join(words[:8])


def test_validator_cases_from_real_sections():
    sec_map, _ = _sections_map()
    s43a = sec_map[make_parent_key(IT_ACT, "43A")]
    s66a = sec_map[make_parent_key(IT_ACT, "66A")]
    s33 = sec_map[make_parent_key(DPDP_ACT, "33")]

    quote_43a = _eight_word_verbatim(s43a["text"])
    context = [s43a, s66a]

    # 1. Valid quote passes
    ok = validate_answer(
        {
            "answerable": True,
            "answer": "A body corporate is liable for negligence [IT Act, Sec 43A].",
            "citations": [{"act": "IT Act", "section": "43A", "quote": quote_43a}],
        },
        context,
        sec_map,
    )
    assert ok["valid"] is True, ok["failures"]

    # 2. Wrong section fails (43A quote attributed to DPDP Sec 33)
    wrong_sec = validate_answer(
        {
            "answerable": True,
            "answer": "Penalties apply [DPDP Act, Sec 33].",
            "citations": [{"act": "DPDP Act", "section": "33", "quote": quote_43a}],
        },
        [s33],
        sec_map,
    )
    assert wrong_sec["valid"] is False

    # 3. Altered quote fails
    altered = validate_answer(
        {
            "answerable": True,
            "answer": "Liability applies [IT Act, Sec 43A].",
            "citations": [{"act": "IT Act", "section": "43A", "quote": quote_43a + " zzzaltered"}],
        },
        context,
        sec_map,
    )
    assert altered["valid"] is False

    # 4. Citation outside context fails
    outside = validate_answer(
        {
            "answerable": True,
            "answer": "Penalties apply [DPDP Act, Sec 33].",
            "citations": [{"act": "DPDP Act", "section": "33", "quote": _eight_word_verbatim(s33["text"])}],
        },
        context,
        sec_map,
    )
    assert outside["valid"] is False

    # 5. Omitted section cited as current (without saying omitted) fails
    omitted_bad = validate_answer(
        {
            "answerable": True,
            "answer": "Offensive messages are punishable [IT Act, Sec 66A].",
            "citations": [{"act": "IT Act", "section": "66A", "quote": _eight_word_verbatim(s66a["text"])}],
        },
        context,
        sec_map,
    )
    assert omitted_bad["valid"] is False

    # 6. Uncited sentence fails
    uncited = validate_answer(
        {
            "answerable": True,
            "answer": "This has no citation. Liability applies [IT Act, Sec 43A].",
            "citations": [{"act": "IT Act", "section": "43A", "quote": quote_43a}],
        },
        context,
        sec_map,
    )
    assert uncited["valid"] is False

    # 7. Bracket / whitespace / case differences still pass
    noisy_quote = f"  [{quote_43a.upper()}]  ".replace(" ", "   ")
    noisy_ok = validate_answer(
        {
            "answerable": True,
            "answer": "Liability applies [IT Act, Sec 43A].",
            "citations": [{"act": "IT Act", "section": "43A", "quote": noisy_quote}],
        },
        context,
        sec_map,
    )
    assert noisy_ok["valid"] is True, noisy_ok["failures"]


def _make_stub_searcher(secs):
    stub = object.__new__(LegalSearcher)
    stub.sections = secs
    stub.sections_by_key = {make_parent_key(s["act_name"], s["section_number"]): s for s in secs}
    stub.cited_by = build_cited_by_map(secs)
    stub.amended_by = build_amended_by_map(secs)
    stub.query_prefix = ""
    return stub


def test_hard_tier_makes_no_llm_call(tmp_path: Path):
    _, secs = _sections_map()
    stub = _make_stub_searcher(secs)
    stub.get_context = lambda q, k=8: {
        "query": q,
        "low_confidence_tier": "HARD",
        "out_of_corpus_act": "Right to Information Act",
        "best_vector_similarity": 0.0,
        "top_term_overlap": 0.0,
        "sections": [],
        "related_sections": [],
    }
    client = LLMClient(provider="mock", cache_dir=tmp_path, use_cache=False)
    res = generate_answer("section 8 of the RTI Act", searcher=stub, client=client)
    assert res["tier"] == "HARD"
    assert res["answerable"] is False
    assert client.call_count == 0


def test_invalid_answer_triggers_one_retry_then_safe_refusal(tmp_path: Path):
    sec_map, secs = _sections_map()
    s43a = sec_map[make_parent_key(IT_ACT, "43A")]
    stub = _make_stub_searcher(secs)
    stub.get_context = lambda q, k=8: {
        "query": q,
        "low_confidence_tier": "OK",
        "out_of_corpus_act": None,
        "best_vector_similarity": 1.0,
        "top_term_overlap": 1.0,
        "sections": [{**s43a, "match_type": "direct", "score": 1.0, "vector_similarity": 1.0}],
        "related_sections": [],
    }
    client = LLMClient(provider="mock", cache_dir=tmp_path, use_cache=False)
    # Force invalid answer (uncited sentence + bad quote) on every call
    client._call_mock = lambda sys, usr, json_mode=False: json.dumps(
        {
            "answerable": True,
            "answer": "Uncited claim here.",
            "citations": [{"act": "IT Act", "section": "43A", "quote": "fake quote not in text"}],
            "limitations": "",
        }
    )
    res = generate_answer("section 43A", searcher=stub, client=client)
    assert res["retries"] == 1
    assert res["verified"] is False
    assert res["answer"] == UNVERIFIED_REFUSAL_TEXT
    assert client.call_count == 2


def test_rewrite_failure_falls_back(tmp_path: Path):
    sec_map, secs = _sections_map()
    s8 = sec_map[make_parent_key(DPDP_ACT, "8")]
    stub = _make_stub_searcher(secs)
    stub.get_context = lambda q, k=8: {
        "query": q,
        "low_confidence_tier": "OK",
        "out_of_corpus_act": None,
        "best_vector_similarity": 0.8,
        "top_term_overlap": 0.6,
        "sections": [{**s8, "match_type": "hybrid", "score": 0.03, "vector_similarity": 0.8}],
        "related_sections": [],
    }
    client = LLMClient(provider="mock", cache_dir=tmp_path, use_cache=False)
    client._call_mock = lambda sys, usr, json_mode=False: "NOT VALID JSON"

    ctx, rq = rewrite_and_retrieve("data breach obligations", searcher=stub, client=client)
    assert rq == []
    assert len(ctx["sections"]) == 1


def test_cache_hit_avoids_second_call(tmp_path: Path):
    client = LLMClient(provider="mock", cache_dir=tmp_path, use_cache=True)
    out1 = client.complete("sys", "user prompt", json_mode=True)
    out2 = client.complete("sys", "user prompt", json_mode=True)
    assert out1 == out2
    assert client.call_count == 1


def test_amended_by_adds_dpdp_44_for_it_43a():
    sec_map, secs = _sections_map()
    amended_by = build_amended_by_map(secs)
    key_43a = make_parent_key(IT_ACT, "43A")
    assert make_parent_key(DPDP_ACT, "44") in amended_by.get(key_43a, [])
