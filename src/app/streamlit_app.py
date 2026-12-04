"""Streamlit UI for the Cited Legal Research Assistant (Day 4 Run A skeleton)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import streamlit as st
from dotenv import load_dotenv

from src.app.ui_helpers import (
    load_saved_results,
    split_answer_blocks,
    status_badge,
)
from src.llm.client import DEFAULT_MODELS

DEFAULT_SAVED_RESULTS_PATH = Path("data/cache/battery_results_run_j.json")


@st.cache_resource
def get_searcher() -> Any:
    """Lazily instantiate and cache LegalSearcher (never called at module import)."""
    from src.retrieval.search import LegalSearcher

    return LegalSearcher()


def _get_provider_and_model() -> tuple[str, str]:
    load_dotenv()
    provider = os.getenv("LLM_PROVIDER", "mock").strip().lower() or "mock"
    model = os.getenv("LLM_MODEL", "").strip() or DEFAULT_MODELS.get(provider, provider)
    return provider, model


def _render_result(result: dict[str, Any], is_saved: bool = False) -> None:
    if is_saved:
        st.info("Showing **saved result (not live)** from battery log.")

    label = result.get("label") or result.get("verification_status", "UNKNOWN")
    badge_text, badge_colour = status_badge(label)
    tier = result.get("tier", "UNKNOWN")

    col1, col2 = st.columns([1, 1])
    with col1:
        st.markdown(f"**Status:** :{badge_colour}[{badge_text}]")
    with col2:
        st.markdown(f"**Confidence Tier:** `{tier}`")

    blocks = split_answer_blocks(result.get("answer", ""))
    if blocks["status_lines"]:
        for sl in blocks["status_lines"]:
            st.caption(sl)

    st.subheader("Answer")
    st.write(blocks["body"] or "_No answer text._")

    if blocks["related_notes"]:
        for note in blocks["related_notes"]:
            st.info(note)

    limitations = (result.get("limitations") or "").strip()
    if limitations:
        st.subheader("Limitations")
        st.write(limitations)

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


def main() -> None:
    st.set_page_config(
        page_title="Cited Legal Research Assistant",
        layout="wide",
    )

    st.title("Cited Legal Research Assistant")
    st.caption(
        "Plain-English legal research over the IT Act, 2000 and DPDP Act, 2023 "
        "with verified section citations."
    )
    st.warning("Disclaimer: Not legal advice. For informational and research purposes only.")

    provider, model = _get_provider_and_model()
    saved_records = load_saved_results(DEFAULT_SAVED_RESULTS_PATH)

    with st.sidebar:
        st.header("Configuration")
        st.text_input("Provider (read-only)", value=provider, disabled=True)
        st.text_input("Model (read-only)", value=model, disabled=True)

        st.divider()
        st.header("Dev: load saved battery answer")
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
            st.caption("No saved battery results file found.")

    query = st.text_area(
        "Ask a legal question about the IT Act 2000 or DPDP Act 2023:",
        value=selected_record["query"] if selected_record else "",
        height=90,
    )
    ask_clicked = st.button("Ask", type="primary")

    if ask_clicked:
        if not query.strip():
            st.error("Please enter a question.")
        elif provider == "mock":
            st.info("Mock provider: no live answer")
        else:
            from src.llm.answer import generate_answer
            from src.llm.client import LLMClient

            searcher = get_searcher()
            client = LLMClient(provider=provider, model=model)
            with st.spinner("Generating cited answer..."):
                res = generate_answer(query.strip(), searcher=searcher, client=client, k=8)
            _render_result(res, is_saved=False)
    elif selected_record is not None:
        _render_result(selected_record, is_saved=True)


if __name__ == "__main__":
    main()
