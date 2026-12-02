"""Lightweight query parsing and text-overlap helpers (no heavy ML imports)."""

from __future__ import annotations

import re

from typing import Any

from src.retrieval.config import DPDP_ACT, IT_ACT
from src.retrieval.units import make_parent_key

STOPWORDS = frozenset(
    {
        "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
        "of", "to", "in", "for", "on", "with", "at", "by", "from", "as",
        "or", "and", "that", "this", "it", "its", "which", "who", "whom",
        "shall", "may", "such", "any", "into", "under", "other", "than",
    }
)

DIRECT_SEC_RE = re.compile(
    r"\b(?:sections?|secs?\.?|s\.)\s*(\d+[A-Z]?)(?:\([a-z0-9]+\))*",
    re.IGNORECASE,
)
MULTI_SEC_RE = re.compile(
    r"\bsections?\s+(\d+[A-Z]?(?:\s*(?:,|and|or)\s*\d+[A-Z]?)+)",
    re.IGNORECASE,
)
SCHEDULE_MENTION_RE = re.compile(
    r"\b(?:(first|second|third|fourth)\s+schedule|the\s+schedule|dpdp\s+schedule)\b",
    re.IGNORECASE,
)

DEFINITION_QUERY_RE = re.compile(
    r"\b(?:what\s+is|meaning\s+of|define|definition\s+of|what\s+does\s+.+?\s+mean)\b",
    re.IGNORECASE,
)

OUT_OF_CORPUS_ACTS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:rti\s+act|right\s+to\s+information(?:\s+act)?)\b", re.I), "Right to Information Act"),
    (re.compile(r"\b(?:ipc|indian\s+penal\s+code)\b", re.I), "Indian Penal Code"),
    (re.compile(r"\b(?:crpc|code\s+of\s+criminal\s+procedure)\b", re.I), "Code of Criminal Procedure"),
    (re.compile(r"\b(?:bns|bnss|bharatiya\s+nyaya\s+sanhita)\b", re.I), "Bharatiya Nyaya Sanhita"),
    (re.compile(r"\bcompanies\s+act\b", re.I), "Companies Act"),
    (re.compile(r"\bconsumer\s+protection\s+act\b", re.I), "Consumer Protection Act"),
    (re.compile(r"\b(?:telecom\s+act|trai\s+act|telecom\s+regulatory)\b", re.I), "Telecom Act / TRAI Act"),
    (re.compile(r"\bgdpr\b", re.I), "GDPR"),
    (re.compile(r"\bincome\s+tax(?:\s+act)?\b", re.I), "Income Tax Act"),
    (re.compile(r"\bgst(?:\s+act)?\b", re.I), "GST Act"),
]


def tokenize_bm25(text: str) -> list[str]:
    """Lowercase alphanumeric tokenizer preserving tokens like '43a' and '66a'."""
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return [t for t in tokens if t not in STOPWORDS]


def compute_term_overlap(query: str, doc_text: str) -> float:
    """Fraction of non-stopword query terms that appear in doc_text."""
    q_terms = set(tokenize_bm25(query))
    if not q_terms:
        return 0.0
    d_terms = set(tokenize_bm25(doc_text))
    return len(q_terms & d_terms) / len(q_terms)


def detect_out_of_corpus_act(query: str) -> str | None:
    """Return the name of a non-corpus Act/law if mentioned in the query."""
    for pat, label in OUT_OF_CORPUS_ACTS:
        if pat.search(query):
            return label
    return None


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


def is_definition_query(query: str) -> bool:
    """Return True if the query asks for a definition or meaning of a term."""
    return bool(DEFINITION_QUERY_RE.search(query))


def build_cited_by_map(sections: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Build a reverse map: parent_key -> list of same-Act parent_keys that cite it."""
    cited_by: dict[str, list[str]] = {}
    valid_keys = {make_parent_key(s["act_name"], s["section_number"]) for s in sections}

    for sec in sections:
        src_key = make_parent_key(sec["act_name"], sec["section_number"])
        for ref_num in sec.get("cross_references", []):
            tgt_key = make_parent_key(sec["act_name"], ref_num)
            if tgt_key in valid_keys and tgt_key != src_key:
                lst = cited_by.setdefault(tgt_key, [])
                if src_key not in lst:
                    lst.append(src_key)
    return cited_by


def build_amended_by_map(sections: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Build a reverse map: target parent_key -> list of amending parent_keys from external_references."""
    amended_by: dict[str, list[str]] = {}
    valid_keys = {make_parent_key(s["act_name"], s["section_number"]) for s in sections}

    for sec in sections:
        src_key = make_parent_key(sec["act_name"], sec["section_number"])
        for ext in sec.get("external_references", []):
            ext_act = ext.get("act", "")
            ext_sec = ext.get("section", "")
            # Strip sub-clause suffix like "87(2)(ob)" -> "87"
            base_sec = re.match(r"^(\d+[A-Z]?)", ext_sec)
            if not base_sec:
                continue
            tgt_key = make_parent_key(ext_act, base_sec.group(1))
            if tgt_key in valid_keys and tgt_key != src_key:
                lst = amended_by.setdefault(tgt_key, [])
                if src_key not in lst:
                    lst.append(src_key)
    return amended_by
