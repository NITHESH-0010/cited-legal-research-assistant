# PROGRESS

## CURRENT STATE (read this first)
- **Status:** Day 5 Complete (`v1.0.2`: Status `num_units` fix, `N9` retry `VERIFIED`, minimal toolbar, zip verified)
- **Last verified code commit:** `33430e9` (prior `v1.0.1` commit; `v1.0.2` fixes Status `num_units`, retries `N9`, adds `.streamlit/config.toml`)
- **Done:**
  - Day 1: PDF ingestion (`174` chunks: IT `125+4`, DPDP `44+1`) -> `DAY1_REPORT.md`
  - Day 2: ChromaDB (`BAAI/bge-small-en-v1.5`, `246` units) + BM25 + RRF + `get_context` -> `DAY2_REPORT.md`
  - Day 3 (Run K/K2): Run I->J label diff (`A1`), `A3` audit (`3/51`), `A2` blocked by `429` -> `DAY3_REPORT.md`
  - Day 4 (Runs A–E): Streamlit UI (`src/app/streamlit_app.py`, `src/app/ui_helpers.py`), saved demo (`data/demo/demo_results.json`), `AppTest` + launch tests -> `DAY4_REPORT.md`
  - Day 5: `METRICS.md`, `scripts/metrics.py`, pinned `requirements.txt`, `README.md`, `SKILL.md`, `DAY5_REPORT.md`, zip delivery
- **Key numbers:**
  - Tests (`LLM_PROVIDER=mock`): repo `70 passed, 2 deselected` (`22.54s`/`24.50s`); `SECURITY SCAN: PASS`
  - Metrics (`METRICS.md`, 75 saved runs): citation validity `100.0%` (`88.2%` first-attempt), strict behavior `96.0%` (`72/75`), gold `>=2/3` `81.2%` (`26/32`)
  - Retrieval: section-title `hit@5=100.0%, MRR=1.0000`; paraphrase `hit@5=91.7%, recall@5=48.5%, MRR=0.4944/0.5167`
- **Public interfaces:**
  - `generate_answer(query, searcher, client, k=8)` (`src/llm/answer.py`) -> `VERIFIED`/`REFUSAL`/`UNVERIFIED`/`LLM_ERROR`
  - UI: `streamlit run src/app/streamlit_app.py` (`src/app/ui_helpers.py`)
  - CLI: `python -m src.app.ask "q"`, `python -m scripts.metrics`, `python -m scripts.security_scan`
  - Data: `data/processed/sections.json`, `data/demo/demo_results.json`, `data/eval/battery_results_run_j.json`
- **Open issues:** `Q4` seed 0 false refusal; `B7` `2/3 REFUSAL`; `UNQUOTED_NUM` misses `Q2` s2; `Q1`/`B12` partial gold coverage
- **Assessor requirements:** See [CEHPOINT_REQUIREMENTS.md](CEHPOINT_REQUIREMENTS.md) & [SKILL.md](SKILL.md)
- **Next action:** Final delivery zip verification & push

## Current status
- Day: 5 Complete (docs-only count fix)
- Last updated: 2026-12-09 12:30 IST
- Overall: Day 5 complete (repo `66 passed, 2 deselected` / `68 passed` full; zip `65 passed, 1 skipped, 2 deselected` / `67 passed, 1 skipped` full; `SECURITY SCAN: PASS`)
- Next action: Submit portal reports & final link

## Day tracker
| Day | Date | Goal | Status |
|-----|------|------|--------|
| 1 | Wed 2 Dec | Scaffold + ingestion | Complete |
| 2 | Thu 3 Dec | Hybrid retrieval | Complete |
| 3 | Fri 4 Dec | Generation + citation validator | Complete |
| 4 | Sat 5 Dec | UI + refusals | Complete |
| 5 | Sun 6 Dec | Evaluation + fixes | Complete |
| Buffer | 7-8 Dec | Polish + final push | Not started |

## Task checklist
- [x] Project scaffold and requirements
- [x] Parse IT Act into sections
- [x] Parse DPDP Act into sections
- [x] Verify section counts and samples
- [x] Embeddings + ChromaDB index
- [x] BM25 index
- [x] Hybrid retrieval + direct section lookup
- [x] LLM wrapper + cited answer generation
- [x] Citation validator
- [x] Streamlit UI
- [x] Refusal handling + disclaimer
- [x] Evaluation set (25+) and metrics
- [x] README + demo script
- [x] Final GitHub push

## Change log (append only, newest at the bottom)
| Date/time | What changed | Files touched | Result |
|-----------|--------------|---------------|--------|
| 2026-12-01 23:39 IST | Created PLAN.md and PROGRESS.md | PLAN.md, PROGRESS.md | Done |
| 2026-12-01 23:47 IST | Day 1 scaffold, git init, PDF ingestion (169 sections) & verification | requirements.txt, README.md, .gitignore, .env.example, src/ingest/parse_acts.py, data/processed/sections.json, PROGRESS.md | Done |
| 2026-12-01 23:53 IST | Day 1 fix: added Schedules (5 chunks), external_references, status_note, text_raw/cleaned text, footnotes, 66A struck-down/judicial_note, and extended verification (174 chunks) | src/ingest/parse_acts.py, data/processed/sections.json, PROGRESS.md | Done |
| 2026-12-01 23:59 IST | Day 1 fix round 2: Schedule table row extraction (rows field), zero word-loss check, 66A status="omitted" + annotation_source, page-level footnote attachment & audit, pytest suite (5/5 passed) | requirements.txt, src/ingest/parse_acts.py, tests/test_ingest.py, data/processed/sections.json, PROGRESS.md | Done |
| 2026-12-02 10:01 IST | Day 1 fix round 3: fixed DPDP Sec 44 external_references (TRAI s.14, RTI s.8(1)(j), IT s.43A/81/87(2)(ob)), exact footnote reconciliation (0 unaccounted), fixed small-caps letter preservation in Sec 3A footnote 2, schedule bracket cleaning + omitted flag on [***], pytest (7/7 passed) | src/ingest/parse_acts.py, tests/test_ingest.py, data/processed/sections.json, PROGRESS.md | Done |
| 2026-12-02 10:18 IST | Day 1 close-out: ran final verification & regression checks, created DAY1_REPORT.md, updated README.md and .gitignore to track data/processed/sections.json | DAY1_REPORT.md, README.md, .gitignore, data/processed/sections.json, PROGRESS.md | Done |
| 2026-12-02 10:25 IST | Day 1 final verification + setup: full-field regression diff vs e91b10e (0 unexplained), bracket audit, pytest.ini slow marker (0.26s fast / full suite), added git automation rules 9-11 to PLAN.md, updated DAY1_REPORT.md and README.md | PLAN.md, pytest.ini, tests/test_ingest.py, DAY1_REPORT.md, README.md, PROGRESS.md | Done |
| 2026-12-02 10:42 IST | Day 2: built boundary-aware retrieval units (246 units), ChromaDB (BAAI/bge-small-en-v1.5) + BM25 index, hybrid RRF + direct lookup search & CLI, evaluation (10/10 hit@5, 1/2 OOS), tests (11/11), DAY2_REPORT.md | .env.example, .gitignore, src/retrieval/units.py, src/retrieval/build_index.py, src/retrieval/search.py, src/retrieval/cli.py, src/retrieval/evaluate_retrieval.py, tests/retrieval_cases.json, tests/test_retrieval.py, DAY2_REPORT.md, README.md, PROGRESS.md | Done |
| 2026-12-02 10:52 IST | Day 2 fix round 1: calibrated low-confidence gate (T1=0.70, T2=0.35 on 40 queries), added out-of-corpus Act detector, Sec 2 definition boost, lazy ML imports (fast pytest 0.31s, full 23.34s, 13/13 passed), re-ran eval (10/10 hit@5, 2/2 OOS) | src/retrieval/config.py, src/retrieval/query_utils.py, src/retrieval/search.py, src/retrieval/cli.py, src/retrieval/calibrate.py, tests/calibration_queries.json, tests/test_retrieval.py, DAY2_REPORT.md, README.md, PROGRESS.md | Done |
| 2026-12-02 11:09 IST | Day 2 fix round 2: added chapter prefix & rebuilt index, added cited_by related sections (max 3), added recall@5 & MRR, created 12-query paraphrase_queries.json (48.5% recall@5), calibrated two-tier gate (HARD_LOW < 0.56, SOFT_LOW < 0.70 / overlap < 0.35), updated DAY2_REPORT.md & README.md | src/retrieval/units.py, src/retrieval/config.py, src/retrieval/query_utils.py, src/retrieval/search.py, src/retrieval/cli.py, src/retrieval/evaluate_retrieval.py, tests/paraphrase_queries.json, tests/test_retrieval.py, DAY2_REPORT.md, README.md, PROGRESS.md | Done |
| 2026-12-02 11:29 IST | Day 2 fix round 3: audited 12 paraphrase misses & recall@5+rel (58.9%), benchmarked bge-base-en-v1.5 (kept bge-small), widened HARD_LOW to 0.53 (+0.054 margin), added get_context(query, k=8) + stub test, updated DAY2_REPORT.md & README.md | .env.example, src/retrieval/config.py, src/retrieval/search.py, tests/test_retrieval.py, DAY2_REPORT.md, README.md, PROGRESS.md | Done |
| 2026-12-02 15:52 IST | Docs: added CURRENT STATE block (<30 lines) to PROGRESS.md and updated PLAN.md Section 7 rules 10-12 | PLAN.md, PROGRESS.md | Done |
| 2026-12-02 15:57 IST | Day 3: built LLMClient (mock/gemini/anthropic/openai + cache), amended_by map, query rewriting (RRF), context builder, cited answer generator, citation validator (retry-once-then-refuse), ask.py CLI, smoke_llm.py, 6 fast tests (21/21 passed), DAY3_REPORT.md | .env.example, .gitignore, requirements.txt, src/llm/*, src/validate/*, src/retrieval/*, src/app/ask.py, scripts/smoke_llm.py, tests/test_llm_and_validator.py, DAY3_REPORT.md, README.md, PROGRESS.md | Done |
| 2026-12-02 16:07 IST | Day 3 Run A: enforced strict cache hygiene (never cache errors/empty/unvalidated), replaced Verified:True with VERIFIED/REFUSAL/UNVERIFIED, added scripted mock_responses + 3 mock rewrite queries, split 13 individual tests (28/28 passed), updated smoke_llm.py oos_tax & DAY3_REPORT.md | src/llm/client.py, src/llm/answer.py, src/app/ask.py, scripts/smoke_llm.py, tests/test_llm_and_validator.py, DAY3_REPORT.md, PROGRESS.md | Done |
| 2026-12-02 16:36 IST | Day 3 Run B fix: added sanitized exception reasons (key/URL param scrubbing), LLM_ERROR label (no validation retry), smoke_llm probe + reason output, 2 new tests (30/30 passed), ran live smoke (revealed gemini-2.5-flash 404) | src/llm/client.py, src/llm/answer.py, src/app/ask.py, scripts/smoke_llm.py, tests/test_llm_and_validator.py, DAY3_REPORT.md, PROGRESS.md | Done |
| 2026-12-02 16:44 IST | Day 3 Run C: added --show-answers and --extra to smoke_llm.py, ran live smoke with gemini/gemini-3.5-flash-lite (6/6 VERIFIED, 2/2 HARD REFUSAL, 4/4 extra pass, 0 retries, 0 invalid citations), updated DAY3_REPORT.md & PROGRESS.md | scripts/smoke_llm.py, DAY3_REPORT.md, PROGRESS.md | Done |
| 2026-12-02 16:50 IST | Day 3 Run D: tightened system prompt (absence statements only in limitations, no legal conclusions), added non-failing validator warnings (title-only/<5-word quote, 'not stated'/'not provided' cited sentence), 2 new tests (32/32 passed), re-ran live smoke (12/12 pass) | src/llm/answer.py, src/validate/citations.py, src/app/ask.py, scripts/smoke_llm.py, tests/test_llm_and_validator.py, DAY3_REPORT.md, PROGRESS.md | Done |
| 2026-12-02 17:02 IST | Day 3 Run E: recorded full attempt history on retries, added temperature=0.0 to rewrite/answer/cache-key, formatted Schedule as [DPDP Act, Schedule], deduped --extra to 11 distinct questions, added --repeat/--no-cache/--only + N=3 benchmark (12/12 VERIFIED), 3 new tests (35/35 passed) | src/llm/client.py, src/llm/rewrite.py, src/llm/answer.py, src/validate/citations.py, src/app/ask.py, scripts/smoke_llm.py, tests/test_llm_and_validator.py, DAY3_REPORT.md, PROGRESS.md | Done |
| 2026-12-02 17:31 IST | Day 3 Run F: added scripts/security_scan.py (PASS), robust fenced/prose JSON parsing + 'unparseable output' retry, 429 backoff test, LLM_SEED=0 (3/3 identical on Q1 & Q3), --timing latency stats (4.06s LLM / 2.54s direct), README setup, 4 new tests (39/39 passed) | scripts/security_scan.py, src/llm/client.py, src/llm/answer.py, scripts/smoke_llm.py, tests/test_llm_and_validator.py, README.md, DAY3_REPORT.md, PROGRESS.md | Done |
| 2026-12-02 17:48 IST | Day 3 Run G: created tests/battery_questions.json (Q1-Q11 + B1-B14) & scripts/battery.py with post-hoc checks (a)-(g), ran 53 uncached runs across seeds 0/1/2, generated BATTERY_REPORT.md (16 flags, 11/14 3/3 seed agreement, no gold), 1 new test (40/40 passed) | tests/battery_questions.json, scripts/battery.py, tests/test_battery_runner.py, BATTERY_REPORT.md, DAY3_REPORT.md, PROGRESS.md | Done |
| 2026-12-03 13:20 IST | Day 3 Run H: locked gold_sections.json (3e14369), removed quote chars in normalization, added Schedule<->Sec 8/33 expansion, updated prompt/display + validator warnings, updated battery.py flags & gold coverage, ran BATTERY_REPORT_2.md (39 VERIFIED, 14 REFUSAL, 0 UNVERIFIED, 13 flags; reverted Rule 9 after B2 regression), 4 new tests (44/44 passed) | src/validate/citations.py, src/retrieval/search.py, src/llm/answer.py, scripts/battery.py, tests/*, BATTERY_REPORT_2.md, DAY3_REPORT.md, PROGRESS.md | Done |
| 2026-12-03 14:21 IST | Day 3 Run H completion: ran B2 prompt ablation (A-D), fixed Rule 10, added nearest-span fuzzy retry hint in validator, added deterministic injection guard (0 LLM calls), added B2 grounded-only criterion & commit header to battery.py, re-ran full 25-question battery into BATTERY_REPORT_2.md (36 VERIFIED, 17 REFUSAL, 0 UNVERIFIED, 8 flags, 14/14 3/3 seed agreement), 2 new tests (46/46 passed) | src/validate/citations.py, src/llm/answer.py, scripts/battery.py, tests/test_llm_and_validator.py, BATTERY_REPORT_2.md, DAY3_REPORT.md, PROGRESS.md | Done |
| 2026-12-03 15:09 IST | Day 3 Run I: moved Schedule expansion to _related_sections (live-path fix), added deterministic Related provision note, sped up _find_nearest_span (133ms->4.5ms), committed code (bfc2ca3), ran 75-run battery into BATTERY_REPORT_2.md (overall gold >=2/3=87.5%, 28/32), 3 new tests (49/49 passed) | src/retrieval/search.py, src/llm/answer.py, src/validate/citations.py, scripts/battery.py, tests/test_llm_and_validator.py, BATTERY_REPORT_2.md, DAY3_REPORT.md, PROGRESS.md | Done |
| 2026-12-03 16:15 IST | Day 3 Run J: added amended_by status wording, stripped display wrappers in battery.py (29->7 flags on Run I), retry keeps other claims, 503 backoff, Rule 4+11 prompt tweak (B3 3/3 VERIFIED, 0 regressions), committed code (49dae4d), ran 75-run battery into BATTERY_REPORT_2.md (51 VERIFIED, 24 REFUSAL, 10 flags, gold >=2/3=81.2%), 4 new tests (53/53 passed) | src/llm/answer.py, src/llm/client.py, scripts/battery.py, tests/*, BATTERY_REPORT_2.md, DAY3_REPORT.md, PROGRESS.md | Done |
| 2026-12-04 00:20 IST | Day 3 Run K: diffed Run I vs Run J labels (A1), ran A3 unquoted number/duration audit (3/51 sentences: Q2, B10, B12), recorded A2 429 quota block, corrected BATTERY_REPORT_2.md 1b header & rerun note, updated DAY3_REPORT.md Known limitations & PROGRESS.md status/open issues | BATTERY_REPORT_2.md, DAY3_REPORT.md, PROGRESS.md | Done |
| 2026-12-04 10:16 IST | Day 3 Run K2: ran A2 measurement (Batch 1 & Batch 2 hit 429 RESOURCE_EXHAUSTED on first run; 4 API calls made, 2 LLM_ERRORs), clarified LLM_ERROR logs in BATTERY_REPORT_2.md (Run J B3 s1 rerun vs Run I Q11 s2 503), updated DAY3_REPORT.md (A2/Q4/A3 wording) and PROGRESS.md | BATTERY_REPORT_2.md, DAY3_REPORT.md, PROGRESS.md | Done |
| 2026-12-04 10:45 IST | Day 4 Run A: built pure UI helpers (src/app/ui_helpers.py), Streamlit UI skeleton with disclaimer, read-only sidebar & saved-battery viewer (src/app/streamlit_app.py), 4 fast unit tests (tests/test_ui_helpers.py), updated README.md & PROGRESS.md | src/app/ui_helpers.py, src/app/streamlit_app.py, tests/test_ui_helpers.py, README.md, PROGRESS.md | Done |
| 2026-12-04 11:00 IST | Day 4 Run B: added build_highlight_segments, render_highlighted_html, retrieved_not_cited, refusal_kind, extract_limitation_citations, load_sections_map (ui_helpers.py); added side-by-side source panel with HTML-escaped quote highlighting, omitted flag, Schedule tables, related provisions panel & 5-way refusal handling (streamlit_app.py); added 5 tests (60/60 fast pytest); updated README.md & PROGRESS.md | src/app/ui_helpers.py, src/app/streamlit_app.py, tests/test_ui_helpers.py, README.md, PROGRESS.md | Done |
| 2026-12-04 11:06 IST | Docs: created CEHPOINT_REQUIREMENTS.md (1 Dec 2026 assessor requirements + Requirement -> Status checklist) and linked it in PROGRESS.md CURRENT STATE | CEHPOINT_REQUIREMENTS.md, PROGRESS.md | Done |
| 2026-12-04 11:10 IST | Day 4 Run C: created data/demo/demo_results.json (9 Run J records), updated .gitignore to track data/demo/, wired live error handling/500-char limit/disabled Ask/SAVED RESULT banner in streamlit_app.py, added demo schema + AppTest tests (62/62 fast pytest), security_scan PASS, created DAY4_REPORT.md, updated README.md & PROGRESS.md | .gitignore, data/demo/demo_results.json, src/app/streamlit_app.py, tests/test_ui_helpers.py, DAY4_REPORT.md, README.md, PROGRESS.md | Done |
| 2026-12-04 17:40 IST | Day 4 Run D: added sys.path repo-root bootstrap + >500-char guard in streamlit_app.py, verified headless streamlit run, added outside-CWD launch test & stubbed AppTest live-path tests (64/64 fast pytest in 5.92s), replaced Q5 s0 with Q5 s1 in demo_results.json, updated DAY4_REPORT.md, README.md & PROGRESS.md | src/app/streamlit_app.py, tests/test_ui_helpers.py, data/demo/demo_results.json, DAY4_REPORT.md, README.md, PROGRESS.md | Done |
| 2026-12-05 10:22 IST | Day 4 Run E: added `pythonpath = .` to pytest.ini (both `pytest` and `python -m pytest` pass 64/64), proved launch test fails with ModuleNotFoundError without sys.path bootstrap and passes after restore, updated README.md (30s note, email skip, pytest commands) & DAY4_REPORT.md (Run E verification status) | pytest.ini, README.md, DAY4_REPORT.md, PROGRESS.md | Done |
| 2026-12-08 13:20 IST | Day 5 Run F: copied Run J battery to data/eval/battery_results_run_j.json & tracked data/eval/ in .gitignore, added scripts/metrics.py & METRICS.md (zero LLM calls), removed 10 undefined stub.search lambdas in test_llm_and_validator.py, added tests/test_metrics.py (65/65 fast pytest in 35.11s), updated README.md & PROGRESS.md | .gitignore, data/eval/battery_results_run_j.json, scripts/metrics.py, METRICS.md, tests/test_metrics.py, tests/test_llm_and_validator.py, README.md, PROGRESS.md | Done |
| 2026-12-08 13:28 IST | Day 5 Run G: reconciled paraphrase MRR (0.4944 bucketed 1/3/5 vs 0.5167 true rank), added strict behavior accuracy (96.0%, 3/54 refusal on answerable), first-attempt validity (88.2%, 45/51) & retry rate (11.8%), deterministic vs model refusal split (9 vs 15), 49dae4d code-state note (no changes), warm/cold pytest timings (7.42s/7.76s warm, 35.11s first run), updated METRICS.md, tests/test_metrics.py, README.md & PROGRESS.md | scripts/metrics.py, METRICS.md, tests/test_metrics.py, README.md, PROGRESS.md | Done |
| 2026-12-09 11:45 IST | Day 5 final delivery (Steps 1-5): pinned requirements.txt in fresh temp venv (65 passed in 14.65s), rewrote README.md as product README, created SKILL.md & DAY5_REPORT.md, updated PROGRESS.md (CURRENT STATE, Metrics, checklist) & CEHPOINT_REQUIREMENTS.md | requirements.txt, README.md, SKILL.md, DAY5_REPORT.md, CEHPOINT_REQUIREMENTS.md, PROGRESS.md | Done |
| 2026-12-09 11:57 IST | Day 5 Step 6 clean-machine verification: built zip via git archive (1,180,890 bytes), verified 0 secrets/forbidden dirs, ran full clean-machine test (pip install 588.78s, build_index 82.41s / 128.4 MB HF cache, fast pytest 64 passed/1 skipped in 11.67s, full pytest 66 passed/1 skipped in 55.63s, headless streamlit OK), marked clean-machine install DONE in CEHPOINT_REQUIREMENTS.md, updated README/SKILL/DAY5_REPORT/PROGRESS | README.md, SKILL.md, CEHPOINT_REQUIREMENTS.md, DAY5_REPORT.md, PROGRESS.md | Done |
| 2026-12-09 12:12 IST | Day 5 security-scan placeholder fix & zip re-verification: proved 6380682/2d26d4a hits were only LLM_API_KEY=your_key_here, added placeholder allowlist to scripts/security_scan.py + tests/test_security_scan.py (PASS), updated SKILL.md/DAY5_REPORT.md/CEHPOINT_REQUIREMENTS.md/PROGRESS.md, rebuilt & re-verified zip | scripts/security_scan.py, tests/test_security_scan.py, SKILL.md, DAY5_REPORT.md, CEHPOINT_REQUIREMENTS.md, PROGRESS.md | Done |
| 2026-12-09 12:30 IST | Day 5 docs-only count fix: measured fast (x2) & full pytest in clean_test_2 (65 passed/1 skipped in 34.42s/30.67s; 67 passed/1 skipped in 50.53s) and repo (66 passed in 11.78s/10.97s; 68 passed in 56.56s), synced counts across README.md, SKILL.md, DAY5_REPORT.md & PROGRESS.md, rebuilt & verified zip | README.md, SKILL.md, DAY5_REPORT.md, PROGRESS.md | Done |
| 2026-12-09 13:35 IST | Day 5 v1.0.0 hand-in: created tests/eval_questions_40.json (25 dev + 15 new), ran N1-N8 live seed 0 (N1-N7 VERIFIED, stopped on 429 at N8; N9-N15 NOT RUN) into eval_results_new15.json & eval_results_40.json, added scripts/eval_report.py, Evaluation tab + sidebar Status + logs/app.log in streamlit_app.py/ui_helpers.py, VERSION (1.0.0), CHANGELOG.md, updated README/SKILL/DAY5_REPORT/PROGRESS & tagged v1.0.0 | .gitignore, VERSION, CHANGELOG.md, tests/eval_questions_40.json, tests/test_eval_questions.py, data/eval/eval_results_new15.json, data/eval/eval_results_40.json, scripts/eval_report.py, src/app/ui_helpers.py, src/app/streamlit_app.py, README.md, SKILL.md, DAY5_REPORT.md, PROGRESS.md | Done |
| 2026-12-09 13:42 IST | Day 5 v1.0.1: resumed N8-N15 (14 executed with a result / 1 LLM_ERROR on N9 / 0 not run; N14-N15 deterministic HARD with 0 LLM calls), rebuilt eval_results_40.json (39/1/0, 100% cits, 95.0% behavior, 35/43 gold sections, 11/11 refusal), fixed wording in eval_report/UI/docs, bumped VERSION to 1.0.1 & CHANGELOG, verified repo (69/71) & clean_test_v101 zip | VERSION, CHANGELOG.md, data/eval/eval_results_new15.json, data/eval/eval_results_40.json, scripts/eval_report.py, src/app/streamlit_app.py, README.md, SKILL.md, DAY5_REPORT.md, PROGRESS.md | Done |
| 2026-12-09 13:58 IST | Day 5 v1.0.2: fixed get_app_status num_units lookup (246 units) + unit test, diagnosed N9 prior 503 UNAVAILABLE & ran single live retry (VERIFIED, both attempts recorded), rebuilt eval_results_40.json (40/0/0, 100% cits 69/69, 97.5% behavior 39/40, 83.7% gold 36/43; new15 15/15, 90.9% gold 10/11), added .streamlit/config.toml, bumped VERSION to 1.0.2 & CHANGELOG, updated docs | .streamlit/config.toml, VERSION, CHANGELOG.md, src/app/ui_helpers.py, tests/test_eval_questions.py, data/eval/eval_results_new15.json, data/eval/eval_results_40.json, README.md, SKILL.md, DAY5_REPORT.md, PROGRESS.md | Done |

## Decisions
| Date | Decision | Reason |
|------|----------|--------|
| 2026-12-01 | Filter out Helvetica watermarks, Calibri page numbers, <7.8pt footnote superscripts, and <=9.2pt bottom footnote blocks during PDF extraction; stop before Schedules | Prevents TOC, headers/footers, amendment footnotes, and schedule items from polluting section text or creating false section boundaries |
| 2026-12-01 | Include Schedules as chunks (chapter="SCHEDULES", status="schedule" or "omitted"); add text_raw, status_note, footnotes, external_references, and judicial_note fields | Preserves penalty/procedure tables (e.g. DPDP Schedule, IT First/Second Schedules), separates same-Act cross_references from other-Act external_references, and keeps raw vs cleaned text |
| 2026-12-01 | Override IT Act Section 66A status to "struck-down" with judicial_note citing Shreya Singhal v. Union of India (2015) | PDF lists 66A as omitted by Jan Vishwas Act 2023 (w.e.f. 30-11-2023), while Supreme Court struck it down in 2015; ensures assistant never treats 66A as enforceable |
| 2026-12-01 | Revert IT Act Section 66A status to "omitted" (matching the PDF) and add annotation_source="external-not-in-corpus" on judicial_note | Keeps status strictly faithful to the source PDF while marking judicial_note as an external annotation not quoted from the corpus |
| 2026-12-01 | Extract Schedule tables via word x0-position column clustering into a structured "rows" field and rebuild "text" row-by-row | pdfplumber extract_tables() returned 0 tables for DPDP Schedule and partial border fragments for IT Schedules; x0 clustering preserves all columns and words with zero word loss |
| 2026-12-02 | Filter <7.8pt characters only when they are digits (superscript footnote numbers), preserving small-caps letters | Filtering all <7.8pt chars stripped small-caps letters in footnotes (e.g. "DIGITAL SIGNATURE" -> "D "); digit-only filtering removes superscripts without losing letters |
| 2026-12-02 | Strip leading "The " from external Act names and include sub-clauses (e.g. 8(1)(j), 87(2)(ob)) in external_references | Keeps Act names consistent across chunks and preserves exact sub-clause citations |
| 2026-12-02 | Register @pytest.mark.slow in pytest.ini with default addopts = -m "not slow" | Keeps default pytest run under 1s (0.26s) while allowing full PDF footnote audit via pytest -m "slow or not slow" |
| 2026-12-02 | Mandate git add/commit/push to origin main after every completed task (PLAN.md rules 9-11) | Ensures all verified progress, daily reports, and README updates are backed up on GitHub without unpushed work |
| 2026-12-02 | Split long sections (>1200 chars) at sub-section/clause/item boundaries into 246 retrieval units for indexing only, aggregating back to parent section for results/citations | Differs from PLAN.md ("never fixed size"); improves vector/BM25 precision on 8,700-char definitions/schedules while keeping citations strictly section-level |
| 2026-12-02 | Set LOW_CONFIDENCE_THRESHOLD = 0.55 on BAAI/bge-small-en-v1.5 cosine similarity | Flags clearly unrelated queries (e.g. cooking at 0.4211) while keeping constant tunable in search.py |
| 2026-12-02 | Calibrate combined low-confidence gate to vec_sim < 0.70 OR term_overlap < 0.35 (in src/retrieval/config.py) + out-of-corpus Act detector | 0/25 false refusals with +0.06 vec_sim / +0.15 overlap margin; catches 14/15 OOS on semantics/overlap and remaining adjacent-law OOS via Act detector |
| 2026-12-02 | Lazy-import chromadb and sentence_transformers inside LegalSearcher.__init__ | Reduces fast unit-test pytest run from 11.57s to 0.31s |
| 2026-12-02 | Prefix unit embed/BM25 text with cleaned chapter name ("<Act> | <Chapter> | Section N | <title>") | Places all 5 DPDP Chapter III Rights & Duties sections into top-5 for "rights of a data principal" |
| 2026-12-02 | Add cited_by reverse map and surface up to 3 related non-omitted sections separately (match_type="related") | Surfaces cross-referenced offences like IT Sec 66 (citing Sec 43) without displacing ranked results |
| 2026-12-02 | Use two-tier confidence gate: HARD_LOW (out-of-corpus Act or vec_sim < 0.56) and SOFT_LOW (0.56 <= vec_sim < 0.70 or overlap < 0.35) | Avoids false hard refusals on plain-English paraphrases (min 0.5842) while blocking clear OOS queries before calling Day 3 LLM |
| 2026-12-02 | Keep BAAI/bge-small-en-v1.5 over BAAI/bge-base-en-v1.5 and widen HARD_LOW to 0.53 (+0.054 margin below min legitimate 0.5842) | bge-small beat bge-base on paraphrase recall@5 (48.5% vs 46.8%/44.0%), MRR (0.5167 vs 0.5056/0.4924), and build speed (18.6s vs 130.5s) |
| 2026-12-02 | Rewrite non-direct, non-HARD queries via LLM (json_mode) and merge via RRF with fallback to original query | Improves recall on plain-English paraphrases without risking invented section numbers or failing if rewrite errors |
| 2026-12-02 | Build amended_by reverse map from external_references and surface DPDP Sec 44 alongside IT 43A/81/87 | Lets LLM quote Sec 44's own text while stating commencement dates are not in the corpus |
| 2026-12-02 | Validate every citation/quote/omitted-disclosure/sentence; retry once on failure, then replace with safe refusal | Prevents unverified or hallucinated citations from ever being shown as verified |
| 2026-12-02 | Use three-state verification_status (VERIFIED / REFUSAL / UNVERIFIED) and never cache errors, empty responses, or validation failures | Distinguishes legitimate refusals from verified answers and failed retries, and prevents poisoned cache entries |
| 2026-12-02 | Use gemini-3.5-flash-lite (via .env) for live Gemini smoke verification | gemini-2.5-flash returned 404 NOT_FOUND for new users; gemini-3.5-flash-lite achieved 100% valid citations with 0 retries |
| 2026-12-02 | Add non-failing validator warnings for title-only/<5-word quotes and cited 'not stated'/'not provided' sentences | Surfaces weak quotes and misplaced absence statements without triggering unnecessary UNVERIFIED refusals |

## Open issues / blockers
- **IT Act Sec 43A vs DPDP Sec 44(2)(a):** IT Act PDF shows Sec 43A as in-force, while DPDP Sec 44(2)(a) states "section 43A shall be omitted" (commencement notification status is not in the corpus).
- **`Q4` seed 0 false refusal:** Regressed from `3/3 VERIFIED` (Run I) to `2/3 VERIFIED, 1/3 REFUSAL` (`seed=0`) after the Run J prompt tweak.
- **`B7` `2/3 REFUSAL`:** Refusal text (`seed=1, 2`) contains a correct partial answer (`IT Act, Sec 43A`) with an unvalidated quote instead of returning `answerable=true` with a caveat.
- **Number-outside-quote gap (`Q2`, `B10`, `B12`):** `3/51` `VERIFIED` sentences contain numbers/number-words/duration words (`three years`, `five lakh rupees`, `two`, `5`) outside any cited quote.
- **`UNQUOTED_NUM` misses `Q2` s2:** The existing `UNQUOTED_NUM` flag did not catch the unquoted penalty figure in `Q2` seed 2 (`"three years"`, `"five lakh rupees"`).
- **Model-cited coverage incomplete on `Q1` and `B12` by design (`50%–75%`):** To be surfaced in the Day 4 `"Related provisions"` UI panel.

## Metrics
- **Retrieval (local index, no LLM):**
  - Section-title (`n=10`, `2` OOS): `hit@1=100.0%`, `hit@3=100.0%`, `hit@5=100.0%`, `recall@5=95.0%`, `MRR (bucketed)=1.0000`, `MRR (true)=1.0000`, OOS `2/2`
  - Paraphrase (`n=12`): `hit@1=33.3%`, `hit@3=66.7%`, `hit@5=91.7%`, `recall@5=48.5%`, `MRR (bucketed)=0.4944`, `MRR (true)=0.5167`
- **Generation, Citation & Refusal (`data/eval/battery_results_run_j.json`, 75 runs):**
  - Citation validity (after retry): `100.0%` (`121/121`); first-attempt valid (`VERIFIED`): `88.2%` (`45/51`, retry rate `11.8%`)
  - Runs with `>=1` flag: `13.3%` (`10/75`)
  - Behavior accuracy: lenient `98.7%` (`74/75`), strict `96.0%` (`72/75`; refusal on answerable `3/54`)
  - Refusals: `9` deterministic (`HARD`) vs `15` model (`24` total)
  - Gold coverage (`must_cite=32`): Run 1 `81.2%` (`26/32`), Run 2 `84.4%` (`27/32`), Run 3 `81.2%` (`26/32`), `>=2/3` runs `81.2%` (`26/32`)
  - Seed label agreement (`3/3`): `92.0%` (`23/25`)
