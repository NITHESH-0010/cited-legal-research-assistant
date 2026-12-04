"""Fast unit tests for src/app/ui_helpers.py (no streamlit or LLM calls)."""

from __future__ import annotations

import json
from pathlib import Path

from src.app.ui_helpers import (
    find_quote_span,
    load_saved_results,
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
