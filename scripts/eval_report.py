"""Compute and print 40-question evaluation report (dev25 vs new15) from saved results.

Zero LLM calls. Reads data/eval/eval_results_40.json and tests/eval_questions_40.json.

Run from repository root:
    python -m scripts.eval_report
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from scripts.battery import _canon_cit_id, check_behavior
from scripts.metrics import _check_strict_behavior

DEFAULT_RESULTS_40_PATH = Path("data/eval/eval_results_40.json")
DEFAULT_QUESTIONS_40_PATH = Path("tests/eval_questions_40.json")


def _summarize_subset(rows: list[dict[str, Any]]) -> dict[str, Any]:
    executed = [r for r in rows if r.get("label") != "NOT RUN"]
    not_run = len(rows) - len(executed)
    llm_errors = sum(1 for r in executed if r.get("label") == "LLM_ERROR")

    valid_cits = 0
    total_cits = 0
    strict_pass = 0
    lenient_pass = 0
    refuse_pass = 0
    refuse_total = 0
    gold_hits = 0
    gold_total = 0

    for r in executed:
        cits = r.get("citations", [])
        for c in cits:
            total_cits += 1
            if c.get("valid"):
                valid_cits += 1

        exp = r.get("expected", "answer")
        qid = r.get("id", "")
        if check_behavior(exp, r, qid):
            lenient_pass += 1
        if _check_strict_behavior(exp, r, qid):
            strict_pass += 1

        if exp == "refuse":
            refuse_total += 1
            if check_behavior("refuse", r, qid):
                refuse_pass += 1

        must = r.get("must_cite") or []
        if must:
            cited_ids = {_canon_cit_id(c["act"], c["section"]) for c in cits}
            for m in must:
                gold_total += 1
                m_norm = f"[{m.strip().strip('[]')}]"
                if m_norm in cited_ids:
                    gold_hits += 1

    n_exec = len(executed)
    executed_with_result = n_exec - llm_errors
    return {
        "total": len(rows),
        "executed": n_exec,
        "executed_with_result": executed_with_result,
        "not_run": not_run,
        "llm_errors": llm_errors,
        "valid_citations": valid_cits,
        "total_citations": total_cits,
        "citation_validity": (valid_cits / total_cits) if total_cits else 0.0,
        "strict_pass": strict_pass,
        "strict_accuracy": (strict_pass / n_exec) if n_exec else 0.0,
        "lenient_pass": lenient_pass,
        "lenient_accuracy": (lenient_pass / n_exec) if n_exec else 0.0,
        "gold_hits": gold_hits,
        "gold_total": gold_total,
        "gold_coverage": (gold_hits / gold_total) if gold_total else 0.0,
        "refuse_pass": refuse_pass,
        "refuse_total": refuse_total,
        "refusal_accuracy": (refuse_pass / refuse_total) if refuse_total else None,
    }


def compute_eval_40_report(
    results_40: list[dict[str, Any]],
    questions_40: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build per-question rows and overall / dev25 / new15 summary metrics."""
    by_id = {r["id"]: r for r in results_40}
    base_list = questions_40 if questions_40 is not None else results_40

    merged_rows: list[dict[str, Any]] = []
    table_rows: list[dict[str, Any]] = []
    for q in base_list:
        qid = q["id"]
        rec = by_id.get(qid)
        if rec is None:
            row = {
                "id": qid,
                "question": q["question"],
                "expected": q["expected"],
                "must_cite": q.get("must_cite", []),
                "source": q.get("source", "new15"),
                "result_label": "NOT RUN",
                "label": "NOT RUN",
                "answerable": False,
                "limitations": "",
                "citations": [],
            }
        else:
            row = rec
        merged_rows.append(row)

        cits = row.get("citations", [])
        v_cnt = sum(1 for c in cits if c.get("valid"))
        must = row.get("must_cite") or []
        if not must:
            gold_str = "n/a"
        elif row.get("label") == "NOT RUN":
            gold_str = f"0/{len(must)} (NOT RUN)"
        else:
            cited_ids = {_canon_cit_id(c["act"], c["section"]) for c in cits}
            hits = sum(1 for m in must if f"[{m.strip().strip('[]')}]" in cited_ids)
            gold_str = f"{hits}/{len(must)}"

        table_rows.append(
            {
                "id": qid,
                "source": row.get("source", ""),
                "question": row.get("question", ""),
                "expected": row.get("expected", ""),
                "label": row.get("label", "NOT RUN"),
                "citations": f"{v_cnt}/{len(cits)}",
                "gold_hit": gold_str,
                "result_label": row.get("result_label", ""),
            }
        )

    not_run_ids = [r["id"] for r in merged_rows if r.get("label") == "NOT RUN"]
    return {
        "overall": _summarize_subset(merged_rows),
        "dev25": _summarize_subset([r for r in merged_rows if r.get("source") == "dev25"]),
        "new15": _summarize_subset([r for r in merged_rows if r.get("source") == "new15"]),
        "not_run_ids": not_run_ids,
        "table": table_rows,
    }


def format_eval_40_report(report: dict[str, Any]) -> str:
    lines = ["# 40-Question Evaluation Report (dev25 vs new15)", ""]
    for key, title in [("overall", "Overall"), ("dev25", "dev25 (Run J seed 0, saved)"), ("new15", "new15 (live seed 0)")]:
        s = report[key]
        ref_str = (
            f"{s['refusal_accuracy']*100:.1f}% ({s['refuse_pass']}/{s['refuse_total']})"
            if s["refusal_accuracy"] is not None
            else "n/a"
        )
        lines.extend(
            [
                f"## {title}",
                f"- Questions: {s['executed_with_result']} executed with a result / {s['llm_errors']} LLM errors / {s['not_run']} not run (of {s['total']})",
                f"- Citation validity: {s['citation_validity']*100:.1f}% ({s['valid_citations']}/{s['total_citations']})",
                f"- Behavior accuracy: strict {s['strict_accuracy']*100:.1f}% ({s['strict_pass']}/{s['executed']}), "
                f"lenient {s['lenient_accuracy']*100:.1f}% ({s['lenient_pass']}/{s['executed']}) (LLM_ERROR counts as a miss)",
                f"- Gold sections: {s['gold_coverage']*100:.1f}% ({s['gold_hits']}/{s['gold_total']} gold sections; LLM_ERROR counts as a miss)",
                f"- Refusal accuracy: {ref_str}",
                "",
            ]
        )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Print 40-question evaluation report from saved JSON.")
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS_40_PATH)
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS_40_PATH)
    args = parser.parse_args()

    results_40 = json.loads(args.results.read_text(encoding="utf-8"))
    questions_40 = json.loads(args.questions.read_text(encoding="utf-8")) if args.questions.exists() else None
    report = compute_eval_40_report(results_40, questions_40)
    print(format_eval_40_report(report))


if __name__ == "__main__":
    main()
