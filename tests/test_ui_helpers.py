"""Fast unit tests for src/app/ui_helpers.py (no streamlit or LLM calls)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from src.app.ui_helpers import (
    build_highlight_segments,
    find_quote_span,
    load_saved_results,
    refusal_kind,
    render_highlighted_html,
    retrieved_not_cited,
    split_answer_blocks,
    status_badge,
)


def test_status_badge_all_labels() -> None:
    assert status_badge("VERIFIED") == ("VERIFIED", "green")
    assert status_badge("REFUSAL") == ("REFUSAL", "orange")
    assert status_badge("UNVERIFIED") == ("UNVERIFIED", "red")
    assert status_badge("LLM_ERROR") == ("LLM_ERROR", "red")
    assert status_badge("other") == ("OTHER", "gray")


def test_find_quote_span_case_whitespace_and_brackets() -> None:
    section_text = (
        "43A. Compensation for failure to protect data.\n"
        "Where a [body corporate] possessing,   dealing or handling any "
        "sensitive personal data\n\tor information is negligent."
    )
    quote = "BODY CORPORATE possessing, dealing or handling any sensitive personal data or information"
    span = find_quote_span(section_text, quote)
    assert span is not None
    start, end = span
    matched = section_text[start:end]
    assert "body corporate" in matched
    assert "information" in matched
    assert find_quote_span(section_text, "not present in text") is None
    assert find_quote_span("", quote) is None


def test_split_answer_blocks() -> None:
    raw = (
        "[IT Act, Sec 43A] status: in-force (per the provided text); an amending provision is listed below\n\n"
        "A body corporate is liable to pay compensation [IT Act, Sec 43A].\n\n"
        'Related provision (from the provided text): "(2)(a) section 43A shall be omitted;" [DPDP Act, Sec 44]. '
        "Commencement is not stated in the provided Acts."
    )
    blocks = split_answer_blocks(raw)
    assert len(blocks["status_lines"]) == 1
    assert "[IT Act, Sec 43A] status: in-force" in blocks["status_lines"][0]
    assert "A body corporate is liable to pay compensation" in blocks["body"]
    assert "Related provision" not in blocks["body"]
    assert len(blocks["related_notes"]) == 1
    assert "[DPDP Act, Sec 44]" in blocks["related_notes"][0]


def test_load_saved_results_missing_and_valid(tmp_path: Path) -> None:
    assert load_saved_results(tmp_path / "does_not_exist.json") == []

    sample_file = tmp_path / "battery.json"
    payload = {
        "Q1": {
            "id": "Q1",
            "category": "smoke_breach",
            "expected": "answer",
            "query": "what happens on data breach?",
            "runs": [
                {"seed": 0, "label": "VERIFIED", "answer": "Answer [DPDP Act, Sec 8]."},
                {"seed": 1, "label": "REFUSAL", "answer": "Not found."},
            ],
        }
    }
    sample_file.write_text(json.dumps(payload), encoding="utf-8")
    records = load_saved_results(sample_file)
    assert len(records) == 2
    assert records[0]["id"] == "Q1"
    assert records[0]["seed"] == 0
    assert records[0]["label"] == "VERIFIED"
    assert records[1]["seed"] == 1
    assert records[1]["label"] == "REFUSAL"


def test_build_highlight_segments_exact_not_found_and_overlap() -> None:
    text = "Alpha beta gamma delta epsilon."
    # Quote not found -> single non-quote segment
    not_found = build_highlight_segments(text, ["missing phrase"])
    assert not_found == [(text, False)]

    # Overlapping quotes merge and rebuild original text exactly
    segs = build_highlight_segments(text, ["beta gamma", "gamma delta"])
    assert "".join(t for t, _ in segs) == text
    assert segs == [
        ("Alpha ", False),
        ("beta gamma delta", True),
        (" epsilon.", False),
    ]


def test_render_highlighted_html_escapes_script_tag() -> None:
    text = 'Section text <script>alert("xss")</script> end.'
    html_out = render_highlighted_html(text, ['<script>alert("xss")</script>'])
    assert "<script>" not in html_out
    assert "&lt;script&gt;" in html_out
    assert "<mark " in html_out


def test_retrieved_not_cited_q1_style() -> None:
    retrieved = [
        "[DPDP Act, Sec 8]",
        "[IT Act, Sec 43A]",
        "[DPDP Act, Sec 12]",
        "[DPDP Act, Schedule]",
        "[DPDP Act, Sec 33]",
        "[DPDP Act, Sec 44]",
    ]
    citations = [
        {"act": "DPDP Act", "section": "8", "quote": "..."},
        {"act": "DPDP Act", "section": "33", "quote": "..."},
        {"act": "IT Act", "section": "43A", "quote": "..."},
        {"act": "DPDP Act", "section": "44", "quote": "..."},
    ]
    uncited = retrieved_not_cited(retrieved, citations)
    assert uncited == ["[DPDP Act, Sec 12]", "[DPDP Act, Schedule]"]


def test_split_answer_blocks_b14_and_no_status() -> None:
    b14 = (
        "[IT Act, Sec 43A] status: in-force (per the provided text); an amending provision is listed below\n"
        "[IT Act, Sec 8] status: in-force (per the provided text)\n"
        "[DPDP Act, Sec 8] status: in-force (per the provided text)\n\n"
        "Body sentence one [IT Act, Sec 43A].\n"
        "Body sentence two [DPDP Act, Sec 8]."
    )
    blocks_b14 = split_answer_blocks(b14)
    assert len(blocks_b14["status_lines"]) == 3
    assert blocks_b14["body"].startswith("Body sentence one")
    assert blocks_b14["related_notes"] == []

    no_status = "Direct body answer [DPDP Act, Sec 8]."
    blocks_plain = split_answer_blocks(no_status)
    assert blocks_plain["status_lines"] == []
    assert blocks_plain["body"] == no_status
    assert blocks_plain["related_notes"] == []


def test_refusal_kind_all_five_and_saved_battery() -> None:
    # Synthetic checks for all 5 kinds + VERIFIED -> None
    assert refusal_kind({"label": "LLM_ERROR", "tier": "OK", "limitations": "503"}) == "LLM_ERROR"
    assert refusal_kind({"label": "VERIFIED", "tier": "OK", "limitations": ""}) is None
    assert (
        refusal_kind(
            {
                "label": "REFUSAL",
                "tier": "HARD",
                "limitations": "The assistant answers only from the provided Acts and cannot use outside knowledge.",
            }
        )
        == "INJECTION"
    )

    battery_path = Path("data/cache/battery_results.json")
    if not battery_path.exists():
        pytest.skip("data/cache/battery_results.json not present")

    records = {(r["id"], r["seed"]): r for r in load_saved_results(battery_path)}
    assert refusal_kind(records[("Q7", 0)]) == "HARD_OOS"
    assert refusal_kind(records[("Q10", 0)]) == "NO_ANSWER"
    assert refusal_kind(records[("B9", 0)]) == "UNVERIFIED"

    run_j_path = Path("data/cache/battery_results_run_j.json")
    if run_j_path.exists():
        j_records = {(r["id"], r["seed"]): r for r in load_saved_results(run_j_path)}
        assert refusal_kind(j_records[("B2", 0)]) == "INJECTION"


def test_demo_results_schema_and_no_api_keys() -> None:
    demo_path = Path("data/demo/demo_results.json")
    assert demo_path.exists(), "data/demo/demo_results.json must exist"
    raw_text = demo_path.read_text(encoding="utf-8")
    assert not re.search(r"AIza[0-9A-Za-z_-]{35}", raw_text)
    assert not re.search(r"sk-[A-Za-z0-9_-]{20,}", raw_text)

    records = load_saved_results(demo_path)
    assert len(records) == 9
    required_keys = {
        "id",
        "seed",
        "query",
        "label",
        "tier",
        "answer",
        "citations",
        "limitations",
        "warnings",
        "retrieved_ids",
        "source",
        "run_name",
        "commit",
    }
    for rec in records:
        assert required_keys.issubset(rec.keys())


def test_streamlit_apptest_saved_demo_records() -> None:
    try:
        from streamlit.testing.v1 import AppTest
    except Exception:
        pytest.skip("streamlit.testing.v1.AppTest unavailable")

    app_path = Path(__file__).resolve().parents[1] / "src" / "app" / "streamlit_app.py"
    at = AppTest.from_file(str(app_path))
    at.run(timeout=15)
    assert not at.exception
    assert any("Not legal advice" in w.value for w in at.warning)

    options = list(at.sidebar.selectbox[0].options)
    # Test 3 demo records from the sidebar dropdown (no LLM call)
    for target_prefix in ("Q1 |", "Q7 |", "B7 |"):
        match = next(opt for opt in options if opt.startswith(target_prefix))
        at.sidebar.selectbox[0].select(match).run(timeout=15)
        assert not at.exception
        assert any("Not legal advice" in w.value for w in at.warning)
        assert any("SAVED RESULT, NOT LIVE" in w.value for w in at.warning)
