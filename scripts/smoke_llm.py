"""End-to-end smoke test over 8 questions (plus optional --extra 4) with the .env-configured LLM provider.

Not part of pytest. Skips cleanly if LLM_PROVIDER=mock or no API key is set.
Never prints the API key or its length.
Run from repository root:
    python -m scripts.smoke_llm [--show-answers] [--extra]
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

from src.llm.answer import generate_answer
from src.llm.client import LLMClient, LLMError
from src.retrieval.query_utils import parse_direct_mentions
from src.retrieval.search import LegalSearcher
from src.validate.citations import format_citation_id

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
    parser.add_argument("--extra", action="store_true", help="Run 3 additional adversarial/edge questions")
    parser.add_argument("--repeat", type=int, default=1, help="Repeat each selected question N times")
    parser.add_argument("--no-cache", action="store_true", help="Disable LLM disk cache")
    parser.add_argument("--timing", action="store_true", help="Disable cache and print per-question latency + summary")
    parser.add_argument(
        "--only",
        type=str,
        default="",
        help="Comma-separated 1-based question indices to run (e.g. 1,3,6,11)",
    )
    args = parser.parse_args()

    use_cache = not (args.no_cache or args.timing)
    client = LLMClient(use_cache=use_cache)
    has_key = "yes" if bool(client._api_key) else "no"
    print(
        f"Configured provider={client.provider}, model={client.model}, "
        f"LLM_API_KEY set={has_key}, use_cache={client.use_cache}"
    )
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
            ]
        )

    indexed_questions = list(enumerate(questions, start=1))
    if args.only.strip():
        wanted = {int(tok.strip()) for tok in args.only.split(",") if tok.strip()}
        indexed_questions = [(i, q) for i, q in indexed_questions if i in wanted]

    searcher = LegalSearcher()
    if args.repeat > 1:
        print(f"\n=== REPEAT BENCHMARK (N={args.repeat}, use_cache={client.use_cache}) ===")
        for q_idx, q in indexed_questions:
            print(f"\n[Q{q_idx}] {q}")
            run1_answer: str | None = None
            for r_idx in range(1, args.repeat + 1):
                if r_idx > 1 or q_idx != indexed_questions[0][0]:
                    # Keep well within free-tier RPM limits
                    time.sleep(3.0)
                before_calls = client.call_count
                res = generate_answer(q, searcher=searcher, client=client, k=8)
                calls_used = client.call_count - before_calls
                cits = res["citation_results"]
                valid_cnt = sum(1 for c in cits if c["valid"])
                total_cnt = len(cits)
                if r_idx == 1:
                    run1_answer = res["answer"]
                    identical = True
                else:
                    identical = res["answer"] == run1_answer
                print(
                    f"  Run {r_idx}: label={res['verification_status']} | "
                    f"citations={valid_cnt}/{total_cnt} | identical_to_run_1={identical} | "
                    f"retries={res['retries']} | calls={calls_used}"
                )
        return

    header = f"\n{'Question':<55} | {'Tier':<4} | {'Label':<10} | {'Ans':<5} | {'Val/Inv':<7} | {'Ret':<3} | {'Calls':<5}"
    if args.timing:
        header += " | Sec"
    print(header)
    print("-" * (114 if args.timing else 106))
    failures: list[tuple[str, str]] = []
    details: list[tuple[int, dict]] = []
    llm_path_times: list[float] = []
    direct_times: list[float] = []
    total_t0 = time.perf_counter()

    for q_idx, q in indexed_questions:
        before_calls = client.call_count
        t0 = time.perf_counter()
        res = generate_answer(q, searcher=searcher, client=client, k=8)
        elapsed = time.perf_counter() - t0
        calls_used = client.call_count - before_calls
        cits = res["citation_results"]
        valid_cnt = sum(1 for c in cits if c["valid"])
        inv_cnt = len(cits) - valid_cnt
        q_short = (q[:52] + "...") if len(q) > 55 else q
        row = (
            f"{q_short:<55} | {res['tier']:<4} | {res['verification_status']:<10} | "
            f"{str(res['answerable']):<5} | {valid_cnt}/{inv_cnt:<5} | {res['retries']:<3} | {calls_used:<5}"
        )
        if args.timing:
            row += f" | {elapsed:.2f}s"
            if res["tier"] != "HARD":
                if parse_direct_mentions(q):
                    direct_times.append(elapsed)
                else:
                    llm_path_times.append(elapsed)
        print(row)
        if res.get("error_reason"):
            failures.append((q_short, res["error_reason"]))
        details.append((q_idx, res))

    total_elapsed = time.perf_counter() - total_t0
    if args.timing:
        print(f"\nTotal elapsed: {total_elapsed:.2f}s")
        if llm_path_times:
            print(
                f"LLM-path questions (n={len(llm_path_times)}): "
                f"median={statistics.median(llm_path_times):.2f}s, max={max(llm_path_times):.2f}s"
            )
        if direct_times:
            print(
                f"Direct-lookup questions (n={len(direct_times)}): "
                f"median={statistics.median(direct_times):.2f}s, max={max(direct_times):.2f}s"
            )

    if failures:
        print("\nSanitized LLM_ERROR reasons:")
        for q_short, reason in failures:
            print(f"  - {q_short}: {reason}")

    if args.show_answers:
        print("\n=== FULL ANSWERS & CITATIONS ===")
        for idx, res in details:
            print(f"\n[{idx}] Q: {res['query']}")
            print(f"    Tier: {res['tier']} | Label: {res['verification_status']} | Rewritten: {res['rewritten_queries']}")
            print(f"    Answer: {res['answer']}")
            if res["citation_results"]:
                print("    Citations:")
                for c in res["citation_results"]:
                    tag = "VALID" if c["valid"] else "INVALID"
                    cit_label = format_citation_id(c["act"], c["section"])
                    print(f"      - [{tag}] {cit_label} | quote={c['quote']!r}")
            if res.get("retries", 0) > 0 and res.get("attempts"):
                print("    Attempt history:")
                for att in res["attempts"]:
                    print(f"      Attempt {att['attempt']} [{att['label']}]:")
                    if att.get("failures"):
                        for f in att["failures"]:
                            print(f"        - failure: {f}")
                    if att.get("warnings"):
                        for w in att["warnings"]:
                            print(f"        - warning: {w}")
                    print(f"        - raw: {att['raw']}")
            if res.get("warnings"):
                print("    Warnings:")
                for w in res["warnings"]:
                    print(f"      - [WARN] {w}")
            print(f"    Limitations: {res['limitations']}")


if __name__ == "__main__":
    main()
