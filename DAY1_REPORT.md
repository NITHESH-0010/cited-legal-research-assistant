# Day 1 Report — Cited Legal Research Assistant (IT Act 2000 + DPDP Act 2023)

## 1. Objective of Day 1
Set up the project repository ([GitHub](https://github.com/NITHESH-0010/cited-legal-research-assistant)), folder structure, and dependencies, and build a verified ingestion pipeline that parses both source PDFs (`corpus/IT ACT 21.pdf` and `corpus/DPDP ACT 22.pdf`) into clean, section-level and schedule-level JSON chunks in `data/processed/sections.json` without inventing or losing any legal text.

## 2. What Was Built
- `requirements.txt` — Python dependencies (`pdfplumber`, `chromadb`, `sentence-transformers`, `rank-bm25`, `python-dotenv`, `streamlit`, `pytest`).
- `README.md` — Project overview, setup instructions, Day 1 usage/test commands, and "not legal advice" disclaimer.
- `.gitignore` — Excludes `.venv/`, `.env`, caches, and vector stores while allowing `data/processed/sections.json` to be committed.
- `.env.example` — Template for LLM provider configuration (used from Day 3 onwards).
- `src/ingest/parse_acts.py` — PDF ingestion, cleaning, schedule table extraction, cross/external-reference extraction, footnote attachment, and verification checks.
- `data/processed/sections.json` — Parsed dataset of all 174 chunks across both Acts.
- `tests/test_ingest.py` — 7 automated `pytest` checks validating counts, duplicates, empty text, 66A status, DPDP Schedule rows, word preservation, Sec 44 external references, and footnote reconciliation.
- `src/retrieval/`, `src/app/` — Placeholder package directories for Day 2–4 work.

## 3. How the Ingestion Works
1. **Locate the Act body:** Skips cover pages, lists of amending acts, and the Arrangement of Sections (Table of Contents), starting only at the enacted body and stopping before the Statement of Objects and Reasons.
2. **Filter page noise:** Removes diagonal "India Code" watermarks (Helvetica), page numbers (Calibri), and `< 7.8 pt` superscript footnote digits (while keeping small-caps letters intact).
3. **Separate bottom footnotes:** Detects `<= 9.2 pt` footnote blocks at the bottom of each page, groups wrapped lines into individual footnote entries, and attaches them to the matching chunk on that page.
4. **Split by section and schedule:** Tracks `CHAPTER` headings and splits the body at each numbered/sub-lettered section boundary (`1.`, `3A.`, `43A.`, etc.) and each Schedule (`First Schedule`–`Fourth Schedule`, `Schedule`).
5. **Parse schedule tables:** Extracts table rows for the DPDP Schedule, IT First Schedule, and IT Second Schedule using word horizontal (`x0`) column clustering, storing structured `rows` and rebuilding readable line-by-line `text`.
6. **Clean & annotate:** Preserves `text_raw`, produces cleaned `text` (fixing hyphen-wraps, normalizing dashes, stripping stray amendment brackets), detects `status` (`in-force`, `omitted`, `schedule`), extracts `status_note` for omitted provisions, and adds the external `judicial_note` (`annotation_source: "external-not-in-corpus"`) on IT Act Section 66A.
7. **Extract references:** Separates same-Act `cross_references` from other-Act `external_references` (stripping leading `"The "` and keeping sub-clauses such as `8(1)(j)`).
8. **Verify & save:** Writes `data/processed/sections.json` and runs word-loss, footnote reconciliation, duplicate, empty/short, and sequence-gap checks.

## 4. Results

| Act | Numbered Sections | Schedules | Total Chunks | In-Force | Omitted | Schedule |
|---|---:|---:|---:|---:|---:|---:|
| Information Technology Act, 2000 | 125 | 4 | 129 | 109 | 18 | 2 |
| Digital Personal Data Protection Act, 2023 | 44 | 1 | 45 | 44 | 0 | 1 |
| **Total** | **169** | **5** | **174** | **153** | **18** | **3** |

*Note:* The IT Act's 18 `omitted` chunks include the **Third Schedule** and **Fourth Schedule**, which are marked omitted in the PDF.

## 5. Problems Found and How Each Was Fixed
- **Schedule tables losing/interleaving words:** `pdfplumber`'s `extract_tables()` returned 0 tables for the DPDP Schedule (no grid lines) and only partial fragments for IT Schedules. Fixed by clustering words by `x0` column coordinates into structured `rows` and rebuilding `text` row-by-row.
- **Cross-Act references leaking into `cross_references`:** Amending clauses like DPDP Sec 44(2) ("The Information Technology Act, 2000 ... section 43A shall be omitted") were initially misclassified as same-Act references, and sub-sections (1) and (3) (TRAI Act s. 14, RTI Act s. 8(1)(j)) were missed due to a greedy regex. Fixed by handling both inline (`section X of <Act>`) and block-level amending patterns, normalizing Act names, and capturing sub-clauses.
- **Omitted section titles polluted with notes:** Omitted sections had titles like `[Filling up of vacancies.] Omitted by...`. Fixed by stripping brackets/omission text from `section_title` and storing the full omission note in `status_note`.
- **Footnote leakage & reconciliation:** Bottom-of-page amendment footnotes were initially dropped before chunking. Fixed by capturing them per page, attaching them to matching chunks on that page, and adding an exact 3-bucket audit (`in chunk.footnotes`, `in chunk.text`, `unaccounted`).
- **Small-caps glyph loss:** Filtering all `< 7.8 pt` characters stripped small-caps letters inside footnotes (turning `"DIGITAL SIGNATURE"` into `"D "` in Sec 3A footnote 2). Fixed by filtering `< 7.8 pt` characters only when they are digits.
- **Section 66A status decision:** Initially tagged as `"struck-down"`, which conflicted with the PDF's own text ("Omitted by the Jan Vishwas (Amendment of Provisions) Act, 2023 ... w.e.f. 30-11-2023"). Changed `status` back to `"omitted"` to match the PDF, while keeping `judicial_note` tagged with `annotation_source: "external-not-in-corpus"`.

## 6. Quality Checks and Test Results
- **Fast vs. Full `pytest` setup (`pytest.ini`):** `test_footnote_audit_zero_unaccounted` is marked `@pytest.mark.slow` because it re-reads both PDFs. Default `pytest` runs `-m "not slow"` (`6 passed, 1 deselected in 0.26s`); full `pytest -m "slow or not slow"` runs all 7 tests (`7 passed`).
  1. `test_section_and_schedule_counts` — verifies 44 + 1 DPDP chunks and 125 + 4 IT Act chunks.
  2. `test_no_duplicates_and_no_empty_text` — verifies 0 duplicate `(act_name, section_number)` pairs and no empty `text`.
  3. `test_it_act_66a_status_and_annotation` — verifies `status == "omitted"`, `judicial_note` present, and `annotation_source == "external-not-in-corpus"`.
  4. `test_dpdp_schedule_rows` — verifies 7 structured rows and exact penalty amounts in rows 1, 2, 5, and 7.
  5. `test_no_word_loss` — verifies 0 chunks lose any words between `text_raw` and `text`.
  6. `test_dpdp_sec_44_external_references` — verifies `cross_references == []` and `external_references` includes TRAI Act s. 14, RTI Act s. 8(1)(j), and IT Act s. 43A.
  7. `test_footnote_audit_zero_unaccounted` (`slow`) — verifies 0 unaccounted footnote lines across both PDFs.
- **Full-field regression diff vs. commit `e91b10e` (all 12 fields across 174 chunks):**
  - `chapter`: 4 chunks (DPDP Sec 29–32: `ALTERNATEDISPUTE` -> `ALTERNATE DISPUTE`, small-caps fix).
  - `footnotes`: 2 chunks (IT Act Sec 3A: `“D ”` -> `“DIGITAL SIGNATURE”`; Sec 43: `“P ”` -> `“PENALTIES AND ADJUDICATION”`, small-caps fix).
  - `text` & `rows`: 2 chunks each (IT Act First & Second Schedules: stray bracket strip + `omitted: true` on `[***]`).
  - `external_references`: 1 chunk (DPDP Sec 44: added TRAI s. 14, RTI s. 8(1)(j), IT s. 87(2)(ob), stripped `"The "`).
  - All other fields (`section_title`, `text_raw`, `status`, `status_note`, `judicial_note`, `annotation_source`, `cross_references`): `0` changes; `0` unexplained changes; `0` truncated 1–2 char quotes in footnotes.
- **Bracket audit:** In cleaned `text`, brackets remain in `4` IT Act schedule chunks, `0` omitted chunks, and `61` other IT Act chunks (publisher editorial markers for inserted/substituted text, e.g. `[electronic signature]`), plus `1` DPDP schedule chunk (`[See section 33 (1)]`). Retained as-is to preserve exact PDF wording.
- **Word-loss audit:** `0` chunks with lost words across all 174 chunks.
- **Footnote reconciliation:** IT Act has `142` body+schedule lines matching footnote patterns (`120` in `chunk.footnotes`, `22` in `chunk.text` of omitted/schedule chunks, `0` unaccounted). DPDP Act has `0` footnote lines (`0` unaccounted).

## 7. Design Decisions Made
- **Section-level chunking + Schedules as chunks:** Keeps citations exact and preserves penalty/procedure tables (`rows` field on schedule chunks) for downstream retrieval.
- **66A status & `annotation_source`:** `status` is `"omitted"` (matching the PDF), while `judicial_note` is explicitly marked `annotation_source: "external-not-in-corpus"` so later stages never confuse external Supreme Court context with text quoted from the PDFs.
- **Keep `text_raw` alongside cleaned `text`:** Allows automated word-loss checks and exact quote verification.

## 8. Known Limitations
- **Page-level footnote attachment:** Footnotes are matched to chunks on the same page by quoted phrase, falling back to the last chunk on that page when no quoted phrase matches; occasionally a footnote may attach to a neighbouring section on the same page.
- **Column-position schedule parsing:** Schedule tables are parsed by word `x0` coordinates rather than drawn grid lines, so future PDFs with different margins would need updated column bounds.
- **IT Act Second Schedule:** Extracted via 3-column `x0` clustering, which is reliable for the current PDF's layout.

## 9. How to Run It
```powershell
# Activate virtual environment
.\.venv\Scripts\Activate.ps1

# Run PDF ingestion and verification
python -m src.ingest.parse_acts

# Run fast tests (default, skips PDF re-scan)
python -m pytest -v

# Run full test suite including slow PDF footnote audit
python -m pytest -m "slow or not slow" -v
```

## 10. Plan for Day 2
- Build `sentence-transformers` embeddings and store chunks in ChromaDB.
- Build a BM25 keyword index over the 174 chunks.
- Implement hybrid retrieval (BM25 + vector search, merged and re-ranked) with direct section-number lookup (e.g., `"section 43A"`), runnable from a CLI.
