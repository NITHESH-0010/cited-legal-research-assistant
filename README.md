# Cited Legal Research Assistant (IT Act 2000 + DPDP Act 2023)

**Repository:** https://github.com/NITHESH-0010/cited-legal-research-assistant

A cited legal research assistant that answers plain-English questions over two Indian laws:
- **Information Technology Act, 2000** (as amended)
- **Digital Personal Data Protection Act, 2023**

Every claim is backed by an exact section citation and quoted text from the source PDFs. If the corpus does not support an answer, the assistant explicitly states that it is not found in the provided Acts.

> **Disclaimer:** This tool is for informational and research purposes only and does **not** constitute legal advice.

## Current Status
- **Day 5 (Run G — Metrics Corrections):** Reconciled paraphrase MRR (`0.4944` bucketed `1/3/5` vs `0.5167` true rank), added strict behavior accuracy (`96.0%`, `refusal on answerable: 3/54`), first-attempt citation validity (`88.2%`, `45/51`; retry rate `11.8%`), deterministic vs model refusal split (`9` vs `15`), `49dae4d` code-state note (`no changes`), and warm/cold `pytest` timings (`7.42s` / `7.76s` warm, `35.11s` first run).

## Daily Reports
- [DAY1_REPORT.md](DAY1_REPORT.md) — Day 1 scaffold, PDF ingestion, schedule table extraction, verification, and test results.
- [DAY2_REPORT.md](DAY2_REPORT.md) — Day 2 retrieval units, ChromaDB + BM25 index, hybrid search CLI, and evaluation results.
- [DAY3_REPORT.md](DAY3_REPORT.md) — Day 3 LLM wrapper, query rewriting, cited answer generation, citation validator, and `ask` CLI.
- [DAY4_REPORT.md](DAY4_REPORT.md) — Day 4 Streamlit UI, source highlighting, refusal handling, saved demo data, and `AppTest` verification.

## Setup

1. Create and activate a virtual environment:
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   # macOS/Linux:
   source .venv/bin/activate
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Configure environment variables (`.env` in the repository root, ignored by git):
   ```bash
   cp .env.example .env
   ```
   Defaults include `EMBED_MODEL=BAAI/bge-small-en-v1.5` and `TOP_K=5`.

   **LLM Provider Setup (`.env` in repository root):**
   - `LLM_PROVIDER`: `mock` (offline deterministic tests), `gemini` (Google GenAI), `anthropic`, or `openai`.
   - `LLM_MODEL`:
     - For `gemini`, model availability depends on your API key/tier (e.g. `gemini-3.5-flash-lite`; older or restricted models like `gemini-2.5-flash` may return `404 NOT_FOUND` if unavailable to your key—if you see `404`, switch `LLM_MODEL` to an available model for your account).
     - For `anthropic` / `openai`, set a valid chat model (e.g. `claude-3-5-sonnet-latest`, `gpt-4o-mini`).
   - `LLM_API_KEY`: paste your provider API key in `.env` **only** (never commit `.env` or put keys in docs/code).
   - `LLM_SEED`: optional integer seed (default `0`, passed to Gemini when supported).
   - `LLM_TIMEOUT=60`, `LLM_MAX_RETRIES=2`.

## Usage

### 1. Run Ingestion (Day 1)
Parse `corpus/IT ACT 21.pdf` and `corpus/DPDP ACT 22.pdf` into `data/processed/sections.json`:
```bash
python -m src.ingest.parse_acts
```

### 2. Build Search Index (Day 2)
Build the persistent ChromaDB vector index and BM25 keyword index (`data/index/`):
```bash
python -m src.retrieval.build_index
```

### 3. Search via CLI (Day 2)
```bash
python -m src.retrieval.cli "section 43A"
python -m src.retrieval.cli "what is the penalty for a personal data breach" --k 5
python -m src.retrieval.cli "rights of a data principal" --act dpdp
```

### 4. Ask Cited Questions & Run Live Smoke Test (Day 3)
Configure `LLM_PROVIDER`, `LLM_MODEL`, and `LLM_API_KEY` in `.env` (at the repository root), then run:
```bash
python -m src.app.ask "what is the penalty for a personal data breach"
python -m src.app.ask "section 66A" --show-context
```
Run the live smoke test (11 distinct questions with `--extra`, optional `--timing`, `--repeat N --no-cache`, `--show-answers`):
```bash
python -m scripts.smoke_llm --extra --show-answers
python -m scripts.smoke_llm --extra --timing
```
Run the repository secret scanner:
```bash
python -m scripts.security_scan
```

### 5. Launch Streamlit UI (Day 4)
```bash
streamlit run src/app/streamlit_app.py
```
- The first time `streamlit run` is used, Streamlit may ask for an email address; press Enter to skip.
- **Demo answers (no API key required):** The sidebar **Demo answers (saved, not live)** dropdown loads `9` saved battery results from `data/demo/demo_results.json` (marked with a `SAVED RESULT, NOT LIVE` banner) so you can inspect verified answers, refusals, source highlighting, and Schedule tables without calling an LLM.
- With `LLM_PROVIDER=mock`, clicking **Ask** displays `"Mock provider: no live answer"`. Configure a live provider in `.env` for live queries.

### 6. Known Limitations
- **IT Act Sec 43A vs DPDP Sec 44(2)(a):** IT Act PDF shows Sec 43A as in-force, while DPDP Sec 44(2)(a) states `"section 43A shall be omitted"` (commencement notification status is not in the corpus).
- **`Q4` seed 0 false refusal:** Regressed from `3/3 VERIFIED` (Run I) to `2/3 VERIFIED, 1/3 REFUSAL` (`seed=0`) after the Run J changes.
- **`B7` `2/3 REFUSAL`:** Refusal text (`seed=1, 2`) contains a correct partial answer (`IT Act, Sec 43A`) with an unvalidated quote instead of returning `answerable=true` with a caveat.
- **Number-outside-quote gap (`Q2`, `B10`, `B12`):** `3/51` `VERIFIED` sentences contain numbers/number-words/duration words (`three years`, `five lakh rupees`, `two`, `5`) outside any cited quote.
- **`UNQUOTED_NUM` misses `Q2` s2:** The existing `UNQUOTED_NUM` flag did not catch the unquoted penalty figure in `Q2` seed 2 (`"three years"`, `"five lakh rupees"`).
- **Model-cited coverage incomplete on `Q1` and `B12` by design (`50%–75%`):** Uncited retrieved provisions are surfaced in the UI `"Retrieved but not cited by the answer (not verified)"` panel.

### 7. Run Tests & Evaluation
Fast suite (default, skips slow PDF/model tests; `65 passed, 2 deselected` in about `7.5 s` warm — measured `7.42s` / `7.76s` warm, `35.11s` on first run — because of the Streamlit `AppTest` and subprocess launch tests; both `pytest` and `python -m pytest` work):
```bash
pytest -v
# or
python -m pytest -v
```
Full suite (includes `@pytest.mark.slow` tests):
```bash
python -m pytest -m "slow or not slow" -v
```
Retrieval & Day 5 metrics evaluation (zero LLM calls):
```bash
python -m src.retrieval.evaluate_retrieval
python -m scripts.metrics
```

## Metrics
See [METRICS.md](METRICS.md) for exact definitions and `49dae4d` code-state note (`no changes` to `src/llm`, `src/validate`, `src/retrieval`). Note: the `25` battery questions were used while tuning prompts across Runs G–J (a **development set, not held-out**), and citation validity is high partly because the automated validator enforces it.

| Benchmark | In-Scope n | hit@1 | hit@3 | hit@5 | recall@5 | MRR (bucketed 1/3/5) | MRR (true rank) | OOS |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Section-title (`tests/retrieval_cases.json`) | 10 | 100.0% | 100.0% | 100.0% | 95.0% | 1.0000 | 1.0000 | 2/2 |
| Paraphrase (`tests/paraphrase_queries.json`) | 12 | 33.3% | 66.7% | 91.7% | 48.5% | 0.4944 | 0.5167 | n/a |

| Metric (Saved Run J Battery, 75 runs) | Value | Detail |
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
