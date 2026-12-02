"""Build retrieval units from section-level chunks in data/processed/sections.json.

Short sections (<= 1200 chars) become a single unit. Longer sections (e.g. Sec 2
definitions, Sec 87, Schedules) are split only at sub-section/clause/item
boundaries into ~800-1200 char units for indexing. Search and citations always
aggregate back to the parent section.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

SECTIONS_PATH = Path("data/processed/sections.json")

MAX_UNIT_CHARS = 1200
TARGET_UNIT_CHARS = 950

# Matches legal sub-section / clause / schedule-item boundaries
BOUNDARY_RE = re.compile(
    r"(?:\n(?=Item\s+\d+\s*\|)"
    r"|\s(?=\(\d+\)\s)"
    r"|\s(?=\([a-z]{1,2}\)\s))"
)


def make_parent_key(act_name: str, section_number: str) -> str:
    """Return a canonical parent key for a section."""
    return f"{act_name}::{section_number}"


def act_short_name(act_name: str) -> str:
    """Return a concise Act label for embedding prefixes."""
    if act_name.startswith("Information Technology"):
        return "IT Act 2000"
    if act_name.startswith("Digital Personal Data"):
        return "DPDP Act 2023"
    return act_name


def load_sections(path: Path = SECTIONS_PATH) -> list[dict[str, Any]]:
    """Load parsed sections/schedules from JSON."""
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def split_section_text(text: str, max_chars: int = MAX_UNIT_CHARS, target_chars: int = TARGET_UNIT_CHARS) -> list[str]:
    """Split long section text only at sub-section/clause/item boundaries.

    Joining the returned slices with '' reproduces the original text exactly.
    """
    if len(text) <= max_chars:
        return [text]

    # Collect all candidate split offsets (preserving exact characters)
    split_points = [m.start() for m in BOUNDARY_RE.finditer(text)]
    if not split_points:
        return [text]

    slices: list[str] = []
    start = 0
    last_good_split: int | None = None

    for pt in split_points:
        if pt <= start:
            continue
        chunk_len = pt - start
        if chunk_len <= max_chars:
            last_good_split = pt
            if chunk_len >= target_chars:
                slices.append(text[start:pt])
                start = pt
                last_good_split = None
        else:
            if last_good_split is not None and last_good_split > start:
                slices.append(text[start:last_good_split])
                start = last_good_split
                last_good_split = pt if (pt - start) <= max_chars else None
            else:
                # Single clause exceeds max_chars; split at this boundary to avoid mid-word cut
                slices.append(text[start:pt])
                start = pt
                last_good_split = None

    if start < len(text):
        # If the trailing slice is tiny and fits onto the previous slice, merge it
        if slices and (len(slices[-1]) + len(text) - start) <= max_chars:
            slices[-1] = slices[-1] + text[start:]
        else:
            slices.append(text[start:])

    return slices


def build_units(sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert section records into retrieval units for ChromaDB and BM25."""
    units: list[dict[str, Any]] = []

    for sec in sections:
        act_name = sec["act_name"]
        sec_num = sec["section_number"]
        sec_title = sec["section_title"]
        chapter = sec["chapter"]
        status = sec["status"]
        text = sec["text"]
        parent_key = make_parent_key(act_name, sec_num)
        short_act = act_short_name(act_name)

        clean_chapter = chapter.replace("[", "").replace("]", "").strip()
        slices = split_section_text(text)
        # Heading line used as context prefix for continuation units
        heading_line = f"Section {sec_num}. {sec_title}"

        for idx, slice_text in enumerate(slices):
            unit_id = f"{short_act.replace(' ', '_')}::{sec_num.replace(' ', '_')}::{idx}"
            if idx == 0:
                unit_body_with_heading = slice_text.lstrip()
            else:
                unit_body_with_heading = f"{heading_line} (cont.)\n{slice_text.lstrip()}"

            embed_text = f"{short_act} | {clean_chapter} | Section {sec_num} | {sec_title}\n{unit_body_with_heading}"
            units.append(
                {
                    "unit_id": unit_id,
                    "parent_key": parent_key,
                    "act_name": act_name,
                    "section_number": sec_num,
                    "section_title": sec_title,
                    "chapter": chapter,
                    "status": status,
                    "unit_index": idx,
                    "unit_text": slice_text,
                    "embed_text": embed_text,
                }
            )

    return units


if __name__ == "__main__":
    secs = load_sections()
    all_units = build_units(secs)
    print(f"Loaded {len(secs)} sections -> {len(all_units)} retrieval units")
    long_secs = {}
    for u in all_units:
        long_secs.setdefault(u["parent_key"], 0)
        long_secs[u["parent_key"]] += 1
    multi = {k: v for k, v in long_secs.items() if v > 1}
    print(f"Split sections ({len(multi)}): {multi}")
