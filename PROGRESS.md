# PROGRESS

## Current status
- Day: 1 (completed, round 2 fixes verified)
- Last updated: 2026-12-01 23:59 IST
- Overall: Day 1 scaffold, PDF ingestion (174 chunks), schedule table extraction, word-loss check, footnote audit, and pytest suite (5/5 passing) complete
- Next action: Day 2 embeddings, ChromaDB, BM25, and hybrid retrieval

## Day tracker
| Day | Date | Goal | Status |
|-----|------|------|--------|
| 1 | Wed 2 Dec | Scaffold + ingestion | Done |
| 2 | Thu 3 Dec | Hybrid retrieval | Not started |
| 3 | Fri 4 Dec | Generation + citation validator | Not started |
| 4 | Sat 5 Dec | UI + refusals | Not started |
| 5 | Sun 6 Dec | Evaluation + fixes | Not started |
| Buffer | 7-8 Dec | Polish + final push | Not started |

## Task checklist
- [x] Project scaffold and requirements
- [x] Parse IT Act into sections
- [x] Parse DPDP Act into sections
- [x] Verify section counts and samples
- [ ] Embeddings + ChromaDB index
- [ ] BM25 index
- [ ] Hybrid retrieval + direct section lookup
- [ ] LLM wrapper + cited answer generation
- [ ] Citation validator
- [ ] Streamlit UI
- [ ] Refusal handling + disclaimer
- [ ] Evaluation set (25+) and metrics
- [ ] README + demo script
- [ ] Final GitHub push

## Change log (append only, newest at the bottom)
| Date/time | What changed | Files touched | Result |
|-----------|--------------|---------------|--------|
| 2026-12-01 23:39 IST | Created PLAN.md and PROGRESS.md | PLAN.md, PROGRESS.md | Done |
| 2026-12-01 23:47 IST | Day 1 scaffold, git init, PDF ingestion (169 sections) & verification | requirements.txt, README.md, .gitignore, .env.example, src/ingest/parse_acts.py, data/processed/sections.json, PROGRESS.md | Done |
| 2026-12-01 23:53 IST | Day 1 fix: added Schedules (5 chunks), external_references, status_note, text_raw/cleaned text, footnotes, 66A struck-down/judicial_note, and extended verification (174 chunks) | src/ingest/parse_acts.py, data/processed/sections.json, PROGRESS.md | Done |
| 2026-12-01 23:59 IST | Day 1 fix round 2: Schedule table row extraction (rows field), zero word-loss check, 66A status="omitted" + annotation_source, page-level footnote attachment & audit, pytest suite (5/5 passed) | requirements.txt, src/ingest/parse_acts.py, tests/test_ingest.py, data/processed/sections.json, PROGRESS.md | Done |

## Decisions
| Date | Decision | Reason |
|------|----------|--------|
| 2026-12-01 | Filter out Helvetica watermarks, Calibri page numbers, <7.8pt footnote superscripts, and <=9.2pt bottom footnote blocks during PDF extraction; stop before Schedules | Prevents TOC, headers/footers, amendment footnotes, and schedule items from polluting section text or creating false section boundaries |
| 2026-12-01 | Include Schedules as chunks (chapter="SCHEDULES", status="schedule" or "omitted"); add text_raw, status_note, footnotes, external_references, and judicial_note fields | Preserves penalty/procedure tables (e.g. DPDP Schedule, IT First/Second Schedules), separates same-Act cross_references from other-Act external_references, and keeps raw vs cleaned text |
| 2026-12-01 | Override IT Act Section 66A status to "struck-down" with judicial_note citing Shreya Singhal v. Union of India (2015) | PDF lists 66A as omitted by Jan Vishwas Act 2023 (w.e.f. 30-11-2023), while Supreme Court struck it down in 2015; ensures assistant never treats 66A as enforceable |
| 2026-12-01 | Revert IT Act Section 66A status to "omitted" (matching the PDF) and add annotation_source="external-not-in-corpus" on judicial_note | Keeps status strictly faithful to the source PDF while marking judicial_note as an external annotation not quoted from the corpus |
| 2026-12-01 | Extract Schedule tables via word x0-position column clustering into a structured "rows" field and rebuild "text" row-by-row | pdfplumber extract_tables() returned 0 tables for DPDP Schedule and partial border fragments for IT Schedules; x0 clustering preserves all columns and words with zero word loss |

## Open issues / blockers
(none yet)

## Metrics
(filled in on Day 5: retrieval hit@k, citation validity %, refusal accuracy %)
