# Cited Legal Research Assistant (IT Act 2000 + DPDP Act 2023)

**Repository:** https://github.com/NITHESH-0010/cited-legal-research-assistant

A cited legal research assistant that answers plain-English questions over two Indian laws:
- **Information Technology Act, 2000** (as amended)
- **Digital Personal Data Protection Act, 2023**

Every claim is backed by an exact section citation and quoted text from the source PDFs. If the corpus does not support an answer, the assistant explicitly states that it is not found in the provided Acts.

> **Disclaimer:** This tool is for informational and research purposes only and does **not** constitute legal advice.

## Current Status
- **Day 3 Hardening (Run F, Day 4 not started):** Provider-agnostic LLM wrapper (`mock` | `gemini` | `anthropic` | `openai`), query rewriting, `amended_by` corpus linkage, cited answer generation (`temperature=0`, `seed` support), automated citation validator + robust JSON parsing + retry-once-then-refuse, `src.app.ask` CLI, `scripts/smoke_llm.py`, `scripts/security_scan.py`, and `39/39` `pytest` checks (`37` fast in `1.32s`) are complete.

## Daily Reports
- [DAY1_REPORT.md](DAY1_REPORT.md) — Day 1 scaffold, PDF ingestion, schedule table extraction, verification, and test results.
- [DAY2_REPORT.md](DAY2_REPORT.md) — Day 2 retrieval units, ChromaDB + BM25 index, hybrid search CLI, and evaluation results.
- [DAY3_REPORT.md](DAY3_REPORT.md) — Day 3 LLM wrapper, query rewriting, cited answer generation, citation validator, and `ask` CLI.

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

### 5. Run Tests & Evaluation
Fast suite (default, skips slow PDF/model tests):
```bash
python -m pytest -v
```
Full suite (includes `@pytest.mark.slow` tests):
```bash
python -m pytest -m "slow or not slow" -v
```
Retrieval evaluation:
```bash
python -m src.retrieval.evaluate_retrieval
```
