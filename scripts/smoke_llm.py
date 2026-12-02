"""End-to-end smoke test over 8 questions with the .env-configured LLM provider.

Not part of pytest. Skips cleanly if LLM_PROVIDER=mock or no API key is set.
Run from repository root:
    python -m scripts.smoke_llm
"""

from __future__ import annotations

import json
from pathlib import Path

from src.llm.answer import generate_answer
from src.llm.client import LLMClient
from src.retrieval.search import LegalSearcher

CAL_PATH = Path("tests/calibration_queries.json")


def _load_oos_tax_query() -> str:
    cal = json.loads(CAL_PATH.read_text(encoding="utf-8"))
    for q in cal["out_of_scope"]:
        if "income tax" in q.lower():
            return q
    return cal["out_of_scope"][0]


def main() -> None:
    client = LLMClient()
    print(f"Configured provider={client.provider}, model={client.model}")
    if client.provider == "mock" or not client._api_key:
        print(
            f"Skipping live smoke test: LLM_PROVIDER={client.provider!r} "
            "(set a live provider and LLM_API_KEY in .env to run)."
        )
        return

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

    searcher = LegalSearcher()
    print(f"\n{'Question':<55} | {'Tier':<4} | {'Label':<10} | {'Ans':<5} | {'Val/Inv':<7} | {'Ret':<3} | {'Calls'}")
    print("-" * 106)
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


if __name__ == "__main__":
    main()
