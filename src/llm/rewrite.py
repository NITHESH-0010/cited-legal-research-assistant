"""Query rewriting using the configured LLM, with RRF merge over rewritten queries."""

from __future__ import annotations

import json
from typing import Any

from src.llm.client import LLMClient, get_default_client
from src.retrieval.config import DPDP_ACT, IT_ACT, RRF_K
from src.retrieval.query_utils import detect_out_of_corpus_act, parse_direct_mentions
from src.retrieval.units import make_parent_key

REWRITE_SYSTEM = (
    "You are a legal search query rewriter for two Indian laws: "
    "the Information Technology Act, 2000 (IT Act) and the Digital Personal Data Protection Act, 2023 (DPDP Act). "
    "Turn the user's plain-English question into 2-3 short legal-terminology search queries, "
    "and list which Act(s) it likely concerns ('IT Act', 'DPDP Act', or both). "
    "Do NOT answer the question and do NOT invent or guess section numbers. "
    'Respond with JSON only: {"queries": ["..."], "acts": ["IT Act", "DPDP Act"]}.'
)


def _map_act_flag(acts: list[str]) -> str | None:
    norm = " ".join(str(a).lower() for a in acts)
    has_it = "it" in norm or "information technology" in norm
    has_dpdp = "dpdp" in norm or "data protection" in norm
    if has_it and not has_dpdp:
        return "it"
    if has_dpdp and not has_it:
        return "dpdp"
    return None


def rewrite_and_retrieve(
    query: str,
    searcher: Any,
    client: LLMClient | None = None,
    k: int = 8,
) -> tuple[dict[str, Any], list[str]]:
    """Rewrite plain-English query if appropriate, merge via RRF, and return (context, rewritten_queries)."""
    # Skip rewriting if direct section lookup or out-of-corpus Act
    if parse_direct_mentions(query) or detect_out_of_corpus_act(query):
        return searcher.get_context(query, k=k), []

    base_ctx = searcher.get_context(query, k=k)
    if base_ctx["low_confidence_tier"] == "HARD":
        return base_ctx, []

    llm = client or get_default_client()
    rewritten_queries: list[str] = []
    act_flag: str | None = None

    try:
        raw = llm.complete(REWRITE_SYSTEM, query, json_mode=True, temperature=0.0)
        parsed = json.loads(raw)
        q_list = parsed.get("queries") or []
        rewritten_queries = [str(q).strip() for q in q_list if str(q).strip()][:3]
        acts = parsed.get("acts") or []
        if isinstance(acts, list):
            act_flag = _map_act_flag(acts)
    except Exception:
        # Fall back to original question only
        return base_ctx, []

    if not rewritten_queries:
        return base_ctx, []

    # Merge original query + rewritten queries with Reciprocal Rank Fusion
    rrf_scores: dict[str, float] = {}
    best_item_by_key: dict[str, dict[str, Any]] = {}

    all_queries = [(query, None)] + [(rq, act_flag) for rq in rewritten_queries]
    for q_text, a_flag in all_queries:
        res = searcher.search(q_text, top_k=k, act=a_flag)
        for rank, item in enumerate(res["results"], start=1):
            key = make_parent_key(item["act_name"], item["section_number"])
            rrf_scores[key] = rrf_scores.get(key, 0.0) + 1.0 / (RRF_K + rank)
            if key not in best_item_by_key:
                best_item_by_key[key] = item

    ranked_keys = sorted(rrf_scores.keys(), key=lambda key: rrf_scores[key], reverse=True)[:k]
    merged_results = [best_item_by_key[key] for key in ranked_keys]
    merged_related = searcher._related_sections(merged_results)

    # Enrich via get_context's structure while keeping base_ctx confidence tier
    def enrich(item: dict[str, Any]) -> dict[str, Any]:
        sec = searcher.sections_by_key[make_parent_key(item["act_name"], item["section_number"])]
        out = {
            "act_name": sec["act_name"],
            "section_number": sec["section_number"],
            "section_title": sec["section_title"],
            "chapter": sec["chapter"],
            "status": sec["status"],
            "status_note": sec.get("status_note"),
            "footnotes": sec.get("footnotes", []),
            "text": sec["text"],
            "match_type": item["match_type"],
            "score": round(rrf_scores.get(make_parent_key(sec["act_name"], sec["section_number"]), item["score"]), 4),
            "vector_similarity": item.get("vector_similarity"),
        }
        if "related_to" in item:
            out["related_to"] = item["related_to"]
        return out

    related_enriched = [enrich(r) for r in merged_related]
    existing_keys = set(ranked_keys) | {
        make_parent_key(x["act_name"], x["section_number"]) for x in related_enriched
    }
    amended_by_map = getattr(searcher, "amended_by", {})
    for key in ranked_keys:
        sec = searcher.sections_by_key[key]
        for amend_key in amended_by_map.get(key, []):
            if amend_key in existing_keys:
                for rel_item in related_enriched:
                    if make_parent_key(rel_item["act_name"], rel_item["section_number"]) == amend_key:
                        rel_item["amended_by"] = True
                        rel_item["amended_target"] = f"{sec['act_name']} Sec {sec['section_number']}"
                continue
            amend_sec = searcher.sections_by_key.get(amend_key)
            if not amend_sec:
                continue
            existing_keys.add(amend_key)
            related_enriched.append(
                {
                    "act_name": amend_sec["act_name"],
                    "section_number": amend_sec["section_number"],
                    "section_title": amend_sec["section_title"],
                    "chapter": amend_sec["chapter"],
                    "status": amend_sec["status"],
                    "status_note": amend_sec.get("status_note"),
                    "footnotes": amend_sec.get("footnotes", []),
                    "text": amend_sec["text"],
                    "match_type": "related",
                    "score": 0.0,
                    "vector_similarity": None,
                    "amended_by": True,
                    "amended_target": f"{sec['act_name']} Sec {sec['section_number']}",
                }
            )

    merged_ctx = {
        "query": query,
        "low_confidence_tier": base_ctx["low_confidence_tier"],
        "out_of_corpus_act": base_ctx.get("out_of_corpus_act"),
        "best_vector_similarity": base_ctx.get("best_vector_similarity"),
        "top_term_overlap": base_ctx.get("top_term_overlap"),
        "sections": [enrich(r) for r in merged_results],
        "related_sections": related_enriched,
    }
    return merged_ctx, rewritten_queries
