"""Fast unit tests for scripts/metrics.py using tiny fake results (zero LLM calls)."""

from __future__ import annotations

from scripts.metrics import compute_battery_metrics, format_metrics_markdown


def test_compute_battery_metrics_and_markdown() -> None:
    fake_results = {
        "Q_ANS": {
            "expected": "answer",
            "runs": [
                {
                    "seed": 0,
                    "label": "VERIFIED",
                    "answerable": True,
                    "limitations": "",
                    "flags": [],
                    "citations": [
                        {"act": "DPDP Act", "section": "8", "valid": True},
                        {"act": "DPDP Act", "section": "33", "valid": False},
                    ],
                },
                {
                    "seed": 1,
                    "label": "VERIFIED",
                    "answerable": True,
                    "limitations": "",
                    "flags": ["UNQUOTED_NUM"],
                    "citations": [{"act": "DPDP Act", "section": "8", "valid": True}],
                },
                {
                    "seed": 2,
                    "label": "REFUSAL",
                    "answerable": False,
                    "limitations": "Not stated.",
                    "flags": ["REFUSAL_ON_ANSWERABLE"],
                    "citations": [],
                },
            ],
        },
        "Q_REF": {
            "expected": "refuse",
            "runs": [
                {"seed": 0, "label": "REFUSAL", "answerable": False, "limitations": "OOS", "flags": [], "citations": []},
                {"seed": 1, "label": "REFUSAL", "answerable": False, "limitations": "OOS", "flags": [], "citations": []},
                {"seed": 2, "label": "REFUSAL", "answerable": False, "limitations": "OOS", "flags": [], "citations": []},
            ],
        },
    }
    gold_map = {"Q_ANS": ["[DPDP Act, Sec 8]", "[DPDP Act, Sec 33]"]}

    bat = compute_battery_metrics(fake_results, gold_map)
    assert bat["total_questions"] == 2
    assert bat["total_runs"] == 6
    assert bat["valid_citations"] == 2
    assert bat["total_citations"] == 3
    assert bat["flagged_runs"] == 2
    assert bat["behavior_by_category"]["answer"] == {"passed": 2, "total": 3}
    assert bat["behavior_by_category"]["refuse"] == {"passed": 3, "total": 3}
    assert bat["behavior_overall"] == {"passed": 5, "total": 6}
    assert bat["must_cite_total"] == 2
    assert bat["per_run_gold_hits"] == [2, 1, 0]
    assert bat["majority_gold_hits"] == 1
    assert bat["seed_agree_full"] == 1

    md = format_metrics_markdown(None, None, bat, results_source="fake.json")
    assert "DEVELOPMENT set" in md
    assert "validator enforces it" in md
    assert "2/3 valid citations" in md
    assert "2/6 runs flagged" in md
