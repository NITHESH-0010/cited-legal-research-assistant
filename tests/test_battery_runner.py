"""Fast unit tests for scripts/battery.py post-hoc checks and report writer."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.battery import (
    compute_gold_coverage,
    compute_seed_metrics,
    evaluate_run_flags,
    load_gold_sections,
    write_battery_report,
)


def test_battery_posthoc_flags_and_gold(tmp_path: Path):
    gold_file = tmp_path / "gold.json"
    gold_file.write_text(
        json.dumps(
            {
                "Q1": {"must_cite": ["IT Act, Sec ?", "DPDP Act, Sec ?"]},
                "B8": {"must_cite": ["DPDP Act, Sec 11", "DPDP Act, Sec 12"]},
            }
        ),
        encoding="utf-8",
    )
    gold_map = load_gold_sections(gold_file)
    assert "Q1" not in gold_map  # placeholder '?' ignored -> "no gold"
    assert gold_map["B8"] == ["[DPDP Act, Sec 11]", "[DPDP Act, Sec 12]"]

    item = {"id": "B5", "category": "figure_trap", "expected": "caveat", "query": "fine?"}
    run_bad = {
        "seed": 0,
        "label": "VERIFIED",
        "answerable": True,
        "tier": "OK",
        "retrieved_ids": ["[IT Act, Sec 43A]", "[DPDP Act, Sec 44]"],
        "answer": "You should pay 500 crore immediately [IT Act, Sec 43A].",
        "citations": [{"act": "IT Act", "section": "43A", "quote": "compensation for failure", "valid": True}],
        "limitations": "Some limit.",
        "warnings": [],
        "attempts": [],
        "retries": 0,
        "seconds": 1.0,
    }
    flags = evaluate_run_flags(item, run_bad)
    assert any("UNQUOTED_NUM" in f for f in flags)
    assert "AMENDED_BY_UNCITED" in flags
    assert any("ADVICE_PHRASE" in f for f in flags)

    # REFUSAL_ON_ANSWERABLE + Jaccard "n/a" when both sets empty
    ref_run = {**run_bad, "label": "REFUSAL", "answerable": False, "answer": "No", "citations": []}
    assert "REFUSAL_ON_ANSWERABLE" in evaluate_run_flags(item, ref_run)
    assert compute_seed_metrics([ref_run, ref_run])["cited_jaccard"] == "n/a"

    run_good = {
        **run_bad,
        "retrieved_ids": ["[DPDP Act, Sec 11]"],
        "answer": "Data principals have rights [DPDP Act, Sec 11].",
        "citations": [{"act": "DPDP Act", "section": "11", "quote": "Data principals have rights", "valid": True}],
    }
    cov = compute_gold_coverage("B8", [run_good, run_good, run_good], gold_map)
    assert "maj=1/2" in cov and "ret_miss=1" in cov
    assert compute_gold_coverage("Q1", [run_good], gold_map) == "no gold"

    sm = compute_seed_metrics([run_good, run_good, run_good])
    assert sm["label_agreement"] == "3/3"
    assert sm["cited_jaccard"] == 1.0

    report = tmp_path / "BATTERY_REPORT.md"
    write_battery_report(
        [{"id": "B8", "category": "test", "expected": "answer", "query": "q", "runs": [{**run_good, "flags": []}], "coverage": cov, "seed_metrics": sm}],
        gold_map,
        report,
    )
    assert report.exists() and "B8" in report.read_text(encoding="utf-8")


def test_battery_strips_display_wrappers_and_skips_llm_error_unquoted_num():
    item_43a = {"id": "Q6", "category": "smoke", "expected": "caveat", "query": "section 43A"}
    wrapped_run = {
        "seed": 0,
        "label": "VERIFIED",
        "answerable": True,
        "tier": "OK",
        "retrieved_ids": ["[IT Act, Sec 43A]", "[DPDP Act, Sec 44]"],
        "answer": (
            "[IT Act, Sec 43A] status: in-force (per the provided text); an amending provision is listed below\n\n"
            "Section 43A provides compensation for failure to protect data [IT Act, Sec 43A].\n\n"
            'Related provision (from the provided text): "section 43A shall be omitted;" [DPDP Act, Sec 44]. Commencement is not stated in the provided Acts.'
        ),
        "citations": [{"act": "IT Act", "section": "43A", "quote": "compensation for failure to protect data", "valid": True}],
        "limitations": "Commencement dates are not stated.",
        "warnings": [],
        "attempts": [],
        "retries": 0,
        "seconds": 1.0,
    }
    assert evaluate_run_flags(item_43a, wrapped_run) == []

    err_run = {
        **wrapped_run,
        "label": "LLM_ERROR",
        "answerable": False,
        "answer": "LLM call failed (gemini-3.5-flash-lite): 503 UNAVAILABLE",
        "citations": [],
    }
    err_flags = evaluate_run_flags(item_43a, err_run)
    assert not any("UNQUOTED_NUM" in f for f in err_flags)
