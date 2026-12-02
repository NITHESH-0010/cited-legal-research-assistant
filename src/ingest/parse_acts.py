"""Ingest IT Act 2000 and DPDP Act 2023 PDFs into section-level and schedule chunks.

Run from the repository root:
    python -m src.ingest.parse_acts
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

import pdfplumber

CORPUS_DIR = Path("corpus")
OUTPUT_PATH = Path("data/processed/sections.json")

SECTION_START_RE = re.compile(r"^\[?(\d+[A-Z]*)\.\s*([A-Za-z\[].+)$")
CHAPTER_RE = re.compile(r"^\[?CHAPTER\s*([IVXLC\d]+[A-Z]?)\b(.*)$", re.IGNORECASE)
SCHEDULE_RE = re.compile(
    r"^\[?THE\s+(?:(FIRST|SECOND|THIRD|FOURTH)\s+)?SCHEDULE(?:\.\])?(.*)$",
    re.IGNORECASE,
)
TITLE_SPLIT_RE = re.compile(r"\.\s*(?:––|—|–|--|-)\s*")
OMISSION_NOTE_RE = re.compile(r"((?:Omitted|Repealed)\s+by\s+.+)$", re.IGNORECASE | re.DOTALL)

FOOTNOTE_LINE_RE = re.compile(
    r"^(?:\d+\.|\*)?\s*(?:Ins\.|Subs\.|Omitted|Added|Inserted|Substituted|The words?|Clause)\b"
    r".*?\b(?:by\s+Act|by\s+s\.|ibid\.|w\.e\.f\.).*$",
    re.IGNORECASE,
)
FOOTNOTE_PATTERN_RE = re.compile(r"Ins\.\s*by|Subs\.\s*by|Omitted\s*by|w\.e\.f\.")

EXTERNAL_REF_RE = re.compile(
    r"\bsections?\s+(\d+[A-Z]?(?:\s*(?:,|and|or)\s*\d+[A-Z]?)*)"
    r"\s+of\s+(?:the\s+)?([A-Z][A-Za-z0-9\s,\-()']*?\b(?:Act|Code)(?:\s*,\s*\d{4})?)",
)
CROSS_REF_BLOCK_RE = re.compile(
    r"\bsections?\s+(\d+[A-Z]?(?:\s*(?:,|and|or)\s*\d+[A-Z]?)*)",
    re.IGNORECASE,
)
SEC_NUM_TOKEN_RE = re.compile(r"\b\d+[A-Z]?\b")


def _cluster_visual_lines(words: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    visual_lines: list[list[dict[str, Any]]] = []
    for w in sorted(words, key=lambda x: (round(x["top"] / 3) * 3, x["x0"])):
        if not visual_lines or abs(w["top"] - visual_lines[-1][0]["top"]) > 3.5:
            visual_lines.append([w])
        else:
            visual_lines[-1].append(w)
    return visual_lines


def _join_line(vline: list[dict[str, Any]]) -> str:
    ordered = sorted(vline, key=lambda x: x["x0"])
    parts = [ordered[0]["text"]]
    for prev, curr in zip(ordered, ordered[1:]):
        gap = curr["x0"] - prev["x1"]
        parts.append(("" if gap < 1.5 else " ") + curr["text"])
    return "".join(parts).strip()


def _group_footnote_entries(lines: list[str]) -> list[str]:
    """Group wrapped bottom-of-page footnote lines into one string per footnote."""
    entries: list[str] = []
    for line in lines:
        if re.match(r"^(?:\d+\.|\*)\s+", line):
            entries.append(line)
        elif entries:
            entries[-1] = f"{entries[-1]} {line}"
        else:
            entries.append(line)
    return [re.sub(r"\s+", " ", e).strip() for e in entries]


def _extract_pages_data(
    pdf_path: Path,
    body_start_markers: tuple[str, ...],
    body_end_markers: tuple[str, ...],
) -> list[dict[str, Any]]:
    """Extract cleaned body lines, footnote entries, and word positions per page."""
    pages_data: list[dict[str, Any]] = []
    in_body = False

    with pdfplumber.open(pdf_path) as pdf:
        for page_idx, page in enumerate(pdf.pages):
            raw_text = page.extract_text() or ""
            if not in_body:
                if any(marker in raw_text for marker in body_start_markers):
                    in_body = True
                else:
                    continue

            clean_page = page.filter(
                lambda obj: obj.get("object_type") != "char"
                or (
                    not (obj.get("size", 0) < 7.8 and obj.get("text", "").isdigit())
                    and "Helvetica" not in obj.get("fontname", "")
                    and "Calibri" not in obj.get("fontname", "")
                )
            )
            words = clean_page.extract_words(extra_attrs=["size"])
            if not words:
                continue

            visual_lines = _cluster_visual_lines(words)

            footnote_start_idx = len(visual_lines)
            for idx, vline in enumerate(visual_lines):
                avg_size = sum(w["size"] for w in vline) / len(vline)
                text_line = _join_line(vline)
                if (
                    vline[0]["top"] > 450
                    and avg_size <= 9.2
                    and re.match(r"^(?:\d+\.|\*)\s+", text_line)
                ):
                    footnote_start_idx = idx
                    break

            body_lines: list[str] = []
            body_vlines: list[list[dict[str, Any]]] = []
            reached_end = False
            for vline in visual_lines[:footnote_start_idx]:
                text_line = _join_line(vline)
                if not text_line:
                    continue
                if any(marker in text_line for marker in body_end_markers):
                    reached_end = True
                    break
                if re.fullmatch(r"\d{1,3}", text_line) or re.fullmatch(r"[_\-–—\s]+", text_line):
                    continue
                body_lines.append(text_line)
                body_vlines.append(vline)

            raw_fn_lines: list[str] = []
            if not reached_end:
                for vline in visual_lines[footnote_start_idx:]:
                    text_line = _join_line(vline)
                    if not text_line or re.fullmatch(r"\d{1,3}", text_line):
                        continue
                    raw_fn_lines.append(text_line)

            pages_data.append(
                {
                    "page_num": page_idx + 1,
                    "raw_text": raw_text,
                    "body_lines": body_lines,
                    "body_vlines": body_vlines,
                    "footnotes": _group_footnote_entries(raw_fn_lines),
                }
            )
            if reached_end:
                break

    return pages_data


def _section_sort_key(sec_num: str) -> tuple[int, str]:
    m = re.match(r"^(\d+)([A-Z]*)$", sec_num)
    if not m:
        return (9999, sec_num)
    return (int(m.group(1)), m.group(2))


def _detect_status(title: str, raw_text: str, is_schedule: bool = False) -> tuple[str, str | None]:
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
    txt = raw
    txt = re.sub(r"(\d)-\s+(\d)", r"\1-\2", txt)
    txt = re.sub(r"([A-Za-z])-\s*\n\s*([A-Za-z])", r"\1-\2", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    txt = re.sub(r"^\[(\d+[A-Z]*\.)", r"\1", txt)
    txt = re.sub(r"^(\d+[A-Z]*\.\s*)\[([^\]]+)\]", r"\1\2", txt)
    txt = txt.replace("––", "—").replace("–", "—")
    txt = re.sub(r"\.\s*—\s*", ".—", txt, count=1)
    return txt.strip()


def _clean_title(title: str, status: str) -> str:
    t = title.strip()
    t = re.sub(r"\s*(?:Omitted|Repealed)\s+by\s+.+$", "", t, flags=re.IGNORECASE).strip()
    t = t.replace("[", "").replace("]", "").strip()
    t = re.sub(r"[.\-–—\s]+$", "", t).strip()
    if not t and status in ("omitted", "repealed"):
        return status.capitalize()
    return t


def _extract_inline_footnotes(lines: list[str], status: str) -> tuple[list[str], list[str]]:
    if status in ("omitted", "repealed"):
        return lines, []
    kept: list[str] = []
    footnotes: list[str] = []
    for line in lines:
        if FOOTNOTE_LINE_RE.match(line):
            footnotes.append(_clean_text(line))
        else:
            kept.append(line)
    return kept, footnotes


def _normalize_act_name(name: str) -> str:
    """Clean and strip leading 'The ' from external Act names for consistency."""
    cleaned = re.sub(r"\s+", " ", name).strip(" ,.")
    return re.sub(r"^The\s+", "", cleaned, flags=re.IGNORECASE)


def _extract_references(
    clean_text: str,
    own_section: str,
    own_act_name: str,
) -> tuple[list[str], list[dict[str, str]]]:
    external_refs: list[dict[str, str]] = []
    seen_ext: set[tuple[str, str]] = set()
    external_spans: list[tuple[int, int]] = []
    own_act_short = own_act_name.split(",")[0].lower()

    # Handle "(2) The <Other Act> (..) shall be amended ... section X ..." blocks
    in_act_re = re.compile(
        r"\(\d+\)\s+(?:In\s+the\s+|The\s+)(?!(?:section|clause|sub-section)\b)"
        r"([A-Z][A-Za-z0-9 ,\-']{2,60}?\b(?:Act|Code)(?:\s*,\s*\d{4})?)"
        r"\s*(?:\(\d+\s+of\s+\d{4}\))?\s*(?:,|shall\s+be\s+amended)[^—]{0,40}—(.+?)(?=\(\d+\)\s+[A-Z]|$)",
    )
    for block_m in in_act_re.finditer(clean_text):
        target_act = _normalize_act_name(block_m.group(1))
        if "this act" in target_act.lower() or own_act_short in target_act.lower():
            continue
        external_spans.append((block_m.start(), block_m.end()))
        for sec_m in CROSS_REF_BLOCK_RE.finditer(block_m.group(2)):
            for token in SEC_NUM_TOKEN_RE.findall(sec_m.group(1)):
                sub_m = re.match(
                    r"^\s*,\s*in\s+sub-section\s+\((\d+)\)\s*,\s*(?:for\s+)?clause\s+\(([a-z0-9]+)\)",
                    block_m.group(2)[sec_m.end() :],
                    re.IGNORECASE,
                )
                sec_ref = f"{token}({sub_m.group(1)})({sub_m.group(2)})" if sub_m else token
                key = (target_act, sec_ref)
                if key not in seen_ext:
                    seen_ext.add(key)
                    external_refs.append({"act": target_act, "section": sec_ref})

    for m in EXTERNAL_REF_RE.finditer(clean_text):
        if any(s <= m.start() < e for s, e in external_spans):
            continue
        target_act = _normalize_act_name(m.group(2))
        if "this act" in target_act.lower() or own_act_short in target_act.lower():
            continue
        external_spans.append((m.start(), m.end()))
        sub_m = re.match(
            r"^\s*(?:\(\d+\s+of\s+\d{4}\))?\s*,\s*in\s+sub-section\s+\((\d+)\)\s*,\s*(?:for\s+)?clause\s+\(([a-z0-9]+)\)",
            clean_text[m.end() :],
            re.IGNORECASE,
        )
        for token in SEC_NUM_TOKEN_RE.findall(m.group(1)):
            sec_ref = f"{token}({sub_m.group(1)})({sub_m.group(2)})" if sub_m else token
            key = (target_act, sec_ref)
            if key not in seen_ext:
                seen_ext.add(key)
                external_refs.append({"act": target_act, "section": sec_ref})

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
    m = TITLE_SPLIT_RE.search(first_line_rest)
    if m:
        return first_line_rest[: m.start()].strip()
    return first_line_rest.strip()


def _parse_schedule_table_rows(
    vlines: list[list[dict[str, Any]]],
    act_name: str,
    sched_name: str,
) -> tuple[list[dict[str, str]] | None, str | None]:
    """Parse Schedule tables row-by-row using word x0 column clustering."""
    if act_name.startswith("Digital Personal Data") and sched_name == "Schedule":
        col_bounds = [("sl_no", 0, 115), ("breach", 115, 372), ("penalty", 372, 9999)]
    elif act_name.startswith("Information Technology") and sched_name == "First Schedule":
        col_bounds = [("sl_no", 0, 110), ("description", 110, 9999)]
    elif act_name.startswith("Information Technology") and sched_name == "Second Schedule":
        col_bounds = [("sl_no", 0, 125), ("description", 125, 358), ("procedure", 358, 9999)]
    else:
        return None, None

    rows: list[dict[str, str]] = []
    header_lines: list[str] = []
    in_rows = False
    current_row: dict[str, list[str]] | None = None

    for vline in vlines:
        line_text = _join_line(vline)
        if not in_rows:
            header_lines.append(line_text)
            # Table rows start after the "(1) (2)" column-number line or "Sl. No." header
            if re.match(r"^\[?1\.\s", line_text):
                in_rows = True
                header_lines.pop()
            else:
                continue

        # Assign each word on this visual line to its column by x0
        cols_on_line: dict[str, list[str]] = {name: [] for name, _, _ in col_bounds}
        for w in sorted(vline, key=lambda x: x["x0"]):
            for name, lo, hi in col_bounds:
                if lo <= w["x0"] < hi:
                    cols_on_line[name].append(w["text"])
                    break

        sl_text = " ".join(cols_on_line["sl_no"]).strip().lstrip("[")
        if re.match(r"^\d+\.$", sl_text):
            if current_row is not None:
                rows.append({k: _clean_text(" ".join(v)) for k, v in current_row.items()})
            current_row = {name: [] for name, _, _ in col_bounds}
            current_row["sl_no"].append(sl_text.rstrip("."))
            for name, _, _ in col_bounds[1:]:
                current_row[name].extend(cols_on_line[name])
        elif current_row is not None:
            for name, _, _ in col_bounds:
                current_row[name].extend(cols_on_line[name])

    if current_row is not None:
        rows.append({k: _clean_text(" ".join(v)) for k, v in current_row.items()})

    if not rows:
        return None, None

    # Clean stray leading/trailing amendment brackets on schedule headers & cells (keep [***])
    def strip_stray_brackets(val: str) -> str:
        if val.strip() == "[***]":
            return "[***]"
        val = re.sub(r"^\[+(?!\*\*\*\])", "", val.strip())
        val = re.sub(r"(?<!\[\*\*\*)\]+$", "", val.strip())
        return val.strip()

    cleaned_rows: list[dict[str, Any]] = []
    for r in rows:
        cr: dict[str, Any] = {k: strip_stray_brackets(v) for k, v in r.items()}
        if any("[***]" in str(v) for v in cr.values()):
            cr["omitted"] = True
        cleaned_rows.append(cr)

    header_str = strip_stray_brackets(_clean_text(" ".join(header_lines)))
    if len(col_bounds) == 3 and "breach" in col_bounds[1][0]:
        body = "\n".join(
            f"Item {r['sl_no']} | Breach: {r['breach']} | Penalty: {r['penalty']}"
            for r in cleaned_rows
        )
    elif len(col_bounds) == 3:
        body = "\n".join(
            f"Item {r['sl_no']} | Description: {r['description']} | Procedure: {r['procedure']}"
            for r in cleaned_rows
        )
    else:
        body = "\n".join(
            f"Item {r['sl_no']} | Description: {r['description']}"
            for r in cleaned_rows
        )

    return cleaned_rows, f"{header_str}\n{body}"


def parse_act(
    pdf_path: Path,
    act_name: str,
    body_start_markers: tuple[str, ...],
    body_end_markers: tuple[str, ...],
) -> list[dict[str, Any]]:
    """Parse a single Act PDF into section and schedule chunks."""
    pages_data = _extract_pages_data(pdf_path, body_start_markers, body_end_markers)

    chunks: list[dict[str, Any]] = []
    current_chapter = "PRELIMINARY"
    current_item: dict[str, Any] | None = None
    body_lines: list[str] = []
    body_vlines: list[list[dict[str, Any]]] = []
    active_pages: list[int] = []
    in_schedules = False

    # Track chunks created per page so bottom-of-page footnotes attach accurately
    chunks_by_page: dict[int, list[dict[str, Any]]] = {}
    footnotes_by_page: dict[int, list[str]] = {
        p["page_num"]: p["footnotes"] for p in pages_data if p["footnotes"]
    }

    def flush_item() -> None:
        nonlocal current_item, body_lines, body_vlines, active_pages
        if current_item is None:
            return

        is_schedule = current_item.pop("_is_schedule")
        raw_text = "\n".join(body_lines).strip()
        status, status_note = _detect_status(
            current_item["section_title"], raw_text, is_schedule=is_schedule
        )

        judicial_note: str | None = None
        annotation_source: str | None = None
        if (
            act_name == "Information Technology Act, 2000"
            and current_item["section_number"] == "66A"
        ):
            status = "omitted"
            judicial_note = (
                "Struck down in its entirety by the Supreme Court in "
                "Shreya Singhal v. Union of India (2015)"
            )
            annotation_source = "external-not-in-corpus"

        kept_lines, inline_footnotes = _extract_inline_footnotes(body_lines, status)
        cleaned_text = _clean_text("\n".join(kept_lines))
        cleaned_title = _clean_title(current_item["section_title"], status)

        rows: list[dict[str, str]] | None = None
        if is_schedule and status == "schedule":
            parsed_rows, rebuilt_text = _parse_schedule_table_rows(
                body_vlines, act_name, current_item["section_number"]
            )
            if parsed_rows and rebuilt_text:
                rows = parsed_rows
                cleaned_text = rebuilt_text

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
        current_item["annotation_source"] = annotation_source
        current_item["footnotes"] = inline_footnotes
        if rows is not None:
            current_item["rows"] = rows
        current_item["cross_references"] = cross_refs
        current_item["external_references"] = external_refs
        chunks.append(current_item)

        for pno in set(active_pages):
            chunks_by_page.setdefault(pno, []).append(current_item)

        current_item = None
        body_lines = []
        body_vlines = []
        active_pages = []

    for pdata in pages_data:
        pno = pdata["page_num"]
        lines = pdata["body_lines"]
        vlines = pdata["body_vlines"]

        i = 0
        while i < len(lines):
            line = lines[i]
            vline = vlines[i]

            if current_item is None and not in_schedules and (
                act_name.upper() in line.upper()
                or line.startswith("ACT NO.")
                or line.startswith("BE it enacted")
                or line.startswith("An Act to")
            ):
                i += 1
                continue

            sched_match = SCHEDULE_RE.match(line)
            if sched_match:
                flush_item()
                in_schedules = True
                ordinal = sched_match.group(1)
                sched_name = f"{ordinal.capitalize()} Schedule" if ordinal else "Schedule"
                raw_title = sched_match.group(2).strip()
                if not raw_title and i + 1 < len(lines):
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
                body_vlines = [vline]
                active_pages = [pno]
                i += 1
                continue

            if in_schedules:
                if current_item is not None:
                    body_lines.append(line)
                    body_vlines.append(vline)
                    active_pages.append(pno)
                i += 1
                continue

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
                body_vlines = [vline]
                active_pages = [pno]
                i += 1
                continue

            if current_item is not None:
                body_lines.append(line)
                body_vlines.append(vline)
                active_pages.append(pno)

            i += 1

    flush_item()

    # Attach each page's bottom footnotes to the matching chunk on that page
    for pno, fn_list in footnotes_by_page.items():
        page_chunks = chunks_by_page.get(pno, [])
        if not page_chunks:
            continue
        for fn in fn_list:
            # Default to the last chunk on the page if no specific match is found
            target = page_chunks[-1]
            # Try matching footnote text against chunk's bracketed edits or title
            m_quoted = re.search(r"“([^”]{3,40})”", fn)
            if m_quoted:
                term = m_quoted.group(1)
                for c in page_chunks:
                    if term in c["text_raw"]:
                        target = c
                        break
            if fn not in target["footnotes"]:
                target["footnotes"].append(fn)

    return chunks


def _tokenize_words(text: str) -> Counter[str]:
    """Normalize punctuation/brackets/hyphen-wraps and return word frequency Counter."""
    t = text.replace("[", " ").replace("]", " ")
    t = re.sub(r"(\d)-\s+(\d)", r"\1-\2", t)
    t = re.sub(r"([A-Za-z])-\s*\n\s*([A-Za-z])", r"\1-\2", t)
    t = t.replace("––", " ").replace("–", " ").replace("—", " ")
    return Counter(re.findall(r"[A-Za-z0-9]+", t.lower()))


def check_word_loss(sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compare words of text_raw vs text for every chunk, returning any with lost words."""
    losses: list[dict[str, Any]] = []
    for s in sections:
        raw_words = _tokenize_words(s["text_raw"])
        clean_words = _tokenize_words(s["text"])
        # Ignore words that were intentionally moved into footnotes from text_raw
        # (page-bottom footnotes were extracted separately and are not in text_raw)
        diff = raw_words - clean_words
        if diff:
            losses.append(
                {
                    "act_name": s["act_name"],
                    "section_number": s["section_number"],
                    "lost_words": dict(diff),
                }
            )
    return losses


def _norm_for_match(text: str) -> str:
    """Normalize brackets, dashes, and whitespace for line reconciliation."""
    t = text.replace("[", "").replace("]", "")
    t = t.replace("––", " ").replace("–", " ").replace("—", " ")
    t = re.sub(r"(\d)-\s+(\d)", r"\1-\2", t)
    return re.sub(r"\s+", " ", t).strip().lower()


def audit_footnotes(sections: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Classify every body/schedule PDF line matching the footnote pattern into:
    in_footnotes, in_omitted_or_schedule_text, or unaccounted.
    """
    results: dict[str, dict[str, Any]] = {}
    for pdf_name, act_name in [
        ("IT ACT 21.pdf", "Information Technology Act, 2000"),
        ("DPDP ACT 22.pdf", "Digital Personal Data Protection Act, 2023"),
    ]:
        act_chunks = [s for s in sections if s["act_name"] == act_name]
        fn_norms = [_norm_for_match(fn) for c in act_chunks for fn in c["footnotes"]]
        omitted_sched_norms = [
            _norm_for_match(c["text"])
            for c in act_chunks
            if c["status"] in ("omitted", "repealed", "schedule")
        ]

        in_body = False
        start_marker = (
            "An Act to provide legal recognition"
            if "IT ACT" in pdf_name
            else "BE it enacted by Parliament"
        )
        in_footnotes_cnt = 0
        in_text_cnt = 0
        unaccounted: list[dict[str, Any]] = []

        with pdfplumber.open(CORPUS_DIR / pdf_name) as pdf:
            for pno, page in enumerate(pdf.pages, 1):
                txt = page.extract_text() or ""
                if not in_body:
                    if start_marker in txt:
                        in_body = True
                    else:
                        continue
                for line in txt.splitlines():
                    if "STATEMENT OF OBJECTS AND REASONS" in line:
                        in_body = False
                        break
                    if not FOOTNOTE_PATTERN_RE.search(line):
                        continue
                    probe = _norm_for_match(line)
                    # Strip leading footnote/section number for wrapped-line substring match
                    probe_core = re.sub(r"^\d+[a-z]*\.\s*", "", probe)[:35]
                    if any(probe_core in fn for fn in fn_norms):
                        in_footnotes_cnt += 1
                    elif any(probe_core in t for t in omitted_sched_norms):
                        in_text_cnt += 1
                    else:
                        unaccounted.append({"page": pno, "line": line})

        results[act_name] = {
            "total_body_lines": in_footnotes_cnt + in_text_cnt + len(unaccounted),
            "in_footnotes": in_footnotes_cnt,
            "in_omitted_or_schedule_text": in_text_cnt,
            "unaccounted": unaccounted,
        }
    return results


def report_footnotes(sections: list[dict[str, Any]]) -> None:
    """Print exact footnote reconciliation table and sample chunks."""
    print("\n=== FOOTNOTE RECONCILIATION ===")
    audit = audit_footnotes(sections)
    for act_name, stats in audit.items():
        print(
            f"  {act_name}:\n"
            f"    Total body+schedule lines matching pattern: {stats['total_body_lines']}\n"
            f"    -> in chunk.footnotes:                    {stats['in_footnotes']}\n"
            f"    -> in chunk.text (omitted/schedule):      {stats['in_omitted_or_schedule_text']}\n"
            f"    -> unaccounted:                           {len(stats['unaccounted'])}"
        )
        for item in stats["unaccounted"]:
            print(f"       [UNACCOUNTED p.{item['page']}] {item['line']!r}")

    print("\n  Sample chunks with non-empty footnotes (3 examples, incl. IT Act 43A):")
    examples: list[dict[str, Any]] = []
    for c in sections:
        if c["act_name"].startswith("Information Technology") and c["section_number"] == "43A" and c["footnotes"]:
            examples.append(c)
            break
    for c in sections:
        if c["footnotes"] and c not in examples:
            examples.append(c)
        if len(examples) >= 3:
            break
    for ex in examples:
        print(f"    {ex['act_name']} Sec {ex['section_number']} ({len(ex['footnotes'])} footnotes): {ex['footnotes'][:3]}")


def verify_sections(sections: list[dict[str, Any]]) -> None:
    """Run extended Day 1 verification checks."""
    by_act: dict[str, list[dict[str, Any]]] = {}
    for sec in sections:
        by_act.setdefault(sec["act_name"], []).append(sec)

    print("=== 1. SECTION COUNTS PER ACT (BY STATUS) ===")
    for act, secs in by_act.items():
        counts = {"in-force": 0, "omitted": 0, "schedule": 0}
        for s in secs:
            counts[s["status"]] = counts.get(s["status"], 0) + 1
        print(f"  {act}: {len(secs)} total -> {counts}")
    print(f"  GRAND TOTAL: {len(sections)} chunks\n")

    def find_chunk(act_prefix: str, sec_num: str) -> dict[str, Any] | None:
        for s in sections:
            if s["act_name"].startswith(act_prefix) and s["section_number"] == sec_num:
                return s
        return None

    print("=== 2. SPECIFIC CHUNK INSPECTIONS ===")
    for label, chunk, limit in [
        ("DPDP Act Schedule (FULL)", find_chunk("Digital Personal Data", "Schedule"), None),
        ("IT Act First Schedule (FIRST 1500 CHARS)", find_chunk("Information Technology", "First Schedule"), 1500),
        ("IT Act Sec 66A (FULL)", find_chunk("Information Technology", "66A"), None),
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

    dpdp_44 = find_chunk("Digital Personal Data", "44")
    if dpdp_44:
        print("\n--- DPDP Sec 44 (FULL TEXT & REFERENCES) ---")
        print("  text:", dpdp_44["text"])
        print("  cross_references:", dpdp_44["cross_references"])
        print("  external_references:", dpdp_44["external_references"])

    print("\n=== 3. WORD-LOSS REPORT (text_raw vs text) ===")
    losses = check_word_loss(sections)
    print(f"  Chunks with lost words: {len(losses)}")
    for item in losses:
        print(f"    {item}")

    report_footnotes(sections)

    print("\n=== 4. DUPLICATE CHECK (act_name, section_number) ===")
    seen: set[tuple[str, str]] = set()
    dups: list[tuple[str, str]] = []
    for s in sections:
        key = (s["act_name"], s["section_number"])
        if key in seen:
            dups.append(key)
        seen.add(key)
    print(f"  Duplicates found: {len(dups)} {dups if dups else ''}")

    print("\n=== 5. EMPTY / MISSING / SUSPICIOUSLY SHORT SECTIONS (< 60 chars) ===")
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

    print("\n=== 6. SEQUENCE GAP CHECK ===")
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
