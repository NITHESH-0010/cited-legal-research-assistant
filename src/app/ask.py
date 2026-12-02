"""CLI to ask cited legal questions over IT Act 2000 and DPDP Act 2023.

Run from repository root:
    python -m src.app.ask "question" [--show-context]
"""

from __future__ import annotations

import argparse

from src.llm.answer import build_llm_context, generate_answer
from src.llm.client import get_default_client
from src.retrieval.search import LegalSearcher


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask a cited legal question.")
    parser.add_argument("query", help="Plain-English legal question or section reference")
    parser.add_argument("--show-context", action="store_true", help="Print full LLM context")
    args = parser.parse_args()

    client = get_default_client()
    searcher = LegalSearcher()
    res = generate_answer(args.query, searcher=searcher, client=client, k=8)

    print(f"\nProvider/Model: {client.provider} / {client.model}")
    print(f"Tier: {res['tier']} | Answerable: {res['answerable']} | Status: {res['verification_status']} | Retries: {res['retries']}")
    if res.get("error_reason"):
        print(f"Error: {res['error_reason']}")
    if res["rewritten_queries"]:
        print(f"Rewritten queries: {res['rewritten_queries']}")
    print("-" * 72)
    print(f"Answer:\n{res['answer']}\n")

    if res["citation_results"]:
        print("Citations:")
        for c in res["citation_results"]:
            status_tag = "VALID" if c["valid"] else "INVALID"
            print(f"  - [{status_tag}] {c['act']}, Sec {c['section']} ({c['reason']})")
            print(f"    quote: {c['quote']!r}")
    elif res["validation_failures"]:
        print("Validation failures:")
        for f in res["validation_failures"]:
            print(f"  - {f}")

    if res.get("warnings"):
        print("\nWarnings:")
        for w in res["warnings"]:
            print(f"  - [WARN] {w}")

    if res["limitations"]:
        print(f"\nLimitations: {res['limitations']}")

    ctx = res["context"]
    print("\nSources used:")
    for r in ctx["sections"]:
        print(f"  - {r['act_name']} | Sec {r['section_number']} — {r['section_title']} ({r['status']}, {r['match_type']})")
    for r in ctx.get("related_sections", []):
        extra = f", amended_by target={r.get('amended_target')}" if r.get("amended_by") else ""
        print(f"  - [related] {r['act_name']} | Sec {r['section_number']} — {r['section_title']} ({r['status']}{extra})")

    if args.show_context:
        print("\n--- FULL CONTEXT ---")
        print(build_llm_context(ctx, searcher.sections_by_key))

    print("\nDisclaimer: This tool is for informational purposes only and is NOT legal advice.")


if __name__ == "__main__":
    main()
