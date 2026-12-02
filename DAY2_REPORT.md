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
