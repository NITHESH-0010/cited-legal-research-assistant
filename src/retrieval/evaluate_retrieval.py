"""Evaluate Day 2 retrieval against tests/retrieval_cases.json.

Run from repository root:
    python -m src.retrieval.evaluate_retrieval
"""

from __future__ import annotations

import json
from pathlib import Path

from src.retrieval.search import LegalSearcher

CASES_PATH = Path("tests/retrieval_cases.json")


def evaluate() -> None:
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    searcher = LegalSearcher()

    in_scope = [c for c in cases if not c["out_of_scope"]]
    out_of_scope = [c for c in cases if c["out_of_scope"]]

    hits = {1: 0, 3: 0, 5: 0}
    failures = []

    for c in in_scope:
        resp = searcher.search(c["query"], top_k=5)
        got = [(r["act_name"], r["section_number"]) for r in resp["results"]]
        expected = {(e["act_name"], e["section_number"]) for e in c["expected"]}

        matched_at = None
        for k in (1, 3, 5):
            if any(pair in expected for pair in got[:k]):
                hits[k] += 1
                if matched_at is None:
                    matched_at = k

        if matched_at is None:
            failures.append({"case": c, "got": got, "best_vec_sim": resp["best_vector_similarity"]})

    n = len(in_scope)
    print("=== RETRIEVAL EVALUATION (IN-SCOPE) ===")
    print(f"  Cases evaluated: {n}")
    for k in (1, 3, 5):
        print(f"  hit@{k}: {hits[k]}/{n} ({hits[k] / n * 100:.1f}%)")

    print("\n=== OUT-OF-SCOPE LOW-CONFIDENCE CHECK ===")
    oos_ok = 0
    for c in out_of_scope:
        resp = searcher.search(c["query"], top_k=5)
        ok = resp["low_confidence"] is True
        if ok:
            oos_ok += 1
        print(
            f"  [{ 'PASS' if ok else 'FAIL' }] {c['id']}: "
            f"low_confidence={resp['low_confidence']}, best_vec_sim={resp['best_vector_similarity']}"
        )
    print(f"  Out-of-scope accuracy: {oos_ok}/{len(out_of_scope)}")

    print("\n=== FAILED IN-SCOPE CASES ===")
    if not failures:
        print("  None.")
    else:
        for f in failures:
            print(f"  [FAIL] {f['case']['id']}: {f['case']['query']!r}")
            print(f"    expected: {f['case']['expected']}")
            print(f"    got top-5: {f['got']} (best_vec_sim={f['best_vec_sim']})")


if __name__ == "__main__":
    evaluate()
