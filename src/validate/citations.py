"""Citation validator for generated legal answers."""

from __future__ import annotations

from difflib import SequenceMatcher
import re
from typing import Any

from src.retrieval.config import DPDP_ACT, IT_ACT
from src.retrieval.units import make_parent_key

INLINE_CITATION_RE = re.compile(
    r"\[((?:IT Act|Information Technology Act(?:, 2000)?|DPDP Act|Digital Personal Data Protection Act(?:, 2023)?))"
    r"\s*,\s*(?:Sec\.?\s*)?([A-Za-z0-9 ]+?)\]",
    re.IGNORECASE,
)

# Abbreviations that end with '.' and should not split sentences
ABBREV_RE = re.compile(
    r"\b(?:Sec|Secs|s|No|Nos|w\.e\.f|e\.g|i\.e|v|vs|etc|Dr|Mr|Mrs|Ms)\.",
    re.IGNORECASE,
)


def normalize_act_label(act: str) -> str:
    a = act.strip().lower()
    if a in ("it act", "it", "information technology act", "information technology act, 2000"):
        return IT_ACT
    if a in ("dpdp act", "dpdp", "digital personal data protection act", "digital personal data protection act, 2023"):
        return DPDP_ACT
    return act.strip()


def short_act_label(act_name: str) -> str:
    if act_name == IT_ACT:
        return "IT Act"
    if act_name == DPDP_ACT:
        return "DPDP Act"
    return act_name


def format_section_ref(section_number: str) -> str:
    """Format a section or schedule reference without prepending 'Sec' to Schedules."""
    if "schedule" in section_number.lower():
        return section_number
    return f"Sec {section_number}"


def format_citation_id(act_name: str, section_number: str) -> str:
    label = short_act_label(act_name)
    return f"[{label}, {format_section_ref(section_number)}]"


def normalize_for_quote(text: str) -> str:
    """Normalize case, brackets, quotes (removed), dashes, and whitespace for quote matching."""
    t = text.lower()
    t = t.replace("[", " ").replace("]", " ")
    t = re.sub(r'["\'“”‘’]', "", t)
    t = t.replace("––", "-").replace("–", "-").replace("—", "-")
    t = re.sub(r"\s+", " ", t)
    return t.strip()


def _find_nearest_span(quote: str, section_text: str) -> str:
    """Return the closest verbatim substring in section_text to quote using token pre-filtering + fuzzy match."""
    word_matches = list(re.finditer(r"\S+", section_text))
    if not word_matches:
        return section_text[:160].strip()
    q_words = quote.split()
    win_len = max(5, min(len(word_matches), len(q_words) + 2))
    norm_q = normalize_for_quote(quote)
    q_tokens = set(re.findall(r"[a-z0-9]+", norm_q))

    max_start = max(1, len(word_matches) - win_len + 1)
    if max_start <= 20 or not q_tokens:
        candidate_starts = list(range(max_start))
    else:
        # Fast O(N) token-overlap pre-filter to top 12 candidate windows
        norm_tokens = [re.sub(r"[^a-z0-9]", "", m.group(0).lower()) for m in word_matches]
        scored: list[tuple[int, int]] = []
        for start in range(max_start):
            win_toks = set(norm_tokens[start : start + win_len])
            overlap = len(q_tokens & win_toks)
            if overlap > 0:
                scored.append((overlap, start))
        scored.sort(key=lambda x: (-x[0], x[1]))
        candidate_starts = [s for _, s in scored[:12]] or [0]

    best_ratio = -1.0
    best_span = section_text[:160].strip()
    for start in candidate_starts:
        end = min(len(word_matches) - 1, start + win_len - 1)
        span = section_text[word_matches[start].start() : word_matches[end].end()]
        ratio = SequenceMatcher(None, norm_q, normalize_for_quote(span)).ratio()
        if ratio > best_ratio:
            best_ratio = ratio
            best_span = span
    return best_span.strip()


def split_sentences(text: str) -> list[str]:
    """Split answer text into sentences without breaking on legal abbreviations or citations."""
    cleaned = text.strip()
    if not cleaned:
        return []
    # Temporarily mask periods inside abbreviations and bracketed citations
    masked = ABBREV_RE.sub(lambda m: m.group(0).replace(".", "<DOT>"), cleaned)
    masked = re.sub(r"\[[^\]]+\]", lambda m: m.group(0).replace(".", "<DOT>"), masked)
    # Also mask decimal/section dots like "s. 43A" or "Sec. 2"
    masked = re.sub(r"(\b\d+)\.(\d+)", r"\1<DOT>\2", masked)
    parts = re.split(r"(?<=[.!?])\s+", masked)
    return [p.replace("<DOT>", ".").strip() for p in parts if p.strip()]


def extract_inline_citations(text: str) -> list[tuple[str, str]]:
    """Return list of (canonical_act_name, section_number) found in text."""
    found: list[tuple[str, str]] = []
    for m in INLINE_CITATION_RE.finditer(text):
        act = normalize_act_label(m.group(1))
        sec = re.sub(r"^Sec\.?\s*", "", m.group(2).strip(), flags=re.IGNORECASE)
        # Normalize case for sub-lettered numbers like 43a -> 43A
        if re.match(r"^\d+[a-z]+$", sec, re.I):
            sec = sec.upper()
        found.append((act, sec))
    return found


def validate_answer(
    parsed: dict[str, Any],
    context_sections: list[dict[str, Any]],
    all_sections_by_key: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Validate citations, quotes, omitted-status disclosures, and sentence coverage."""
    failures: list[str] = []
    warnings: list[str] = []
    citation_results: list[dict[str, Any]] = []

    answerable = bool(parsed.get("answerable", False))
    answer = str(parsed.get("answer") or "").strip()
    citations = parsed.get("citations") or []

    if not answerable:
        return {"valid": True, "failures": [], "warnings": [], "citation_results": []}

    if not answer:
        failures.append("answerable=true but answer text is empty.")
        return {"valid": False, "failures": failures, "warnings": [], "citation_results": []}

    context_keys = {
        make_parent_key(s["act_name"], s["section_number"]) for s in context_sections
    }

    if not citations:
        failures.append("No structured citations provided for answerable=true.")

    for cit in citations:
        act_raw = str(cit.get("act", ""))
        sec_raw = str(cit.get("section", "")).strip()
        sec_norm = re.sub(r"^Sec\.?\s*", "", sec_raw, flags=re.IGNORECASE)
        if re.match(r"^\d+[a-z]+$", sec_norm, re.I):
            sec_norm = sec_norm.upper()
        quote = str(cit.get("quote", "")).strip()
        act_canon = normalize_act_label(act_raw)
        key = make_parent_key(act_canon, sec_norm)

        reasons: list[str] = []
        sec_record = all_sections_by_key.get(key)
        if sec_record is None:
            reasons.append(f"Section {key} does not exist in sections.json.")
        else:
            if key not in context_keys:
                reasons.append(f"Section {key} was not in the provided retrieval context.")
            if not quote:
                reasons.append(f"Missing verbatim quote for {key}.")
            else:
                norm_quote = normalize_for_quote(quote)
                norm_text = normalize_for_quote(sec_record["text"])
                if norm_quote not in norm_text:
                    nearest = _find_nearest_span(quote, sec_record["text"])
                    reasons.append(
                        f"Quote for {key} not found verbatim in section text. "
                        f"Nearest verbatim span (copy this exactly): {nearest!r}"
                    )
                else:
                    # Non-failing warnings for weak quotes
                    norm_title = normalize_for_quote(sec_record.get("section_title", ""))
                    if norm_title and norm_quote == norm_title:
                        warnings.append(f"Quote for {key} is only the section title/heading.")
                    elif norm_title and norm_quote.startswith(norm_title) and len(norm_quote.split()) <= len(norm_title.split()) + 5:
                        warnings.append(f"Quote for {key} is only the section heading plus its first words.")
                    if len(quote.split()) < 5:
                        warnings.append(f"Quote for {key} is shorter than 5 words ({len(quote.split())} words).")
            if sec_record.get("status") == "omitted" and "omitted" not in answer.lower():
                reasons.append(
                    f"Section {key} has status='omitted', but answer does not state that it is omitted."
                )

        is_ok = len(reasons) == 0
        if not is_ok:
            failures.extend(reasons)
        citation_results.append(
            {
                "act": act_canon,
                "section": sec_norm,
                "quote": quote,
                "valid": is_ok,
                "reason": "; ".join(reasons) if reasons else "OK",
            }
        )

    # Check inline citations in answer text also exist and were in context
    inline = extract_inline_citations(answer)
    for act_canon, sec_norm in inline:
        key = make_parent_key(act_canon, sec_norm)
        sec_record = all_sections_by_key.get(key)
        if sec_record is None:
            failures.append(f"Inline citation {key} does not exist in sections.json.")
        elif key not in context_keys:
            failures.append(f"Inline citation {key} was not in the provided retrieval context.")
        elif sec_record.get("status") == "omitted" and "omitted" not in answer.lower():
            failures.append(
                f"Inline citation {key} has status='omitted', but answer does not state that it is omitted."
            )

    # (e) Every sentence of the answer must contain at least one citation
    quote_tokens = set(
        re.findall(r"[a-z0-9]+", " ".join(str(c.get("quote", "")) for c in citations).lower())
    )
    for idx, sent in enumerate(split_sentences(answer), start=1):
        sent_cits = extract_inline_citations(sent)
        if not sent_cits:
            failures.append(f"Sentence {idx} has no inline citation: {sent[:80]!r}")
        else:
            if re.search(r"\bnot\s+(?:stated|provided)\b", sent, re.IGNORECASE):
                warnings.append(
                    f"Sentence {idx} states something is 'not stated'/'not provided' with a citation (belongs in limitations): {sent[:80]!r}"
                )
            sent_clean = re.sub(r"\[[^\]]+\]", " ", sent)
            sent_words = set(re.findall(r"[a-z0-9]+", sent_clean.lower()))
            if len(sent_words) >= 4 and quote_tokens and (len(sent_words & quote_tokens) / len(sent_words)) < 0.20:
                warnings.append(
                    f"Sentence {idx} has low word overlap (<20%) with cited quotes: {sent[:80]!r}"
                )

    # (f) Non-failing warning if limitations names a section or says omitted/amended
    limitations_text = str(parsed.get("limitations") or "").strip()
    if limitations_text:
        for l_idx, l_sent in enumerate(split_sentences(limitations_text), start=1):
            if re.search(r"\b(?:section|sec\.?)\s+\d+[a-z]*\b|\bomitted\b|\bamended\b", l_sent, re.IGNORECASE):
                warnings.append(
                    f"Limitations sentence {l_idx} names a section or omitted/amended status (positive claims belong in answer): {l_sent[:80]!r}"
                )

    # Deduplicate failure and warning messages while preserving order
    unique_failures = list(dict.fromkeys(failures))
    unique_warnings = list(dict.fromkeys(warnings))
    return {
        "valid": len(unique_failures) == 0,
        "failures": unique_failures,
        "warnings": unique_warnings,
        "citation_results": citation_results,
    }
