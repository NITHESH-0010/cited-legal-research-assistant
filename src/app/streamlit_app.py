"""Streamlit UI for the Cited Legal Research Assistant (v1.0.0)."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

# Streamlit puts src/app on sys.path rather than the repo root; ensure the
# repo root is importable when launched via `streamlit run src/app/streamlit_app.py`.
_REPO_ROOT = str(Path(__file__).resolve().parents[2])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import streamlit as st
from dotenv import load_dotenv

from scripts.eval_report import compute_eval_40_report
from src.app.ui_helpers import (
    REFUSAL_MESSAGES,
    extract_limitation_citations,
    get_app_status,
    load_saved_results,
    load_sections_map,
    log_question_event,
    read_app_version,
    refusal_kind,
    render_highlighted_html,
    retrieved_not_cited,
    split_answer_blocks,
    status_badge,
)
from src.llm.client import DEFAULT_MODELS
from src.validate.citations import format_citation_id, normalize_act_label

DEMO_RESULTS_PATH = Path("data/demo/demo_results.json")
FALLBACK_CACHE_PATH = Path("data/cache/battery_results_run_j.json")
SECTIONS_PATH = Path("data/processed/sections.json")
EVAL_QUESTIONS_40_PATH = Path("tests/eval_questions_40.json")
EVAL_RESULTS_40_PATH = Path("data/eval/eval_results_40.json")
LOG_PATH = Path("logs/app.log")

FRIENDLY_PROVIDER_ERROR = (
    "The AI provider is busy or out of quota. "
    "Try again later or open a demo answer from the sidebar."
)


@st.cache_resource
def get_searcher() -> Any:
    """Lazily instantiate and cache LegalSearcher (never called at module import)."""
    from src.retrieval.search import LegalSearcher

    return LegalSearcher()


@st.cache_data
def get_sections_map() -> dict[str, dict[str, Any]]:
    """Load and cache sections.json indexed by '[Act, Sec N]'."""
    return load_sections_map(SECTIONS_PATH)


def _get_provider_and_model() -> tuple[str, str]:
    load_dotenv()
    provider = os.getenv("LLM_PROVIDER", "mock").strip().lower() or "mock"
    model = os.getenv("LLM_MODEL", "").strip() or DEFAULT_MODELS.get(provider, provider)
    return provider, model


def _load_demo_or_cache() -> tuple[list[dict[str, Any]], str]:
    if DEMO_RESULTS_PATH.exists():
        return load_saved_results(DEMO_RESULTS_PATH), "Demo answers (saved, not live)"
    return load_saved_results(FALLBACK_CACHE_PATH), "Dev: load saved battery answer (saved, not live)"


def _get_retrieved_ids(result: dict[str, Any]) -> list[str]:
    if "retrieved_ids" in result and result["retrieved_ids"]:
        return list(result["retrieved_ids"])
    ctx = result.get("context") or {}
    secs = list(ctx.get("sections", [])) + list(ctx.get("related_sections", []))
    return [format_citation_id(s["act_name"], s["section_number"]) for s in secs]


def _render_section_body(sec: dict[str, Any], quotes: list[str]) -> None:
    title = sec.get("section_title", "")
    status = sec.get("status", "unknown")
    st.markdown(f"**{title}**")
    if str(status).lower() == "omitted":
        st.error("Status: OMITTED (removed/omitted in the provided Act — not current law)")
    else:
        st.caption(f"Status: `{status}`")

    rows = sec.get("rows")
    if rows and "schedule" in str(sec.get("section_number", "")).lower():
        st.table(rows)
    else:
        st.markdown(render_highlighted_html(sec.get("text", ""), quotes), unsafe_allow_html=True)


def _render_result(result: dict[str, Any], sections_map: dict[str, dict[str, Any]], is_saved: bool = False) -> None:
    if is_saved:
        run_info = result.get("run_name") or "saved battery run"
        st.warning(f"SAVED RESULT, NOT LIVE — loaded from {run_info}.")

    label = result.get("label") or result.get("verification_status", "UNKNOWN")
    badge_text, badge_colour = status_badge(label)
    tier = result.get("tier", "UNKNOWN")

    col1, col2 = st.columns([1, 1])
    with col1:
        st.markdown(f"**Status:** :{badge_colour}[{badge_text}]")
    with col2:
        st.markdown(f"**Confidence Tier:** `{tier}`")

    r_kind = refusal_kind(result)
    if r_kind is not None:
        st.info(REFUSAL_MESSAGES[r_kind])

    blocks = split_answer_blocks(result.get("answer", ""))
    if blocks["status_lines"]:
        for sl in blocks["status_lines"]:
            st.caption(sl)

    left_col, right_col = st.columns([1, 1])

    with left_col:
        st.subheader("Answer")
        st.write(blocks["body"] or "_No answer text._")

        if blocks["related_notes"]:
            for note in blocks["related_notes"]:
                st.info(note)

        limitations = (result.get("limitations") or "").strip()
        if limitations:
            st.subheader("Limitations")
            st.write(limitations)

        if r_kind in ("NO_ANSWER", "HARD_OOS") and limitations:
            lim_cits = extract_limitation_citations(limitations)
            if lim_cits:
                st.markdown("**The Acts may still be relevant** *(not verified)*:")
                for lc in lim_cits:
                    st.markdown(f"- `{lc}`")

        warnings = result.get("warnings") or []
        with st.expander(f"Warnings ({len(warnings)})", expanded=False):
            if warnings:
                for w in warnings:
                    st.warning(str(w))
            else:
                st.write("No validator warnings.")

        st.subheader("Citations")
        citations = result.get("citation_results") or result.get("citations") or []
        if not citations:
            st.write("No citations.")
        else:
            for c in citations:
                valid = bool(c.get("valid", False))
                tag = "VALID" if valid else "INVALID"
                act = c.get("act", "")
                sec = c.get("section", "")
                quote = c.get("quote", "")
                st.markdown(f"- **[{tag}]** `{act}, {sec}` — \"{quote}\"")

    with right_col:
        st.subheader("Source Sections")
        citations = result.get("citation_results") or result.get("citations") or []
        quotes_by_cid: dict[str, list[str]] = {}
        for c in citations:
            if not c.get("valid", False):
                continue
            cid = format_citation_id(normalize_act_label(str(c.get("act", ""))), str(c.get("section", "")).strip())
            quotes_by_cid.setdefault(cid, []).append(str(c.get("quote", "")))

        if quotes_by_cid:
            for cid, qlist in quotes_by_cid.items():
                sec_obj = sections_map.get(cid)
                with st.expander(f"{cid}", expanded=True):
                    if sec_obj:
                        _render_section_body(sec_obj, qlist)
                    else:
                        st.caption("Section text not found in sections.json.")
        elif r_kind not in ("UNVERIFIED", "NO_ANSWER"):
            st.write("No valid cited sections to display.")

        retrieved_ids = _get_retrieved_ids(result)
        if r_kind in ("UNVERIFIED", "NO_ANSWER"):
            st.markdown("**Retrieved source sections (for manual review)**")
            if not retrieved_ids:
                st.write("No retrieved sections recorded.")
            for rid in retrieved_ids:
                sec_obj = sections_map.get(rid)
                with st.expander(rid, expanded=False):
                    if sec_obj:
                        _render_section_body(sec_obj, [])
                    else:
                        st.caption("Section text not found in sections.json.")

    uncited = retrieved_not_cited(retrieved_ids, citations)
    if uncited:
        st.divider()
        st.subheader("Retrieved but not cited by the answer (not verified)")
        for rid in uncited:
            sec_obj = sections_map.get(rid)
            title = sec_obj.get("section_title", "") if sec_obj else ""
            header = f"{rid} — {title}" if title else rid
            with st.expander(header, expanded=False):
                if sec_obj:
                    _render_section_body(sec_obj, [])
                else:
                    st.caption("Section text not found in sections.json.")


def _render_evaluation_tab(provider: str, model: str, key_set: bool) -> None:
    st.warning("SAVED RESULT, NOT LIVE — loaded from data/eval/eval_results_40.json.")

    if not EVAL_QUESTIONS_40_PATH.exists():
        st.error("Missing tests/eval_questions_40.json.")
        return

    questions_40 = json.loads(EVAL_QUESTIONS_40_PATH.read_text(encoding="utf-8"))
    results_40 = (
        json.loads(EVAL_RESULTS_40_PATH.read_text(encoding="utf-8"))
        if EVAL_RESULTS_40_PATH.exists()
        else []
    )
    report = compute_eval_40_report(results_40, questions_40)

    if report["not_run_ids"]:
        st.warning(f"PARTIAL EVALUATION — NOT RUN: {', '.join(report['not_run_ids'])}")

    c1, c2, c3 = st.columns(3)
    for col, key, title in [
        (c1, "overall", "Overall (40)"),
        (c2, "dev25", "dev25 (Run J seed 0)"),
        (c3, "new15", "new15 (live seed 0)"),
    ]:
        s = report[key]
        with col:
            st.markdown(f"**{title}**")
            st.write(
                f"Questions: `{s['executed_with_result']}` executed with a result / "
                f"`{s['llm_errors']}` LLM errors / `{s['not_run']}` not run"
            )
            st.write(f"Citation validity: `{s['citation_validity']*100:.1f}%` ({s['valid_citations']}/{s['total_citations']})")
            st.write(
                f"Behavior strict / lenient: `{s['strict_accuracy']*100:.1f}%` / "
                f"`{s['lenient_accuracy']*100:.1f}%` (LLM_ERROR counts as a miss)"
            )
            st.write(
                f"Gold sections: `{s['gold_coverage']*100:.1f}%` "
                f"({s['gold_hits']}/{s['gold_total']} gold sections; LLM_ERROR counts as a miss)"
            )
            ref_str = (
                f"`{s['refusal_accuracy']*100:.1f}%` ({s['refuse_pass']}/{s['refuse_total']})"
                if s["refusal_accuracy"] is not None
                else "`n/a`"
            )
            st.write(f"Refusal accuracy: {ref_str}")

    if st.button("Re-check retrieval now (no key needed)"):
        searcher = get_searcher()
        gold_qs = [q for q in questions_40 if q.get("must_cite")]
        hits = 0
        for q in gold_qs:
            resp = searcher.search(q["question"], top_k=5)
            got_cids = {format_citation_id(r["act_name"], r["section_number"]) for r in resp["results"][:5]}
            must_cids = {f"[{m.strip().strip('[]')}]" for m in q["must_cite"]}
            if got_cids & must_cids:
                hits += 1
        pct = (hits / len(gold_qs) * 100) if gold_qs else 0.0
        st.success(f"Live retrieval hit@5 across {len(gold_qs)} gold-bearing questions: {hits}/{len(gold_qs)} ({pct:.1f}%)")

    if provider != "mock" and key_set:
        if st.button("Run full live evaluation"):
            from src.llm.answer import generate_answer
            from src.llm.client import LLMClient

            searcher = get_searcher()
            prog = st.progress(0.0)
            live_rows: list[dict[str, Any]] = []
            stopped_429 = False
            for idx, q in enumerate(questions_40):
                client = LLMClient(provider=provider, model=model, seed=0, max_retries=0)
                res = generate_answer(q["question"], searcher=searcher, client=client, k=8)
                is_429 = any(
                    "429" in str(f).lower() or "resource_exhausted" in str(f).lower()
                    for att in res.get("attempts", [])
                    for f in att.get("failures", [])
                )
                cits = [
                    {
                        "act": c.get("act", ""),
                        "section": c.get("section", ""),
                        "quote": c.get("quote", ""),
                        "valid": bool(c.get("valid", False)),
                    }
                    for c in res.get("citation_results", [])
                ]
                live_rows.append(
                    {
                        **q,
                        "label": res["verification_status"],
                        "answerable": res["answerable"],
                        "limitations": res["limitations"],
                        "citations": cits,
                    }
                )
                prog.progress((idx + 1) / len(questions_40))
                if is_429:
                    stopped_429 = True
                    break
            if stopped_429:
                st.warning(f"PARTIAL (stopped on 429): completed {len(live_rows)}/{len(questions_40)} questions.")
            live_rep = compute_eval_40_report(live_rows, questions_40)
            st.dataframe(live_rep["table"], use_container_width=True)

    st.subheader("Per-Question Evaluation Results")
    st.dataframe(report["table"], use_container_width=True)


def main() -> None:
    version = read_app_version()
    st.set_page_config(
        page_title=f"Cited Legal Research Assistant v{version}",
        layout="wide",
    )
    st.session_state.setdefault("is_running", False)

    st.title(f"Cited Legal Research Assistant (v{version})")
    st.caption(
        "Plain-English legal research over the IT Act, 2000 and DPDP Act, 2023 "
        "with verified section citations."
    )
    st.warning("Disclaimer: Not legal advice. For informational and research purposes only.")

    provider, model = _get_provider_and_model()
    app_status = get_app_status(provider=provider, model=model, log_path=LOG_PATH)
    saved_records, dropdown_header = _load_demo_or_cache()
    sections_map = get_sections_map()

    with st.sidebar:
        st.header("Configuration")
        st.text_input("Provider (read-only)", value=provider, disabled=True)
        st.text_input("Model (read-only)", value=model, disabled=True)

        with st.expander("Status", expanded=False):
            st.write(f"**Index:** `{app_status['index_status']}`")
            st.write(f"**Sections:** `{app_status['section_count']}` | **Units:** `{app_status['unit_count']}`")
            st.write(f"**Provider / Model:** `{provider}` / `{model}`")
            st.write(f"**API key set:** `{'yes' if app_status['key_set'] else 'no'}`")
            st.write(f"**App version:** `v{app_status['version']}`")
            st.write(f"**Log file:** `{app_status['log_path']}`")

        st.divider()
        st.header(dropdown_header)
        selected_record: dict[str, Any] | None = None
        if saved_records:
            options = [
                f"{r['id']} | seed {r.get('seed', 0)} ({r.get('label', '')})"
                for r in saved_records
            ]
            choice = st.selectbox(
                "Saved run (question id + seed)",
                options=["-- None --", *options],
                index=0,
            )
            if choice != "-- None --":
                idx = options.index(choice)
                selected_record = saved_records[idx]
        else:
            st.caption("No saved demo or battery results found.")

    tab_ask, tab_eval = st.tabs(["Ask & Demo", "Evaluation"])

    with tab_ask:
        query = st.text_area(
            "Ask a legal question about the IT Act 2000 or DPDP Act 2023:",
            value=selected_record["query"] if selected_record else "",
            max_chars=500,
            height=90,
        )
        ask_clicked = st.button("Ask", type="primary", disabled=st.session_state["is_running"])

        if ask_clicked:
            cleaned_query = query.strip()
            if not cleaned_query:
                pass  # Ignore empty input
            elif len(cleaned_query) > 500:
                st.error("Question must be 500 characters or fewer.")
            elif provider == "mock":
                st.info("Mock provider: no live answer")
            else:
                from src.llm.answer import generate_answer
                from src.llm.client import LLMClient

                st.session_state["is_running"] = True
                t0 = time.perf_counter()
                try:
                    searcher = get_searcher()
                    client = LLMClient(provider=provider, model=model, max_retries=0)
                    with st.spinner("Generating cited answer..."):
                        res = generate_answer(cleaned_query, searcher=searcher, client=client, k=8)
                    elapsed = time.perf_counter() - t0
                    log_question_event(
                        LOG_PATH,
                        query=cleaned_query,
                        tier=str(res.get("tier", "UNKNOWN")),
                        label=str(res.get("verification_status", "UNKNOWN")),
                        retries=int(res.get("retries", 0)),
                        latency_s=elapsed,
                        error=str(res.get("limitations", "")) if res.get("verification_status") == "LLM_ERROR" else "",
                    )
                    if res.get("verification_status") == "LLM_ERROR":
                        st.error(FRIENDLY_PROVIDER_ERROR)
                    else:
                        _render_result(res, sections_map, is_saved=False)
                except Exception as exc:
                    elapsed = time.perf_counter() - t0
                    log_question_event(
                        LOG_PATH,
                        query=cleaned_query,
                        tier="UNKNOWN",
                        label="ERROR",
                        retries=0,
                        latency_s=elapsed,
                        error=type(exc).__name__,
                    )
                    st.error(FRIENDLY_PROVIDER_ERROR)
                finally:
                    st.session_state["is_running"] = False
        elif selected_record is not None:
            _render_result(selected_record, sections_map, is_saved=True)

    with tab_eval:
        _render_evaluation_tab(provider, model, app_status["key_set"])


if __name__ == "__main__":
    main()
