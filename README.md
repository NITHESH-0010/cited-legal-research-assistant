# Cited Legal Research Assistant (IT Act 2000 + DPDP Act 2023)

**Repository:** https://github.com/NITHESH-0010/cited-legal-research-assistant

A cited legal research assistant that answers plain-English questions over two Indian laws:
- **Information Technology Act, 2000** (as amended)
- **Digital Personal Data Protection Act, 2023**

Every claim is backed by an exact section citation and quoted text from the source PDFs. If the corpus does not support an answer, the assistant explicitly states that it is not found in the provided Acts.

> **Disclaimer:** This tool is for informational and research purposes only and does **not** constitute legal advice.

## Current Status
- **Day 2 Complete and Verified (Day 3 not started):** ChromaDB (`BAAI/bge-small-en-v1.5`, chapter-prefixed, validated against `bge-base-en-v1.5`) + BM25 hybrid retrieval, direct section lookup, `cited_by` related sections, out-of-corpus Act detector, Sec 2 definition boost, two-tier confidence gate (`HARD_LOW < 0.53`, `SOFT_LOW < 0.70 / overlap < 0.35`), `get_context(query, k=8)` for Day 3 LLM, CLI, and evaluation (`100%` hit@5, `95%` recall@5, `1.0` MRR; `48.5%` paraphrase recall@5 / `58.9%` recall@5+related).

## Daily Reports
- [DAY1_REPORT.md](DAY1_REPORT.md) — Day 1 scaffold, PDF ingestion, schedule table extraction, verification, and test results.
- [DAY2_REPORT.md](DAY2_REPORT.md) — Day 2 retrieval units, ChromaDB + BM25 index, hybrid search CLI, and evaluation results.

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

3. Configure environment variables:
   ```bash
   cp .env.example .env
   ```
   Defaults include `EMBED_MODEL=BAAI/bge-small-en-v1.5` and `TOP_K=5`. Fill in your LLM provider settings in `.env` from Day 3 onwards.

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

### 4. Run Tests & Evaluation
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
