"""Compute and report Day 5 evaluation metrics from saved results and local retrieval.

Zero LLM calls. Reads data/eval/battery_results_run_j.json, tests/gold_sections.json,
tests/retrieval_cases.json, and tests/paraphrase_queries.json; prints and writes METRICS.md.

Run from repository root:
    python -m scripts.metrics
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from typing import Any

from scripts.battery import (
    _canon_cit_id,
    check_behavior,
    compute_seed_metrics,
    load_gold_sections,
)

DEFAULT_RESULTS_PATH = Path("data/eval/battery_results_run_j.json")
DEFAULT_GOLD_PATH = Path("tests/gold_sections.json")
DEFAULT_RETRIEVAL_PATH = Path("tests/retrieval_cases.json")
DEFAULT_PARAPHRASE_PATH = Path("tests/paraphrase_queries.json")
DEFAULT_OUT_PATH = Path("METRICS.md")


def evaluate_retrieval_cases(cases: list[dict[str, Any]], searcher: Any) -> dict[str, Any]:
    """Compute hit@1/3/5, recall@5, bucketed & true MRR, and out-of-scope accuracy."""
    in_scope = [c for c in cases if not c.get("out_of_scope", False)]
    out_of_scope = [c for c in cases if c.get("out_of_scope", False)]

    hits = {1: 0, 3: 0, 5: 0}
    recalls_at_5: list[float] = []
    bucket_mrrs: list[float] = []
    true_mrrs: list[float] = []

    for c in in_scope:
        resp = searcher.search(c["query"], top_k=5)
        got = [(r["act_name"], r["section_number"]) for r in resp["results"]]
        expected_list = [(e["act_name"], e["section_number"]) for e in c["expected"]]
        expected_set = set(expected_list)

        matched_bucket = None
        for k in (1, 3, 5):
            if any(pair in expected_set for pair in got[:k]):
                hits[k] += 1
                if matched_bucket is None:
                    matched_bucket = k

        true_rank = next((idx + 1 for idx, pair in enumerate(got[:5]) if pair in expected_set), None)
        found_in_5 = [pair for pair in expected_list if pair in got[:5]]
        recalls_at_5.append(len(found_in_5) / len(expected_list) if expected_list else 0.0)
        bucket_mrrs.append(1.0 / matched_bucket if matched_bucket is not None else 0.0)
        true_mrrs.append(1.0 / true_rank if true_rank is not None else 0.0)

    oos_ok = 0
    for c in out_of_scope:
        resp = searcher.search(c["query"], top_k=5)
        if resp.get("low_confidence") is True:
            oos_ok += 1

    n = len(in_scope)
    return {
        "n": n,
        "hit@1": hits[1] / n if n else 0.0,
        "hit@3": hits[3] / n if n else 0.0,
        "hit@5": hits[5] / n if n else 0.0,
        "hits": hits,
        "recall@5": sum(recalls_at_5) / n if n else 0.0,
        "mrr": sum(bucket_mrrs) / n if n else 0.0,
        "true_mrr": sum(true_mrrs) / n if n else 0.0,
        "oos_ok": oos_ok,
        "oos_total": len(out_of_scope),
    }


def _check_strict_behavior(expected: str, run: dict[str, Any], qid: str) -> bool:
    """Strict behavior: for answer/caveat, a REFUSAL is a FAIL."""
    label = run.get("label", "")
    answerable = bool(run.get("answerable", False))
    lims = (run.get("limitations") or "").strip()
    if expected == "answer":
        return label == "VERIFIED" and answerable
    if expected == "caveat":
        return label == "VERIFIED" and bool(lims)
    return check_behavior(expected, run, qid)


def compute_battery_metrics(
    results_data: dict[str, Any],
    gold_map: dict[str, list[str]],
) -> dict[str, Any]:
    """Compute lenient & strict behavior, citation validity (after retry & first-attempt), refusals, gold, and seed agreement."""
    valid_cits = 0
    total_cits = 0
    flagged_runs = 0
    total_runs = 0

    verified_runs = 0
    verified_retried = 0
    refusal_deterministic = 0
    refusal_model = 0
    refusal_on_answerable = 0
    answerable_total = 0

    cat_counts: dict[str, dict[str, int]] = {
        "answer": {"passed": 0, "total": 0},
        "caveat": {"passed": 0, "total": 0},
        "refuse": {"passed": 0, "total": 0},
    }
    strict_cat_counts: dict[str, dict[str, int]] = {
        "answer": {"passed": 0, "total": 0},
        "caveat": {"passed": 0, "total": 0},
        "refuse": {"passed": 0, "total": 0},
    }

    agree_full = 0
    total_questions = len(results_data)

    must_cite_total = 0
    per_run_hits: list[int] = []
    majority_hits = 0

    for qid, entry in results_data.items():
        expected = entry.get("expected", "answer")
        runs = entry.get("runs", [])

        sm = compute_seed_metrics(runs)
        if runs and sm["label_agreement"] == f"{len(runs)}/{len(runs)}":
            agree_full += 1

        for r in runs:
            total_runs += 1
            label = r.get("label", "")
            tier = r.get("tier", "")
            if r.get("flags"):
                flagged_runs += 1
            for c in r.get("citations", []):
                total_cits += 1
                if c.get("valid"):
                    valid_cits += 1

            if label == "VERIFIED":
                verified_runs += 1
                attempts = r.get("attempts") or []
                if attempts and attempts[0].get("label") != "VERIFIED":
                    verified_retried += 1
                elif not attempts and int(r.get("retries", 0)) > 0:
                    verified_retried += 1

            if label == "REFUSAL":
                if tier == "HARD":
                    refusal_deterministic += 1
                else:
                    refusal_model += 1

            if expected in ("answer", "caveat"):
                answerable_total += 1
                if label == "REFUSAL":
                    refusal_on_answerable += 1

            if expected in cat_counts:
                cat_counts[expected]["total"] += 1
                strict_cat_counts[expected]["total"] += 1
                if check_behavior(expected, r, qid):
                    cat_counts[expected]["passed"] += 1
                if _check_strict_behavior(expected, r, qid):
                    strict_cat_counts[expected]["passed"] += 1

        if qid in gold_map:
            must = gold_map[qid]
            must_cite_total += len(must)
            while len(per_run_hits) < len(runs):
                per_run_hits.append(0)
            hit_counts = {m: 0 for m in must}
            for r_idx, r in enumerate(runs):
                cited = {_canon_cit_id(c["act"], c["section"]) for c in r.get("citations", [])}
                for m in must:
                    if m in cited:
                        per_run_hits[r_idx] += 1
                        hit_counts[m] += 1
            thresh = 2 if len(runs) >= 3 else 1
            majority_hits += sum(1 for cnt in hit_counts.values() if cnt >= thresh)

    overall_passed = sum(v["passed"] for v in cat_counts.values())
    overall_total = sum(v["total"] for v in cat_counts.values())
    strict_passed = sum(v["passed"] for v in strict_cat_counts.values())
    strict_total = sum(v["total"] for v in strict_cat_counts.values())

    return {
        "total_questions": total_questions,
        "total_runs": total_runs,
        "valid_citations": valid_cits,
        "total_citations": total_cits,
        "citation_validity_rate": (valid_cits / total_cits) if total_cits else 0.0,
        "verified_runs": verified_runs,
        "verified_retried": verified_retried,
        "first_attempt_verified": verified_runs - verified_retried,
        "flagged_runs": flagged_runs,
        "flagged_run_rate": (flagged_runs / total_runs) if total_runs else 0.0,
        "refusal_deterministic": refusal_deterministic,
        "refusal_model": refusal_model,
        "refusal_on_answerable": refusal_on_answerable,
        "answerable_total": answerable_total,
        "behavior_by_category": cat_counts,
        "behavior_overall": {"passed": overall_passed, "total": overall_total},
        "strict_behavior_by_category": strict_cat_counts,
        "strict_behavior_overall": {"passed": strict_passed, "total": strict_total},
        "must_cite_total": must_cite_total,
        "per_run_gold_hits": per_run_hits,
        "majority_gold_hits": majority_hits,
        "seed_agree_full": agree_full,
    }


def _git_code_state_note() -> str:
    try:
        out = subprocess.check_output(
            ["git", "diff", "--stat", "49dae4d", "HEAD", "--", "src/llm", "src/validate", "src/retrieval"],
            text=True,
            encoding="utf-8",
        ).strip()
        return out if out else "no changes"
    except Exception:
        return "unavailable"


def format_metrics_markdown(
    ret_title: dict[str, Any] | None,
    ret_para: dict[str, Any] | None,
    bat: dict[str, Any],
    results_source: str = "data/eval/battery_results_run_j.json",
    code_diff_stat: str | None = None,
) -> str:
    """Format METRICS.md with exact definitions, side-by-side lenient/strict metrics, and caveats."""
    diff_note = code_diff_stat if code_diff_stat is not None else "no changes"
    lines = [
        "# Evaluation Metrics (Day 5 Run G)",
        "",
        f"**Saved battery source:** `{results_source}` (`{bat['total_questions']}` questions x `3` seeds = `{bat['total_runs']}` runs, zero live LLM calls).",
        f"**Code state:** Battery produced at commit `49dae4d`; `git diff --stat 49dae4d HEAD -- src/llm src/validate src/retrieval`: `{diff_note}`.",
        "",
        "> [!IMPORTANT]",
        "> **Development set & validator caveats:**",
        "> - The `25` battery questions (`tests/battery_questions.json`) were used while tuning prompts and heuristics across Runs G–J, so they are a **DEVELOPMENT set, not a held-out test set**.",
        "> - **Citation validity is high partly because the validator enforces it** (`src/validate/citations.py` retries once on invalid citations/quotes and otherwise replaces the response with a safe `UNVERIFIED` refusal).",
        "",
        "## 1. Metric Definitions",
        "- **`hit@k` (`k=1,3,5`):** Fraction of in-scope queries where at least one expected section appears in the top-`k` retrieved results.",
        "- **`recall@5`:** Mean fraction of expected sections for each query found in the top-`5` retrieved results.",
        "- **`MRR` (bucketed 1/3/5 vs true rank):** `METRICS.md` reports `src/retrieval/evaluate_retrieval.py`'s bucketed `1/3/5` MRR (`1/1`, `1/3`, or `1/5` for ranks `1`, `2–3`, `4–5`) alongside true-rank MRR (`1/rank`, used in `DAY2_REPORT.md` where paraphrase MRR was `0.5167`).",
        "- **Citation validity (after retry):** `valid citations / total citations` across final validated runs; **first-attempt valid share** is the fraction of `VERIFIED` runs whose `attempts[0]` already passed (`label == VERIFIED`).",
        "- **Flagged run share:** `runs with >= 1 post-hoc flag / total runs` (`scripts/battery.py` flags).",
        "- **Behavior accuracy (lenient vs strict):** Lenient (`check_behavior`) counts `REFUSAL` as passing for `caveat`; **strict** treats any `REFUSAL` on `expected=answer` or `expected=caveat` as a FAIL.",
        "- **Refusals (deterministic vs model):** Deterministic (`tier=HARD`, 0 LLM calls) vs model (`tier!=HARD`, LLM returned `answerable=false`).",
        "- **Gold coverage (`must_cite`):** Fraction of locked gold sections (`tests/gold_sections.json`) cited per run (`Run 1/2/3`) and in `>= 2/3` runs.",
        "- **Seed label agreement:** Fraction of questions where all `3` seeds (`0, 1, 2`) produced the same verification label (`3/3`).",
        "",
        "## 2. Retrieval Metrics (Local Index, No LLM)",
        "",
        "| Benchmark | In-Scope n | hit@1 | hit@3 | hit@5 | recall@5 | MRR (bucketed 1/3/5) | MRR (true rank) | OOS |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]

    if ret_title is not None:
        lines.append(
            f"| Section-title (`tests/retrieval_cases.json`) | {ret_title['n']} | "
            f"{ret_title['hit@1']*100:.1f}% | {ret_title['hit@3']*100:.1f}% | {ret_title['hit@5']*100:.1f}% | "
            f"{ret_title['recall@5']*100:.1f}% | {ret_title['mrr']:.4f} | {ret_title['true_mrr']:.4f} | "
            f"{ret_title['oos_ok']}/{ret_title['oos_total']} |"
        )
    if ret_para is not None:
        lines.append(
            f"| Paraphrase (`tests/paraphrase_queries.json`) | {ret_para['n']} | "
            f"{ret_para['hit@1']*100:.1f}% | {ret_para['hit@3']*100:.1f}% | {ret_para['hit@5']*100:.1f}% | "
            f"{ret_para['recall@5']*100:.1f}% | {ret_para['mrr']:.4f} | {ret_para['true_mrr']:.4f} | n/a |"
        )

    bc = bat["behavior_by_category"]
    bo = bat["behavior_overall"]
    sc = bat["strict_behavior_by_category"]
    so = bat["strict_behavior_overall"]
    mc = bat["must_cite_total"]
    pr = bat["per_run_gold_hits"]
    maj = bat["majority_gold_hits"]
    vr = bat["verified_runs"]
    fa = bat["first_attempt_verified"]
    rt = bat["verified_retried"]

    def _pct(num: int, den: int) -> str:
        return f"{(num / den * 100):.1f}%" if den else "0.0%"

    lines.extend(
        [
            "",
            "## 3. Generation, Citation & Refusal Metrics (Saved Run J Battery)",
            "",
            "| Metric | Value | Detail |",
            "|---|---|---|",
            f"| Citation validity (after retry) | {_pct(bat['valid_citations'], bat['total_citations'])} | {bat['valid_citations']}/{bat['total_citations']} valid citations |",
            f"| First-attempt valid share (`VERIFIED` runs) | {_pct(fa, vr)} | {fa}/{vr} first-attempt `VERIFIED`; retry rate {_pct(rt, vr)} ({rt}/{vr}) |",
            f"| Runs with >= 1 flag | {_pct(bat['flagged_runs'], bat['total_runs'])} | {bat['flagged_runs']}/{bat['total_runs']} runs flagged |",
            f"| Behavior accuracy — lenient (`answer` / `caveat` / `refuse`) | {_pct(bc['answer']['passed'], bc['answer']['total'])} / {_pct(bc['caveat']['passed'], bc['caveat']['total'])} / {_pct(bc['refuse']['passed'], bc['refuse']['total'])} | Overall lenient: {_pct(bo['passed'], bo['total'])} ({bo['passed']}/{bo['total']}) |",
            f"| Behavior accuracy — strict (`answer` / `caveat` / `refuse`) | {_pct(sc['answer']['passed'], sc['answer']['total'])} / {_pct(sc['caveat']['passed'], sc['caveat']['total'])} / {_pct(sc['refuse']['passed'], sc['refuse']['total'])} | Overall strict: {_pct(so['passed'], so['total'])} ({so['passed']}/{so['total']}); refusal on answerable: {bat['refusal_on_answerable']}/{bat['answerable_total']} |",
            f"| Refusals (deterministic vs model) | {bat['refusal_deterministic']} vs {bat['refusal_model']} | {bat['refusal_deterministic']} deterministic (`HARD`), {bat['refusal_model']} model (`{bat['refusal_deterministic'] + bat['refusal_model']}` total) |",
            f"| Gold coverage (`must_cite`, Run 1/2/3) | "
            + " / ".join(_pct(h, mc) for h in pr)
            + " | "
            + " / ".join(f"{h}/{mc}" for h in pr)
            + " |",
            f"| Gold coverage (`>=2/3` runs) | {_pct(maj, mc)} | {maj}/{mc} gold sections |",
            f"| Seed label agreement (`3/3`) | {_pct(bat['seed_agree_full'], bat['total_questions'])} | {bat['seed_agree_full']}/{bat['total_questions']} questions |",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Compute and write METRICS.md (zero LLM calls).")
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS_PATH)
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD_PATH)
    parser.add_argument("--retrieval", type=Path, default=DEFAULT_RETRIEVAL_PATH)
    parser.add_argument("--paraphrase", type=Path, default=DEFAULT_PARAPHRASE_PATH)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_PATH)
    args = parser.parse_args()

    from src.retrieval.search import LegalSearcher

    searcher = LegalSearcher()
    ret_title = evaluate_retrieval_cases(json.loads(args.retrieval.read_text(encoding="utf-8")), searcher)
    ret_para = evaluate_retrieval_cases(json.loads(args.paraphrase.read_text(encoding="utf-8")), searcher)

    results_data = json.loads(args.results.read_text(encoding="utf-8"))
    gold_map = load_gold_sections(args.gold)
    bat = compute_battery_metrics(results_data, gold_map)
    diff_note = _git_code_state_note()

    md = format_metrics_markdown(
        ret_title,
        ret_para,
        bat,
        results_source=str(args.results).replace("\\", "/"),
        code_diff_stat=diff_note,
    )
    args.out.write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
