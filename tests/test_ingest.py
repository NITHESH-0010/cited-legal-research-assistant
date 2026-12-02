"""Verification tests for Day 1 PDF ingestion output (data/processed/sections.json)."""

import json
import re
from pathlib import Path

import pytest

from src.ingest.parse_acts import audit_footnotes, check_word_loss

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


def test_dpdp_sec_44_external_references():
    sections = _load_sections()
    sec_44 = next(
        s for s in sections
        if s["act_name"] == "Digital Personal Data Protection Act, 2023"
        and s["section_number"] == "44"
    )
    ext = sec_44["external_references"]
    assert sec_44["cross_references"] == []
    assert any(
        "Telecom Regulatory Authority of India Act" in r["act"] and r["section"] == "14"
        for r in ext
    )
    assert any(
        "Right to Information Act" in r["act"] and r["section"].startswith("8")
        for r in ext
    )
    assert any(
        "Information Technology Act" in r["act"] and r["section"] == "43A"
        for r in ext
    )


@pytest.mark.slow
def test_footnote_audit_zero_unaccounted():
    sections = _load_sections()
    audit = audit_footnotes(sections)
    for act_name, stats in audit.items():
        assert stats["unaccounted"] == [], f"Unaccounted footnotes in {act_name}: {stats['unaccounted']}"
