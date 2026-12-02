"""CLI for hybrid legal search over IT Act 2000 and DPDP Act 2023.

Run from repository root:
    python -m src.retrieval.cli "your question" [--k 5] [--act it|dpdp] [--include-omitted]
"""

from __future__ import annotations

import argparse

from src.retrieval.config import LOW_CONFIDENCE_OVERLAP_THRESHOLD, LOW_CONFIDENCE_VEC_THRESHOLD
from src.retrieval.search import LegalSearcher


def main() -> None:
    parser = argparse.ArgumentParser(description="Search IT Act 2000 and DPDP Act 2023.")
    parser.add_argument("query", help="Legal question or section reference")
    parser.add_argument("--k", type=int, default=5, help="Number of results (default: 5)")
    parser.add_argument("--act", choices=["it", "dpdp"], default=None, help="Filter to one Act")
    parser.add_argument(
        "--include-omitted",
        action="store_true",
        help="Include omitted sections in hybrid search",
    )
    args = parser.parse_args()

    searcher = LegalSearcher()
    resp = searcher.search(
        args.query,
        top_k=args.k,
        act=args.act,
        include_omitted=args.include_omitted,
    )

    print(f"\nQuery: {resp['query']}")
    if resp["act_filter"]:
        print(f"Act filter: {resp['act_filter']}")
    if resp.get("out_of_corpus_act"):
        print(f"Out-of-corpus Act detected: {resp['out_of_corpus_act']}")
    print(
        f"Best vector similarity: {resp['best_vector_similarity']} (threshold={LOW_CONFIDENCE_VEC_THRESHOLD}) | "
        f"Top term overlap: {resp.get('top_term_overlap')} (threshold={LOW_CONFIDENCE_OVERLAP_THRESHOLD})"
    )
    if resp["low_confidence"]:
        print("[WARNING] LOW CONFIDENCE: query may be outside the scope of the provided Acts.")
    print("-" * 72)

    for rank, r in enumerate(resp["results"], start=1):
        snippet = r["snippet"].replace("\n", " ")[:200]
        print(
            f"[{rank}] {r['act_name']} | Sec {r['section_number']} — {r['section_title']}\n"
            f"    status={r['status']} | match={r['match_type']} | score={r['score']} | vec_sim={r['vector_similarity']}\n"
            f"    snippet: {snippet!r}"
        )
        if r.get("status_note"):
            print(f"    status_note: {r['status_note']}")


if __name__ == "__main__":
    main()
