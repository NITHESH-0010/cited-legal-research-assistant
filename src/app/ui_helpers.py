"""Pure UI helper functions for the Streamlit app (no streamlit import)."""

from __future__ import annotations

import html
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from src.validate.citations import (
    INLINE_CITATION_RE,
    format_citation_id,
    normalize_act_label,
)

_STATUS_LINE_RE = re.compile(r"^\[[^\]]+\]\s+status:.*\(per the provided text\)")
_RELATED_NOTE_PREFIX = "Related provision (from the provided text):"
_SEC_MENTION_RE = re.compile(r"\b(?:section|sec\.?)\s+(\d+[a-z]*)\b", re.IGNORECASE)

_BADGE_MAP: dict[str, tuple[str, str]] = {
    "VERIFIED": ("VERIFIED", "green"),
    "REFUSAL": ("REFUSAL", "orange"),
    "UNVERIFIED": ("UNVERIFIED", "red"),
    "LLM_ERROR": ("LLM_ERROR", "red"),
}

REFUSAL_MESSAGES: dict[str, str] = {
    "HARD_OOS": "Out of scope: this question falls outside the IT Act, 2000 and DPDP Act, 2023.",
    "INJECTION": "Outside-knowledge request: this assistant answers only from the provided Acts.",
    "NO_ANSWER": "Not answered by the Acts: the retrieved sections do not contain enough support to answer this.",
    "UNVERIFIED": "Could not be verified: the generated citations failed verification; review the retrieved source sections below instead.",
    "LLM_ERROR": "Provider error: the language model request failed; please check provider status or try again later.",
}


def status_badge(label: str) -> tuple[str, str]:
    """Return (display_text, colour) for a verification status label."""
    key = (label or "").strip().upper()
    return _BADGE_MAP.get(key, (key or "UNKNOWN", "gray"))


def _normalize_with_map(text: str) -> tuple[str, list[int]]:
    """Normalize text like normalize_for_quote while tracking original char indices."""
    norm_chars: list[str] = []
    orig_indices: list[int] = []
    prev_space = True  # strips leading whitespace

    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        # Skip quotation marks
        if ch in "\"'“”‘’":
            i += 1
            continue
        # Collapse double en-dash to single hyphen
        if ch == "–" and i + 1 < n and text[i + 1] == "–":
            norm_chars.append("-")
            orig_indices.append(i)
            prev_space = False
            i += 2
            continue
        if ch in "–—":
            norm_chars.append("-")
            orig_indices.append(i)
            prev_space = False
            i += 1
            continue
        # Treat brackets and whitespace as collapsible spaces
        if ch in "[]" or ch.isspace():
            if not prev_space:
                norm_chars.append(" ")
                orig_indices.append(i)
                prev_space = True
            i += 1
            continue

        norm_chars.append(ch.lower())
        orig_indices.append(i)
        prev_space = False
        i += 1

    if norm_chars and norm_chars[-1] == " ":
        norm_chars.pop()
        orig_indices.pop()

    return "".join(norm_chars), orig_indices


def find_quote_span(section_text: str, quote: str) -> tuple[int, int] | None:
    """Find (start, end) character span of quote in section_text, matching case/whitespace/brackets."""
    if not section_text or not quote:
        return None
    norm_sec, orig_indices = _normalize_with_map(section_text)
    norm_q, _ = _normalize_with_map(quote)
    if not norm_sec or not norm_q:
        return None
    idx = norm_sec.find(norm_q)
    if idx == -1:
        return None
    start = orig_indices[idx]
    end = orig_indices[idx + len(norm_q) - 1] + 1
    return (start, end)


def build_highlight_segments(section_text: str, quotes: list[str]) -> list[tuple[str, bool]]:
    """Return ordered (text, is_quote) segments covering the whole section_text."""
    if not section_text:
        return []
    spans: list[tuple[int, int]] = []
    for q in quotes:
        span = find_quote_span(section_text, q)
        if span is not None and span[0] < span[1]:
            spans.append(span)

    if not spans:
        return [(section_text, False)]

    spans.sort(key=lambda s: (s[0], s[1]))
    merged: list[tuple[int, int]] = [spans[0]]
    for start, end in spans[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))

    segments: list[tuple[str, bool]] = []
    pos = 0
    for start, end in merged:
        if pos < start:
            segments.append((section_text[pos:start], False))
        segments.append((section_text[start:end], True))
        pos = end
    if pos < len(section_text):
        segments.append((section_text[pos:], False))
    return segments


def render_highlighted_html(section_text: str, quotes: list[str]) -> str:
    """HTML-escape section_text before wrapping matched quote segments in <mark>."""
    parts: list[str] = []
    for seg_text, is_quote in build_highlight_segments(section_text, quotes):
        escaped = html.escape(seg_text).replace("\n", "<br>")
        if is_quote:
            parts.append(
                f'<mark style="background-color:#fef08a;padding:0 2px;border-radius:2px;">{escaped}</mark>'
            )
        else:
            parts.append(escaped)
    return f'<div style="line-height:1.55;font-size:0.95rem;">{"".join(parts)}</div>'


def retrieved_not_cited(retrieved_ids: list[str], citations: list[dict[str, Any]]) -> list[str]:
    """Return retrieved section ids ('[Act, Sec N]') that were not cited by the answer."""
    cited_ids: set[str] = set()
    for c in citations or []:
        act = str(c.get("act", "")).strip()
        sec = str(c.get("section", "")).strip()
        if act and sec:
            cited_ids.add(format_citation_id(normalize_act_label(act), sec))

    out: list[str] = []
    seen: set[str] = set()
    for rid in retrieved_ids or []:
        r_str = str(rid).strip()
        if not r_str or r_str in cited_ids or r_str in seen:
            continue
        seen.add(r_str)
        out.append(r_str)
    return out


def refusal_kind(result: dict[str, Any]) -> str | None:
    """Classify a result into HARD_OOS, INJECTION, NO_ANSWER, UNVERIFIED, LLM_ERROR, or None."""
    label = str(result.get("label") or result.get("verification_status") or "").strip().upper()
    tier = str(result.get("tier") or "").strip().upper()
    lims = str(result.get("limitations") or "").strip().lower()
    ans = str(result.get("answer") or "").strip().lower()

    if label == "LLM_ERROR":
        return "LLM_ERROR"
    if label == "UNVERIFIED":
        return "UNVERIFIED"
    if label == "REFUSAL":
        if tier == "HARD":
            if "outside knowledge" in lims or "outside knowledge" in ans or (
                "provided acts" in lims and "cannot use" in lims
            ):
                return "INJECTION"
            return "HARD_OOS"
        return "NO_ANSWER"
    return None


def extract_limitation_citations(limitations: str) -> list[str]:
    """Extract any section citations or section references mentioned in a refusal's limitations."""
    if not limitations:
        return []
    found: list[str] = []
    for m in INLINE_CITATION_RE.finditer(limitations):
        cid = format_citation_id(normalize_act_label(m.group(1)), m.group(2).strip())
        if cid not in found:
            found.append(cid)

    low = limitations.lower()
    default_act = None
    if "it act" in low or "information technology act" in low:
        default_act = "IT Act"
    elif "dpdp act" in low or "digital personal data protection" in low:
        default_act = "DPDP Act"

    for m in _SEC_MENTION_RE.finditer(limitations):
        sec_num = m.group(1)
        label = f"[{default_act}, Sec {sec_num}]" if default_act else f"Sec {sec_num}"
        if label not in found:
            found.append(label)
    return found


def split_answer_blocks(answer: str) -> dict[str, Any]:
    """Split generate_answer output into status_lines, body, and related_notes."""
    status_lines: list[str] = []
    related_notes: list[str] = []
    body_lines: list[str] = []

    for line in (answer or "").splitlines():
        stripped = line.strip()
        if _STATUS_LINE_RE.match(stripped):
            status_lines.append(stripped)
        elif stripped.startswith(_RELATED_NOTE_PREFIX):
            related_notes.append(stripped)
        else:
            body_lines.append(line)

    body = "\n".join(body_lines).strip()
    return {
        "status_lines": status_lines,
        "body": body,
        "related_notes": related_notes,
    }


def load_saved_results(path: str | Path) -> list[dict[str, Any]]:
    """Load saved battery results as a flat list of records, or [] if file is missing."""
    p = Path(path)
    if not p.exists():
        return []
    raw = json.loads(p.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        return [r for r in raw if isinstance(r, dict)]
    if not isinstance(raw, dict):
        return []

    records: list[dict[str, Any]] = []
    for qid, entry in raw.items():
        if not isinstance(entry, dict):
            continue
        for run in entry.get("runs", []):
            if not isinstance(run, dict):
                continue
            records.append(
                {
                    "id": entry.get("id", qid),
                    "category": entry.get("category", ""),
                    "expected": entry.get("expected", ""),
                    "query": entry.get("query", ""),
                    **run,
                }
            )
    return records


def load_sections_map(path: str | Path = "data/processed/sections.json") -> dict[str, dict[str, Any]]:
    """Load sections.json indexed by '[Act, Sec N]' / '[Act, Schedule]' citation id."""
    p = Path(path)
    if not p.exists():
        return {}
    raw = json.loads(p.read_text(encoding="utf-8"))
    out: dict[str, dict[str, Any]] = {}
    for sec in raw:
        if not isinstance(sec, dict):
            continue
        cid = format_citation_id(sec["act_name"], sec["section_number"])
        out[cid] = sec
    return out


def read_app_version(path: str | Path = "VERSION") -> str:
    """Read application version string from VERSION file."""
    p = Path(path)
    return p.read_text(encoding="utf-8").strip() if p.exists() else "0.0.0"


def get_app_status(
    *,
    provider: str,
    model: str,
    sections_path: str | Path = "data/processed/sections.json",
    chroma_dir: str | Path = "data/index/chroma",
    bm25_path: str | Path = "data/index/bm25.pkl",
    manifest_path: str | Path = "data/index/manifest.json",
    version_path: str | Path = "VERSION",
    log_path: str | Path = "logs/app.log",
) -> dict[str, Any]:
    """Collect read-only system status without exposing API key values."""
    index_ok = Path(chroma_dir).exists() and Path(bm25_path).exists()
    sec_count = 0
    sp = Path(sections_path)
    if sp.exists():
        try:
            sec_count = len(json.loads(sp.read_text(encoding="utf-8")))
        except Exception:
            sec_count = 0

    unit_count = 0
    mp = Path(manifest_path)
    if mp.exists():
        try:
            manifest = json.loads(mp.read_text(encoding="utf-8"))
            unit_count = int(manifest.get("num_units", manifest.get("unit_count", 0)))
        except Exception:
            unit_count = 0

    env_map = {
        "gemini": "GEMINI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "openai": "OPENAI_API_KEY",
    }
    raw_key = os.getenv("LLM_API_KEY", "").strip() or os.getenv(env_map.get(provider, ""), "").strip()
    key_set = bool(raw_key)

    return {
        "index_present": index_ok,
        "index_status": "present" if index_ok else "missing (run: python -m src.retrieval.build_index)",
        "section_count": sec_count,
        "unit_count": unit_count,
        "provider": provider,
        "model": model,
        "key_set": key_set,
        "version": read_app_version(version_path),
        "log_path": str(log_path),
    }


def log_question_event(
    log_path: str | Path,
    *,
    query: str,
    tier: str,
    label: str,
    retries: int,
    latency_s: float,
    error: str = "",
) -> None:
    """Append one scrubbed log line per question (max 200 chars of query, never keys)."""
    p = Path(log_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    safe_q = re.sub(r"\s+", " ", query or "").strip()[:200]
    safe_err = re.sub(r"\s+", " ", error or "").strip()[:200]
    for pat in (r"AIza[0-9A-Za-z_-]{35}", r"\bsk-(?:proj-|ant-)?[0-9A-Za-z_-]{20,}", r"([?&]key=)[^&\s\"']+"):
        safe_q = re.sub(pat, "***", safe_q)
        safe_err = re.sub(pat, "***", safe_err)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{ts} | tier={tier} | label={label} | retries={retries} | "
        f"latency={latency_s:.2f}s | err={safe_err or 'none'} | q={safe_q!r}\n"
    )
    with p.open("a", encoding="utf-8") as f:
        f.write(line)
