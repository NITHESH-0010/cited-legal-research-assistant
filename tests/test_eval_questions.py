"""Validation tests for the 40-question evaluation set (tests/eval_questions_40.json)."""

from __future__ import annotations

import json
from pathlib import Path

from src.validate.citations import format_citation_id


def test_eval_questions_40_schema_and_gold_exist() -> None:
    q_path = Path("tests/eval_questions_40.json")
    s_path = Path("data/processed/sections.json")
    rows = json.loads(q_path.read_text(encoding="utf-8"))
    sections = json.loads(s_path.read_text(encoding="utf-8"))

    assert len(rows) == 40
    ids = [r["id"] for r in rows]
    assert len(set(ids)) == 40

    valid_cids = {format_citation_id(s["act_name"], s["section_number"]) for s in sections}
    for r in rows:
        assert r["expected"] in {"answer", "caveat", "refuse"}
        assert r["source"] in {"dev25", "new15"}
        assert isinstance(r["question"], str) and r["question"].strip()
        assert isinstance(r["must_cite"], list)
        for mc in r["must_cite"]:
            cid = f"[{mc.strip().strip('[]')}]"
            assert cid in valid_cids, f"Missing gold section {cid} for {r['id']}"


def test_compute_eval_40_report_partial_and_split() -> None:
    from scripts.eval_report import compute_eval_40_report

    questions = [
        {"id": "Q1", "question": "q1", "expected": "answer", "must_cite": ["DPDP Act, Sec 8"], "source": "dev25"},
        {"id": "N1", "question": "n1", "expected": "answer", "must_cite": ["IT Act, Sec 66C"], "source": "new15"},
        {"id": "N2", "question": "n2", "expected": "refuse", "must_cite": [], "source": "new15"},
    ]
    results = [
        {
            "id": "Q1",
            "question": "q1",
            "expected": "answer",
            "must_cite": ["DPDP Act, Sec 8"],
            "source": "dev25",
            "label": "VERIFIED",
            "answerable": True,
            "limitations": "",
            "citations": [{"act": "DPDP Act", "section": "8", "valid": True}],
        },
        {
            "id": "N1",
            "question": "n1",
            "expected": "answer",
            "must_cite": ["IT Act, Sec 66C"],
            "source": "new15",
            "label": "LLM_ERROR",
            "answerable": False,
            "limitations": "429",
            "citations": [],
        },
    ]
    rep = compute_eval_40_report(results, questions)
    assert rep["overall"]["executed"] == 2
    assert rep["overall"]["not_run"] == 1
    assert rep["overall"]["llm_errors"] == 1
    assert rep["dev25"]["gold_hits"] == 1
    assert rep["new15"]["not_run"] == 1
    assert rep["table"][2]["label"] == "NOT RUN"


def test_get_app_status_and_log_question_event(tmp_path: Path, monkeypatch) -> None:
    from src.app.ui_helpers import get_app_status, log_question_event

    fake_key = "AIza" + "Sy" + ("TEST" * 8) + "12345"
    monkeypatch.setenv("LLM_API_KEY", fake_key)
    st = get_app_status(
        provider="gemini",
        model="gemini-3.5-flash-lite",
        chroma_dir=tmp_path / "missing_chroma",
        bm25_path=tmp_path / "missing_bm25",
        log_path=tmp_path / "app.log",
    )
    assert st["index_present"] is False
    assert "python -m src.retrieval.build_index" in st["index_status"]
    assert st["key_set"] is True
    assert fake_key not in str(st)

    log_file = tmp_path / "logs" / "app.log"
    long_q = ("hello " * 60) + fake_key
    log_question_event(
        log_file,
        query=long_q,
        tier="OK",
        label="VERIFIED",
        retries=0,
        latency_s=1.25,
    )
    text = log_file.read_text(encoding="utf-8")
    assert fake_key not in text
    assert "tier=OK | label=VERIFIED | retries=0 | latency=1.25s" in text
    assert len(text.splitlines()) == 1


def test_get_app_status_reads_real_index_metadata(tmp_path: Path) -> None:
    from src.app.ui_helpers import get_app_status

    manifest_file = tmp_path / "manifest.json"
    manifest_file.write_text('{"num_sections": 174, "num_units": 246}', encoding="utf-8")
    st_tmp = get_app_status(provider="mock", model="mock", manifest_path=manifest_file)
    assert st_tmp["section_count"] == 174
    assert st_tmp["unit_count"] == 246

    real_manifest = Path("data/index/manifest.json")
    if real_manifest.exists():
        st_real = get_app_status(provider="mock", model="mock")
        assert st_real["section_count"] == 174
        assert st_real["unit_count"] == 246
