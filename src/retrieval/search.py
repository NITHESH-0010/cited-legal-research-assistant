"""Hybrid legal retrieval: direct section lookup + ChromaDB vector + BM25 RRF.

All results are returned at the parent SECTION level, never unit level.
"""

from __future__ import annotations

import json
import os
import pickle
import re
from pathlib import Path
from typing import Any

import chromadb
from dotenv import load_dotenv

from src.retrieval.build_index import (
    BM25_PATH,
    CHROMA_DIR,
    COLLECTION_NAME,
    DEFAULT_EMBED_MODEL,
    MANIFEST_PATH,
    load_embed_model,
    tokenize_bm25,
)
from src.retrieval.units import SECTIONS_PATH, load_sections, make_parent_key

# Cosine similarity threshold below which semantic results are flagged low-confidence.
# Tuned for BAAI/bge-small-en-v1.5 normalized embeddings (1 - cosine_distance).
LOW_CONFIDENCE_THRESHOLD = 0.55

RRF_K = 60
CANDIDATE_POOL_N = 20

IT_ACT = "Information Technology Act, 2000"
DPDP_ACT = "Digital Personal Data Protection Act, 2023"

# Direct section mention patterns:
#   "section 43A", "sec. 66", "s. 8(1)(j)", "sections 66 and 66A"
DIRECT_SEC_RE = re.compile(
    r"\b(?:sections?|secs?\.?|s\.)\s*(\d+[A-Z]?)(?:\([a-z0-9]+\))*",
    re.IGNORECASE,
)
# Also catch "sections 66 and 66A" / "sections 6, 7 and 8"
MULTI_SEC_RE = re.compile(
    r"\bsections?\s+(\d+[A-Z]?(?:\s*(?:,|and|or)\s*\d+[A-Z]?)+)",
    re.IGNORECASE,
)
SCHEDULE_MENTION_RE = re.compile(
    r"\b(?:(first|second|third|fourth)\s+schedule|the\s+schedule|dpdp\s+schedule)\b",
    re.IGNORECASE,
)


def detect_act_filter(query: str, act_flag: str | None = None) -> str | None:
    """Detect whether the query or CLI flag restricts search to a specific Act."""
    if act_flag:
        flag = act_flag.strip().lower()
        if flag in ("it", "it_act", "it2000"):
            return IT_ACT
        if flag in ("dpdp", "dpdp2023"):
            return DPDP_ACT

    q = query.lower()
    has_it = bool(re.search(r"\bit\s+act\b|\binformation\s+technology\b", q))
    has_dpdp = bool(re.search(r"\bdpdp\b|\bdigital\s+personal\s+data\b", q))
    if has_it and not has_dpdp:
        return IT_ACT
    if has_dpdp and not has_it:
        return DPDP_ACT
    return None


def parse_direct_mentions(query: str) -> list[str]:
    """Extract explicit section or schedule numbers from a query string."""
    mentions: list[str] = []
    seen: set[str] = set()

    def add(val: str) -> None:
        norm = val.upper() if re.match(r"^\d+[a-z]+$", val, re.I) else val
        if norm not in seen:
            seen.add(norm)
            mentions.append(norm)

    for m in MULTI_SEC_RE.finditer(query):
        for tok in re.findall(r"\d+[A-Z]?", m.group(1), re.IGNORECASE):
            add(tok)

    for m in DIRECT_SEC_RE.finditer(query):
        add(m.group(1))

    for m in SCHEDULE_MENTION_RE.finditer(query):
        ordinal = m.group(1)
        if ordinal:
            add(f"{ordinal.capitalize()} Schedule")
        else:
            add("Schedule")

    return mentions


class LegalSearcher:
    """Stateful searcher holding sections, ChromaDB collection, BM25 index, and embedder."""

    def __init__(self) -> None:
        load_dotenv()
        self.sections = load_sections(SECTIONS_PATH)
        self.sections_by_key: dict[str, dict[str, Any]] = {
            make_parent_key(s["act_name"], s["section_number"]): s for s in self.sections
        }

        if not CHROMA_DIR.exists() or not BM25_PATH.exists():
            raise FileNotFoundError(
                "Index not found. Run: python -m src.retrieval.build_index"
            )

        with BM25_PATH.open("rb") as f:
            bm25_data = pickle.load(f)
        self.bm25 = bm25_data["bm25"]
        self.units: list[dict[str, Any]] = bm25_data["units"]
        self.units_by_id: dict[str, dict[str, Any]] = {u["unit_id"]: u for u in self.units}

        model_name = os.getenv("EMBED_MODEL", DEFAULT_EMBED_MODEL).strip() or DEFAULT_EMBED_MODEL
        if MANIFEST_PATH.exists():
            manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
            model_name = manifest.get("embed_model", model_name)
        self.embed_model, self.embed_model_name = load_embed_model(model_name)

        client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        self.collection = client.get_collection(COLLECTION_NAME)

    def _format_result(
        self,
        sec: dict[str, Any],
        match_type: str,
        score: float,
        snippet: str,
        vector_similarity: float | None = None,
    ) -> dict[str, Any]:
        return {
            "act_name": sec["act_name"],
            "section_number": sec["section_number"],
            "section_title": sec["section_title"],
            "chapter": sec["chapter"],
            "status": sec["status"],
            "status_note": sec.get("status_note"),
            "match_type": match_type,
            "score": round(score, 4),
            "vector_similarity": round(vector_similarity, 4) if vector_similarity is not None else None,
            "snippet": snippet,
            "text": sec["text"],
        }

    def _direct_lookup(self, mentions: list[str], act_filter: str | None) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        seen_keys: set[str] = set()
        for sec_num in mentions:
            for sec in self.sections:
                if sec["section_number"].lower() != sec_num.lower():
                    continue
                if act_filter and sec["act_name"] != act_filter:
                    continue
                key = make_parent_key(sec["act_name"], sec["section_number"])
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                results.append(
                    self._format_result(
                        sec=sec,
                        match_type="direct",
                        score=1.0,
                        snippet=sec["text"][:300],
                        vector_similarity=1.0,
                    )
                )
        return results

    def search(
        self,
        query: str,
        top_k: int | None = None,
        act: str | None = None,
        include_omitted: bool = False,
    ) -> dict[str, Any]:
        """Run direct lookup first; fall back to hybrid (Chroma + BM25 RRF) search."""
        if top_k is None:
            top_k = int(os.getenv("TOP_K", "5"))
        act_filter = detect_act_filter(query, act_flag=act)

        # a) Direct section lookup
        mentions = parse_direct_mentions(query)
        direct_results = self._direct_lookup(mentions, act_filter) if mentions else []
        if direct_results:
            return {
                "query": query,
                "act_filter": act_filter,
                "low_confidence": False,
                "best_vector_similarity": 1.0,
                "results": direct_results[:top_k],
            }

        # b) Hybrid search: top-N from Chroma + top-N from BM25, merged via RRF
        q_emb = self.embed_model.encode(
            [query], normalize_embeddings=True, show_progress_bar=False
        )[0].tolist()

        where_clause: dict[str, Any] | None = None
        if act_filter and not include_omitted:
            where_clause = {"$and": [{"act_name": act_filter}, {"status": {"$ne": "omitted"}}]}
        elif act_filter:
            where_clause = {"act_name": act_filter}
        elif not include_omitted:
            where_clause = {"status": {"$ne": "omitted"}}

        chroma_res = self.collection.query(
            query_embeddings=[q_emb],
            n_results=CANDIDATE_POOL_N,
            where=where_clause,
            include=["distances"],
        )
        vec_ids = chroma_res["ids"][0] if chroma_res["ids"] else []
        vec_dists = chroma_res["distances"][0] if chroma_res["distances"] else []
        vec_sims = {uid: (1.0 - dist) for uid, dist in zip(vec_ids, vec_dists)}

        best_vec_sim = max(vec_sims.values()) if vec_sims else 0.0

        # BM25 top-N (filtered by act_filter & include_omitted)
        q_tokens = tokenize_bm25(query)
        bm25_scores = self.bm25.get_scores(q_tokens) if q_tokens else [0.0] * len(self.units)
        bm25_ranked_indices = sorted(
            range(len(self.units)),
            key=lambda idx: bm25_scores[idx],
            reverse=True,
        )
        bm25_ids: list[str] = []
        for idx in bm25_ranked_indices:
            if bm25_scores[idx] <= 0:
                break
            u = self.units[idx]
            if act_filter and u["act_name"] != act_filter:
                continue
            if not include_omitted and u["status"] == "omitted":
                continue
            bm25_ids.append(u["unit_id"])
            if len(bm25_ids) >= CANDIDATE_POOL_N:
                break

        # Reciprocal Rank Fusion at unit level
        unit_rrf: dict[str, float] = {}
        for rank, uid in enumerate(vec_ids, start=1):
            unit_rrf[uid] = unit_rrf.get(uid, 0.0) + 1.0 / (RRF_K + rank)
        for rank, uid in enumerate(bm25_ids, start=1):
            unit_rrf[uid] = unit_rrf.get(uid, 0.0) + 1.0 / (RRF_K + rank)

        # Aggregate to SECTION level: best unit score per parent_key
        best_per_section: dict[str, tuple[float, str, float | None]] = {}
        for uid, score in unit_rrf.items():
            u = self.units_by_id[uid]
            pkey = u["parent_key"]
            vsim = vec_sims.get(uid)
            prev = best_per_section.get(pkey)
            if prev is None or score > prev[0]:
                best_per_section[pkey] = (score, u["unit_text"].strip(), vsim)

        ranked_sections = sorted(
            best_per_section.items(),
            key=lambda item: item[1][0],
            reverse=True,
        )[:top_k]

        results: list[dict[str, Any]] = []
        for pkey, (score, snippet, vsim) in ranked_sections:
            sec = self.sections_by_key[pkey]
            results.append(
                self._format_result(
                    sec=sec,
                    match_type="hybrid",
                    score=score,
                    snippet=snippet,
                    vector_similarity=vsim,
                )
            )

        low_confidence = best_vec_sim < LOW_CONFIDENCE_THRESHOLD
        return {
            "query": query,
            "act_filter": act_filter,
            "low_confidence": low_confidence,
            "best_vector_similarity": round(best_vec_sim, 4),
            "results": results,
        }
