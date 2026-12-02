"""Context builder and cited legal answer generator with retry-once validation."""

from __future__ import annotations

import json
import re
from typing import Any

from src.llm.client import LLMClient, LLMError, get_default_client
from src.llm.rewrite import rewrite_and_retrieve
from src.retrieval.units import make_parent_key
from src.validate.citations import format_citation_id, validate_answer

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
3. Every factual sentence in "answer" MUST end with an exact citation in the format [IT Act, Sec 43A] or [DPDP Act, Sec 33] or [DPDP Act, Schedule].
4. Support each claim with a short verbatim quote (under 25 words, at least 5 words from the operative text, not just the section title) copied EXACTLY from the cited section's text in "citations". If a claim is wider than the quote supporting it, add a second citation for the extra part or drop the extra part.
5. Never cite a section that was not provided in the context.
6. If a section's status is "omitted", explicitly state that it is omitted and do NOT describe it as current law.
7. If an amendment relationship (amended_by) is provided, mention it using ONLY the amending section's own text.
8. Statements that something is not stated or not available in the provided Acts (for example, commencement dates) must go ONLY in "limitations", never as an "answer" sentence with a citation.
9. "limitations" must NOT contain legal conclusions such as "X Act does not apply"; it may only state what the provided sections do or do not contain.
10. Do NOT give legal advice.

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
                    "Fix every issue above using ONLY exact verbatim quotes from the provided sections, "
                    "or set answerable=false."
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
            err_msg = str(exc)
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
    final_answer = (
        str(parsed.get("answer", "")).strip()
        if answerable
        else HARD_REFUSAL_TEXT
    )
    return {
        "query": query,
        "tier": ctx["low_confidence_tier"],
        "rewritten_queries": rewritten_queries,
        "answerable": answerable,
        "verification_status": "VERIFIED" if answerable else "REFUSAL",
        "retries": retries,
        "answer": final_answer,
        "citations": parsed.get("citations", []),
        "citation_results": val_report["citation_results"],
        "validation_failures": [],
        "warnings": val_report.get("warnings", []),
        "attempts": attempts,
        "limitations": str(parsed.get("limitations", "")).strip(),
        "context": ctx,
    }
