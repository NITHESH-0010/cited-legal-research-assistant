"""Ingest IT Act 2000 and DPDP Act 2023 PDFs into section-level and schedule chunks.

Run from the repository root:
    python -m src.ingest.parse_acts
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pdfplumber

CORPUS_DIR = Path("corpus")
OUTPUT_PATH = Path("data/processed/sections.json")

# Matches the start of a section line, e.g.:
#   "1. Short title, extent..."
#   "[3A. Electronic signature..."
#   "23.Proceedings of Board..."
#   "66A. [Punishment for sending offensive messages..."
SECTION_START_RE = re.compile(r"^\[?(\d+[A-Z]*)\.\s*([A-Za-z\[].+)$")

# Matches chapter headings, e.g. "CHAPTER 1", "CHAPTERVII", "[CHAPTER XII", "CHAPTER XIIA"
CHAPTER_RE = re.compile(r"^\[?CHAPTER\s*([IVXLC\d]+[A-Z]?)\b(.*)$", re.IGNORECASE)

# Matches Schedule headings at the end of an Act
SCHEDULE_RE = re.compile(
    r"^\[?THE\s+(?:(FIRST|SECOND|THIRD|FOURTH)\s+)?SCHEDULE(?:\.\])?(.*)$",
    re.IGNORECASE,
)

# Matches dash separators between section title and body text
TITLE_SPLIT_RE = re.compile(r"\.\s*(?:––|—|–|--|-)\s*")

# Matches omission/repeal notes inside omitted sections/schedules
OMISSION_NOTE_RE = re.compile(
    r"((?:Omitted|Repealed)\s+by\s+.+)$",
    re.IGNORECASE | re.DOTALL,
)

# Matches leaked amendment footnote lines in non-omitted sections
FOOTNOTE_LINE_RE = re.compile(
    r"^(?:\d+\.|\*)?\s*(?:Ins\.|Subs\.|Omitted|Added|Inserted|Substituted|The words?|Clause)\b"
    r".*?\b(?:by\s+Act|by\s+s\.|ibid\.|w\.e\.f\.).*$",
    re.IGNORECASE,
)

# Matches external section references like "section 14 of the Telecom Regulatory Authority of India Act, 1997"
EXTERNAL_REF_RE = re.compile(
    r"\bsections?\s+(\d+[A-Z]?(?:\s*(?:,|and|or)\s*\d+[A-Z]?)*)"
    r"\s+of\s+(?:the\s+)?([A-Z][A-Za-z0-9\s,\-()']*?\b(?:Act|Code)(?:\s*,\s*\d{4})?)",
)

# Matches all section references in legal prose
CROSS_REF_BLOCK_RE = re.compile(
    r"\bsections?\s+(\d+[A-Z]?(?:\s*(?:,|and|or)\s*\d+[A-Z]?)*)",
    re.IGNORECASE,
)
SEC_NUM_TOKEN_RE = re.compile(r"\b\d+[A-Z]?\b")


def _extract_body_lines(
    pdf_path: Path,
    body_start_markers: tuple[str, ...],
    body_end_markers: tuple[str, ...],
) -> list[str]:
    """Extract clean body + schedule lines from a Bare Act PDF, skipping TOC,
    headers, footers, watermarks, page numbers, and bottom-of-page footnotes.
    """
    lines: list[str] = []
    in_body = False

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            raw_text = page.extract_text() or ""

            if not in_body:
                if any(marker in raw_text for marker in body_start_markers):
                    in_body = True
                else:
                    continue

            # Remove "India Code" watermark (Helvetica), page numbers (Calibri),
            # and footnote superscripts (< 7.8 pt) while keeping small-caps (>= 8 pt).
            clean_page = page.filter(
                lambda obj: obj.get("object_type") != "char"
                or (
                    obj.get("size", 0) >= 7.8
                    and "Helvetica" not in obj.get("fontname", "")
                    and "Calibri" not in obj.get("fontname", "")
                )
            )

            words = clean_page.extract_words(extra_attrs=["size"])
            if not words:
                continue

            visual_lines: list[list[dict[str, Any]]] = []
            for w in sorted(words, key=lambda x: (round(x["top"] / 3) * 3, x["x0"])):
                if not visual_lines or abs(w["top"] - visual_lines[-1][0]["top"]) > 3.5:
                    visual_lines.append([w])
                else:
                    visual_lines[-1].append(w)

            def join_line(vline: list[dict[str, Any]]) -> str:
                ordered = sorted(vline, key=lambda x: x["x0"])
                parts = [ordered[0]["text"]]
                for prev, curr in zip(ordered, ordered[1:]):
                    gap = curr["x0"] - prev["x1"]
                    parts.append(("" if gap < 1.5 else " ") + curr["text"])
                return "".join(parts).strip()

            # Detect bottom-of-page footnote block (<= 9.2 pt in lower half of page)
            footnote_start_idx = len(visual_lines)
            for idx, vline in enumerate(visual_lines):
                avg_size = sum(w["size"] for w in vline) / len(vline)
                text_line = join_line(vline)
                if (
                    vline[0]["top"] > 450
                    and avg_size <= 9.2
                    and re.match(r"^(?:\d+\.|\*)\s+", text_line)
                ):
                    footnote_start_idx = idx
                    break

            for vline in visual_lines[:footnote_start_idx]:
                text_line = join_line(vline)
                if not text_line:
                    continue
                if any(marker in text_line for marker in body_end_markers):
                    return lines
                if re.fullmatch(r"\d{1,3}", text_line) or re.fullmatch(r"[_\-–—\s]+", text_line):
                    continue
                lines.append(text_line)

    return lines


def _section_sort_key(sec_num: str) -> tuple[int, str]:
    m = re.match(r"^(\d+)([A-Z]*)$", sec_num)
    if not m:
        return (9999, sec_num)
    return (int(m.group(1)), m.group(2))


def _detect_status(title: str, raw_text: str, is_schedule: bool = False) -> tuple[str, str | None]:
    """Detect section/schedule status and extract omission/repeal note if applicable."""
    head = f"{title} {raw_text[:300]}".lower()
    if re.search(r"\bomitted\s+by\b|\[\s*omitted\b", head):
        note_m = OMISSION_NOTE_RE.search(raw_text)
        note = _clean_text(note_m.group(1)) if note_m else None
        return "omitted", note
    if re.search(r"\brepealed\s+by\b|\[\s*repealed\b", head):
        note_m = OMISSION_NOTE_RE.search(raw_text)
        note = _clean_text(note_m.group(1)) if note_m else None
        return "repealed", note
    return ("schedule" if is_schedule else "in-force"), None


def _clean_text(raw: str) -> str:
    """Clean legal text: fix line-wrap artifacts, strip amendment brackets around
    section numbers/headings, normalize dashes, and collapse whitespace.
    """
    txt = raw
    # Fix line-wrap hyphenated dates like "26-5-\n2017" or "26-5- 2017"
    txt = re.sub(r"(\d)-\s+(\d)", r"\1-\2", txt)
    # Fix line-wrap hyphenation between words like "e-\nauthentication"
    txt = re.sub(r"([A-Za-z])-\s*\n\s*([A-Za-z])", r"\1-\2", txt)
    # Replace newlines with spaces and collapse whitespace
    txt = re.sub(r"\s+", " ", txt).strip()
    # Strip leading "[" before section number (e.g. "[43A." -> "43A.")
    txt = re.sub(r"^\[(\d+[A-Z]*\.)", r"\1", txt)
    # Strip amendment brackets around section headings (e.g. "53. [Filling up of vacancies.]" -> "53. Filling up of vacancies.")
    txt = re.sub(r"^(\d+[A-Z]*\.\s*)\[([^\]]+)\]", r"\1\2", txt)
    # Normalize double en-dash / en-dash separators to em-dash
    txt = txt.replace("––", "—").replace("–", "—")
    # Clean stray space before/after em-dash on section header
    txt = re.sub(r"\.\s*—\s*", ".—", txt, count=1)
    return txt.strip()


def _clean_title(title: str, status: str) -> str:
    """Return a clean section title without brackets or omission notes."""
    t = title.strip()
    # Remove any trailing omission/repeal note
    t = re.sub(r"\s*(?:Omitted|Repealed)\s+by\s+.+$", "", t, flags=re.IGNORECASE).strip()
    # Strip surrounding square brackets and trailing punctuation
    t = t.replace("[", "").replace("]", "").strip()
    t = re.sub(r"[.\-–—\s]+$", "", t).strip()
    if not t and status in ("omitted", "repealed"):
        return status.capitalize()
    return t


def _extract_footnotes(lines: list[str], status: str) -> tuple[list[str], list[str]]:
    """Separate leaked amendment footnotes from body lines for non-omitted sections."""
    if status in ("omitted", "repealed", "struck-down"):
        return lines, []
    kept: list[str] = []
    footnotes: list[str] = []
    for line in lines:
        if FOOTNOTE_LINE_RE.match(line):
            footnotes.append(_clean_text(line))
        else:
            kept.append(line)
    return kept, footnotes


def _extract_references(
    clean_text: str,
    own_section: str,
    own_act_name: str,
) -> tuple[list[str], list[dict[str, str]]]:
    """Extract same-Act cross_references and other-Act external_references."""
    external_refs: list[dict[str, str]] = []
    seen_ext: set[tuple[str, str]] = set()
    external_spans: list[tuple[int, int]] = []

    own_act_short = own_act_name.split(",")[0].lower()

    # Handle "(2) The <Other Act> shall be amended ... section X ..." blocks (e.g. DPDP Sec 44(2))
    in_act_re = re.compile(
        r"\(\d+\)\s+(?:In\s+)?(?:the\s+)?(?!(?:section|clause|sub-section)\b)([A-Z][A-Za-z0-9\s,\-()']*?\b(?:Act|Code)(?:\s*,\s*\d{4})?)"
        r"\s*(?:\(\d+\s+of\s+\d{4}\))?\s*(?:,|shall\s+be\s+amended)[^—]*—(.+?)(?=\(\d+\)\s+[A-Z]|$)",
    )
    for block_m in in_act_re.finditer(clean_text):
        target_act = re.sub(r"\s+", " ", block_m.group(1)).strip(" ,.")
        if "this act" in target_act.lower() or own_act_short in target_act.lower():
            continue
        external_spans.append((block_m.start(), block_m.end()))
        for sec_m in CROSS_REF_BLOCK_RE.finditer(block_m.group(2)):
            for token in SEC_NUM_TOKEN_RE.findall(sec_m.group(1)):
                key = (target_act, token)
                if key not in seen_ext:
                    seen_ext.add(key)
                    external_refs.append({"act": target_act, "section": token})

    for m in EXTERNAL_REF_RE.finditer(clean_text):
        if any(s <= m.start() < e for s, e in external_spans):
            continue
        target_act = re.sub(r"\s+", " ", m.group(2)).strip(" ,.")
        # "this Act" or the current Act itself is an internal reference
        if "this act" in target_act.lower() or own_act_short in target_act.lower():
            continue
        external_spans.append((m.start(), m.end()))
        for token in SEC_NUM_TOKEN_RE.findall(m.group(1)):
            key = (target_act, token)
            if key not in seen_ext:
                seen_ext.add(key)
                external_refs.append({"act": target_act, "section": token})

    # For cross_references, ignore spans already classified as external references
    cross_refs: set[str] = set()
    for m in CROSS_REF_BLOCK_RE.finditer(clean_text):
        if any(s <= m.start() < e for s, e in external_spans):
            continue
        after = clean_text[m.end() : m.end() + 60]
        if re.match(r"^\s+of\s+(?:the\s+)?(?!this\s+Act\b)[A-Z]", after):
            continue
        for token in SEC_NUM_TOKEN_RE.findall(m.group(1)):
            if token != own_section:
                cross_refs.add(token)

    return sorted(cross_refs, key=_section_sort_key), external_refs


def _split_title_and_body(first_line_rest: str) -> str:
    """Extract the raw title portion from the first line of a section."""
    m = TITLE_SPLIT_RE.search(first_line_rest)
    if m:
        return first_line_rest[: m.start()].strip()
    return first_line_rest.strip()


def parse_act(
    pdf_path: Path,
    act_name: str,
    body_start_markers: tuple[str, ...],
    body_end_markers: tuple[str, ...],
) -> list[dict[str, Any]]:
    """Parse a single Act PDF into a list of section and schedule dictionaries."""
    lines = _extract_body_lines(pdf_path, body_start_markers, body_end_markers)

    chunks: list[dict[str, Any]] = []
    current_chapter = "PRELIMINARY"
    current_item: dict[str, Any] | None = None
    body_lines: list[str] = []
    in_schedules = False

    def flush_item() -> None:
        nonlocal current_item, body_lines
        if current_item is None:
            return

        is_schedule = current_item.pop("_is_schedule")
        raw_text = "\n".join(body_lines).strip()
        status, status_note = _detect_status(
            current_item["section_title"], raw_text, is_schedule=is_schedule
        )

        # Judicial status override for IT Act Section 66A only
        judicial_note: str | None = None
        if (
            act_name == "Information Technology Act, 2000"
            and current_item["section_number"] == "66A"
        ):
            status = "struck-down"
            judicial_note = (
                "Struck down in its entirety by the Supreme Court in "
                "Shreya Singhal v. Union of India (2015)"
            )

        kept_lines, footnotes = _extract_footnotes(body_lines, status)
        cleaned_text = _clean_text("\n".join(kept_lines))
        cleaned_title = _clean_title(current_item["section_title"], status)

        # For Schedules without an explicit title yet, use a clean default
        if is_schedule and not cleaned_title:
            cleaned_title = current_item["section_number"]

        cross_refs, external_refs = _extract_references(
            cleaned_text, current_item["section_number"], act_name
        )

        current_item["section_title"] = cleaned_title
        current_item["text_raw"] = raw_text
        current_item["text"] = cleaned_text
        current_item["status"] = status
        current_item["status_note"] = status_note
        current_item["judicial_note"] = judicial_note
        current_item["footnotes"] = footnotes
        current_item["cross_references"] = cross_refs
        current_item["external_references"] = external_refs
        chunks.append(current_item)

        current_item = None
        body_lines = []

    i = 0
    while i < len(lines):
        line = lines[i]

        # Skip Act header preamble lines before Section 1
        if current_item is None and not in_schedules and (
            act_name.upper() in line.upper()
            or line.startswith("ACT NO.")
            or line.startswith("BE it enacted")
            or line.startswith("An Act to")
        ):
            i += 1
            continue

        # Check for Schedule start (must come before section check)
        sched_match = SCHEDULE_RE.match(line)
        if sched_match:
            flush_item()
            in_schedules = True
            ordinal = sched_match.group(1)
            sched_name = f"{ordinal.capitalize()} Schedule" if ordinal else "Schedule"

            # Look ahead for subtitle if not omitted
            raw_title = sched_match.group(2).strip()
            if not raw_title and i + 1 < len(lines):
                # Skip "[See section ...]" line when picking schedule title
                look = i + 1
                if lines[look].startswith("[See ") and look + 1 < len(lines):
                    look += 1
                if not SCHEDULE_RE.match(lines[look]) and not re.match(r"^(?:Sl\.|1\.)", lines[look]):
                    raw_title = lines[look].strip()
            if not raw_title:
                raw_title = sched_name

            current_item = {
                "act_name": act_name,
                "chapter": "SCHEDULES",
                "section_number": sched_name,
                "section_title": raw_title,
                "_is_schedule": True,
            }
            body_lines = [line]
            i += 1
            continue

        # Inside Schedules, all lines belong to the current Schedule until the next Schedule
        if in_schedules:
            if current_item is not None:
                body_lines.append(line)
            i += 1
            continue

        # Check for Chapter heading
        chap_match = CHAPTER_RE.match(line)
        if chap_match and len(line) < 40:
            chap_num = chap_match.group(1)
            if chap_num == "1":
                chap_num = "I"
            chap_title = ""
            if i + 1 < len(lines) and not SECTION_START_RE.match(lines[i + 1]):
                chap_title = lines[i + 1].replace("[", "").replace("]", "").strip()
                i += 1
            current_chapter = f"CHAPTER {chap_num}: {chap_title}".strip(": ")
            i += 1
            continue

        # Check for Section start
        sec_match = SECTION_START_RE.match(line)
        if sec_match:
            flush_item()
            sec_num = sec_match.group(1)
            rest = sec_match.group(2)
            raw_title = _split_title_and_body(rest)
            current_item = {
                "act_name": act_name,
                "chapter": current_chapter,
                "section_number": sec_num,
                "section_title": raw_title,
                "_is_schedule": False,
            }
            body_lines = [line]
            i += 1
            continue

        if current_item is not None:
            body_lines.append(line)

        i += 1

    flush_item()
    return chunks


def verify_sections(sections: list[dict[str, Any]]) -> None:
    """Run extended Day 1 verification checks and print summary statistics."""
    by_act: dict[str, list[dict[str, Any]]] = {}
    for sec in sections:
        by_act.setdefault(sec["act_name"], []).append(sec)

    print("=== 1. SECTION COUNTS PER ACT (BY STATUS) ===")
    for act, secs in by_act.items():
        counts = {"in-force": 0, "omitted": 0, "struck-down": 0, "schedule": 0}
        for s in secs:
            counts[s["status"]] = counts.get(s["status"], 0) + 1
        print(f"  {act}: {len(secs)} total -> {counts}")
    print(f"  GRAND TOTAL: {len(sections)} chunks\n")

    print("=== 2. OMITTED & STRUCK-DOWN SECTIONS (IT ACT) ===")
    it_secs = by_act.get("Information Technology Act, 2000", [])
    omitted_it = [s["section_number"] for s in it_secs if s["status"] == "omitted"]
    struck_it = [s["section_number"] for s in it_secs if s["status"] == "struck-down"]
    print(f"  Omitted ({len(omitted_it)}): {omitted_it}")
    print(f"  Struck-down ({len(struck_it)}): {struck_it}\n")

    print("=== 3. SPECIFIC CHUNK INSPECTIONS ===")
    def find_chunk(act_prefix: str, sec_num: str) -> dict[str, Any] | None:
        for s in sections:
            if s["act_name"].startswith(act_prefix) and s["section_number"] == sec_num:
                return s
        return None

    for label, chunk, limit in [
        ("IT Act Sec 66A (FULL)", find_chunk("Information Technology", "66A"), None),
        ("IT Act Sec 2 (FIRST 600 CHARS)", find_chunk("Information Technology", "2"), 600),
        ("DPDP Act Sec 33 (FULL)", find_chunk("Digital Personal Data", "33"), None),
        ("DPDP Act Schedule (FULL)", find_chunk("Digital Personal Data", "Schedule"), None),
    ]:
        print(f"\n--- {label} ---")
        if chunk is None:
            print("  [NOT FOUND]")
            continue
        display = dict(chunk)
        if limit is not None:
            display["text"] = display["text"][:limit] + "..."
            display["text_raw"] = f"<{len(display['text_raw'])} chars>"
        print(json.dumps(display, indent=2, ensure_ascii=False))

    print("\n=== 4. TOP 5 LONGEST CHUNKS PER ACT ===")
    for act, secs in by_act.items():
        print(f"  {act}:")
        top5 = sorted(secs, key=lambda s: len(s["text"]), reverse=True)[:5]
        for s in top5:
            print(f"    Sec {s['section_number']} ({s['section_title'][:45]}): {len(s['text'])} chars")

    print("\n=== 5. FOOTNOTE LEAKAGE CHECK ('Ins. by' / 'Subs. by' IN text) ===")
    leaked = [
        (s["act_name"], s["section_number"])
        for s in sections
        if "Ins. by" in s["text"] or "Subs. by" in s["text"]
    ]
    print(f"  Chunks with 'Ins. by' or 'Subs. by' in text: {len(leaked)}")
    if leaked:
        print(f"    {leaked}")

    print("\n=== 6. DUPLICATE CHECK (act_name, section_number) ===")
    seen: set[tuple[str, str]] = set()
    dups: list[tuple[str, str]] = []
    for s in sections:
        key = (s["act_name"], s["section_number"])
        if key in seen:
            dups.append(key)
        seen.add(key)
    print(f"  Duplicates found: {len(dups)} {dups if dups else ''}")

    print("\n=== 7. EMPTY / MISSING / SUSPICIOUSLY SHORT SECTIONS (< 60 chars) ===")
    issues = 0
    for s in sections:
        if not s["section_number"] or not s["text"].strip():
            print(f"  [ERROR] Empty/missing: {s['act_name']} Sec {s['section_number']!r}")
            issues += 1
        elif len(s["text"]) < 60:
            print(
                f"  [SHORT] {s['act_name']} Sec {s['section_number']} "
                f"({len(s['text'])} chars, status={s['status']}): {s['text']!r}"
            )
            issues += 1
    if issues == 0:
        print("  None found.")

    print("\n=== 8. SEQUENCE GAP CHECK ===")
    for act, secs in by_act.items():
        num_secs = [s for s in secs if re.match(r"^\d+[A-Z]*$", s["section_number"])]
        base_nums = sorted(
            {int(re.match(r"^(\d+)", s["section_number"]).group(1)) for s in num_secs}
        )
        expected = set(range(1, max(base_nums) + 1))
        missing = sorted(expected - set(base_nums))
        sub_secs = [
            s["section_number"] for s in num_secs if re.search(r"[A-Z]$", s["section_number"])
        ]
        sched_secs = [s["section_number"] for s in secs if s["chapter"] == "SCHEDULES"]
        print(f"  {act}: range 1..{max(base_nums)}, missing base numbers={missing}")
        if sub_secs:
            print(f"    sub-lettered sections ({len(sub_secs)}): {', '.join(sub_secs)}")
        if sched_secs:
            print(f"    schedules ({len(sched_secs)}): {', '.join(sched_secs)}")


def main() -> None:
    it_sections = parse_act(
        pdf_path=CORPUS_DIR / "IT ACT 21.pdf",
        act_name="Information Technology Act, 2000",
        body_start_markers=("An Act to provide legal recognition",),
        body_end_markers=("STATEMENT OF OBJECTS AND REASONS",),
    )
    dpdp_sections = parse_act(
        pdf_path=CORPUS_DIR / "DPDP ACT 22.pdf",
        act_name="Digital Personal Data Protection Act, 2023",
        body_start_markers=("BE it enacted by Parliament",),
        body_end_markers=("STATEMENT OF OBJECTS AND REASONS",),
    )

    all_sections = it_sections + dpdp_sections
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(all_sections, f, indent=2, ensure_ascii=False)

    print(f"Saved {len(all_sections)} chunks to {OUTPUT_PATH}\n")
    verify_sections(all_sections)


if __name__ == "__main__":
    main()
