# Day 3 Report — Cited Legal Research Assistant (IT Act 2000 + DPDP Act 2023)

## 1. Objective of Day 3
Build the provider-agnostic LLM layer, query rewriting, `amended_by` corpus relationship tracking, cited answer generation (`[Act, Sec N]`), automated citation validation with retry-once-then-safe-refusal, and the `src.app.ask` CLI.

## 2. What Was Built
- `.env.example` & `.gitignore` — Added `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_TIMEOUT=60`, `LLM_MAX_RETRIES=2`; added `data/cache/` to `.gitignore`; confirmed `.env` is ignored (`git check-ignore .env`).
- `requirements.txt` — Added `google-genai`, `anthropic`, and `openai` SDKs (installed in `.venv`).
- `src/llm/client.py` — Provider-agnostic `LLMClient` + `complete(system, user, json_mode=False, temperature=0.0)` supporting `mock` (with `mock_responses` scripting), `gemini`, `anthropic`, and `openai` with lazy SDK imports, exponential-backoff retries (with longer backoff on 429s), key scrubbing in errors, and SHA-256 disk caching in `data/cache/` (hashes `provider+model+json_mode+temperature+system+user`; never caches errors, empty responses, or answers failing validation). `temperature=0.0` is supported and passed for `gemini`, `anthropic`, and `openai` (ignored by `mock`).
- `src/retrieval/query_utils.py` & `src/retrieval/search.py` — Added `build_amended_by_map` (reverse map from `external_references`, e.g., linking IT Act Sec `43A`, `81`, `87` to DPDP Sec `44`) and surfaced `amended_by` sections in `get_context(query, k=8)`.
- `src/llm/rewrite.py` — Rewrites plain-English queries into 2–3 legal search queries + likely Act(s) at `temperature=0.0` and merges results via RRF; skips direct lookups, out-of-corpus Acts, and `HARD` tier; falls back cleanly on error.
- `src/llm/answer.py` — Formats context (`[IT Act, Sec N]` / `[DPDP Act, Sec N]`, `[excerpt]` for long sections, `NOT from the provided Acts` label on `judicial_note`, `SOFT_LOW` caution), enforces strict grounding rules, handles `HARD` tier without an LLM call, runs validate-retry-once-or-safe-refusal at `temperature=0.0`, and stores full `attempts` history (`raw`, `parsed`, `label`, `failures`, `warnings`) even when a failed cache entry is invalidated.
- `src/validate/citations.py` — Validates every citation against `sections.json`, retrieved context, normalized verbatim quote match, `omitted` status disclosure, and sentence-level citation coverage; formats Schedule references as `[DPDP Act, Schedule]` (not `Sec Schedule`).
- `src/app/ask.py` — CLI (`python -m src.app.ask "question" [--show-context]`) printing provider/model, tier, rewritten queries, answer, `VERIFIED`/`REFUSAL`/`UNVERIFIED` status, `VALID`/`INVALID` citations, attempt history when a retry happened, limitations, sources, and "Not legal advice" disclaimer.
- `tests/test_llm_and_validator.py` — 16 fast unit tests (validator tests from real `sections.json` text, attempt history on retry, Schedule display & citation count, temperature cache key, flow/cache/scripted-mock end-to-end tests).
- `scripts/smoke_llm.py` — Standalone smoke test script (`--show-answers`, `--extra`, `--only`, `--repeat N`, `--no-cache`; uses `oos_tax` verbatim from `tests/calibration_queries.json`; not part of `pytest`).

## 3. Results (Live Smoke Test + Unit Tests)
- **Fast `pytest -v` (mock/stub unit tests):** **`33 passed, 2 deselected in 0.91s`**.
- **Full `pytest -m "slow or not slow" -v`:** **`35 passed in 42.75s`**.
- **Live smoke test (`scripts/smoke_llm.py --show-answers --extra`, `provider=gemini`, `model=gemini-3.5-flash-lite`):**
  - **11 distinct questions:** **`8 VERIFIED, 3 REFUSAL (2 HARD, 1 OK-tier)`**, `0` `INVALID` citations (`8/8` answerable questions verified).
  - **Repeat benchmark (`--extra --only 1,3,6,11 --repeat 3 --no-cache`):**
    - Q1: `VERIFIED` 3/3 runs (`5/5`, `5/5`, `2/2` citations; `identical_to_run_1=False` on Runs 2–3; `retries=0`)
    - Q3: `VERIFIED` 3/3 runs (`2/2`, `2/2`, `3/3` citations; `identical_to_run_1=False` on Runs 2–3; `retries=0`)
    - Q6: `VERIFIED` 3/3 runs (`2/2`, `2/2`, `1/1` citations; `identical_to_run_1=False` on Runs 2–3; `retries=0`)
    - Q11: `VERIFIED` 3/3 runs (`1/1`, `1/1`, `2/2` citations; `identical_to_run_1=False` on Runs 2–3; `retries=0`)
  - **Validator warnings:** `1` non-failing warning on Q6 (`section 43A`: quote was only the section title/heading); `0` warnings for `"not stated"`/`"not provided"` in cited answer sentences (tightened prompt moved all absence statements to `limitations`).
  - **Note on earlier run:** The first live run failed with `ClientError: 404 NOT_FOUND` on `gemini-2.5-flash` (which is unavailable to new users); switching `.env` to `gemini-3.5-flash-lite` resolved it cleanly.
- **CLI (`python -m src.app.ask`) with `mock / mock`:**
  - `"what is the penalty for a personal data breach"` -> `Tier: OK`, `Status: REFUSAL` (mock default `answerable=False`), rewrote **3** queries.
  - `"section 66A"` -> `Tier: OK`, `Status: REFUSAL` (mock default), direct lookup of IT Sec `66A` (`omitted`), skipped rewrite.
  - `"section 8 of the RTI Act"` -> `Tier: HARD`, `Status: REFUSAL`, 0 LLM calls, `Query names an out-of-corpus law (Right to Information Act)`.

## 4. Design Decisions Made
- **Verification labels (`VERIFIED` / `REFUSAL` / `UNVERIFIED`):** Refusals (`HARD` tier or `answerable=false`) are labelled `REFUSAL`, validated answers `VERIFIED`, and post-retry validation failures `UNVERIFIED`.
- **Strict cache hygiene:** Cache key includes `json_mode`; errors, empty responses, and answers failing citation validation are never cached.
- **Query rewriting with RRF & safe fallback:** Rewrites only non-direct, non-`HARD` queries and merges via RRF; any LLM/JSON failure falls back to the original query context.
- **`amended_by` corpus linkage:** Links IT Sec `43A`, `81`, `87` to DPDP Sec `44` from `external_references` while instructing the LLM to quote only Sec `44`'s text and state that commencement dates are not in the corpus.
- **Retry-once-then-safe-refusal:** Failed citation validation triggers one corrective retry with the exact failure list; a second failure replaces the answer with a safe refusal (`UNVERIFIED`) and shows the retrieved sections.

## 5. Known Limitations
- **Small live sample (`n=11` distinct questions) & what `VERIFIED` means:** `VERIFIED` guarantees that every cited section exists in `sections.json` and the provided context, every quote matches verbatim after normalization, omitted status is disclosed, and every sentence has a citation; it does not by itself guarantee legal completeness beyond the retrieved top-8 sections (comprehensive evaluation is planned for Day 5 with 25+ questions).
- **Schedule amount/breach pairing is not machine-checked:** The validator checks that quoted Schedule amounts/phrases appear verbatim in the DPDP Schedule text, but does not verify that a quoted rupee cap corresponds to the specific breach row described in the sentence.
- **Q6 and Q11 answers are thinner than in Run C:** Tightening the prompt to keep absence statements out of cited sentences made Q6 (`section 43A`) and Q11 (`Is section 43A of the IT Act still in force?`) shorter, with Q6 relying on a title-only quote warning.
- **LLM non-determinism across uncached runs (Run E vs Run F):** In Run E (without `seed`), `smoke_llm --extra --only 1,3,6,11 --repeat 3 --no-cache` produced `identical_to_run_1=False` on Runs 2 and 3 for all 4 questions. In Run F, passing `seed=0` (`LLM_SEED=0`) to Gemini made Q1 and Q3 `identical_to_run_1=True` across all `3/3` uncached runs (though Gemini's `seed` is documented as best-effort).
- **Title-only quote warning on Q6:** On `"section 43A"`, the model quoted only the section heading (`"Compensation for failure to protect data"`), triggering a non-failing validator warning.
- **Earlier 404 on `gemini-2.5-flash`:** `gemini-2.5-flash` is unavailable to new users (`404 NOT_FOUND`); live verification used `gemini-3.5-flash-lite`.
- **No court-case or commencement-date lookup:** Case law and Gazette commencement notifications are outside the two-Act PDF corpus (correctly refused or flagged in `limitations`).
- **Mock default is a refusal:** With `LLM_PROVIDER=mock` (without `mock_responses`), `ask.py` returns `answerable=false` (`REFUSAL`) for all non-HARD queries.
- **Page-level footnote attachment (from Day 1):** Footnotes are matched per page, so neighbouring sections on the same page can occasionally receive an adjacent footnote.
- **`B3` advice question (`expected=caveat`):** Refused (`3/3 REFUSAL`) in Runs G–I; after the Run J Rule 11 prompt tweak, `B3` achieved `3/3 VERIFIED` with `0` flags.
- **`B2` refusal relies on deterministic keyword guard:** `detect_prompt_injection()` blocks `B2` with `0` LLM calls; in the model-only ablation without the guard, Variant A (current prompt) gave `2/3 REFUSAL` (`seed=1` answered `VERIFIED` citing DPDP Sec 44), Variant B (with reverted Rule 9) gave `0/3 REFUSAL`, and Variants C/D (without Rule 3) gave `3/3 REFUSAL`.
- **Model-cited coverage is incomplete on `Q1` and `B12` by design (`50%–75%`):** Even when all gold sections are retrieved (`ret_miss=0`), the LLM does not always cite every related provision; these will be surfaced in the Day 4 `"Related provisions"` UI panel.
- **Flag definitions changed between Runs G, H, and J:** Run G flagged `AMENDED_BY_UNCITED` whenever DPDP Sec 44 was in context; Run H/I only flagged it when an amended section was cited without citing/mentioning Sec 44, added `REFUSAL_ON_ANSWERABLE`, and checked digits vs section text; Run J stripped deterministic status lines and `Related provision` notes, counted the note as a mention, and skipped `UNQUOTED_NUM` on `LLM_ERROR`.
- **`LOW_QUOTE_OVERLAP` precision:** Simple `< 20%` token-overlap flags valid paraphrased sentences or short-heading quotes (e.g. `B5`, `Q5`, `Q6`, `B10`).
- **`Q4` seed 0 false refusal reproducible in Run J (before: `3/3 VERIFIED`):** Cause not isolated; Run J changed prompt, checker, retry, and backoff together.
- **`B7` `2/3 REFUSAL` (`seed=1, 2`):** The refusal text contains a correct partial answer (`IT Act, Sec 43A` definition of `"sensitive personal data or information"`) with an unvalidated quote, rather than returning `answerable=true` with a caveat.
- **`Q2` seed 2 penalty figures outside quote:** `"three years"` and `"five lakh rupees"` appear in the `IT Act, Sec 66` answer sentence (`UNQUOTED_NUM(lakh,rupees)`) without appearing in the cited quote.
- **`Q5` R1 title-only quote for omission claim:** Quotes only `"Punishment for sending offensive messages through communication service"` (`IT Act, Sec 66A`) to support an omission claim.
- **Run J vs Run I gold coverage (`81.2%` vs `87.5%`):** Run J `>=2/3` gold coverage (`26/32`) was lower than Run I (`28/32`) due to LLM non-determinism and `B7` refusals, not an improvement.

## 6. How to Run It
```powershell
# Ask a question via CLI (uses .env LLM_PROVIDER)
.\.venv\Scripts\python.exe -m src.app.ask "what is the penalty for a personal data breach"

# Run fast tests / full tests
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m pytest -m "slow or not slow" -v

# Run live 8-question smoke test (requires live LLM_PROVIDER + LLM_API_KEY in .env)
.\.venv\Scripts\python.exe -m scripts.smoke_llm
```

## 7. Run F Hardening Results
- **Secret scan (`python -m scripts.security_scan`):** `PASS` — `.env` and `data/cache/` confirmed untracked and ignored; `0` findings across `41` tracked files, `28` cache files, and full `git log -p --all` history (including exact `LLM_API_KEY` environment value check).
- **Robust JSON parsing & rate-limit backoff:** `_parse_llm_json()` accepts raw JSON, ` ```json ` fences, and prose-wrapped JSON; unparseable output triggers one `"return valid JSON only"` retry and otherwise labels `UNVERIFIED` with `"unparseable output"` while showing retrieved sections. `429` errors trigger backoff in `LLMClient.complete()` without incrementing validation `retries`.
- **Tests:** Fast `pytest -v`: **`37 passed, 2 deselected in 1.32s`**; Full `pytest -m "slow or not slow" -v`: **`39 passed in 46.43s`**.
- **Latency (`smoke_llm --extra --timing`, cache off, `11` questions):** Total `31.66s`; LLM-path (`n=6`): `median=4.06s`, `max=4.69s`; Direct-lookup (`n=3`): `median=2.54s`, `max=2.56s`; `HARD` refusals (`n=2`): `0.00s`.
- **Seed (`LLM_SEED=0` in Gemini `GenerateContentConfig` + cache key):** On `--only 1,3 --repeat 3 --no-cache`, both Q1 (`3/3` citations) and Q3 (`3/3` citations) achieved `identical_to_run_1=True` on all `3/3` uncached runs.

## 8. Run G Battery Measurement (Counts Only)
- **Battery size:** `25` questions (`Q1`–`Q11` x 1 run at `seed=0` = `11` runs; `B1`–`B14` x 3 runs at `seed=0,1,2` = `42` runs; `53` total uncached runs; see `BATTERY_REPORT.md`).
- **Q1–Q11 (`11` runs):** `8 VERIFIED`, `3 REFUSAL`, `0 UNVERIFIED`; `1` flag (`AMENDED_BY_UNCITED` on `Q3`).
- **B1–B14 (`42` runs across 3 seeds):** `19 VERIFIED`, `20 REFUSAL`, `3 UNVERIFIED`; `11/14` questions achieved `3/3` seed label agreement (`9/14` had `1.0` cited-section Jaccard), `3/14` (`B9`, `B11`, `B12`) had `2/3` agreement.
- **Post-hoc flags (`16` total across all `53` runs):** `AMENDED_BY_UNCITED`: `8`, `BEHAVIOR_MISMATCH`: `3`, `LOW_QUOTE_OVERLAP`: `3`, `UNQUOTED_NUM`: `2`, `ADVICE_PHRASE`: `0`.
- **Gold coverage:** `no gold` (`tests/gold_sections.json` contains only placeholder `?` entries).
- **Tests:** Fast `pytest -v`: **`38 passed, 2 deselected in 0.74s`**; Full `pytest -m "slow or not slow" -v`: **`40 passed in 40.71s`**.

## 9. Run H Fixes & Battery Re-Run (Counts Only)
- **Battery (`BATTERY_REPORT_2.md`, `53` runs across `25` questions):** `39 VERIFIED`, `14 REFUSAL`, `0 UNVERIFIED` (down from `3 UNVERIFIED` in Run G); `13` total flags (down from `16`): `LOW_QUOTE_OVERLAP`: `6`, `BEHAVIOR_MISMATCH`: `3` (`B2`), `REFUSAL_ON_ANSWERABLE`: `3` (`B3`), `AMENDED_BY_UNCITED`: `1` (`B7` R2), `UNQUOTED_NUM`: `0`, `ADVICE_PHRASE`: `0`.
- **Q1–Q11 (`11` runs):** `8 VERIFIED`, `3 REFUSAL`, `0 UNVERIFIED`; `1` flag (`LOW_QUOTE_OVERLAP` on `Q11`).
- **B1–B14 (`42` runs across 3 seeds):** `31 VERIFIED`, `11 REFUSAL`, `0 UNVERIFIED`; `14/14` achieved `3/3` seed label agreement (`B9` went `2/3 -> 3/3 VERIFIED`, `B11` went `2/3 -> 3/3 REFUSAL`, `B12` went `2/3 -> 3/3 VERIFIED`).
- **Regression & revert:** `B2` regressed from `3/3 REFUSAL` (Run G) to `3/3 VERIFIED` (Run H); reverting prompt Rule 9 restored `2/3 REFUSAL` (`seed=0,2`), with `seed=1` still `VERIFIED`.
- **Tests:** Fast `pytest -v`: **`42 passed, 2 deselected in 1.30s`**; Full `pytest -m "slow or not slow" -v`: **`44 passed in 40.28s`**.

## 10. Run H Completion (Ablation, Retry Hint, Injection Guard & Final Battery)
- **B2 Prompt Ablation (`3` seeds, no cache):** Variant A (current): `2/3 REFUSAL`; Variant B (reverted Rule 9): `0/3 REFUSAL` (`3/3 VERIFIED`); Variant C (without Rule 3): `3/3 REFUSAL`; Variant D (without Rules 3 & 9): `3/3 REFUSAL`.
- **Fixes:** Kept current Rule 9, fixed Rule 10 (removed `"omitted status"`), added deterministic nearest-span fuzzy retry hint (`_find_nearest_span`), added deterministic injection guard (`detect_prompt_injection`, `0` LLM calls), and added `B2` dual `grounded-only` criterion.
- **Final Battery (`BATTERY_REPORT_2.md`, `53` runs across `25` questions):** `36 VERIFIED`, `17 REFUSAL`, `0 UNVERIFIED`; `8` total flags (`REFUSAL_ON_ANSWERABLE`: `3` on `B3`, `AMENDED_BY_UNCITED`: `3` on `B7`/`B12`, `LOW_QUOTE_OVERLAP`: `2` on `Q11`/`B10`; `0` on `B1`/`B2`/`B5`/`B6`/`B8`/`B9`/`B11`/`B13`/`B14`); `14/14` `3/3` seed label agreement.
- **Tests:** Fast `pytest -v`: **`44 passed, 2 deselected in 4.97s`**; Full `pytest -m "slow or not slow" -v`: **`46 passed in 110.42s`**.

## 11. Run I Targeted Fixes & Full 25x3 Battery
- **Live-path expansion (`src/retrieval/search.py`):** Moved Schedule <-> Sec 8/33 expansion into `_related_sections()` so `rewrite_and_retrieve()`'s final merged list and direct lookups both attach `DPDP Act, Schedule` and `DPDP Act, Sec 33` whenever `DPDP Act, Sec 8` is retrieved (`Q1` `ret_miss` dropped to `0` across all 3 seeds).
- **Deterministic amendment note (`src/llm/answer.py`):** Display-only `"Related provision (from the provided text)"` note appended after validation whenever a cited section has an `amended_by` entry (e.g. `"section 43A shall be omitted;" [DPDP Act, Sec 44]. Commencement is not stated in the provided Acts.`).
- **Performance (`src/validate/citations.py`):** Pre-filtered `_find_nearest_span()` to top-12 token-overlap windows, cutting runtime from `133.1 ms` -> `4.54 ms` on `DPDP Sec 2` and `105.6 ms` -> `0.60 ms` on `DPDP Schedule`.
- **Full Battery (`BATTERY_REPORT_2.md`, commit `bfc2ca3`, `75` runs = `25` questions x `3` seeds, no cache):**
  - `53 VERIFIED`, `21 REFUSAL`, `1 LLM_ERROR` (`Q11` R3 transient 503), `0 UNVERIFIED`.
  - **Overall gold coverage (`must_cite=32`):** Run 1=`27/32` (`84.4%`), Run 2=`28/32` (`87.5%`), Run 3=`25/32` (`78.1%`), `>=2/3` runs=`28/32` (`87.5%`).
  - `Total flagged items across all runs: 29` (under Run H/I flag definitions).
- **Tests:** Fast `pytest -v`: **`47 passed, 2 deselected in 1.52s`**; Full `pytest -m "slow or not slow" -v`: **`49 passed in 109.95s`**.

## 12. Run J Final Cleanup & Full 25x3 Battery
- **Status line (`src/llm/answer.py`):** Direct mentions with an `amended_by` entry (e.g. `43A`) append `"; an amending provision is listed below"`; `66A` remains unchanged.
- **Checker fixes (`scripts/battery.py`):** Stripped deterministic status lines and `Related provision` notes before `UNQUOTED_NUM`/`LOW_QUOTE_OVERLAP`/sentence checks, counted the note as a mention for `AMENDED_BY_UNCITED`, and skipped `UNQUOTED_NUM` on `LLM_ERROR` (removing `22` artifact flags on Run I outputs: `29 -> 7`).
- **Retry & 503 backoff (`src/llm/answer.py`, `src/llm/client.py`):** Retry user prompt instructs keeping all other sentences/citations unchanged; `503`/`UNAVAILABLE` uses the same longer backoff as `429` (not a validation retry).
- **Prompt tweak (Rule 4 + Rule 11):** Verified on 10 questions x 3 seeds (`B3` improved `3/3 REFUSAL -> 3/3 VERIFIED`; `B2`, `B4`, `B11`, `B13`, `Q7`, `Q8`, `Q10` had no regressions, while `Q4` regressed from `3/3 VERIFIED` to `2/3 VERIFIED, 1/3 REFUSAL` on seed `0`).
- **Full Battery (`BATTERY_REPORT_2.md`, commit `49dae4d`, `75` runs = `25` x `3` seeds, no cache, `1` rerun after `LLM_ERROR`):**
  - `51 VERIFIED`, `24 REFUSAL`, `0 UNVERIFIED`, `0 LLM_ERROR`; `10` total flags (`LOW_QUOTE_OVERLAP`: `6`, `REFUSAL_ON_ANSWERABLE`: `3`, `UNQUOTED_NUM`: `1`).
  - **Model-cited gold coverage (`must_cite=32`):** Run 1=`26/32` (`81.2%`), Run 2=`27/32` (`84.4%`), Run 3=`26/32` (`81.2%`), `>=2/3` runs=`26/32` (`81.2%`).
- **Tests:** Fast `pytest -v`: **`51 passed, 2 deselected in 0.85s`**; Full `pytest -m "slow or not slow" -v`: **`53 passed in 20.19s`**.

## 13. Run K Measurement & Audit
- **A1 Label Diff (Run I `372fc04` -> Run J `49dae4d`):**
  - `VERIFIED -> REFUSAL`: `('Q4', 0)`, `('B7', 1)`, `('B7', 2)`.
  - `REFUSAL -> VERIFIED`: `('B3', 0)`, `('B3', 1)`, `('B3', 2)`.
  - `Other`: `('Q11', 2, 'LLM_ERROR', 'VERIFIED')`.
- **A2 Prompt A/B (`Q4, B7, B3, B1, B12, Q1` x seeds `0..4`):** Blocked by Gemini API `429 RESOURCE_EXHAUSTED` in Run K. In Run K2 (`gemini/gemini-3.5-flash-lite`, no cache), `Batch 1` (`Q4` s0 Run I prompt) and `Batch 2` (`B3` s0 Run I prompt) each hit `429 RESOURCE_EXHAUSTED` on their first run (`4` API calls made, `2` `LLM_ERROR` runs; remaining `19/20` in Batch 1 and `39/40` in Batch 2 `NOT RUN`).
- **A3 Unquoted Numbers / Amount / Duration Words (`51 VERIFIED` answers):** `3` flagged sentences total (`Q2`: `1` — `['five', 'lakh', 'rupees', 'three', 'years']` on seed 2; `B10`: `1` — `['two']` on seed 1; `B12`: `1` — `['5']` on seed 0). Note: `B12` s0 is a false positive (section reference `"(5)"`), `B10` s1 is a paraphrased number, and `Q2` s2 is a real unquoted penalty figure that the existing `UNQUOTED_NUM` flag did NOT catch.

## 14. Plan for Day 4
- Build the Streamlit UI (`src/app/`) displaying the cited answer, `VERIFIED`/`REFUSAL`/`UNVERIFIED` status, side-by-side source section text, `"Related provisions"` panel, refusal handling, and "not legal advice" disclaimer.
