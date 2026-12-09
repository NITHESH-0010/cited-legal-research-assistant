# SKILL: Installing, Running & Verifying Cited Legal Research Assistant

This guide provides exact, tested commands to install and run the **Cited Legal Research Assistant (IT Act 2000 + DPDP Act 2023)** on a clean machine.

## 1. Prerequisites
- **Operating System:** Tested on **Windows 11 (PowerShell)**. Equivalent macOS/Linux commands are noted below as **not tested on this OS**.
- **Python:** Tested on **Python 3.12.0** (`python --version`).
- **Disk space:** ~2.5 GB free (virtual environment + PyTorch/ChromaDB + Hugging Face `BAAI/bge-small-en-v1.5` model cache + local vector index).
- **Internet:** Required for `pip install -r requirements.txt` and for the first `python -m src.retrieval.build_index` run (downloads `BAAI/bge-small-en-v1.5`). Demo mode and offline tests require no LLM API key.

## 2. Install
From the extracted repository root (~10 minutes for `pip install`, measured `588.78s`):
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```
*(macOS/Linux, not tested on this OS: `python3 -m venv .venv && source .venv/bin/activate && python -m pip install -r requirements.txt`)*

Create `.env` from the template (uses `LLM_PROVIDER=mock` by default; never commit `.env`):
```powershell
Copy-Item .env.example .env
```
*(macOS/Linux, not tested on this OS: `cp .env.example .env`)*

## 3. No-Key Demo Mode (UI)
Start the Streamlit web app without any LLM API key:
```powershell
streamlit run src/app/streamlit_app.py --server.headless true
```
*(Remove `--server.headless true` to open your browser automatically.)*
In the left sidebar, check **Status** (index present/missing, section/unit counts, provider/model, API key set `yes`/`no`, version `v1.0.0`, log path `logs/app.log`), and select any question under **Demo answers (saved, not live)** (e.g. `Q1 | seed 0 (VERIFIED)`). Switch to the **Evaluation** tab to view the `40`-question (`dev25` vs `new15`) results or click **Re-check retrieval now (no key needed)**.

## 4. Build the Search Index
Required before running live queries or `tests/test_retrieval.py` slow checks (one-time; downloads `BAAI/bge-small-en-v1.5`, ~128 MB (`128.4 MB` HF cache); measured `82.41s` total / `61.44s` build on a fresh folder + fresh venv + fresh HF cache):
```powershell
python -m src.retrieval.build_index
```

## 5. Set Your Own LLM Key (Optional, for Live Queries)
Edit `.env` (never commit `.env` or paste keys into tracked files):
```ini
LLM_PROVIDER=gemini
LLM_MODEL=gemini-3.5-flash-lite
LLM_API_KEY=
```
Supported `LLM_PROVIDER` values: `mock`, `gemini`, `anthropic`, `openai`.

## 6. Run Tests & Security Scan
Set `LLM_PROVIDER=mock` in your shell to ensure zero live LLM calls during testing:
```powershell
$env:LLM_PROVIDER="mock"
python -m pytest -q
python -m pytest -m "slow or not slow" -q
python -m scripts.security_scan
```
*(macOS/Linux, not tested on this OS: `LLM_PROVIDER=mock python -m pytest -q`)*

## 7. What a Correct Result Looks Like
- **Fast `pytest -q`:** `66 passed, 2 deselected` (`11.78s` / `10.97s`) in a git checkout; `65 passed, 1 skipped, 2 deselected` (`34.42s` / `30.67s`) in an extracted zip — 1 test skips in `tests/test_ui_helpers.py` because `data/cache/battery_results.json` is gitignored and not included in the zip; no failures, no `ModuleNotFoundError`.
- **Full `pytest -m "slow or not slow" -q`:** `68 passed` (`56.56s`) in a git checkout; `67 passed, 1 skipped` (`50.53s`) in an extracted zip after running `python -m src.retrieval.build_index` (same 1 skipped test; running full `pytest` before `build_index` fails 1 test with `FileNotFoundError: Index not found`).
- **Security scan (`python -m scripts.security_scan`):** Requires a `.git` repository; prints `SECURITY SCAN: PASS` with `0` findings.
- **Streamlit UI:**
  - Persistent yellow **Disclaimer: Not legal advice** banner at the top of every screen.
  - Saved demo answers show a **SAVED RESULT, NOT LIVE** banner, status badge (`VERIFIED` green, `REFUSAL` orange), highlighted verbatim quotes in **Source Sections**, `OMITTED` red warning on omitted provisions (e.g. `Q5` / IT Act Sec 66A), Schedule tables for `DPDP Act, Schedule`, and collapsed **Retrieved but not cited by the answer (not verified)** sections below.
  - Clicking **Ask** with `LLM_PROVIDER=mock` shows `"Mock provider: no live answer"`.

## 8. Common Errors & Fixes
- **`No module named 'chromadb'` / `No module named 'src'`:** The virtual environment is not activated, or you are not in the repo root — run the activate command first (`.\.venv\Scripts\Activate.ps1` on Windows) from the extracted repository root. (For `streamlit run src/app/streamlit_app.py`, `src/app/streamlit_app.py` also includes a `sys.path` bootstrap, and `pytest.ini` sets `pythonpath = .`.)
- **`404 NOT_FOUND` on `gemini-2.5-flash`:** Some newer Gemini API keys do not have access to `gemini-2.5-flash`. Set `LLM_MODEL=gemini-3.5-flash-lite` in `.env`.
- **`429 RESOURCE_EXHAUSTED` / busy provider:** Free-tier quota is exhausted or rate-limited. The UI displays `"The AI provider is busy or out of quota. Try again later or open a demo answer from the sidebar."` Use the sidebar demo answers or wait for quota reset.
- **Empty index / missing `data/index/`:** Run `python -m src.retrieval.build_index` once to build ChromaDB and BM25 indices from `data/processed/sections.json`.
- **Streamlit email prompt on first run:** Press **Enter** to skip, or pass `--server.headless true`.
