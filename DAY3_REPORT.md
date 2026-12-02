# Day 3 Report — Cited Legal Research Assistant (IT Act 2000 + DPDP Act 2023)

## 1. Objective of Day 3
Build the provider-agnostic LLM layer, query rewriting, `amended_by` corpus relationship tracking, cited answer generation (`[Act, Sec N]`), automated citation validation with retry-once-then-safe-refusal, and the `src.app.ask` CLI.

## 2. What Was Built
- `.env.example` & `.gitignore` — Added `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_TIMEOUT=60`, `LLM_MAX_RETRIES=2`; added `data/cache/` to `.gitignore`; confirmed `.env` is ignored (`git check-ignore .env`).
- `requirements.txt` — Added `google-genai`, `anthropic`, and `openai` SDKs (installed in `.venv`).
- `src/llm/client.py` — Provider-agnostic `LLMClient` + `complete(system, user, json_mode=False)` supporting `mock`, `gemini`, `anthropic`, and `openai` with lazy SDK imports, exponential-backoff retries, key scrubbing in errors, and SHA-256 disk caching in `data/cache/`.
- `src/retrieval/query_utils.py` & `src/retrieval/search.py` — Added `build_amended_by_map` (reverse map from `external_references`, e.g., linking IT Act Sec `43A`, `81`, `87` to DPDP Sec `44`) and surfaced `amended_by` sections in `get_context(query, k=8)`.
- `src/llm/rewrite.py` — Rewrites plain-English queries into 2–3 legal search queries + likely Act(s) and merges results via RRF; skips direct lookups, out-of-corpus Acts, and `HARD` tier; falls back cleanly on error.
- `src/llm/answer.py` — Formats context (`[IT Act, Sec N]` / `[DPDP Act, Sec N]`, `[excerpt]` for long sections, `NOT from the provided Acts` label on `judicial_note`, `SOFT_LOW` caution), enforces strict grounding rules, handles `HARD` tier without an LLM call, and runs validate-retry-once-or-safe-refusal.
- `src/validate/citations.py` — Validates every citation against `sections.json`, retrieved context, normalized verbatim quote match, `omitted` status disclosure, and sentence-level citation coverage.
- `src/app/ask.py` — CLI (`python -m src.app.ask "question" [--show-context]`) printing provider/model, tier, rewritten queries, answer, `VALID`/`INVALID` citations, limitations, sources, and "Not legal advice" disclaimer.
- `tests/test_llm_and_validator.py` — 6 fast unit tests (7 validator cases from real `sections.json` text + 5 flow tests for `HARD` tier, retry-then-refuse, rewrite fallback, cache hit, and `amended_by`).
- `scripts/smoke_llm.py` — Standalone 8-question live smoke test script (not part of `pytest`).

## 3. Results
- **Fast `pytest -v`:** **`19 passed, 2 deselected in 0.55s`** (includes all 6 new Day 3 tests).
- **Full `pytest -m "slow or not slow" -v`:** **`21 passed in 24.85s`**.
- **Live smoke test (`scripts/smoke_llm.py`):** Skipped because `LLM_PROVIDER='mock'` (no live API key configured in `.env`).
- **CLI (`python -m src.app.ask`) with `mock / mock`:**
  - `"what is the penalty for a personal data breach"` -> `Tier: OK`, rewrote 2 queries, retrieved top-8 + 3 related sections, returned safe refusal (`answerable=False`, `Mock provider response`).
  - `"section 66A"` -> `Tier: OK`, direct lookup of IT Sec `66A` (`omitted`), skipped rewrite.
  - `"section 8 of the RTI Act"` -> `Tier: HARD`, 0 LLM calls, refused with `Query names an out-of-corpus law (Right to Information Act)`.

## 4. Design Decisions Made
- **Query rewriting with RRF & safe fallback:** Rewrites only non-direct, non-`HARD` queries and merges via RRF; any LLM/JSON failure falls back to the original query context.
- **`amended_by` corpus linkage:** Links IT Sec `43A`, `81`, `87` to DPDP Sec `44` from `external_references` while instructing the LLM to quote only Sec `44`'s text and state that commencement dates are not in the corpus.
- **Retry-once-then-safe-refusal:** Failed citation validation triggers one corrective retry with the exact failure list; a second failure replaces the answer with a safe refusal and shows the retrieved sections.

## 5. Known Limitations
- **Live LLM output quality not yet measured:** `LLM_PROVIDER` is currently `mock`; live end-to-end smoke results require setting a live provider and `LLM_API_KEY` in `.env`.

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
- Build the Streamlit UI (`src/app/`) displaying the cited answer, validation status, side-by-side source section text, refusal handling, and "not legal advice" disclaimer.
