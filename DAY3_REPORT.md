# Day 3 Report — Cited Legal Research Assistant (IT Act 2000 + DPDP Act 2023)

## 1. Objective of Day 3
Build the provider-agnostic LLM layer, query rewriting, `amended_by` corpus relationship tracking, cited answer generation (`[Act, Sec N]`), automated citation validation with retry-once-then-safe-refusal, and the `src.app.ask` CLI.

## 2. What Was Built
- `.env.example` & `.gitignore` — Added `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_TIMEOUT=60`, `LLM_MAX_RETRIES=2`; added `data/cache/` to `.gitignore`; confirmed `.env` is ignored (`git check-ignore .env`).
- `requirements.txt` — Added `google-genai`, `anthropic`, and `openai` SDKs (installed in `.venv`).
- `src/llm/client.py` — Provider-agnostic `LLMClient` + `complete(system, user, json_mode=False)` supporting `mock` (with `mock_responses` scripting), `gemini`, `anthropic`, and `openai` with lazy SDK imports, exponential-backoff retries, key scrubbing in errors, and SHA-256 disk caching in `data/cache/` (hashes `provider+model+json_mode+system+user`; never caches errors, empty responses, or answers failing validation).
- `src/retrieval/query_utils.py` & `src/retrieval/search.py` — Added `build_amended_by_map` (reverse map from `external_references`, e.g., linking IT Act Sec `43A`, `81`, `87` to DPDP Sec `44`) and surfaced `amended_by` sections in `get_context(query, k=8)`.
- `src/llm/rewrite.py` — Rewrites plain-English queries into 2–3 legal search queries + likely Act(s) and merges results via RRF; skips direct lookups, out-of-corpus Acts, and `HARD` tier; falls back cleanly on error.
- `src/llm/answer.py` — Formats context (`[IT Act, Sec N]` / `[DPDP Act, Sec N]`, `[excerpt]` for long sections, `NOT from the provided Acts` label on `judicial_note`, `SOFT_LOW` caution), enforces strict grounding rules, handles `HARD` tier without an LLM call, and runs validate-retry-once-or-safe-refusal returning `verification_status` (`VERIFIED` / `REFUSAL` / `UNVERIFIED`).
- `src/validate/citations.py` — Validates every citation against `sections.json`, retrieved context, normalized verbatim quote match, `omitted` status disclosure, and sentence-level citation coverage.
- `src/app/ask.py` — CLI (`python -m src.app.ask "question" [--show-context]`) printing provider/model, tier, rewritten queries, answer, `VERIFIED`/`REFUSAL`/`UNVERIFIED` status, `VALID`/`INVALID` citations, limitations, sources, and "Not legal advice" disclaimer.
- `tests/test_llm_and_validator.py` — 13 fast unit tests (7 split validator tests from real `sections.json` text + 6 flow/cache/scripted-mock end-to-end tests).
- `scripts/smoke_llm.py` — Standalone 8-question live smoke test script (uses `oos_tax` verbatim from `tests/calibration_queries.json`; not part of `pytest`).

## 3. Results (Live Smoke Test + Unit Tests)
- **Fast `pytest -v` (mock/stub unit tests):** **`28 passed, 2 deselected in 0.58s`**.
- **Full `pytest -m "slow or not slow" -v`:** **`30 passed in 25.17s`** (from Run B).
- **Live smoke test (`scripts/smoke_llm.py --show-answers --extra`, `provider=gemini`, `model=gemini-3.5-flash-lite`):**
  - **Initial 8-question set (`n=6` live answers + `2` `HARD` refusals):** `6/6` live answers `VERIFIED` on first attempt (`0` retries, `18/18` citations `VALID`, `0` `INVALID`); `2/2` `HARD` refusals (`oos_tax`, `section 8 of the RTI Act`) with `0` LLM calls.
  - **Extra 4 adversarial questions:** DPDP commencement date (`VERIFIED`, quotes Sec 1), court cases on data fiduciary (`REFUSAL`), Sec 43A still in force (`VERIFIED`, cites IT Sec 43A + DPDP Sec 44 `amended_by` & notes missing commencement date), and `oos_tax` (`HARD` `REFUSAL`).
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
- **Earlier 404 on `gemini-2.5-flash`:** `gemini-2.5-flash` is unavailable to new users (`404 NOT_FOUND`); live verification used `gemini-3.5-flash-lite`.
- **No court-case or commencement-date lookup:** Case law and Gazette commencement notifications are outside the two-Act PDF corpus (correctly refused or flagged as missing by the assistant).
- **Mock default is a refusal:** With `LLM_PROVIDER=mock` (without `mock_responses`), `ask.py` returns `answerable=false` (`REFUSAL`) for all non-HARD queries.
- **Page-level footnote attachment (from Day 1):** Footnotes are matched per page, so neighbouring sections on the same page can occasionally receive an adjacent footnote.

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

## 7. Plan for Day 4
- Build the Streamlit UI (`src/app/`) displaying the cited answer, `VERIFIED`/`REFUSAL`/`UNVERIFIED` status, side-by-side source section text, refusal handling, and "not legal advice" disclaimer.
