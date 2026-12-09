# Cited Legal Research Assistant (IT Act 2000 + DPDP Act 2023)

A cited legal research assistant that answers plain-English questions over India's **Information Technology Act, 2000** and **Digital Personal Data Protection Act, 2023**.
Every claim is backed by an exact section citation (`[IT Act, Sec N]` / `[DPDP Act, Sec N]`) and verbatim quoted text validated against the source PDFs.
If the provided Acts do not support an answer, the assistant refuses instead of guessing.

**Status:** Complete through evaluation and delivery packaging (`66` fast / `68` full tests passing in the git repo; `65 passed, 1 skipped` fast / `67 passed, 1 skipped` full in the unzipped package; `SECURITY SCAN: PASS`; `9` saved demo answers included).

## Quick Start (No API Key — Demo Mode)

Tested on **Windows (PowerShell)** with **Python 3.12.0** (macOS/Linux commands below are provided for convenience and are **not tested on this OS**).

1. **Create and activate a virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
   *(macOS/Linux, not tested on this OS: `python3 -m venv .venv && source .venv/bin/activate`)*

2. **Install pinned dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

3. **Create `.env` (mock mode needs no API key):**
   ```powershell
   Copy-Item .env.example .env
   ```
   *(macOS/Linux, not tested on this OS: `cp .env.example .env`)*

4. **Launch the Streamlit UI:**
   ```powershell
   streamlit run src/app/streamlit_app.py
   ```
   If Streamlit prompts for an email address on first launch, press **Enter** to skip. In the sidebar, open **Demo answers (saved, not live)** to inspect `9` saved answers (`Q1`, `Q3`, `Q5`, `Q6`, `Q7`, `B2`, `B7`, `B8`, `B14`) with highlighted source sections, Schedule tables, and refusal handling—no API key required. Use the **Evaluation** tab to inspect `40`-question (`dev25` vs `new15`) results or click **Re-check retrieval now (no key needed)**, and open the sidebar **Status** expander for index/provider/log (`logs/app.log`) health.

## Full Setup (With Your Own LLM Key)

1. **Edit `.env`** (never commit `.env` to git):
   - Set `LLM_PROVIDER` to `gemini`, `anthropic`, or `openai` (keep `mock` for offline testing).
   - Set `LLM_MODEL` (e.g. `gemini-3.5-flash-lite`, `claude-3-5-sonnet-latest`, or `gpt-4o-mini`; note `gemini-2.5-flash` may return `404 NOT_FOUND` on newer free-tier keys).
   - Set `LLM_API_KEY` to your provider key.

2. **Build the local search index (one-time):**
   ```powershell
   python -m src.retrieval.build_index
   ```
   The first index build requires an internet connection to download the `BAAI/bge-small-en-v1.5` embedding model (`128.4 MB` Hugging Face cache; measured `82.41s` total / `61.44s` index build on a clean machine); see [SKILL.md](SKILL.md).

3. **Run the UI or CLI:**
   ```powershell
   streamlit run src/app/streamlit_app.py
   python -m src.app.ask "what is the penalty for a personal data breach"
   ```

## Running Tests

Run the fast suite (skips slow PDF/model tests; in the git repo measured `11.78s` on first run and `10.97s` on second run for `66 passed, 2 deselected`; in the unzipped package measured `34.42s` on first run and `30.67s` on second run for `65 passed, 1 skipped, 2 deselected`, with `LLM_PROVIDER=mock`):
```powershell
python -m pytest -q
```

Run the full suite (includes `@pytest.mark.slow` PDF and embedding tests, after `build_index`; in the git repo measured `68 passed in 56.56s`; in the unzipped package measured `67 passed, 1 skipped in 50.53s`):
```powershell
python -m pytest -m "slow or not slow" -q
```

Run the security scanner and offline metrics report (zero LLM calls):
```powershell
python -m scripts.security_scan
python -m scripts.metrics
```

## Metrics

See [METRICS.md](METRICS.md) for exact definitions and code-state verification (`49dae4d` -> `HEAD`: `no changes` to `src/llm`, `src/validate`, `src/retrieval`).

> [!IMPORTANT]
> - The `25` battery questions (`tests/battery_questions.json`) were used while tuning prompts and heuristics, so they are a **DEVELOPMENT set, not a held-out test set**.
> - **Citation validity is high partly because the validator enforces it** (`src/validate/citations.py` retries once on invalid citations/quotes and otherwise replaces the response with a safe `UNVERIFIED` refusal).

### Retrieval (Local Index, No LLM)

| Benchmark | In-Scope n | hit@1 | hit@3 | hit@5 | recall@5 | MRR (bucketed 1/3/5) | MRR (true rank) | OOS |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Section-title (`tests/retrieval_cases.json`) | 10 | 100.0% | 100.0% | 100.0% | 95.0% | 1.0000 | 1.0000 | 2/2 |
| Paraphrase (`tests/paraphrase_queries.json`) | 12 | 33.3% | 66.7% | 91.7% | 48.5% | 0.4944 | 0.5167 | n/a |

### Generation, Citation & Refusal (Saved Battery, 75 Runs)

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

## Known Limitations

- **IT Act Sec 43A vs DPDP Sec 44(2)(a):** IT Act PDF shows Sec 43A as in-force, while DPDP Sec 44(2)(a) states `"section 43A shall be omitted"` (commencement notification status is not in the corpus).
- **`Q4` seed 0 false refusal:** Regressed from `3/3 VERIFIED` to `2/3 VERIFIED, 1/3 REFUSAL` (`seed=0`) in the saved evaluation set; cause not isolated.
- **`B7` `2/3 REFUSAL`:** Refusal text (`seed=1, 2`) contains a partial answer (`IT Act, Sec 43A`) with an unvalidated quote instead of returning `answerable=true` with a caveat.
- **Number-outside-quote gap (`Q2`, `B10`, `B12`):** `3/51` `VERIFIED` sentences contain numbers/number-words/duration words (`three years`, `five lakh rupees`, `two`, `5`) outside any cited quote.
- **`UNQUOTED_NUM` misses `Q2` s2:** The existing `UNQUOTED_NUM` flag did not catch the unquoted penalty figure in `Q2` seed 2 (`"three years"`, `"five lakh rupees"`).
- **Model-cited coverage incomplete on `Q1` and `B12` (`50%–75%`):** Uncited retrieved provisions are surfaced in the UI `"Retrieved but not cited by the answer (not verified)"` panel.
- **No reviewer-supplied data ingestion:** The parser (`src/ingest/parse_acts.py`) is built specifically for the two bundled PDFs (`IT ACT 21.pdf`, `DPDP ACT 22.pdf`).
- **No per-matter saving:** Answers are logged in `logs/app.log` and viewable per session, without persistent multi-matter workspaces.

## Disclaimer

> **Not legal advice.** This tool is for informational and research purposes only. Always verify statutory text and commencement notifications against official Gazette publications.

## Repo Layout

- `corpus/` — Source PDFs (`IT ACT 21.pdf`, `DPDP ACT 22.pdf`).
- `data/processed/sections.json` — Parsed section & schedule chunks (`174` total).
- `data/demo/demo_results.json` — `9` saved battery answers for no-key UI demo mode.
- `data/eval/battery_results_run_j.json` — Saved `75`-run evaluation log.
- `src/ingest/` — PDF section/schedule parser.
- `src/retrieval/` — Boundary-aware units, ChromaDB + BM25 hybrid search, confidence gate.
- `src/llm/` — Provider-agnostic LLM client, query rewriter, cited answer generator.
- `src/validate/` — Automated citation, quote, omission, and sentence validator.
- `src/app/` — CLI (`ask.py`) and Streamlit UI (`streamlit_app.py`, `ui_helpers.py`).
- `scripts/` — Metrics (`metrics.py`), security scanner (`security_scan.py`), battery runner (`battery.py`), smoke test (`smoke_llm.py`).
- `tests/` — Unit, retrieval, validator, metrics, and Streamlit `AppTest` suites.

## Daily Reports & Guides

- [SKILL.md](SKILL.md) — Step-by-step installation, verification, and troubleshooting guide.
- [METRICS.md](METRICS.md) — Full metric definitions and evaluation tables.
- [DAY1_REPORT.md](DAY1_REPORT.md) | [DAY2_REPORT.md](DAY2_REPORT.md) | [DAY3_REPORT.md](DAY3_REPORT.md) | [DAY4_REPORT.md](DAY4_REPORT.md) | [DAY5_REPORT.md](DAY5_REPORT.md)
- [CEHPOINT_REQUIREMENTS.md](CEHPOINT_REQUIREMENTS.md) — Assessor requirements checklist.
