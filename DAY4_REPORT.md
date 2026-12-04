# Day 4 Report — Streamlit UI, Refusal Handling & Demo Mode

## 1. Objective of Day 4
Build the Streamlit web UI over the verified Day 1–3 pipeline: side-by-side cited answers and source sections with quote highlighting, `"Retrieved but not cited by the answer (not verified)"` panel, calm 5-way refusal handling, persistent `"Not legal advice"` disclaimer, and committed saved demo data.

## 2. What Was Built (Runs A–C)
- **Run A (`src/app/ui_helpers.py`, `src/app/streamlit_app.py`, `tests/test_ui_helpers.py`):**
  - Pure unit-testable helpers (no `streamlit` import): `status_badge()`, `find_quote_span()`, `split_answer_blocks()`, `load_saved_results()`.
  - Streamlit skeleton with persistent `"Not legal advice"` disclaimer, question input + `Ask` button, read-only `Provider` / `Model` sidebar, `@st.cache_resource` lazy `LegalSearcher`, and `"Mock provider: no live answer"` guard when `provider == "mock"`.
- **Run B (`src/app/ui_helpers.py`, `src/app/streamlit_app.py`, `tests/test_ui_helpers.py`):**
  - Added `build_highlight_segments()`, `render_highlighted_html()` (HTML-escapes section text before adding `<mark>` tags), `retrieved_not_cited()`, `refusal_kind()`, `extract_limitation_citations()`, and `load_sections_map()`.
  - Side-by-side **Source Sections** panel showing full section text from `data/processed/sections.json`, highlighted quotes, section title + status (visibly flagging `OMITTED` sections such as IT Act Sec 66A), and `st.table(rows)` for Schedules.
  - **"Retrieved but not cited by the answer (not verified)"** collapsed panel for uncited retrieved sections.
  - Calm 5-way `refusal_kind` handling (`HARD_OOS`, `INJECTION`, `NO_ANSWER`, `UNVERIFIED`, `LLM_ERROR`), showing retrieved sections for manual review on `UNVERIFIED`/`NO_ANSWER`, and surfacing `"The Acts may still be relevant"` when a refusal's `limitations` cites a section (e.g. `B7`).
- **Run C (`data/demo/demo_results.json`, `.gitignore`, `src/app/streamlit_app.py`, `tests/test_ui_helpers.py`, `README.md`):**
  - Created `data/demo/demo_results.json` with `9` saved battery records from Day 3 Run J (commit `49dae4d`, `"source": "saved battery run"`): `Q1 s0`, `Q3 s0`, `Q5 s0`, `Q6 s0`, `Q7 s0`, `B2 s0`, `B8 s0`, `B14 s0`, and `B7 s1` (refusal with partial answer). Updated `.gitignore` so `data/demo/` is tracked while `data/cache/` stays ignored.
  - Sidebar prefers `data/demo/demo_results.json` (`"Demo answers (saved, not live)"`), falling back to `data/cache/battery_results_run_j.json` if missing, and displays a visible `"SAVED RESULT, NOT LIVE"` banner.
  - Live `Ask` path wraps `generate_answer()` in `try/except` with a spinner, disables the `Ask` button while running, limits input to `500` characters, ignores empty input, and displays a friendly message on `LLM_ERROR` or exception without retrying in a loop or showing stack traces/keys.

## 3. Verification Results (Real Results Only)
- **Module import (`python -c "import src.app.streamlit_app; print('import ok')"`):** Passed (`import ok`) without loading ML models or calling any LLM.
- **Fast `pytest -v` (`62 passed, 2 deselected in 48.48s`):**
  - Includes `11` tests in `tests/test_ui_helpers.py` covering `status_badge`, `find_quote_span`, `build_highlight_segments`, `<script>` escaping in `render_highlighted_html`, `retrieved_not_cited`, `split_answer_blocks`, `refusal_kind` (all 5 kinds), `load_saved_results`, `data/demo/demo_results.json` schema + API-key regex scan, and `streamlit.testing.v1.AppTest`.
- **Streamlit `AppTest` (`test_streamlit_apptest_saved_demo_records`):**
  - Executed `src/app/streamlit_app.py` in saved-result mode across `3` demo records (`Q1`, `Q7`, `B7` from `data/demo/demo_results.json`), verifying zero exceptions, `"Not legal advice"` disclaimer present, and `"SAVED RESULT, NOT LIVE"` banner present.
- **Security scan (`python -m scripts.security_scan`):** `PASS` (`Tracked files scanned: 52 | findings: 0`, `Cache files scanned: 34 | findings: 0`, `Git history commits with findings: 0`).
- **Mock provider behavior:** Verified by design (`"Mock provider: no live answer"` without faking answers).

## 4. What Was NOT Verified on Day 4
- **No live-LLM UI run:** Zero live LLM calls were made during Day 4 (Gemini free-tier quota was exhausted in Run K/K2); the live `Ask` button path with a real provider was not executed end-to-end in the UI.
- **No manual browser check:** The UI was verified via `streamlit.testing.v1.AppTest` and pure-helper unit tests, not by a human clicking through a live browser session.

## 5. How to Run It
```powershell
.\.venv\Scripts\streamlit.exe run src\app\streamlit_app.py
```
Select any entry under **Demo answers (saved, not live)** in the sidebar to inspect saved results without an API key.
