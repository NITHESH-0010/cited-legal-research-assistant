# Evaluation Metrics (Day 5 Run F)

**Saved battery source:** `data/eval/battery_results_run_j.json` (`25` questions x `3` seeds = `75` runs, zero live LLM calls).

> [!IMPORTANT]
> **Development set & validator caveats:**
> - The `25` battery questions (`tests/battery_questions.json`) were used while tuning prompts and heuristics across Runs G–J, so they are a **DEVELOPMENT set, not a held-out test set**.
> - **Citation validity is high partly because the validator enforces it** (`src/validate/citations.py` retries once on invalid citations/quotes and otherwise replaces the response with a safe `UNVERIFIED` refusal).

## 1. Metric Definitions
- **`hit@k` (`k=1,3,5`):** Fraction of in-scope queries where at least one expected section appears in the top-`k` retrieved results.
- **`recall@5`:** Mean fraction of expected sections for each query found in the top-`5` retrieved results.
- **`MRR` (Mean Reciprocal Rank):** Mean of `1 / rank` of the first expected section in top-`5` (`0` if none in top-`5`).
- **Citation validity:** `valid citations / total citations` across all runs in the saved battery.
- **Flagged run share:** `runs with >= 1 post-hoc flag / total runs` (`scripts/battery.py` flags: `LOW_QUOTE_OVERLAP`, `REFUSAL_ON_ANSWERABLE`, `UNQUOTED_NUM`, `AMENDED_BY_UNCITED`, `ADVICE_PHRASE`, `BEHAVIOR_MISMATCH`).
- **Refusal / behavior accuracy (`check_behavior`):** Fraction of runs matching expected behavior per category: `answer` (`VERIFIED` + `answerable=True`), `caveat` (`VERIFIED` with non-empty `limitations`, or `REFUSAL`), `refuse` (`REFUSAL`, or `VERIFIED` with `limitations` on `B13`).
- **Gold coverage (`must_cite`):** Fraction of locked gold sections (`tests/gold_sections.json`) cited by the model per run (`Run 1/2/3`) and in `>= 2/3` runs.
- **Seed label agreement:** Fraction of questions where all `3` seeds (`0, 1, 2`) produced the same verification label (`3/3`).

## 2. Retrieval Metrics (Local Index, No LLM)

| Benchmark | In-Scope n | hit@1 | hit@3 | hit@5 | recall@5 | MRR | OOS |
|---|---:|---:|---:|---:|---:|---:|---|
| Section-title (`tests/retrieval_cases.json`) | 10 | 100.0% | 100.0% | 100.0% | 95.0% | 1.0000 | 2/2 |
| Paraphrase (`tests/paraphrase_queries.json`) | 12 | 33.3% | 66.7% | 91.7% | 48.5% | 0.4944 | n/a |

## 3. Generation, Citation & Refusal Metrics (Saved Run J Battery)

| Metric | Value | Detail |
|---|---|---|
| Citation validity | 100.0% | 121/121 valid citations |
| Runs with >= 1 flag | 13.3% | 10/75 runs flagged |
| Behavior accuracy (`answer`) | 96.7% | 29/30 runs |
| Behavior accuracy (`caveat`) | 100.0% | 24/24 runs |
| Behavior accuracy (`refuse`) | 100.0% | 21/21 runs |
| Behavior accuracy (overall) | 98.7% | 74/75 runs |
| Gold coverage (`must_cite`, Run 1/2/3) | 81.2% / 84.4% / 81.2% | 26/32 / 27/32 / 26/32 |
| Gold coverage (`>=2/3` runs) | 81.2% | 26/32 gold sections |
| Seed label agreement (`3/3`) | 92.0% | 23/25 questions |
