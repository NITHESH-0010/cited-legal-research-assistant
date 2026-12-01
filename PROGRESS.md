# PROGRESS

## Current status
- Day: 1 (completed)
- Last updated: 2026-12-01 23:47 IST
- Overall: Day 1 scaffold and PDF ingestion complete (169 sections verified in data/processed/sections.json)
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

## Decisions
| Date | Decision | Reason |
|------|----------|--------|
| 2026-12-01 | Filter out Helvetica watermarks, Calibri page numbers, <7.8pt footnote superscripts, and <=9.2pt bottom footnote blocks during PDF extraction; stop before Schedules | Prevents TOC, headers/footers, amendment footnotes, and schedule items from polluting section text or creating false section boundaries |

## Open issues / blockers
(none yet)

## Metrics
(filled in on Day 5: retrieval hit@k, citation validity %, refusal accuracy %)
