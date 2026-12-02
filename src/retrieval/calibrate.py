"""Calibrate low-confidence thresholds (vec_sim and term_overlap) on tests/calibration_queries.json.

Run from repository root:
    python -m src.retrieval.calibrate
"""

from __future__ import annotations

import json
from pathlib import Path

from src.retrieval.build_index import tokenize_bm25
from src.retrieval.search import LegalSearcher

CALIBRATION_PATH = Path("tests/calibration_queries.json")


def compute_term_overlap(query: str, doc_text: str) -> float:
    q_terms = set(tokenize_bm25(query))
    if not q_terms:
        return 0.0
    d_terms = set(tokenize_bm25(doc_text))
    return len(q_terms & d_terms) / len(q_terms)


def main() -> None:
    data = json.loads(CALIBRATION_PATH.read_text(encoding="utf-8"))
    searcher = LegalSearcher()

    records: list[dict] = []
    for label, queries in [("in_scope", data["in_scope"]), ("out_of_scope", data["out_of_scope"])]:
        for q in queries:
            resp = searcher.search(q, top_k=5)
            q_tokens = tokenize_bm25(q)
            bm25_scores = searcher.bm25.get_scores(q_tokens) if q_tokens else [0.0]
            best_bm25 = float(max(bm25_scores)) if len(bm25_scores) else 0.0
            bm25_norm = best_bm25 / (best_bm25 + 10.0) if best_bm25 > 0 else 0.0
            top_text = resp["results"][0]["text"] if resp["results"] else ""
            overlap = compute_term_overlap(q, top_text)
            records.append(
                {
                    "label": label,
                    "query": q,
                    "vec_sim": resp["best_vector_similarity"],
                    "bm25_norm": round(bm25_norm, 4),
                    "term_overlap": round(overlap, 4),
                }
            )

    in_recs = [r for r in records if r["label"] == "in_scope"]
    oos_recs = [r for r in records if r["label"] == "out_of_scope"]

    print(f"Calibrated on {len(in_recs)} in-scope and {len(oos_recs)} out-of-scope queries.")
    print(
        f"In-scope vec_sim:  min={min(r['vec_sim'] for r in in_recs):.4f}, "
        f"median={sorted(r['vec_sim'] for r in in_recs)[len(in_recs)//2]:.4f}, "
        f"max={max(r['vec_sim'] for r in in_recs):.4f}"
    )
    print(
        f"OOS vec_sim:       min={min(r['vec_sim'] for r in oos_recs):.4f}, "
        f"median={sorted(r['vec_sim'] for r in oos_recs)[len(oos_recs)//2]:.4f}, "
        f"max={max(r['vec_sim'] for r in oos_recs):.4f}"
    )
    print(
        f"In-scope overlap:  min={min(r['term_overlap'] for r in in_recs):.4f}, "
        f"max={max(r['term_overlap'] for r in in_recs):.4f}"
    )
    print(
        f"OOS overlap:       min={min(r['term_overlap'] for r in oos_recs):.4f}, "
        f"max={max(r['term_overlap'] for r in oos_recs):.4f}"
    )

    print("\n=== SINGLE-THRESHOLD TABLE (vec_sim < T) ===")
    print(f"{'T':>6} | {'False Refusals (in-scope)':>26} | {'Misses (OOS accepted)':>22}")
    print("-" * 62)
    for t in [0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85]:
        fr = sum(1 for r in in_recs if r["vec_sim"] < t)
        ms = sum(1 for r in oos_recs if r["vec_sim"] >= t)
        print(f"{t:6.2f} | {fr:3d}/{len(in_recs):<22d} | {ms:3d}/{len(oos_recs)}")

    print("\n=== COMBINED RULE GRID (vec_sim < T1 OR term_overlap < T2) ===")
    best_candidates = []
    for t1 in [0.55, 0.60, 0.65, 0.68, 0.70, 0.72, 0.75]:
        for t2 in [0.15, 0.20, 0.25, 0.30, 0.35, 0.40]:
            fr = sum(1 for r in in_recs if r["vec_sim"] < t1 or r["term_overlap"] < t2)
            ms = sum(1 for r in oos_recs if r["vec_sim"] >= t1 and r["term_overlap"] >= t2)
            total_err = fr + ms
            best_candidates.append((total_err, fr, ms, t1, t2))

    best_candidates.sort()
    print("Top 5 (T1, T2) combinations by total errors (false_refusals + misses):")
    for err, fr, ms, t1, t2 in best_candidates[:5]:
        print(f"  T1={t1:.2f}, T2={t2:.2f} -> total_err={err} (false_refusals={fr}/{len(in_recs)}, misses={ms}/{len(oos_recs)})")

    print("\n=== PER-QUERY SCORES (sorted by vec_sim) ===")
    for r in sorted(records, key=lambda x: x["vec_sim"]):
        print(
            f"  [{r['label']:12s}] vec={r['vec_sim']:.4f} bm25={r['bm25_norm']:.4f} "
            f"ovlp={r['term_overlap']:.2f} | {r['query']}"
        )


if __name__ == "__main__":
    main()
