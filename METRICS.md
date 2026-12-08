# Evaluation Metrics (Day 5 Run G)

**Saved battery source:** `data/eval/battery_results_run_j.json` (`25` questions x `3` seeds = `75` runs, zero live LLM calls).
**Code state:** Battery produced at commit `49dae4d`; `git diff --stat 49dae4d HEAD -- src/llm src/validate src/retrieval`: `no changes`.

> [!IMPORTANT]
> **Development set & validator caveats:**
> - The `25` battery questions (`tests/battery_questions.json`) were used while tuning prompts and heuristics across Runs G–J, so they are a **DEVELOPMENT set, not a held-out test set**.
> - **Citation validity is high partly because the validator enforces it** (`src/validate/citations.py` retries once on invalid citations/quotes and otherwise replaces the response with a safe `UNVERIFIED` refusal).

## 1. Metric Definitions
- **`hit@k` (`k=1,3,5`):** Fraction of in-scope queries where at least one expected section appears in the top-`k` retrieved results.
- **`recall@5`:** Mean fraction of expected sections for each query found in the top-`5` retrieved results.
- **`MRR` (bucketed 1/3/5 vs true rank):** `METRICS.md` reports `src/retrieval/evaluate_retrieval.py`'s bucketed `1/3/5` MRR (`1/1`, `1/3`, or `1/5` for ranks `1`, `2–3`, `4–5`) alongside true-rank MRR (`1/rank`, used in `DAY2_REPORT.md` where paraphrase MRR was `0.5167`).
- **Citation validity (after retry):** `valid citations / total citations` across final validated runs; **first-attempt valid share** is the fraction of `VERIFIED` runs whose `attempts[0]` already passed (`label == VERIFIED`).
- **Flagged run share:** `runs with >= 1 post-hoc flag / total runs` (`scripts/battery.py` flags).
- **Behavior accuracy (lenient vs strict):** Lenient (`check_behavior`) counts `REFUSAL` as passing for `caveat`; **strict** treats any `REFUSAL` on `expected=answer` or `expected=caveat` as a FAIL.
- **Refusals (deterministic vs model):** Deterministic (`tier=HARD`, 0 LLM calls) vs model (`tier!=HARD`, LLM returned `answerable=false`).
- **Gold coverage (`must_cite`):** Fraction of locked gold sections (`tests/gold_sections.json`) cited per run (`Run 1/2/3`) and in `>= 2/3` runs.
- **Seed label agreement:** Fraction of questions where all `3` seeds (`0, 1, 2`) produced the same verification label (`3/3`).

## 2. Retrieval Metrics (Local Index, No LLM)

| Benchmark | In-Scope n | hit@1 | hit@3 | hit@5 | recall@5 | MRR (bucketed 1/3/5) | MRR (true rank) | OOS |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Section-title (`tests/retrieval_cases.json`) | 10 | 100.0% | 100.0% | 100.0% | 95.0% | 1.0000 | 1.0000 | 2/2 |
| Paraphrase (`tests/paraphrase_queries.json`) | 12 | 33.3% | 66.7% | 91.7% | 48.5% | 0.4944 | 0.5167 | n/a |

## 3. Generation, Citation & Refusal Metrics (Saved Run J Battery)

| Metric | Value | Detail |
|---|---|---|
| Citation validity (after retry) | 100.0% | 121/121 valid citations |
| First-attempt valid share (`VERIFIED` runs) | 88.2% | 45/51 first-attempt `VERIFIED`; retry rate 11.8% (6/51) |
| Runs with >= 1 flag | 13.3% | 10/75 runs flagged |
| Behavior accuracy — lenient (`answer` / `caveat` / `refuse`) | 96.7% / 100.0% / 100.0% | Overall lenient: 98.7% (74/75) |
| Behavior accuracy — strict (`answer` / `caveat` / `refuse`) | 96.7% / 91.7% / 100.0% | Overall strict: 96.0% (72/75); refusal on answerable: 3/54 |
| Refusals (deterministic vs model) | 9 vs 15 | 9 deterministic (`HARD`), 15 model (`24` total) |
| Gold coverage (`must_cite`, Run 1/2/3) | 81.2% / 84.4% / 81.2% | 26/32 / 27/32 / 26/32 |
| Gold coverage (`>=2/3` runs) | 81.2% | 26/32 gold sections |
| Seed label agreement (`3/3`) | 92.0% | 23/25 questions |
