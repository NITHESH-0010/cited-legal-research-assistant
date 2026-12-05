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
  - Created `data/demo/demo_results.json` with `9` saved battery records from Day 3 Run J (commit `49dae4d`, `"source": "saved battery run"`): `Q1 s0`, `Q3 s0`, `Q5 s1` (replaced `Q5 s0` in Run D; `flags=[]`), `Q6 s0`, `Q7 s0`, `B2 s0`, `B8 s0`, `B14 s0`, and `B7 s1` (refusal with partial answer). Updated `.gitignore` so `data/demo/` is tracked while `data/cache/` stays ignored.
  - Sidebar prefers `data/demo/demo_results.json` (`"Demo answers (saved, not live)"`), falling back to `data/cache/battery_results_run_j.json` if missing, and displays a visible `"SAVED RESULT, NOT LIVE"` banner.
  - Live `Ask` path wraps `generate_answer()` in `try/except` with a spinner (`LLMClient(..., max_retries=0)` so the spinner cannot hang ~45s on `429`/`503` backoff), disables the `Ask` button while running, limits input to `500` characters (both `max_chars=500` and server-side check), ignores empty input, and displays a friendly message on `LLM_ERROR` or exception without retrying in a loop or showing stack traces/keys.
- **Run D (`src/app/streamlit_app.py`, `tests/test_ui_helpers.py`, `data/demo/demo_results.json`):**
  - **Launch bug found & fixed:** Manual browser launch by the user hit `ModuleNotFoundError: No module named 'src'` because `streamlit run src/app/streamlit_app.py` puts `src/app` on `sys.path` rather than the repo root (missed by `AppTest` because `pytest` puts the repo root on `sys.path`). Added a `sys.path` bootstrap at the top of `src/app/streamlit_app.py` before any `from src...` import, verified `test_streamlit_app_launch_from_outside_cwd` failed without it and passed with it, and verified headless `streamlit run src/app/streamlit_app.py` started cleanly (`Local URL: http://localhost:8599`).
  - Added stubbed `AppTest` coverage (`test_streamlit_apptest_stub_live_paths`) for `LLM_ERROR` friendly error (no `Traceback`), `>500`-char input truncation/rejection, empty input ignored, and disabled `Ask` button while busy.
  - Replaced `Q5 s0` with `Q5 s1` (`flags=[]`) in `data/demo/demo_results.json` (still `9` records).

## 3. Verification Results (Real Results Only)
- **Module import (`python -c "import src.app.streamlit_app; print('import ok')"`):** Passed (`import ok`) without loading ML models or calling any LLM.
- **Fast `pytest --durations=5 -v` (`LLM_PROVIDER=mock`, `64 passed, 2 deselected in 5.92s`):**
  - Includes `13` tests in `tests/test_ui_helpers.py` covering `status_badge`, `find_quote_span`, `build_highlight_segments`, `<script>` escaping in `render_highlighted_html`, `retrieved_not_cited`, `split_answer_blocks`, `refusal_kind` (all 5 kinds), `load_saved_results`, `data/demo/demo_results.json` schema + API-key regex scan, `streamlit.testing.v1.AppTest` (saved demo + stubbed live paths), and outside-CWD subprocess launch.
  - **Timing note:** Run C's `48.48s` was cold `.pyc` bytecode compilation after installing `streamlit`; warm `pytest --durations=5` is `5.92s` (`2.33s` `AppTest` saved demo, `1.56s` `AppTest` stub live paths, `1.02s` subprocess launch). Saved-result mode loads neither `LegalSearcher` nor `LLMClient`.
- **Streamlit `AppTest` (`test_streamlit_apptest_saved_demo_records`):**
  - Executed `src/app/streamlit_app.py` in saved-result mode across `3` demo records (`Q1`, `Q7`, `B7` from `data/demo/demo_results.json`), verifying zero exceptions, `"Not legal advice"` disclaimer present, and `"SAVED RESULT, NOT LIVE"` banner present.
- **Security scan (`python -m scripts.security_scan`):** `PASS` (`Tracked files scanned: 52 | findings: 0`, `Cache files scanned: 34 | findings: 0`, `Git history commits with findings: 0`).
- **Mock provider behavior:** Verified by design (`"Mock provider: no live answer"` without faking answers).

## 4. What Was NOT Verified on Day 4
- **No live-LLM UI run:** Zero live LLM calls were made during Day 4 (Gemini free-tier quota was exhausted in Run K/K2); the live `Ask` button path with a real provider was not executed end-to-end in the UI.
- **No manual browser check:** The UI was verified via `streamlit.testing.v1.AppTest`, subprocess launch, and pure-helper unit tests, not by a human clicking through a live browser session.
- A manual browser check and a live-LLM UI run are NOT part of this report unless the user confirms them.

## 5. Verification Status (Run E)
All checks in this session ran with `LLM_PROVIDER=mock` (zero live LLM calls).
- **Re-run in this session:**
  - `pytest` (bare, after adding `pythonpath = .` to `pytest.ini`): `64 passed, 2 deselected in 6.23s`.
  - `.venv\Scripts\python.exe -m pytest`: `64 passed, 2 deselected in 5.41s`.
  - Step 2 launch-bug proof (`test_streamlit_app_launch_from_outside_cwd` via `python` from `tmp_path`): **FAILED** with `ModuleNotFoundError: No module named 'src'` when the `sys.path` bootstrap was temporarily commented out, then **PASSED** (`1 passed in 1.35s`) after `git checkout -- src/app/streamlit_app.py`.
  - Headless `streamlit run src/app/streamlit_app.py --server.headless true` from outside the repo (`AppData\Local\Temp`): started and listening on `localhost:8501` (`Uvicorn server started`), stopped after 10 seconds.
  - `python -m scripts.security_scan`: `SECURITY SCAN: PASS` (54 tracked files, 34 cache files, 0 findings).
- **Quoted from earlier Day 4 runs (not re-run separately in Run E):**
  - `python -c "import src.app.streamlit_app; print('import ok')"` (Run C/D).
  - Run C `48.48s` cold `.pyc` timing note.

## 6. How to Run It
```powershell
streamlit run src/app/streamlit_app.py
```
Select any entry under **Demo answers (saved, not live)** in the sidebar to inspect saved results without an API key.
