"""Hybrid legal retrieval: direct lookup + ChromaDB vector + BM25 RRF + definition boost.

Heavy ML imports (chromadb, sentence_transformers) are loaded lazily inside
LegalSearcher.__init__ so unit tests run in < 1s.
"""

from __future__ import annotations

import json
import os
import pickle
import re
from typing import Any

from dotenv import load_dotenv

from src.retrieval.config import (
    CANDIDATE_POOL_N,
    DPDP_ACT,
    HARD_LOW_VEC_THRESHOLD,
    IT_ACT,
    RRF_K,
    SOFT_LOW_OVERLAP_THRESHOLD,
    SOFT_LOW_VEC_THRESHOLD,
)
from src.retrieval.query_utils import (
    build_amended_by_map,
    build_cited_by_map,
    compute_term_overlap,
    detect_act_filter,
    detect_out_of_corpus_act,
    is_definition_query,
    parse_direct_mentions,
    tokenize_bm25,
)
from src.retrieval.units import SECTIONS_PATH, load_sections, make_parent_key


def build_schedule_links(sections: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Build deterministic bidirectional links between Schedules and same-Act sections."""
    links: dict[str, list[str]] = {}
    for sec in sections:
        if sec.get("status") != "schedule" and "schedule" not in str(sec.get("section_number", "")).lower():
            continue
        act = sec["act_name"]
        sched_key = make_parent_key(act, sec["section_number"])

        # Schedule header: e.g. "[See section 33 (1)]" -> Schedule -> Sec 33
        header_match = re.search(r"See\s+section\s+(\d+[A-Z]?)", sec.get("text", "")[:250], re.IGNORECASE)
        if header_match:
            hdr_key = make_parent_key(act, header_match.group(1).upper())
            links.setdefault(sched_key, [])
            if hdr_key not in links[sched_key]:
                links[sched_key].append(hdr_key)

        # Schedule rows: "under sub-section (5) of section 8" -> Sec 8 -> Schedule
        for row in sec.get("rows") or []:
            row_blob = " ".join(str(v) for v in row.values())
            for m in re.finditer(r"\bsection\s+(\d+[A-Z]?)\b", row_blob, re.IGNORECASE):
                sec_key = make_parent_key(act, m.group(1).upper())
                links.setdefault(sec_key, [])
                if sched_key not in links[sec_key]:
                    links[sec_key].append(sched_key)
    return links


class LegalSearcher:
    """Stateful searcher holding sections, ChromaDB collection, BM25 index, and embedder."""

    def __init__(self) -> None:
        import chromadb
        from src.retrieval.build_index import (
            BM25_PATH,
            CHROMA_DIR,
            COLLECTION_NAME,
            DEFAULT_EMBED_MODEL,
            MANIFEST_PATH,
            load_embed_model,
        )

        load_dotenv()
        self.sections = load_sections(SECTIONS_PATH)
        self.sections_by_key: dict[str, dict[str, Any]] = {
            make_parent_key(s["act_name"], s["section_number"]): s for s in self.sections
        }
        self.cited_by = build_cited_by_map(self.sections)
        self.amended_by = build_amended_by_map(self.sections)
        self.schedule_links = build_schedule_links(self.sections)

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
        self.query_prefix = os.getenv("EMBED_QUERY_PREFIX", "")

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

    def _related_sections(
        self,
        ranked_results: list[dict[str, Any]],
        max_related: int = 3,
    ) -> list[dict[str, Any]]:
        """Return up to max_related non-omitted sections citing or cited by top-3 results."""
        ranked_keys = {
            make_parent_key(r["act_name"], r["section_number"]) for r in ranked_results
        }
        related: list[dict[str, Any]] = []
        seen_rel: set[str] = set()

        for r in ranked_results[:3]:
            src_key = make_parent_key(r["act_name"], r["section_number"])
            src_sec = self.sections_by_key.get(src_key)
            if not src_sec:
                continue

            # Candidate keys: sections cited by src_sec + sections citing src_sec
            cand_keys = [
                make_parent_key(r["act_name"], ref)
                for ref in src_sec.get("cross_references", [])
            ] + self.cited_by.get(src_key, [])

            for ckey in cand_keys:
                if ckey in ranked_keys or ckey in seen_rel:
                    continue
                csec = self.sections_by_key.get(ckey)
                if not csec or csec["status"] == "omitted":
                    continue
                seen_rel.add(ckey)
                item = self._format_result(
                    sec=csec,
                    match_type="related",
                    score=0.0,
                    snippet=csec["text"][:300],
                    vector_similarity=None,
                )
                item["related_to"] = f"{r['act_name']} Sec {r['section_number']}"
                related.append(item)
                if len(related) >= max_related:
                    break
            if len(related) >= max_related:
                break

        # Deterministic Schedule <-> section expansion (works for direct, hybrid, and rewrite+RRF merged lists)
        sched_links = getattr(self, "schedule_links", None)
        if sched_links is None:
            sched_links = build_schedule_links(list(self.sections_by_key.values()))

        def _add_sched_rel(target_key: str) -> None:
            if target_key in ranked_keys or target_key in seen_rel:
                return
            tsec = self.sections_by_key.get(target_key)
            if not tsec:
                return
            seen_rel.add(target_key)
            related.append(
                self._format_result(
                    sec=tsec,
                    match_type="related",
                    score=0.0,
                    snippet=tsec["text"][:300],
                    vector_similarity=None,
                )
            )

        for r in ranked_results:
            r_key = make_parent_key(r["act_name"], r["section_number"])
            for target_key in sched_links.get(r_key, []):
                _add_sched_rel(target_key)

        for item in list(ranked_results) + list(related):
            if item.get("status") == "schedule" or "schedule" in str(item.get("section_number", "")).lower():
                s_key = make_parent_key(item["act_name"], item["section_number"])
                for target_key in sched_links.get(s_key, []):
                    _add_sched_rel(target_key)

        return related

    def _best_definition_result(
        self,
        q_emb: list[float],
        q_tokens: list[str],
        target_acts: list[str],
    ) -> dict[str, Any] | None:
        """Find the best-matching Section 2 unit across target_acts."""
        def_keys = [make_parent_key(act, "2") for act in target_acts]
        def_unit_indices = [
            idx for idx, u in enumerate(self.units) if u["parent_key"] in def_keys
        ]
        if not def_unit_indices:
            return None

        bm25_scores = self.bm25.get_scores(q_tokens) if q_tokens else [0.0] * len(self.units)
        chroma_res = self.collection.query(
            query_embeddings=[q_emb],
            n_results=len(def_unit_indices),
            where={"section_number": "2"},
            include=["distances"],
        )
        vec_sims = {
            uid: (1.0 - dist)
            for uid, dist in zip(
                chroma_res["ids"][0] if chroma_res["ids"] else [],
                chroma_res["distances"][0] if chroma_res["distances"] else [],
            )
        }

        best_idx = max(
            def_unit_indices,
            key=lambda idx: vec_sims.get(self.units[idx]["unit_id"], 0.0) + 0.02 * float(bm25_scores[idx]),
        )
        best_u = self.units[best_idx]
        sec = self.sections_by_key[best_u["parent_key"]]
        vsim = vec_sims.get(best_u["unit_id"], 0.0)
        return self._format_result(
            sec=sec,
            match_type="definition",
            score=vsim,
            snippet=best_u["unit_text"].strip(),
            vector_similarity=vsim,
        )

    def search(
        self,
        query: str,
        top_k: int | None = None,
        act: str | None = None,
        include_omitted: bool = False,
    ) -> dict[str, Any]:
        """Run out-of-corpus check, direct lookup, hybrid RRF, and definition boost."""
        if top_k is None:
            top_k = int(os.getenv("TOP_K", "5"))
        act_filter = detect_act_filter(query, act_flag=act)
        out_of_corpus = detect_out_of_corpus_act(query)

        # Fix 3: Out-of-corpus Act mentioned without an explicit corpus Act filter
        if out_of_corpus and act_filter is None:
            return {
                "query": query,
                "act_filter": None,
                "out_of_corpus_act": out_of_corpus,
                "low_confidence": True,
                "confidence_tier": "HARD_LOW",
                "best_vector_similarity": 0.0,
                "top_term_overlap": 0.0,
                "results": [],
                "related_results": [],
            }

        # a) Direct section lookup
        mentions = parse_direct_mentions(query)
        direct_results = self._direct_lookup(mentions, act_filter) if mentions else []
        if direct_results:
            top_direct = direct_results[:top_k]
            return {
                "query": query,
                "act_filter": act_filter,
                "out_of_corpus_act": None,
                "low_confidence": False,
                "confidence_tier": "HIGH",
                "best_vector_similarity": 1.0,
                "top_term_overlap": 1.0,
                "results": top_direct,
                "related_results": self._related_sections(top_direct),
            }

        # b) Hybrid search: top-N from Chroma + top-N from BM25, merged via RRF
        q_for_embed = f"{self.query_prefix}{query}" if getattr(self, "query_prefix", "") else query
        q_emb = self.embed_model.encode(
            [q_for_embed], normalize_embeddings=True, show_progress_bar=False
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

        unit_rrf: dict[str, float] = {}
        for rank, uid in enumerate(vec_ids, start=1):
            unit_rrf[uid] = unit_rrf.get(uid, 0.0) + 1.0 / (RRF_K + rank)
        for rank, uid in enumerate(bm25_ids, start=1):
            unit_rrf[uid] = unit_rrf.get(uid, 0.0) + 1.0 / (RRF_K + rank)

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

        # Fix 4: Definition query boost (ensure best-matching Sec 2 is within top 3)
        if is_definition_query(query) and top_k >= 2:
            target_acts = [act_filter] if act_filter else (
                [results[0]["act_name"]] if results else [IT_ACT, DPDP_ACT]
            )
            def_res = self._best_definition_result(q_emb, q_tokens, target_acts)
            if def_res is not None:
                def_key = make_parent_key(def_res["act_name"], "2")
                existing_idx = next(
                    (
                        i
                        for i, r in enumerate(results)
                        if make_parent_key(r["act_name"], r["section_number"]) == def_key
                    ),
                    None,
                )
                if existing_idx is not None and existing_idx < 3:
                    results[existing_idx]["match_type"] = "definition"
                else:
                    if existing_idx is not None:
                        results.pop(existing_idx)
                    insert_pos = min(1, len(results))
                    results.insert(insert_pos, def_res)
                    results = results[:top_k]

        top_overlap = compute_term_overlap(query, results[0]["text"]) if results else 0.0
        if best_vec_sim < HARD_LOW_VEC_THRESHOLD:
            confidence_tier = "HARD_LOW"
        elif best_vec_sim < SOFT_LOW_VEC_THRESHOLD or top_overlap < SOFT_LOW_OVERLAP_THRESHOLD:
            confidence_tier = "SOFT_LOW"
        else:
            confidence_tier = "HIGH"

        return {
            "query": query,
            "act_filter": act_filter,
            "out_of_corpus_act": None,
            "low_confidence": confidence_tier != "HIGH",
            "confidence_tier": confidence_tier,
            "best_vector_similarity": round(best_vec_sim, 4),
            "top_term_overlap": round(top_overlap, 4),
            "results": results,
            "related_results": self._related_sections(results),
        }

    def get_context(self, query: str, k: int = 8) -> dict[str, Any]:
        """Return top-k ranked sections + up to 3 related sections with full metadata for Day 3 LLM."""
        resp = self.search(query, top_k=k)
        tier_map = {"HARD_LOW": "HARD", "SOFT_LOW": "SOFT", "HIGH": "OK"}
        tier = tier_map.get(resp.get("confidence_tier", "HIGH"), "OK")

        def enrich(item: dict[str, Any]) -> dict[str, Any]:
            sec = self.sections_by_key[make_parent_key(item["act_name"], item["section_number"])]
            enriched = {
                "act_name": sec["act_name"],
                "section_number": sec["section_number"],
                "section_title": sec["section_title"],
                "chapter": sec["chapter"],
                "status": sec["status"],
                "status_note": sec.get("status_note"),
                "footnotes": sec.get("footnotes", []),
                "text": sec["text"],
                "match_type": item["match_type"],
                "score": item["score"],
                "vector_similarity": item.get("vector_similarity"),
            }
            if "related_to" in item:
                enriched["related_to"] = item["related_to"]
            return enriched

        related_enriched = [enrich(r) for r in resp.get("related_results", [])]
        existing_keys = {
            make_parent_key(x["act_name"], x["section_number"])
            for x in resp["results"]
        } | {
            make_parent_key(x["act_name"], x["section_number"])
            for x in related_enriched
        }

        # Step 2 (Day 3): Add amending sections from amended_by map (e.g. DPDP Sec 44 for IT 43A/81/87)
        amended_by_map = getattr(self, "amended_by", {})
        for r in resp["results"]:
            r_key = make_parent_key(r["act_name"], r["section_number"])
            for amend_key in amended_by_map.get(r_key, []):
                if amend_key in existing_keys:
                    # Mark existing related item if already present
                    for rel_item in related_enriched:
                        if make_parent_key(rel_item["act_name"], rel_item["section_number"]) == amend_key:
                            rel_item["amended_by"] = True
                            rel_item["amended_target"] = f"{r['act_name']} Sec {r['section_number']}"
                    continue
                amend_sec = self.sections_by_key.get(amend_key)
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
                        "amended_target": f"{r['act_name']} Sec {r['section_number']}",
                    }
                )

        # Step 3 (Day 3 Run H): Deterministic Schedule <-> section expansion (e.g. DPDP Sec 8 -> Schedule -> Sec 33)
        sched_links = getattr(self, "schedule_links", None)
        if sched_links is None:
            sched_links = build_schedule_links(list(self.sections_by_key.values()))

        def _add_schedule_target(target_key: str) -> None:
            if target_key in existing_keys:
                return
            target_sec = self.sections_by_key.get(target_key)
            if not target_sec:
                return
            existing_keys.add(target_key)
            related_enriched.append(
                {
                    "act_name": target_sec["act_name"],
                    "section_number": target_sec["section_number"],
                    "section_title": target_sec["section_title"],
                    "chapter": target_sec["chapter"],
                    "status": target_sec["status"],
                    "status_note": target_sec.get("status_note"),
                    "footnotes": target_sec.get("footnotes", []),
                    "text": target_sec["text"],
                    "match_type": "related",
                    "score": 0.0,
                    "vector_similarity": None,
                }
            )

        # Pass 1: sections in results -> linked Schedule (e.g. DPDP Sec 8 -> Schedule)
        for r in resp["results"]:
            r_key = make_parent_key(r["act_name"], r["section_number"])
            for target_key in sched_links.get(r_key, []):
                _add_schedule_target(target_key)

        # Pass 2: any Schedule in results or newly added related_enriched -> header section (e.g. Schedule -> Sec 33)
        for item in list(resp["results"]) + list(related_enriched):
            if item.get("status") == "schedule" or "schedule" in str(item.get("section_number", "")).lower():
                s_key = make_parent_key(item["act_name"], item["section_number"])
                for target_key in sched_links.get(s_key, []):
                    _add_schedule_target(target_key)

        return {
            "query": resp["query"],
            "low_confidence_tier": tier,
            "out_of_corpus_act": resp.get("out_of_corpus_act"),
            "best_vector_similarity": resp.get("best_vector_similarity"),
            "top_term_overlap": resp.get("top_term_overlap"),
            "sections": [enrich(r) for r in resp["results"]],
            "related_sections": related_enriched,
        }
