"""End-to-end smoke test over 8 questions with the .env-configured LLM provider.

Not part of pytest. Skips cleanly if LLM_PROVIDER=mock or no API key is set.
Run from repository root:
    python -m scripts.smoke_llm
"""

from __future__ import annotations

from src.llm.answer import generate_answer
from src.llm.client import LLMClient
from src.retrieval.search import LegalSearcher

SMOKE_QUESTIONS = [
    "my company leaked customer data, what happens to us?",
    "someone broke into my laptop and copied my files",
    "can I ask a company to delete my personal data?",
    "what happens if a company ignores the data protection board's order?",
    "what is section 66A",
    "section 43A",
    "how do I bake a chocolate cake at home?",
    "section 8 of the RTI Act",
]


def main() -> None:
    client = LLMClient()
    if client.provider == "mock" or not client._api_key:
        print(
            f"Skipping live smoke test: LLM_PROVIDER={client.provider!r} "
            "(set a live provider and LLM_API_KEY in .env to run)."
        )
        return

    searcher = LegalSearcher()
    print(f"Running smoke test with provider={client.provider}, model={client.model}\n")
    print(f"{'Question':<58} | {'Tier':<4} | {'Ans':<5} | {'Valid/Inv':<9} | {'Ret'}")
    print("-" * 92)
    for q in SMOKE_QUESTIONS:
        res = generate_answer(q, searcher=searcher, client=client, k=8)
        cits = res["citation_results"]
        valid_cnt = sum(1 for c in cits if c["valid"])
        inv_cnt = len(cits) - valid_cnt
        q_short = (q[:55] + "...") if len(q) > 58 else q
        print(
            f"{q_short:<58} | {res['tier']:<4} | {str(res['answerable']):<5} | "
            f"{valid_cnt}/{inv_cnt:<7} | {res['retries']}"
        )


if __name__ == "__main__":
    main()
