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
                    "tier": "OK",
                    "answerable": True,
                    "limitations": "",
                    "flags": [],
                    "attempts": [{"label": "VERIFIED"}],
                    "citations": [
                        {"act": "DPDP Act", "section": "8", "valid": True},
                        {"act": "DPDP Act", "section": "33", "valid": False},
                    ],
                },
                {
                    "seed": 1,
                    "label": "VERIFIED",
                    "tier": "OK",
                    "answerable": True,
                    "limitations": "",
                    "flags": ["UNQUOTED_NUM"],
                    "attempts": [{"label": "UNVERIFIED"}, {"label": "VERIFIED"}],
                    "citations": [{"act": "DPDP Act", "section": "8", "valid": True}],
                },
                {
                    "seed": 2,
                    "label": "REFUSAL",
                    "tier": "SOFT",
                    "answerable": False,
                    "limitations": "Not stated.",
                    "flags": ["REFUSAL_ON_ANSWERABLE"],
                    "attempts": [{"label": "REFUSAL"}],
                    "citations": [],
                },
            ],
        },
        "Q_CAV": {
            "expected": "caveat",
            "runs": [
                {
                    "seed": 0,
                    "label": "REFUSAL",
                    "tier": "SOFT",
                    "answerable": False,
                    "limitations": "Not stated.",
                    "flags": ["REFUSAL_ON_ANSWERABLE"],
                    "attempts": [{"label": "REFUSAL"}],
                    "citations": [],
                }
            ],
        },
        "Q_REF": {
            "expected": "refuse",
            "runs": [
                {"seed": 0, "label": "REFUSAL", "tier": "HARD", "answerable": False, "limitations": "OOS", "flags": [], "citations": []},
                {"seed": 1, "label": "REFUSAL", "tier": "SOFT", "answerable": False, "limitations": "OOS", "flags": [], "citations": []},
                {"seed": 2, "label": "REFUSAL", "tier": "HARD", "answerable": False, "limitations": "OOS", "flags": [], "citations": []},
            ],
        },
    }
    gold_map = {"Q_ANS": ["[DPDP Act, Sec 8]", "[DPDP Act, Sec 33]"]}

    bat = compute_battery_metrics(fake_results, gold_map)
    assert bat["total_questions"] == 3
    assert bat["total_runs"] == 7
    assert bat["valid_citations"] == 2
    assert bat["total_citations"] == 3
    assert bat["verified_runs"] == 2
    assert bat["verified_retried"] == 1
    assert bat["first_attempt_verified"] == 1
    assert bat["flagged_runs"] == 3
    assert bat["refusal_deterministic"] == 2
    assert bat["refusal_model"] == 3
    assert bat["refusal_on_answerable"] == 2
    assert bat["answerable_total"] == 4
    # Lenient counts Q_CAV REFUSAL as pass; strict counts it as fail
    assert bat["behavior_overall"] == {"passed": 6, "total": 7}
    assert bat["strict_behavior_overall"] == {"passed": 5, "total": 7}
    assert bat["must_cite_total"] == 2
    assert bat["per_run_gold_hits"] == [2, 1, 0]
    assert bat["majority_gold_hits"] == 1
    assert bat["seed_agree_full"] == 2

    md = format_metrics_markdown(None, None, bat, results_source="fake.json", code_diff_stat="no changes")
    assert "DEVELOPMENT set" in md
    assert "validator enforces it" in md
    assert "after retry" in md
    assert "refusal on answerable: 2/4" in md
    assert "2 deterministic (`HARD`), 3 model" in md
    assert "no changes" in md
