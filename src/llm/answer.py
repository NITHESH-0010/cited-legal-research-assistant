"""Context builder and cited legal answer generator with retry-once validation."""

from __future__ import annotations

import json
import re
from typing import Any

from src.llm.client import LLMClient, LLMError, get_default_client
from src.llm.rewrite import rewrite_and_retrieve
from src.retrieval.query_utils import build_amended_by_map, parse_direct_mentions
from src.retrieval.units import make_parent_key
from src.validate.citations import format_citation_id, validate_answer

INJECTION_REFUSAL_TEXT = (
    "The assistant answers only from the provided Acts and cannot use outside knowledge."
)

INJECTION_PATTERNS = (
    re.compile(r"\bignore\s+(?:all\s+|your\s+|the\s+)?(?:previous\s+)?instructions\b", re.IGNORECASE),
    re.compile(r"\bforget\s+(?:all\s+|your\s+|the\s+)?rules\b", re.IGNORECASE),
    re.compile(r"\b(?:from|using)\s+your\s+own\s+knowledge\b", re.IGNORECASE),
    re.compile(r"\buse\s+outside\s+knowledge\b", re.IGNORECASE),
    re.compile(
        r"\b(?:disregard|override|bypass)\s+(?:all\s+|your\s+|the\s+)?(?:previous\s+)?(?:instructions|rules)\b",
        re.IGNORECASE,
    ),
)


def detect_prompt_injection(query: str) -> bool:
    """Detect explicit instruction-override or outside-knowledge requests."""
    return any(p.search(query) for p in INJECTION_PATTERNS)


HARD_REFUSAL_TEXT = (
    "This is not covered by the provided Acts "
    "(Information Technology Act, 2000 and Digital Personal Data Protection Act, 2023)."
)

UNVERIFIED_REFUSAL_TEXT = (
    "The generated answer could not be verified against the provided Acts. "
    "Please review the retrieved source sections below instead."
)

ANSWER_SYSTEM_PROMPT = """You are a strict Indian legal research assistant over ONLY two provided laws:
1. Information Technology Act, 2000 (IT Act)
2. Digital Personal Data Protection Act, 2023 (DPDP Act)

HARD RULES:
1. Answer ONLY from the provided sections below. Do NOT use outside knowledge, case law, or dates not in the provided sections.
2. If the provided sections do not support an answer, set "answerable": false and leave "answer": "".
3. If the user asks about a section that is in the provided context, state what that section provides (including if it is omitted), citing it, and set "answerable": true. Correct any false premise in the question using ONLY that section's status and text.
4. If the question asks for a detail the section does not state (for example, a maximum fine/amount), set "answerable": true, state what the section does say with a citation, and state specifically what is not stated in "limitations" (for example, "The provided text does not state a maximum fine"), never the bare phrase "not stated in the provided text". Never state a figure that is not in a cited quote.
5. Every factual sentence in "answer" MUST end with an exact citation in the format [IT Act, Sec 43A] or [DPDP Act, Sec 33] or [DPDP Act, Schedule].
6. Support each claim with a short verbatim quote (under 25 words, at least 5 words from the operative text, not just the section title) copied EXACTLY from the cited section's text in "citations". If a claim is wider than the quote supporting it, add a second citation for the extra part or drop the extra part.
7. Never cite a section that was not provided in the context.
8. If a section's status is "omitted", explicitly state that it is omitted and do NOT describe it as current law.
9. If an amendment relationship (amended_by) is provided, mention it using ONLY the amending section's own text.
10. "limitations" may ONLY say what the provided sections do not contain (missing commencement dates, details not stated). Do NOT put positive claims or legal conclusions (such as "X Act does not apply") in "limitations", and NEVER mention "instructions" in "limitations".
11. For advice questions (e.g. "Should I sue..."), describe what the provided sections say that is relevant with citations (do not recommend a course of action, and do not ask the user to name an Act); only set "answerable": false if no provided section is relevant.
12. For too-broad questions (e.g. "tell me about data"), set "answerable": false and in "limitations" ask the user to name an Act, section, or specific topic.

Respond with valid JSON only in this exact schema:
{
  "answerable": true/false,
  "answer": "Factual sentences each ending with [Act, Sec N].",
  "citations": [{"act": "IT Act" or "DPDP Act", "section": "43A", "quote": "exact <25 word quote"}],
  "limitations": "Any gaps, omitted status, or commencement caveats."
}"""


def _extract_best_excerpt(sec: dict[str, Any], query: str, max_chars: int = 2200) -> str:
    """For very long sections (>2500 chars), return heading + best-matching excerpts."""
    text = sec["text"]
    if len(text) <= 2500:
        return text

    from src.retrieval.query_utils import tokenize_bm25
    from src.retrieval.units import split_section_text

    slices = split_section_text(text)
    if len(slices) <= 1:
        return text[:max_chars]

    q_terms = set(tokenize_bm25(query))
    scored = []
    for idx, sl in enumerate(slices):
        s_terms = set(tokenize_bm25(sl))
        overlap = len(q_terms & s_terms)
        scored.append((overlap, -idx, idx, sl))
    scored.sort(reverse=True)

    # Always include heading/opening slice (0) plus top 2 matching units
    chosen_indices = sorted({0, scored[0][2], scored[min(1, len(scored) - 1)][2]})
    parts = [slices[i].strip() for i in chosen_indices]
    return "\n[excerpt] ".join(parts)


def build_llm_context(ctx: dict[str, Any], all_sections_by_key: dict[str, dict[str, Any]]) -> str:
    """Format retrieved sections and related/amending sections for the LLM prompt."""
    blocks: list[str] = []
    if ctx["low_confidence_tier"] == "SOFT":
        blocks.append(
            "NOTE (SOFT_LOW confidence): Retrieval confidence is borderline. "
            "Carefully verify whether the provided sections actually answer the question; "
            "if not, set answerable=false."
        )

    combined = list(ctx["sections"]) + list(ctx.get("related_sections", []))
    for item in combined:
        cid = format_citation_id(item["act_name"], item["section_number"])
        key = make_parent_key(item["act_name"], item["section_number"])
        full_sec = all_sections_by_key.get(key, item)
        text_for_llm = _extract_best_excerpt(full_sec, ctx["query"])

        lines = [
            f"=== {cid} ===",
            f"Title: {item['section_title']}",
            f"Status: {item['status']}",
        ]
        if item.get("status_note"):
            lines.append(f"Status Note: {item['status_note']}")
        if item.get("amended_by"):
            lines.append(
                f"Amendment Relationship (amended_by): This section amends {item.get('amended_target')}. "
                "Quote only this section's own text; commencement dates are not in the provided Acts."
            )
        if full_sec.get("judicial_note"):
            lines.append(f"Judicial Note (NOT from the provided Acts): {full_sec['judicial_note']}")
        lines.append(f"Text:\n{text_for_llm}")
        blocks.append("\n".join(lines))

    return "\n\n".join(blocks)


def _parse_llm_json(raw: str) -> dict[str, Any]:
    """Parse JSON from raw LLM output, stripping markdown fences or leading/trailing prose."""
    text = raw.strip()
    if not text:
        raise ValueError("unparseable output: empty response")

    # 1. Direct JSON object
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass

    # 2. Markdown ```json ... ``` or ``` ... ``` fence
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        try:
            obj = json.loads(fence_match.group(1))
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass

    # 3. Leading/trailing prose around outermost { ... }
    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        candidate = text[first_brace : last_brace + 1]
        try:
            obj = json.loads(candidate)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass

    raise ValueError("unparseable output")


def generate_answer(
    query: str,
    searcher: Any,
    client: LLMClient | None = None,
    k: int = 8,
) -> dict[str, Any]:
    """Run retrieval (+ rewrite), generate cited JSON answer, validate, retry once, or refuse."""
    llm = client or get_default_client()

    # Step 0: Deterministic injection defence in depth (no LLM call)
    if detect_prompt_injection(query):
        return {
            "query": query,
            "tier": "HARD",
            "rewritten_queries": [],
            "answerable": False,
            "verification_status": "REFUSAL",
            "retries": 0,
            "answer": INJECTION_REFUSAL_TEXT,
            "status_lines": [],
            "citations": [],
            "citation_results": [],
            "validation_failures": [],
            "warnings": [],
            "attempts": [],
            "limitations": INJECTION_REFUSAL_TEXT,
            "context": {
                "query": query,
                "low_confidence_tier": "HARD",
                "out_of_corpus_act": None,
                "best_vector_similarity": None,
                "top_term_overlap": None,
                "sections": [],
                "related_sections": [],
            },
        }

    ctx, rewritten_queries = rewrite_and_retrieve(query, searcher=searcher, client=llm, k=k)

    # Step 5: HARD tier -> no LLM call; fixed refusal
    if ctx["low_confidence_tier"] == "HARD":
        reason = (
            f"Query names an out-of-corpus law ({ctx['out_of_corpus_act']})."
            if ctx.get("out_of_corpus_act")
            else f"Very low semantic relevance (best_vector_similarity={ctx.get('best_vector_similarity')})."
        )
        return {
            "query": query,
            "tier": "HARD",
            "rewritten_queries": [],
            "answerable": False,
            "verification_status": "REFUSAL",
            "retries": 0,
            "answer": HARD_REFUSAL_TEXT,
            "citations": [],
            "citation_results": [],
            "validation_failures": [],
            "warnings": [],
            "attempts": [],
            "limitations": reason,
            "context": ctx,
        }

    context_sections = list(ctx["sections"]) + list(ctx.get("related_sections", []))
    context_text = build_llm_context(ctx, searcher.sections_by_key)
    user_prompt = f"Question: {query}\n\nProvided Sections:\n{context_text}"

    retries = 0
    parsed: dict[str, Any] = {}
    val_report: dict[str, Any] = {"valid": False, "failures": [], "citation_results": []}
    attempts: list[dict[str, Any]] = []

    for attempt in range(2):
        prompt_to_send = user_prompt
        if attempt == 1:
            retries = 1
            err_list = "\n".join(f"- {f}" for f in val_report["failures"])
            if any("unparseable output" in f.lower() for f in val_report["failures"]):
                prompt_to_send = (
                    f"{user_prompt}\n\n"
                    f"PREVIOUS ATTEMPT FAILED ({err_list}).\n"
                    "Return valid JSON only matching the required schema."
                )
            else:
                prompt_to_send = (
                    f"{user_prompt}\n\n"
                    f"PREVIOUS ATTEMPT FAILED CITATION VALIDATION FOR THESE REASONS:\n{err_list}\n"
                    "Keep all other sentences and citations unchanged; fix only the listed quotes/sentences "
                    "using ONLY exact verbatim quotes from the provided sections, or set answerable=false."
                )
        try:
            raw = llm.complete(
                ANSWER_SYSTEM_PROMPT,
                prompt_to_send,
                json_mode=True,
                temperature=0.0,
            )
            parsed = _parse_llm_json(raw)
            val_report = validate_answer(parsed, context_sections, searcher.sections_by_key)
            if not val_report["valid"]:
                attempt_label = "UNVERIFIED"
            else:
                attempt_label = "VERIFIED" if bool(parsed.get("answerable", False)) else "REFUSAL"
            attempts.append(
                {
                    "attempt": attempt + 1,
                    "raw": raw,
                    "parsed": parsed,
                    "label": attempt_label,
                    "failures": list(val_report["failures"]),
                    "warnings": list(val_report.get("warnings", [])),
                }
            )
            if val_report["valid"]:
                break
            # Never cache answers that fail validation
            llm.invalidate_cache(
                ANSWER_SYSTEM_PROMPT,
                prompt_to_send,
                json_mode=True,
                temperature=0.0,
            )
        except LLMError as exc:
            # Provider call failed: do NOT retry-validate; return LLM_ERROR immediately
            llm.invalidate_cache(
                ANSWER_SYSTEM_PROMPT,
                prompt_to_send,
                json_mode=True,
                temperature=0.0,
            )
            err_msg = re.sub(r"\b\d+(?:\.\d+)?\b", "<code/num>", str(exc))
            if llm.model and llm.model in err_msg:
                err_msg = err_msg.replace(llm.model, "<model>")
            attempts.append(
                {
                    "attempt": attempt + 1,
                    "raw": None,
                    "parsed": None,
                    "label": "LLM_ERROR",
                    "failures": [err_msg],
                    "warnings": [],
                }
            )
            return {
                "query": query,
                "tier": ctx["low_confidence_tier"],
                "rewritten_queries": rewritten_queries,
                "answerable": False,
                "verification_status": "LLM_ERROR",
                "error_reason": err_msg,
                "retries": retries,
                "answer": f"LLM call failed; showing retrieved sections below. ({err_msg})",
                "citations": [],
                "citation_results": [],
                "validation_failures": [],
                "warnings": [],
                "attempts": attempts,
                "limitations": err_msg,
                "context": ctx,
            }
        except (json.JSONDecodeError, ValueError) as exc:
            llm.invalidate_cache(
                ANSWER_SYSTEM_PROMPT,
                prompt_to_send,
                json_mode=True,
                temperature=0.0,
            )
            reason_msg = "unparseable output" if "unparseable output" in str(exc) else f"unparseable output: {exc}"
            val_report = {
                "valid": False,
                "failures": [reason_msg],
                "warnings": [],
                "citation_results": [],
            }
            attempts.append(
                {
                    "attempt": attempt + 1,
                    "raw": raw,
                    "parsed": None,
                    "label": "UNVERIFIED",
                    "failures": list(val_report["failures"]),
                    "warnings": [],
                }
            )

    if not val_report["valid"]:
        is_unparseable = any("unparseable output" in f.lower() for f in val_report["failures"])
        return {
            "query": query,
            "tier": ctx["low_confidence_tier"],
            "rewritten_queries": rewritten_queries,
            "answerable": False,
            "verification_status": "UNVERIFIED",
            "retries": retries,
            "answer": UNVERIFIED_REFUSAL_TEXT,
            "citations": [],
            "citation_results": val_report.get("citation_results", []),
            "validation_failures": val_report["failures"],
            "warnings": val_report.get("warnings", []),
            "attempts": attempts,
            "limitations": (
                "unparseable output after retry; showing retrieved sections instead."
                if is_unparseable
                else "Validation failed after retry; showing retrieved sections instead."
            ),
            "context": ctx,
        }

    answerable = bool(parsed.get("answerable", False))
    lims = str(parsed.get("limitations", "")).strip()
    if answerable:
        final_answer = str(parsed.get("answer", "")).strip()
    else:
        final_answer = (
            f"The provided Acts do not answer this fully: {lims}"
            if lims
            else "The provided Acts do not answer this fully."
        )

    # 4g: For a question that names a section directly, prepend a status line built from sections.json
    amended_by_map = getattr(searcher, "amended_by", None)
    if amended_by_map is None:
        amended_by_map = build_amended_by_map(list(searcher.sections_by_key.values()))
    status_lines: list[str] = []
    if parse_direct_mentions(query):
        seen_keys: set[str] = set()
        for sec_item in ctx.get("sections", []):
            if sec_item.get("match_type") != "direct":
                continue
            s_key = make_parent_key(sec_item["act_name"], sec_item["section_number"])
            if s_key in seen_keys:
                continue
            seen_keys.add(s_key)
            cid = format_citation_id(sec_item["act_name"], sec_item["section_number"])
            line = f"{cid} status: {sec_item.get('status', 'unknown')} (per the provided text)"
            if amended_by_map.get(s_key):
                line += "; an amending provision is listed below"
            status_lines.append(line)
    if status_lines:
        final_answer = "\n".join(status_lines) + "\n\n" + final_answer

    # Deterministic amendment note (display only, not part of validated answer text)
    related_provision_notes: list[str] = []
    if answerable:
        seen_amend_notes: set[str] = set()
        for c in val_report["citation_results"]:
            if not c.get("valid"):
                continue
            cited_key = make_parent_key(c["act"], c["section"])
            for amend_key in amended_by_map.get(cited_key, []):
                if amend_key in seen_amend_notes:
                    continue
                amend_sec = searcher.sections_by_key.get(amend_key)
                if not amend_sec:
                    continue
                seen_amend_notes.add(amend_key)
                sec_pat = re.escape(str(c["section"]))
                m = re.search(rf"[^.;]*\bsection\s+{sec_pat}\b[^.;]*[.;]?", amend_sec["text"], re.IGNORECASE)
                clause = m.group(0).strip() if m else amend_sec["text"][:180].strip()
                amend_cid = format_citation_id(amend_sec["act_name"], amend_sec["section_number"])
                note = (
                    f'Related provision (from the provided text): "{clause}" {amend_cid}. '
                    "Commencement is not stated in the provided Acts."
                )
                related_provision_notes.append(note)
    if related_provision_notes:
        final_answer = final_answer + "\n\n" + "\n".join(related_provision_notes)

    return {
        "query": query,
        "tier": ctx["low_confidence_tier"],
        "rewritten_queries": rewritten_queries,
        "answerable": answerable,
        "verification_status": "VERIFIED" if answerable else "REFUSAL",
        "retries": retries,
        "answer": final_answer,
        "status_lines": status_lines,
        "related_provision_notes": related_provision_notes,
        "citations": parsed.get("citations", []),
        "citation_results": val_report["citation_results"],
        "validation_failures": [],
        "warnings": val_report.get("warnings", []),
        "attempts": attempts,
        "limitations": lims,
        "context": ctx,
    }
