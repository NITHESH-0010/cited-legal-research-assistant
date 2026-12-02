# Cited Legal Research Assistant (IT Act 2000 + DPDP Act 2023)

**Repository:** https://github.com/NITHESH-0010/cited-legal-research-assistant

A cited legal research assistant that answers plain-English questions over two Indian laws:
- **Information Technology Act, 2000** (as amended)
- **Digital Personal Data Protection Act, 2023**

Every claim is backed by an exact section citation and quoted text from the source PDFs. If the corpus does not support an answer, the assistant explicitly states that it is not found in the provided Acts.

> **Disclaimer:** This tool is for informational and research purposes only and does **not** constitute legal advice.

## Current Status
- **Day 1 Complete and Verified (Day 2 not started):** Project scaffolded; both Acts parsed into 174 verified section/schedule chunks in `data/processed/sections.json` with full-field regression diff and 7/7 `pytest` checks passing.

## Daily Reports
- [DAY1_REPORT.md](DAY1_REPORT.md) — Day 1 scaffold, PDF ingestion, schedule table extraction, verification, and test results.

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
   Fill in your LLM provider settings in `.env` (used from Day 3 onwards).

## Usage

### Run Ingestion (Day 1)
Parse `corpus/IT ACT 21.pdf` and `corpus/DPDP ACT 22.pdf` into `data/processed/sections.json` and print verification checks:
```bash
python -m src.ingest.parse_acts
```

### Run Tests
Fast suite (default, skips slow PDF re-scan):
```bash
python -m pytest -v
```
Full suite (includes `@pytest.mark.slow` footnote audit):
```bash
python -m pytest -m "slow or not slow" -v
```
