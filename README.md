# Cited Legal Research Assistant (IT Act 2000 + DPDP Act 2023)

A cited legal research assistant that answers plain-English questions over two Indian laws:
- **Information Technology Act, 2000** (as amended)
- **Digital Personal Data Protection Act, 2023**

Every claim is backed by an exact section citation and quoted text from the source PDFs. If the corpus does not support an answer, the assistant explicitly states that it is not found in the provided Acts.

> **Disclaimer:** This tool is for informational and research purposes only and does **not** constitute legal advice.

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

### Day 1: Ingest & Verify PDFs
Parse `corpus/IT ACT 21.pdf` and `corpus/DPDP ACT 22.pdf` into section-level chunks saved to `data/processed/sections.json`:
```bash
python -m src.ingest.parse_acts
```
