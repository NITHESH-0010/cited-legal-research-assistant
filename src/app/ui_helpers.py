"""Pure UI helper functions for the Streamlit app (no streamlit import)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

_STATUS_LINE_RE = re.compile(r"^\[[^\]]+\]\s+status:.*\(per the provided text\)")
_RELATED_NOTE_PREFIX = "Related provision (from the provided text):"

_BADGE_MAP: dict[str, tuple[str, str]] = {
    "VERIFIED": ("VERIFIED", "green"),
    "REFUSAL": ("REFUSAL", "orange"),
    "UNVERIFIED": ("UNVERIFIED", "red"),
    "LLM_ERROR": ("LLM_ERROR", "red"),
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
