# Day 2 Report — Cited Legal Research Assistant (IT Act 2000 + DPDP Act 2023)

## 1. Objective of Day 2
Build the hybrid retrieval layer over the 174 parsed legal chunks in `data/processed/sections.json`: split long sections into boundary-aware retrieval units, build a ChromaDB vector index (`BAAI/bge-small-en-v1.5`) and a BM25 keyword index, implement direct section lookup + Reciprocal Rank Fusion (RRF) search aggregated back to the section level, and verify everything via CLI, evaluation cases, and `pytest`.

## 2. What Was Built
- `.env.example` — Added `EMBED_MODEL=BAAI/bge-small-en-v1.5` and `TOP_K=5`.
- `.gitignore` — Added `data/index/` so local vector/BM25 indices are rebuilt locally rather than committed.
- `src/retrieval/units.py` — Splits long sections (`> 1200` chars) at sub-section, clause, or schedule-item boundaries into 246 retrieval units while keeping short sections intact and preserving exact parent section keys.
- `src/retrieval/build_index.py` — Embeds all 246 units with `BAAI/bge-small-en-v1.5` (normalized embeddings) into ChromaDB (`data/index/chroma`, cosine distance) and builds a BM25 index (`data/index/bm25.pkl`) with alphanumeric tokenization (`43A`, `66A` preserved). Skips rebuilds when `sections.json` SHA-256 and model are unchanged unless `--rebuild` is passed.
- `src/retrieval/search.py` — Implements direct section/schedule lookup (`match_type="direct"`), Act filtering (`it` / `dpdp`), hybrid ChromaDB + BM25 RRF search aggregated to section level (`match_type="hybrid"`), default exclusion of `omitted` sections in hybrid mode, and a `low_confidence` flag (`LOW_CONFIDENCE_THRESHOLD = 0.55`).
- `src/retrieval/cli.py` — Command-line search tool printing rank, Act, section, title, status, match type, score, vector similarity, 200-char snippet, and low-confidence warnings.
- `tests/retrieval_cases.json` — 12 evaluation queries (3 direct lookups, 2 Act-only, 5 natural-language, 2 out-of-scope) derived from `data/processed/sections.json`.
- `src/retrieval/evaluate_retrieval.py` — Computes `hit@1`, `hit@3`, `hit@5`, and out-of-scope low-confidence accuracy.
- `tests/test_retrieval.py` — Fast unit tests for direct-lookup parsing, Act filtering, and lossless unit splitting, plus a `@pytest.mark.slow` end-to-end search test.

## 3. How Retrieval Works
1. **Unit preparation:** Sections `<= 1200` chars stay as 1 unit; 40 longer sections (e.g., IT Sec 2 definitions = 9 units, DPDP Sec 2 = 5 units, Schedules) split only at `(1)`, `(a)`, or `Item N |` boundaries (`174` sections -> `246` units). Footnotes are excluded from embeddings.
2. **Dual indexing:** Units are embedded with `BAAI/bge-small-en-v1.5` into ChromaDB (cosine space) and tokenized into `BM25Okapi`.
3. **Direct lookup first:** Queries mentioning `"section 43A"`, `"sec. 66"`, `"s. 8(1)(j)"`, `"First Schedule"`, etc., are resolved directly against `sections.json` (including `omitted` sections with their `status_note`).
4. **Hybrid RRF + section aggregation:** Other queries fetch top-20 units from ChromaDB and top-20 from BM25, merge via RRF (`1 / (60 + rank)`), and keep the best unit score per parent section, returning `top_k` sections with their full unaltered text.

## 4. Results
- **Index build:** `BAAI/bge-small-en-v1.5` | `174` sections -> `246` units (`IT Act: 129 -> 171`, `DPDP Act: 45 -> 75`) | `63.35s` (including first-time model download).
- **Evaluation (`tests/retrieval_cases.json`):**

| Metric | Result |
|---|---|
| In-scope `hit@1` | 10 / 10 (100.0%) |
| In-scope `hit@3` | 10 / 10 (100.0%) |
| In-scope `hit@5` | 10 / 10 (100.0%) |
| Out-of-scope low-confidence | 1 / 2 (`oos_cooking`: PASS at `0.4211`; `oos_tax`: FAIL at `0.6664`) |

- **Failure analysis (`oos_tax`):** `"what are the income tax slabs for senior citizens in India?"` scored `best_vec_sim = 0.6664` (above `LOW_CONFIDENCE_THRESHOLD = 0.55`) because legal/jurisdictional terms (`"India"`, `"citizens"`) overlap with DPDP/IT Act embeddings. Raising the threshold or combining with Day 3's LLM refusal prompt will address moderate-similarity out-of-scope queries.
- **`pytest` results:**
  - Fast default run (`pytest -v`): `9 passed, 2 deselected in 11.57s`
  - Full run (`pytest -m "slow or not slow" -v`): `11 passed in 23.29s`

## 5. Design Decisions Made
- **Boundary-aware retrieval units (indexing only):** Differs from `PLAN.md` ("never fixed size") by splitting only very long sections (`> 1200` chars) at sub-section/clause boundaries into ~800–1200 char units for embedding/BM25 precision, while always aggregating and citing at the full parent section level.
- **Low-confidence threshold (`0.55`):** Set `LOW_CONFIDENCE_THRESHOLD = 0.55` as a tunable constant in `src/retrieval/search.py` and exposed `best_vector_similarity` in CLI/evaluation outputs.

## 6. Known Limitations & Open Issues
- **Out-of-scope threshold sensitivity:** Legal queries from other Indian statutes (e.g. Income Tax Act) can score ~0.66 cosine similarity, so Day 3's LLM grounding/refusal prompt must remain strict even when `low_confidence` is `False`.
- **Section 43A vs. DPDP Sec 44(2)(a):** The IT Act PDF lists Section 43A as in-force, while DPDP Act Section 44(2)(a) states `"section 43A shall be omitted"` (commencement notification status is not in the corpus).

## 7. How to Run It
```powershell
# Build (or --rebuild) the ChromaDB + BM25 index
.\.venv\Scripts\python.exe -m src.retrieval.build_index

# Search from the CLI
.\.venv\Scripts\python.exe -m src.retrieval.cli "what is the penalty for a personal data breach"

# Run retrieval evaluation
.\.venv\Scripts\python.exe -m src.retrieval.evaluate_retrieval

# Run fast tests (default) / full tests
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m pytest -m "slow or not slow" -v
```

## 8. Plan for Day 3
- Build a provider-agnostic LLM wrapper configured via `.env`.
- Implement cited answer generation (`[Act, Sec N]`) strictly from retrieved sections, plus automated citation validation and safe refusal handling.

---

## 9. Fix Round 1 (Calibration, Out-of-Corpus Detector, Definition Boost, Fast Tests)

### Low-Confidence Gate Calibration (`tests/calibration_queries.json`)
Calibrated over `25` in-scope natural-language queries and `15` out-of-scope queries (easy, adjacent-law, and vocabulary-sharing):
- **In-scope:** `vec_sim` min `0.7599` / median `0.8131` / max `0.9055`; `term_overlap` min `0.5000` / max `1.0000`.
- **Out-of-scope:** `vec_sim` min `0.4211` / median `0.6640` / max `0.7649`; `term_overlap` min `0.1250` / max `0.5000`.

| Threshold `T` (`vec_sim < T`) | False Refusals (in-scope) | Misses (OOS accepted) |
|---:|---:|---:|
| 0.50 | 0 / 25 | 12 / 15 |
| 0.55 | 0 / 25 | 11 / 15 |
| 0.60 | 0 / 25 | 10 / 15 |
| 0.65 | 0 / 25 | 8 / 15 |
| 0.70 | 0 / 25 | 4 / 15 |
| 0.75 | 0 / 25 | 2 / 15 |
| 0.80 | 8 / 25 | 0 / 15 |
| 0.85 | 20 / 25 | 0 / 15 |

- **Combined rule (`vec_sim < T1 OR term_overlap < T2`):** Chosen `T1 = 0.70`, `T2 = 0.35` (in `src/retrieval/config.py`), giving `0/25` false refusals (`+0.06` `vec_sim` and `+0.15` `term_overlap` safety margin below every in-scope query) and `1/15` OOS misses (the IPC query, which is caught by the out-of-corpus Act detector).
- **Two-layer defense:** This retrieval gate is a **first layer**; Day 3's grounded LLM prompt and citation validator act as **second layers**.

### Out-of-Corpus Act Detector (`src/retrieval/query_utils.py`)
Queries naming non-corpus laws (e.g. `Right to Information Act`, `Indian Penal Code`, `Income Tax Act`, `GDPR`, `Companies Act`, `Consumer Protection Act`, `CrPC`, `BNS`, `Telecom Act`) without an explicit corpus Act filter now return `results = []`, `out_of_corpus_act = <name>`, and `low_confidence = True`.

### Definition Query Boost
Definitional queries (`what is`, `meaning of`, `define`, `definition of`, `what does X mean`) now pull the best-matching `Sec 2` unit into the top 3 with `match_type="definition"`:
- `"definition of personal data and data fiduciary"`: DPDP `Sec 2` moved from rank `[5]` to rank `[2]` (`match=definition`, `vec=0.7874`).
- `"what is a computer resource"`: IT Act `Sec 2` placed at rank `[2]` (`match=definition`, `vec=0.7463`).

### Test Speed & Updated Evaluation
- **Lazy heavy imports:** `chromadb` and `sentence_transformers` are imported lazily inside `LegalSearcher.__init__`.
  - Default fast `pytest -v`: **`11 passed, 2 deselected in 0.31s`** (down from `11.57s`).
  - Full `pytest -m "slow or not slow" -v`: **`13 passed in 23.34s`**.
- **Updated `evaluate_retrieval.py`:** `hit@1 = 10/10 (100.0%)`, `hit@3 = 10/10 (100.0%)`, `hit@5 = 10/10 (100.0%)`, out-of-scope accuracy `2/2` (`oos_tax` and `oos_cooking` both `low_confidence=True`).
