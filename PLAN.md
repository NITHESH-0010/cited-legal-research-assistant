# PLAN: Cited Legal Research Assistant (IT Act 2000 + DPDP Act 2023)

## 1. Goal
Answer plain-English legal questions about the two Acts, with every
claim backed by an exact citation (Act name + section number + quoted
text). If the corpus does not support an answer, the system must say so
instead of guessing.

## 2. Success criteria
- Every answer contains citations; every citation points to a section
  that really exists in the corpus (validated automatically).
- Out-of-scope or unsupported questions get a clear "not found in the
  provided Acts" response.
- Evaluated on a set of at least 25 test questions with metrics.
- Runs locally with one command; README explains setup.

## 3. Architecture
1. Ingest: PDF -> one chunk per section -> data/processed/sections.json
   Metadata per chunk: act_name, chapter, section_number, section_title,
   text, status (in-force / omitted / repealed), cross_references.
2. Index: sentence-transformers embeddings in ChromaDB + BM25 keyword
   index.
3. Retrieve: hybrid search (BM25 + vector), merged and re-ranked. Exact
   section mentions in the query (e.g. "section 43A") are looked up
   directly first.
4. Generate: LLM prompted to answer ONLY from retrieved sections, using
   a fixed citation format [Act, Sec N].
5. Verify: a citation validator checks every cited section exists in
   sections.json and that quoted text appears in that section. Failed
   answers are retried once, then replaced by a safe refusal.
6. UI: Streamlit app showing the answer, citations, and the source
   section text side by side.
7. Evaluate: scripted test set producing retrieval hit@k, citation
   validity rate, and refusal accuracy.

## 4. Schedule (daytime work only; I am unavailable 5-10 pm)
- Day 1 (Wed 2 Dec): scaffold + ingestion + section-parsing checks.
  Exit: sections.json verified; section counts sane.
- Day 2 (Thu 3 Dec): embeddings, ChromaDB, BM25, hybrid retrieval,
  direct section lookup. Exit: retrieval works from a CLI.
- Day 3 (Fri 4 Dec): LLM generation (provider-agnostic wrapper, config
  in .env) + citation format + citation validator.
  Exit: cited answers with validation from the CLI.
- Day 4 (Sat 5 Dec): Streamlit UI + refusal handling + disclaimer.
  Exit: full demo runs end to end.
- Day 5 (Sun 6 Dec): evaluation set (25+ questions), metrics, fixes
  from failures. Exit: metrics table in README.
- Buffer (Mon 7 - Tue 8 Dec): polish, README, demo script, final
  GitHub push. Do not plan new features here.

## 5. Key design decisions
- Chunk by legal section, never by fixed size, so citations are exact.
- Hybrid retrieval because legal queries mix exact terms ("section
  66", "data fiduciary") with natural-language questions.
- Track section status (omitted/repealed/amended) so the assistant
  never cites a removed provision as current law.
- Store definitions sections (Sec 2 in both Acts) as separate chunks;
  attach relevant definitions to answers where needed.
- LLM provider is behind one wrapper file so it can be swapped.
- Show a "not legal advice" disclaimer in the UI and README.

## 6. Risks and mitigations
- PDF parsing errors at section boundaries -> verify counts and sample
  chunks on Day 1 before building on top.
- Hallucinated citations -> automated validator (Day 3).
- API rate limits or cost -> cache responses; keep top-k small.
- Running out of time -> the Day 1-4 path is the minimum viable
  product; evaluation depth and UI polish are the first things to cut.

## 7. Working rules for the agent (MANDATORY, every task)
1. Read PLAN.md and PROGRESS.md fully before doing anything.
2. Only do the task I ask for; do not jump ahead in the schedule.
3. After EVERY change, update PROGRESS.md before replying (see its
   format). Never leave PROGRESS.md stale.
4. Never delete or rewrite old PROGRESS.md log entries; only append.
5. If you make a design decision that differs from this plan, record
   it in the Decisions table in PROGRESS.md and tell me.
6. Keep code simple, commented, and runnable. Include how to run it.
7. Never invent legal text. All legal content must come from the PDFs.
8. Commit to git at the end of each day's work with a clear message.
9. Git automation (MANDATORY): after every completed task, update
   PROGRESS.md first, then run: git add -A, git status (check that no
   .env, keys, .venv or secrets are staged), git commit with a clear
   message "Day N: <what changed>", then git push origin main. Show me
   the commit hash and the push result. Never force push. Never
   rewrite history. Never commit .env or API keys. If a push fails,
   record it under Open issues in PROGRESS.md and tell me.
10. Daily report: at the end of each day's work, create or update
    DAYN_REPORT.md (N = day number) in plain English, using only real
    results. DAYN_REPORT.md must exist before the next day starts.
    Update the README status section. Commit and push.
11. On every commit, update the CURRENT STATE block in PROGRESS.md so
    it matches the repo. Keep it under 30 lines.
12. Finish every task reply with git status and git log -1 --oneline.
    Never leave unpushed work.
