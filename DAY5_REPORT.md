# Day 5 Report — Evaluation Metrics, Packaging & Clean-Machine Verification

## 1. Objective of Day 5
Compute and document reproducible evaluation metrics from saved results and local retrieval (zero live LLM calls), clean up test stubs, pin `requirements.txt`, rewrite `README.md` and `SKILL.md` for clean-machine review, and verify a clean-machine zip delivery.

## 2. Evaluation Metrics (from `METRICS.md`)
Source: `data/eval/battery_results_run_j.json` (`25` questions x `3` seeds = `75` runs, produced at commit `49dae4d`; `git diff --stat 49dae4d HEAD -- src/llm src/validate src/retrieval`: `no changes`).

> **Caveats:** The `25` battery questions (`tests/battery_questions.json`) were used while tuning prompts across Runs G–J (**development set, not held-out**), and citation validity is high partly because `src/validate/citations.py` enforces it (retrying once and otherwise replacing with `UNVERIFIED`).

- **Retrieval (local index, no LLM):**
  - Section-title (`n=10` in-scope, `2` OOS): `hit@1 = 100.0%`, `hit@3 = 100.0%`, `hit@5 = 100.0%`, `recall@5 = 95.0%`, `MRR (bucketed 1/3/5) = 1.0000`, `MRR (true rank) = 1.0000`, OOS `2/2`.
  - Paraphrase (`n=12` in-scope): `hit@1 = 33.3%`, `hit@3 = 66.7%`, `hit@5 = 91.7%`, `recall@5 = 48.5%`, `MRR (bucketed 1/3/5) = 0.4944`, `MRR (true rank) = 0.5167`.
- **Generation, Citation & Refusal (75 saved runs):**
  - Citation validity (after retry): `100.0%` (`121/121` valid citations).
  - First-attempt valid share (`VERIFIED` runs): `88.2%` (`45/51` first-attempt `VERIFIED`; retry rate `11.8%`, `6/51`).
  - Runs with `>= 1` flag: `13.3%` (`10/75`).
  - Behavior accuracy (lenient): `98.7%` (`74/75`: `answer` `29/30`, `caveat` `24/24`, `refuse` `21/21`).
  - Behavior accuracy (strict, `REFUSAL` on `answer`/`caveat` = FAIL): `96.0%` (`72/75`: `answer` `29/30`, `caveat` `22/24`, `refuse` `21/21`; `refusal on answerable: 3/54`).
  - Refusals split: `9` deterministic (`tier=HARD`, 0 LLM calls) vs `15` model (`24` total).
  - Gold coverage (`must_cite=32`): Run 1 `81.2%` (`26/32`), Run 2 `84.4%` (`27/32`), Run 3 `81.2%` (`26/32`), `>=2/3` runs `81.2%` (`26/32`).
  - Seed label agreement (`3/3`): `92.0%` (`23/25` questions).

## 3. What Was Verified
- Pinned all `10` direct dependencies in `requirements.txt` inside a fresh temporary venv outside the repo (`65 passed, 2 deselected in 14.65s`, prior to adding `tests/test_security_scan.py`).
- Removed `10` unused `stub.search` lambdas with undefined `s43a`/`s8` in `tests/test_llm_and_validator.py`; added `tests/test_metrics.py` and `tests/test_security_scan.py`.
- Security scan fix: an earlier `python -m scripts.security_scan` run reported `FAIL` because commits `2d26d4a031a69c37f604529e44b1ff115746e57b` and `638068293f34c5a2e0c3b02689c49c4e83c625f6` contained the documented placeholder `LLM_API_KEY=your_key_here` in git history (`SKILL.md`). Added an allowlist in `scripts/security_scan.py` for `""` and `"your_key_here"` (keeping `google_aiza`, `sk_prefix`, and exact `env_llm_api_key_value` active) plus `tests/test_security_scan.py`; `python -m scripts.security_scan` now returns `SECURITY SCAN: PASS` (`0` findings across tracked files, cache, and git history).
- Clean-machine zip delivery test (fresh folder + fresh venv + fresh HF cache on the developer's own Windows PC, Python 3.12.0, mock provider; not a different computer): `pip install` (`588.78s`), `build_index` (`82.41s` total / `61.44s` build, `128.4 MB` HF cache), headless `streamlit run` (`Local URL: http://localhost:8597`).
- Final measured test counts (`LLM_PROVIDER=mock`):
  - **Unzipped package (`clean_test_2`, reusing `clean_test` venv):** fast `pytest -q` `65 passed, 1 skipped, 2 deselected` (`34.42s` first / `30.67s` second); full `pytest -m "slow or not slow" -q` after `build_index` `67 passed, 1 skipped in 50.53s` (`1` skipped because `data/cache/battery_results.json` is gitignored and absent from the zip).
  - **Full git repo (`.venv`):** fast `pytest -q` `66 passed, 2 deselected` (`11.78s` first / `10.97s` second); full `pytest -m "slow or not slow" -q` `68 passed in 56.56s`.

- **40-question evaluation (`tests/eval_questions_40.json`, `scripts/eval_report.py`):**
  - Combined `dev25` (Run J seed 0, `25/25`) + `new15` (live seed 0 on `gemini/gemini-3.5-flash-lite` + deterministic `HARD` refusals `N14`/`N15` with `0` LLM calls; `N1`–`N10`, `N12` `VERIFIED`; `N11`, `N13`–`N15` `REFUSAL`; `N9` succeeded on attempt 2 after prior `503 UNAVAILABLE`, with both attempts recorded in `eval_results_new15.json`).
  - Overall (`40` executed with a result / `0` `LLM_ERROR` / `0` not run): citation validity `100.0%` (`69/69`), strict/lenient behavior `97.5%` (`39/40`, `LLM_ERROR` counts as a miss), gold sections `83.7%` (`36/43` gold sections; `LLM_ERROR` counts as a miss), refusal accuracy `100.0%` (`11/11`).
  - `new15` (`15` executed with a result / `0` `LLM_ERROR` / `0` not run): citation validity `100.0%` (`28/28`), strict/lenient behavior `100.0%` (`15/15`, `LLM_ERROR` counts as a miss), gold sections `90.9%` (`10/11` gold sections; `LLM_ERROR` counts as a miss), refusal accuracy `100.0%` (`4/4`). Only `IT Act, Sec 66A` on `N10` was missed.
- **Streamlit UI v1.0.2:** Added **Evaluation** tab (`dev25` vs `new15` metrics, per-question table, no-key `hit@5` retrieval re-check, key-gated live eval, `PARTIAL` banner naming `NOT RUN` ids when any exist), sidebar **Status** expander (fixed `num_units` lookup so it reports `174` sections and `246` units), `.streamlit/config.toml` (`toolbarMode = "minimal"`), `VERSION` (`1.0.2`), `CHANGELOG.md`, and `logs/app.log` logging (`logs/` gitignored).

## 4. What Was NOT Verified
- **Live LLM through the Streamlit UI:** Zero live LLM calls were made on Day 4–5 (Gemini free-tier quota exhausted in Day 3 Run K/K2; live `Ask` path tested only with `AppTest` stubs).
- **Manual interactive browser click-through:** Not performed by the agent; verified via `AppTest` and headless `streamlit run`.
- **macOS / Linux:** Commands for macOS/Linux in `README.md` and `SKILL.md` are marked `"not tested on this OS"`.

## 5. Known Issues
- `Q4` seed 0 false refusal (`2/3 VERIFIED, 1/3 REFUSAL` in Run J; cause not isolated).
- `B7` `2/3 REFUSAL` (partial answer in refusal `limitations` on seeds `1, 2`).
- Number-outside-quote gap (`Q2` s2, `B10` s1, `B12` s0; `UNQUOTED_NUM` misses `Q2` s2 penalty figure).
