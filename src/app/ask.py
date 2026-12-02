"""CLI to ask cited legal questions over IT Act 2000 and DPDP Act 2023.

Run from repository root:
    python -m src.app.ask "question" [--show-context]
"""

from __future__ import annotations

import argparse

from src.llm.answer import build_llm_context, generate_answer
from src.llm.client import get_default_client
from src.retrieval.search import LegalSearcher
from src.validate.citations import format_citation_id, format_section_ref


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
            cit_label = format_citation_id(c["act"], c["section"])
            print(f"  - [{status_tag}] {cit_label} ({c['reason']})")
            print(f"    quote: {c['quote']!r}")
    elif res["validation_failures"]:
        print("Validation failures:")
        for f in res["validation_failures"]:
            print(f"  - {f}")

    if res.get("retries", 0) > 0 and res.get("attempts"):
        print("\nAttempt history:")
        for att in res["attempts"]:
            print(f"  Attempt {att['attempt']} [{att['label']}]:")
            if att.get("failures"):
                for f in att["failures"]:
                    print(f"    - failure: {f}")
            if att.get("warnings"):
                for w in att["warnings"]:
                    print(f"    - warning: {w}")
            print(f"    - raw: {att['raw']}")

    if res.get("warnings"):
        print("\nWarnings:")
        for w in res["warnings"]:
            print(f"  - [WARN] {w}")

    if res["limitations"]:
        print(f"\nLimitations: {res['limitations']}")

    ctx = res["context"]
    print("\nSources used:")
    for r in ctx["sections"]:
        sec_ref = format_section_ref(r["section_number"])
        print(f"  - {r['act_name']} | {sec_ref} — {r['section_title']} ({r['status']}, {r['match_type']})")
    for r in ctx.get("related_sections", []):
        sec_ref = format_section_ref(r["section_number"])
        extra = f", amended_by target={r.get('amended_target')}" if r.get("amended_by") else ""
        print(f"  - [related] {r['act_name']} | {sec_ref} — {r['section_title']} ({r['status']}{extra})")

    if args.show_context:
        print("\n--- FULL CONTEXT ---")
        print(build_llm_context(ctx, searcher.sections_by_key))

    print("\nDisclaimer: This tool is for informational purposes only and is NOT legal advice.")


if __name__ == "__main__":
    main()
