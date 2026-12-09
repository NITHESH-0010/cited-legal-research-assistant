# Changelog

All notable milestones for **Cited Legal Research Assistant (IT Act 2000 + DPDP Act 2023)**.

## [v1.0.2] — Day 5 (Status Unit-Count Fix, N9 Retry & Minimal Toolbar)
- Fixed `get_app_status()` in `src/app/ui_helpers.py` to read `num_units` (with `unit_count` fallback) from `data/index/manifest.json` so the sidebar **Status** panel displays `246` units instead of `0`; added unit test in `tests/test_eval_questions.py`.
- Retried `N9` once (`seed=0`, `max_retries=0`, `gemini/gemini-3.5-flash-lite`) after its prior transient `503 UNAVAILABLE` `LLM_ERROR`, recording both attempts (`attempt 1: LLM_ERROR ..., attempt 2: VERIFIED`) and rebuilding `data/eval/eval_results_40.json` (`40` executed with a result / `0` `LLM_ERROR` / `0` not run; citation validity `100.0%` `69/69`; strict/lenient behavior `97.5%` `39/40`; `36/43` gold sections `83.7%`; refusal accuracy `100.0%` `11/11`; `new15` `15/15` `100.0%` `28/28` citations, `100.0%` `15/15` behavior, `90.9%` `10/11` gold sections).
- Added `.streamlit/config.toml` (`[client] toolbarMode = "minimal"`) to hide the Deploy button.

## [v1.0.1] — Day 5 (Completed 40-Question Evaluation & Wording Fixes)
- Resumed and completed `N8`–`N15` (`new15` = `14` executed with a result / `1` `LLM_ERROR` (`N9`) / `0` not run; deterministic `HARD` refusals `N14`, `N15` ran with `0` LLM calls); rebuilt `data/eval/eval_results_40.json` (`39` executed with a result / `1` `LLM_ERROR` / `0` not run; citation validity `100.0%` `68/68`; strict/lenient behavior `95.0%` `38/40`; `35/43` gold sections `81.4%`; refusal accuracy `100.0%` `11/11`).
- Fixed wording in `scripts/eval_report.py`, Streamlit **Evaluation** tab, `README.md`, `SKILL.md`, and `DAY5_REPORT.md` (`gold sections` with counts, `LLM_ERROR counts as a miss`, `executed with a result / LLM errors / not run`, and `PARTIAL` banner naming `NOT RUN` ids when any exist).

## [v1.0.0] — Day 5 (Evaluation, Packaging & Clean-Machine Verification)
- Added 40-question evaluation set (`tests/eval_questions_40.json`: `25` dev + `15` new) and `scripts/eval_report.py`.
- Added Streamlit **Evaluation** tab (`dev25` vs `new15` metrics, per-question table, no-key retrieval `hit@5` re-check, optional live eval), sidebar **Status** expander, and `logs/app.log` logging.
- Pinned `requirements.txt`, generated `METRICS.md`, wrote `SKILL.md` and `DAY5_REPORT.md`, and verified clean-machine zip delivery (`128.4 MB` HF cache, `65 passed, 1 skipped` fast / `67 passed, 1 skipped` full in unzipped package).

## [v0.4.0] — Day 4 (Streamlit UI & Demo Mode)
- Built `src/app/streamlit_app.py` and pure `src/app/ui_helpers.py` with persistent `"Not legal advice"` disclaimer, side-by-side source highlighting, `OMITTED` status flagging, Schedule tables, `"Retrieved but not cited by the answer (not verified)"` panel, and 5-way refusal handling.
- Added `data/demo/demo_results.json` (`9` saved Run J answers) and `streamlit.testing.v1.AppTest` + outside-CWD launch tests.

## [v0.3.0] — Day 3 (LLM Generation & Citation Validation)
- Built provider-agnostic `LLMClient` (`mock`, `gemini`, `anthropic`, `openai`) with disk cache hygiene, `amended_by` linkage, query rewriting (RRF), and automated citation/quote/omission validator (`VERIFIED` / `REFUSAL` / `UNVERIFIED` / `LLM_ERROR`).
- Added `src/app/ask.py` CLI, `scripts/smoke_llm.py`, `scripts/security_scan.py`, and `scripts/battery.py` (`75`-run Run J battery).

## [v0.2.0] — Day 2 (Hybrid Retrieval & Confidence Gate)
- Split long sections into `246` boundary-aware retrieval units; built ChromaDB (`BAAI/bge-small-en-v1.5`) + BM25 hybrid RRF search with direct section lookup, `cited_by` related sections, and calibrated `HARD`/`SOFT`/`OK` confidence gate.

## [v0.1.0] — Day 1 (Scaffold & PDF Ingestion)
- Parsed `corpus/IT ACT 21.pdf` (`129` chunks) and `corpus/DPDP ACT 22.pdf` (`45` chunks) into `174` section/schedule chunks in `data/processed/sections.json` with Schedule table extraction and IT Act Sec 66A `omitted` status.
