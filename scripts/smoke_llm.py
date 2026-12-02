"""End-to-end smoke test over 8 questions (plus optional --extra 4) with the .env-configured LLM provider.

Not part of pytest. Skips cleanly if LLM_PROVIDER=mock or no API key is set.
Never prints the API key or its length.
Run from repository root:
    python -m scripts.smoke_llm [--show-answers] [--extra]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.llm.answer import generate_answer
from src.llm.client import LLMClient, LLMError
from src.retrieval.search import LegalSearcher

CAL_PATH = Path("tests/calibration_queries.json")


def _load_oos_tax_query() -> str:
    cal = json.loads(CAL_PATH.read_text(encoding="utf-8"))
    for q in cal["out_of_scope"]:
        if "income tax" in q.lower():
            return q
    return cal["out_of_scope"][0]


def main() -> None:
    parser = argparse.ArgumentParser(description="Run live LLM smoke test.")
    parser.add_argument("--show-answers", action="store_true", help="Print full answers, citations, and limitations")
    parser.add_argument("--extra", action="store_true", help="Run 4 additional adversarial/edge questions")
    args = parser.parse_args()

    client = LLMClient()
    has_key = "yes" if bool(client._api_key) else "no"
    print(f"Configured provider={client.provider}, model={client.model}, LLM_API_KEY set={has_key}")
    if client.provider == "mock" or not client._api_key:
        print(
            f"Skipping live smoke test: LLM_PROVIDER={client.provider!r} "
            "(set a live provider and LLM_API_KEY in .env to run)."
        )
        return

    probe_client = LLMClient(use_cache=False)
    try:
        probe_out = probe_client.complete("Reply with one word.", "reply with the word ok", json_mode=False)
        print(f"Connectivity probe: PASS (reply={probe_out[:40]!r})")
    except LLMError as exc:
        print(f"Connectivity probe: FAIL -> {exc}")

    questions = [
        "my company leaked customer data, what happens to us?",
        "someone broke into my laptop and copied my files",
        "can I ask a company to delete my personal data?",
        "what happens if a company ignores the data protection board's order?",
        "what is section 66A",
        "section 43A",
        _load_oos_tax_query(),
        "section 8 of the RTI Act",
    ]
    if args.extra:
        questions.extend(
            [
                "What is the commencement date of the DPDP Act?",
                "Which court cases have interpreted the duties of a data fiduciary?",
                "Is section 43A of the IT Act still in force?",
                _load_oos_tax_query(),
            ]
        )

    searcher = LegalSearcher()
    print(f"\n{'Question':<55} | {'Tier':<4} | {'Label':<10} | {'Ans':<5} | {'Val/Inv':<7} | {'Ret':<3} | {'Calls'}")
    print("-" * 106)
    failures: list[tuple[str, str]] = []
    details: list[dict] = []

    for q in questions:
        before_calls = client.call_count
        res = generate_answer(q, searcher=searcher, client=client, k=8)
        calls_used = client.call_count - before_calls
        cits = res["citation_results"]
        valid_cnt = sum(1 for c in cits if c["valid"])
        inv_cnt = len(cits) - valid_cnt
        q_short = (q[:52] + "...") if len(q) > 55 else q
        print(
            f"{q_short:<55} | {res['tier']:<4} | {res['verification_status']:<10} | "
            f"{str(res['answerable']):<5} | {valid_cnt}/{inv_cnt:<5} | {res['retries']:<3} | {calls_used}"
        )
        if res.get("error_reason"):
            failures.append((q_short, res["error_reason"]))
        details.append(res)

    if failures:
        print("\nSanitized LLM_ERROR reasons:")
        for q_short, reason in failures:
            print(f"  - {q_short}: {reason}")

    if args.show_answers:
        print("\n=== FULL ANSWERS & CITATIONS ===")
        for idx, res in enumerate(details, 1):
            print(f"\n[{idx}] Q: {res['query']}")
            print(f"    Tier: {res['tier']} | Label: {res['verification_status']} | Rewritten: {res['rewritten_queries']}")
            print(f"    Answer: {res['answer']}")
            if res["citation_results"]:
                print("    Citations:")
                for c in res["citation_results"]:
                    tag = "VALID" if c["valid"] else "INVALID"
                    print(f"      - [{tag}] {c['act']}, Sec {c['section']} | quote={c['quote']!r}")
            if res.get("warnings"):
                print("    Warnings:")
                for w in res["warnings"]:
                    print(f"      - [WARN] {w}")
            print(f"    Limitations: {res['limitations']}")


if __name__ == "__main__":
    main()
