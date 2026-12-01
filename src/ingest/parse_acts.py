"""Ingest IT Act 2000 and DPDP Act 2023 PDFs into section-level chunks.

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
# Requires a letter or "[" after the dot so stray footnote numbers like "1." are ignored.
SECTION_START_RE = re.compile(r"^\[?(\d+[A-Z]*)\.\s*([A-Za-z\[].+)$")

# Matches chapter headings, e.g. "CHAPTER 1", "CHAPTERVII", "[CHAPTER XII", "CHAPTER XIIA"
CHAPTER_RE = re.compile(r"^\[?CHAPTER\s*([IVXLC\d]+[A-Z]?)\b(.*)$", re.IGNORECASE)

# Matches dash separators between section title and body text
TITLE_SPLIT_RE = re.compile(r"\.\s*(?:––|—|–|--|-)\s*")

# Matches section cross-references in legal prose, e.g.:
#   "section 43A", "sections 6, 7 and 8", "section 193 and 228"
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
    """Extract clean body lines from a Bare Act PDF, skipping TOC, headers, footers,
    watermarks, page numbers, and bottom-of-page amendment footnotes.
    """
    lines: list[str] = []
    in_body = False

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            raw_text = page.extract_text() or ""

            # Detect when the actual Act body begins (after cover + Arrangement of Sections)
            if not in_body:
                if any(marker in raw_text for marker in body_start_markers):
                    in_body = True
                else:
                    continue

            # Remove "India Code" watermark (Helvetica), page numbers (Calibri),
            # and footnote superscripts (<= 7.5 pt) while keeping small-caps (>= 8 pt).
            clean_page = page.filter(
                lambda obj: obj.get("object_type") != "char"
                or (
                    obj.get("size", 0) >= 7.8
                    and "Helvetica" not in obj.get("fontname", "")
                    and "Calibri" not in obj.get("fontname", "")
                )
            )

            # Group characters into lines with their median font size so we can
            # drop bottom-of-page footnote blocks (<= 9.0 pt) without losing
            # small-caps chapter subtitles in the body.
            words = clean_page.extract_words(extra_attrs=["size"])
            if not words:
                continue

            # Cluster words into visual lines by vertical position (top within 3.5 pt)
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
                    # Join without space if characters touch (e.g. small-caps initials)
                    gap = curr["x0"] - prev["x1"]
                    parts.append(("" if gap < 1.5 else " ") + curr["text"])
                return "".join(parts).strip()

            # Determine where the footnote block (if any) starts at the bottom of the page.
            # Footnotes are <= 9.2 pt and appear in the lower portion of the page (top > 450)
            # starting with a footnote number like "1." or "*".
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

            for idx, vline in enumerate(visual_lines[:footnote_start_idx]):
                text_line = join_line(vline)
                if not text_line:
                    continue
                # Stop if we reach the Schedules / Appendix at the end of the Act
                if any(marker in text_line for marker in body_end_markers):
                    return lines
                # Skip standalone page numbers or horizontal rules
                if re.fullmatch(r"\d{1,3}", text_line) or re.fullmatch(r"[_\-–—\s]+", text_line):
                    continue
                lines.append(text_line)

    return lines


def _detect_status(title: str, text: str) -> str:
    """Detect whether a section is in-force, omitted, or repealed."""
    # Check title and full text for whole-section omission/repeal markers
    head = f"{title} {text[:250]}".lower()
    if re.search(r"\bomitted\s+by\b|\[\s*omitted\b", head):
        return "omitted"
    if re.search(r"\brepealed\s+by\b|\[\s*repealed\b", head):
        return "repealed"
    return "in-force"


def _extract_cross_references(text: str, own_section: str) -> list[str]:
    """Extract unique sorted section numbers referenced in the section text."""
    refs: set[str] = set()
    for match in CROSS_REF_BLOCK_RE.finditer(text):
        for token in SEC_NUM_TOKEN_RE.findall(match.group(1)):
            if token != own_section:
                refs.add(token)
    return sorted(refs, key=_section_sort_key)


def _section_sort_key(sec_num: str) -> tuple[int, str]:
    m = re.match(r"^(\d+)([A-Z]*)$", sec_num)
    if not m:
        return (0, sec_num)
    return (int(m.group(1)), m.group(2))


def _split_title_and_body(first_line_rest: str) -> tuple[str, str]:
    """Split 'Short title.–(1) This Act...' into (title, body_start)."""
    m = TITLE_SPLIT_RE.search(first_line_rest)
    if m:
        title = first_line_rest[: m.start()].strip().lstrip("[").rstrip("]")
        body = first_line_rest[m.end() :].strip()
        return title, body
    # Omitted/repealed sections sometimes have no dash separator, e.g.
    # "[Controller to act as repository.] Omitted by ..."
    return first_line_rest.strip(), first_line_rest.strip()


def parse_act(
    pdf_path: Path,
    act_name: str,
    body_start_markers: tuple[str, ...],
    body_end_markers: tuple[str, ...],
) -> list[dict[str, Any]]:
    """Parse a single Act PDF into a list of section dictionaries."""
    lines = _extract_body_lines(pdf_path, body_start_markers, body_end_markers)

    sections: list[dict[str, Any]] = []
    current_chapter = "PRELIMINARY"
    current_sec: dict[str, Any] | None = None
    body_lines: list[str] = []

    def flush_section() -> None:
        nonlocal current_sec, body_lines
        if current_sec is None:
            return
        full_text = "\n".join(body_lines).strip()
        # Clean stray footnote-ref brackets around leading numbers if any
        status = _detect_status(current_sec["section_title"], full_text)
        cross_refs = _extract_cross_references(full_text, current_sec["section_number"])
        current_sec["text"] = full_text
        current_sec["status"] = status
        current_sec["cross_references"] = cross_refs
        sections.append(current_sec)
        current_sec = None
        body_lines = []

    i = 0
    while i < len(lines):
        line = lines[i]

        # Skip Act header preamble lines before Section 1
        if current_sec is None and (
            act_name.upper() in line.upper()
            or line.startswith("ACT NO.")
            or line.startswith("BE it enacted")
            or line.startswith("An Act to")
        ):
            i += 1
            continue

        # Check for Chapter heading
        chap_match = CHAPTER_RE.match(line)
        if chap_match and len(line) < 40:
            chap_num = chap_match.group(1)
            # Normalize "CHAPTER 1" -> "CHAPTER I"
            if chap_num == "1":
                chap_num = "I"
            chap_title = ""
            if i + 1 < len(lines) and not SECTION_START_RE.match(lines[i + 1]):
                chap_title = lines[i + 1].strip()
                i += 1
            current_chapter = f"CHAPTER {chap_num}: {chap_title}".strip(": ")
            i += 1
            continue

        # Check for Section start
        sec_match = SECTION_START_RE.match(line)
        if sec_match:
            flush_section()
            sec_num = sec_match.group(1)
            rest = sec_match.group(2)
            title, first_body = _split_title_and_body(rest)
            current_sec = {
                "act_name": act_name,
                "chapter": current_chapter,
                "section_number": sec_num,
                "section_title": title,
                "text": "",
                "status": "in-force",
                "cross_references": [],
            }
            body_lines = [line]
            i += 1
            continue

        if current_sec is not None:
            body_lines.append(line)

        i += 1

    flush_section()
    return sections


def verify_sections(sections: list[dict[str, Any]]) -> None:
    """Run Day 1 verification checks and print summary statistics."""
    by_act: dict[str, list[dict[str, Any]]] = {}
    for sec in sections:
        by_act.setdefault(sec["act_name"], []).append(sec)

    print("=== 1. SECTION COUNTS PER ACT ===")
    for act, secs in by_act.items():
        status_counts: dict[str, int] = {}
        for s in secs:
            status_counts[s["status"]] = status_counts.get(s["status"], 0) + 1
        print(f"  {act}: {len(secs)} sections {status_counts}")
    print(f"  TOTAL: {len(sections)} sections\n")

    print("=== 2. SAMPLE CHUNKS (3 PER ACT) ===")
    for act, secs in by_act.items():
        print(f"\n--- {act} ---")
        samples = [secs[0], secs[len(secs) // 2]]
        # Ensure at least one sub-lettered section (e.g. 43A, 66A) is included if present
        sub_lettered = [s for s in secs if re.search(r"[A-Z]$", s["section_number"])]
        preferred = [s for s in sub_lettered if s["section_number"] in ("43A", "66A")]
        if preferred:
            samples.append(preferred[0])
        elif sub_lettered:
            samples.append(sub_lettered[0])
        else:
            samples.append(secs[-1])

        for s in samples:
            preview = s["text"][:220].replace("\n", " ")
            print(
                f"  Sec {s['section_number']} | {s['chapter']} | "
                f"title={s['section_title']!r} | status={s['status']} | "
                f"refs={s['cross_references']}\n"
                f"    text={preview!r}..."
            )

    print("\n=== 3. EMPTY / MISSING / SUSPICIOUSLY SHORT SECTIONS (< 60 chars) ===")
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

    print("\n=== 4. SEQUENCE GAP CHECK ===")
    for act, secs in by_act.items():
        base_nums = sorted(
            {int(re.match(r"^(\d+)", s["section_number"]).group(1)) for s in secs}
        )
        expected = set(range(1, max(base_nums) + 1))
        missing = sorted(expected - set(base_nums))
        sub_secs = [s["section_number"] for s in secs if re.search(r"[A-Z]$", s["section_number"])]
        print(f"  {act}: range 1..{max(base_nums)}, missing base numbers={missing}")
        if sub_secs:
            print(f"    sub-lettered sections ({len(sub_secs)}): {', '.join(sub_secs)}")


def main() -> None:
    it_sections = parse_act(
        pdf_path=CORPUS_DIR / "IT ACT 21.pdf",
        act_name="Information Technology Act, 2000",
        body_start_markers=("An Act to provide legal recognition",),
        body_end_markers=("THE FIRST SCHEDULE",),
    )
    dpdp_sections = parse_act(
        pdf_path=CORPUS_DIR / "DPDP ACT 22.pdf",
        act_name="Digital Personal Data Protection Act, 2023",
        body_start_markers=("BE it enacted by Parliament",),
        body_end_markers=("THE SCHEDULE",),
    )

    all_sections = it_sections + dpdp_sections
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(all_sections, f, indent=2, ensure_ascii=False)

    print(f"Saved {len(all_sections)} sections to {OUTPUT_PATH}\n")
    verify_sections(all_sections)


if __name__ == "__main__":
    main()
