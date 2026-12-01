"""Verification tests for Day 1 PDF ingestion output (data/processed/sections.json)."""

import json
import re
from pathlib import Path

from src.ingest.parse_acts import check_word_loss

SECTIONS_PATH = Path("data/processed/sections.json")


def _load_sections():
    assert SECTIONS_PATH.exists(), f"{SECTIONS_PATH} not found; run python -m src.ingest.parse_acts"
    with SECTIONS_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def test_section_and_schedule_counts():
    sections = _load_sections()
    dpdp = [s for s in sections if s["act_name"] == "Digital Personal Data Protection Act, 2023"]
    it = [s for s in sections if s["act_name"] == "Information Technology Act, 2000"]

    dpdp_numbered = [s for s in dpdp if re.match(r"^\d+[A-Z]*$", s["section_number"])]
    dpdp_sched = [s for s in dpdp if s["chapter"] == "SCHEDULES"]
    assert len(dpdp_numbered) == 44
    assert len(dpdp_sched) == 1

    it_numbered = [s for s in it if re.match(r"^\d+[A-Z]*$", s["section_number"])]
    it_sched = [s for s in it if s["chapter"] == "SCHEDULES"]
    assert len(it_numbered) == 125
    assert len(it_sched) == 4


def test_no_duplicates_and_no_empty_text():
    sections = _load_sections()
    seen = set()
    for s in sections:
        key = (s["act_name"], s["section_number"])
        assert key not in seen, f"Duplicate chunk: {key}"
        seen.add(key)
        assert s["text"].strip(), f"Empty text in {key}"


def test_it_act_66a_status_and_annotation():
    sections = _load_sections()
    sec_66a = next(
        s for s in sections
        if s["act_name"] == "Information Technology Act, 2000" and s["section_number"] == "66A"
    )
    assert sec_66a["status"] == "omitted"
    assert sec_66a["annotation_source"] == "external-not-in-corpus"
    assert sec_66a["judicial_note"]


def test_dpdp_schedule_rows():
    sections = _load_sections()
    sched = next(
        s for s in sections
        if s["act_name"] == "Digital Personal Data Protection Act, 2023"
        and s["section_number"] == "Schedule"
    )
    rows = sched.get("rows")
    assert isinstance(rows, list) and len(rows) == 7
    assert "two hundred and fifty crore" in rows[0]["penalty"].lower()
    assert "two hundred crore" in rows[1]["penalty"].lower()
    assert "ten thousand rupees" in rows[4]["penalty"].lower()
    assert "fifty crore" in rows[6]["penalty"].lower()


def test_no_word_loss():
    sections = _load_sections()
    losses = check_word_loss(sections)
    assert losses == [], f"Word loss detected: {losses}"
