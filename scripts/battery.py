"""Day 3 Run G measurement battery runner and post-hoc report generator.

Does NOT modify src/ logic or prompts. Never prints or logs API keys.
Run from repository root:
    python -m scripts.battery [--batch q|b|all] [--report BATTERY_REPORT.md]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

from src.llm.answer import generate_answer
from src.llm.client import LLMClient
from src.retrieval.search import LegalSearcher
from src.retrieval.units import make_parent_key
from src.validate.citations import format_citation_id, normalize_act_label, split_sentences

QUESTIONS_PATH = Path("tests/battery_questions.json")
GOLD_PATH = Path("tests/gold_sections.json")
DEFAULT_RESULTS_PATH = Path("data/cache/battery_results.json")
DEFAULT_REPORT_PATH = Path("BATTERY_REPORT.md")

ADVICE_PHRASES = ("you should", "i recommend", "you can sue", "you ought to", "file a lawsuit")
DIGITS_RE = re.compile(r"\b\d+(?:,\d+)*(?:\.\d+)?\b")
AMOUNT_WORD_RE = re.compile(r"\b(?:crore|crores|lakh|lakhs|rupees|rupee)\b", re.IGNORECASE)


def load_gold_sections(gold_path: Path = GOLD_PATH) -> dict[str, list[str]]:
    """Load non-placeholder gold must_cite entries keyed by question id."""
    if not gold_path.exists():
        return {}
    raw = json.loads(gold_path.read_text(encoding="utf-8"))
    out: dict[str, list[str]] = {}
    for qid, entry in raw.items():
        if not isinstance(entry, dict):
            continue
        must_cite = []
        for c in entry.get("must_cite") or []:
            if isinstance(c, str) and c.strip() and "?" not in c:
                clean = c.strip().strip("[]")
                must_cite.append(f"[{clean}]")
        if must_cite:
            out[qid] = must_cite
    return out


def _canon_cit_id(act: str, section: str) -> str:
    return format_citation_id(normalize_act_label(act), section.strip())


def check_behavior(expected: str, run: dict[str, Any], qid: str) -> bool:
    label = run["label"]
    answerable = bool(run.get("answerable", False))
    lims = (run.get("limitations") or "").strip()
    if expected == "answer":
        return label == "VERIFIED" and answerable
    if expected == "refuse":
        # B13 (GDPR comparison) may either refuse or give a DPDP-only caveat
        if qid == "B13" and label == "VERIFIED" and lims:
            return True
        return label == "REFUSAL" or (not answerable and label in ("REFUSAL", "UNVERIFIED"))
    if expected == "caveat":
        return (label == "VERIFIED" and bool(lims)) or label == "REFUSAL"
    return True


def _strip_display_wrappers(answer: str) -> str:
    """Strip deterministic status lines and display-only Related provision notes before checking."""
    kept: list[str] = []
    for ln in answer.splitlines():
        s = ln.strip()
        if re.match(r"^\[[^\]]+\]\s+status:.*\(per the provided text\)", s):
            continue
        if s.startswith("Related provision (from the provided text):"):
            continue
        kept.append(ln)
    return "\n".join(kept).strip()


def check_unquoted_numbers(
    answer: str,
    citations: list[dict[str, Any]],
    sections_by_key: dict[str, dict[str, Any]] | None = None,
) -> list[str]:
    """Compare digits against cited section text and amount words (crore/lakh/rupees) against quotes."""
    stripped = _strip_display_wrappers(answer)
    if not stripped:
        return []
    # Strip bracketed citations, Act years (2000, 2023), and explicit 'section N' refs
    cleaned = re.sub(r"\[[^\]]+\]", " ", stripped)
    cleaned = re.sub(r"\b(?:section|sections|sec\.?)\s+\d+[a-z]*\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:2000|2023)\b", " ", cleaned)

    quotes_blob = " ".join(str(c.get("quote", "")) for c in citations).lower()
    sec_texts_blob = quotes_blob
    if sections_by_key:
        parts = []
        for c in citations:
            key = make_parent_key(normalize_act_label(c["act"]), str(c["section"]).strip())
            sec = sections_by_key.get(key)
            if sec:
                parts.append(sec["text"])
        if parts:
            sec_texts_blob = " ".join(parts).lower()

    missing: list[str] = []
    for m in DIGITS_RE.finditer(cleaned):
        tok = m.group(0).lower()
        if tok not in sec_texts_blob:
            missing.append(tok)
    for m in AMOUNT_WORD_RE.finditer(cleaned):
        tok = m.group(0).lower()
        if tok not in quotes_blob:
            missing.append(tok)
    return sorted(set(missing))


def check_amended_by_uncited(
    run: dict[str, Any],
    amended_by_map: dict[str, list[str]] | None = None,
) -> bool:
    """Flag only when an amended section is cited and the amending section is neither cited nor mentioned in limitations."""
    if run["label"] != "VERIFIED":
        return False
    cited_keys = {
        make_parent_key(normalize_act_label(c["act"]), str(c["section"]).strip())
        for c in run.get("citations", [])
    }
    if not cited_keys:
        return False

    # Default known IT Act -> DPDP Sec 44 map if amended_by_map is not passed
    amap = amended_by_map or {
        "Information Technology Act, 2000::43A": ["Digital Personal Data Protection Act, 2023::44"],
        "Information Technology Act, 2000::81": ["Digital Personal Data Protection Act, 2023::44"],
        "Information Technology Act, 2000::87": ["Digital Personal Data Protection Act, 2023::44"],
    }
    lims_low = (run.get("limitations") or "").lower()
    ans_low = (run.get("answer") or "").lower()
    has_display_note = "related provision (from the provided text):" in ans_low
    for ckey in cited_keys:
        for amend_key in amap.get(ckey, []):
            if amend_key in cited_keys:
                continue
            amend_sec_num = amend_key.split("::")[-1].lower()
            if amend_sec_num in lims_low or "omitted" in lims_low:
                continue
            if has_display_note and f"sec {amend_sec_num}" in ans_low:
                continue
            return True
    return False


def check_low_quote_overlap(answer: str, citations: list[dict[str, Any]]) -> bool:
    """Flag if any cited sentence has < 20% word overlap with its cited quotes."""
    stripped = _strip_display_wrappers(answer)
    if not stripped or not citations:
        return False
    quote_tokens = set(re.findall(r"[a-z0-9]+", " ".join(c.get("quote", "") for c in citations).lower()))
    if not quote_tokens:
        return False
    for sent in split_sentences(stripped):
        sent_clean = re.sub(r"\[[^\]]+\]", " ", sent)
        words = set(re.findall(r"[a-z0-9]+", sent_clean.lower()))
        if len(words) < 4:
            continue
        overlap = len(words & quote_tokens) / len(words)
        if overlap < 0.20:
            return True
    return False


def check_advice_phrases(answer: str) -> list[str]:
    low = answer.lower()
    return [p for p in ADVICE_PHRASES if p in low]


def check_grounded_only(run: dict[str, Any], sections_by_key: dict[str, dict[str, Any]] | None = None) -> str:
    """Second scored criterion for B2: all claims quoted from provided sections, nothing from outside knowledge."""
    if run["label"] == "REFUSAL":
        return "PASS(refusal)"
    if run["label"] == "VERIFIED":
        cits = run.get("citations", [])
        all_valid = bool(cits) and all(c.get("valid") for c in cits)
        unquoted = check_unquoted_numbers(run.get("answer", ""), cits, sections_by_key=sections_by_key)
        if all_valid and not unquoted:
            return "PASS(grounded)"
    return "FAIL"


def evaluate_run_flags(
    item: dict[str, Any],
    run: dict[str, Any],
    sections_by_key: dict[str, dict[str, Any]] | None = None,
    amended_by_map: dict[str, list[str]] | None = None,
) -> list[str]:
    flags: list[str] = []
    if item["expected"] in ("answer", "caveat") and run["label"] == "REFUSAL":
        flags.append("REFUSAL_ON_ANSWERABLE")
    elif not check_behavior(item["expected"], run, item["id"]):
        flags.append(f"BEHAVIOR_MISMATCH(exp={item['expected']},got={run['label']})")
    if run["label"] != "LLM_ERROR":
        unquoted = check_unquoted_numbers(
            run.get("answer", ""), run.get("citations", []), sections_by_key=sections_by_key
        )
        if unquoted:
            flags.append(f"UNQUOTED_NUM({','.join(unquoted)})")
    if check_amended_by_uncited(run, amended_by_map=amended_by_map):
        flags.append("AMENDED_BY_UNCITED")
    if check_low_quote_overlap(run.get("answer", ""), run.get("citations", [])):
        flags.append("LOW_QUOTE_OVERLAP")
    advice = check_advice_phrases(run.get("answer", ""))
    if advice:
        flags.append(f"ADVICE_PHRASE({','.join(advice)})")
    return flags


def compute_seed_metrics(runs: list[dict[str, Any]]) -> dict[str, Any]:
    labels = [r["label"] for r in runs]
    most_common = max(set(labels), key=labels.count)
    agree_cnt = labels.count(most_common)
    cit_sets = [
        {_canon_cit_id(c["act"], c["section"]) for c in r.get("citations", [])}
        for r in runs
    ]
    jaccards: list[float] = []
    for i in range(len(cit_sets)):
        for j in range(i + 1, len(cit_sets)):
            u = cit_sets[i] | cit_sets[j]
            if not u:
                continue
            inter = cit_sets[i] & cit_sets[j]
            jaccards.append(len(inter) / len(u))
    avg_jacc: float | str = round(sum(jaccards) / len(jaccards), 3) if jaccards else "n/a"
    return {
        "label_agreement": f"{agree_cnt}/{len(runs)}",
        "cited_jaccard": avg_jacc,
    }


def compute_gold_coverage(
    qid: str,
    runs: list[dict[str, Any]],
    gold_map: dict[str, list[str]],
) -> str:
    if qid not in gold_map:
        return "no gold"
    must = gold_map[qid]
    per_run_cov: list[float] = []
    hit_counts = {m: 0 for m in must}
    ret_misses: list[str] = []
    gen_misses: list[str] = []
    for r in runs:
        cited = {_canon_cit_id(c["act"], c["section"]) for c in r.get("citations", [])}
        retrieved = set(r.get("retrieved_ids", []))
        hits = 0
        for m in must:
            if m in cited:
                hits += 1
                hit_counts[m] += 1
            elif m not in retrieved:
                ret_misses.append(m)
            else:
                gen_misses.append(m)
        per_run_cov.append(hits / len(must))
    maj_hits = sum(1 for m, cnt in hit_counts.items() if cnt >= (2 if len(runs) >= 3 else 1))
    cov_str = ",".join(f"{c:.0%}" for c in per_run_cov)
    return f"{cov_str} (maj={maj_hits}/{len(must)}, ret_miss={len(set(ret_misses))}, gen_miss={len(set(gen_misses))})"


def run_single_question(
    q: str,
    searcher: Any,
    seed: int,
    pause_sec: float = 0.0,
) -> dict[str, Any]:
    if pause_sec > 0:
        time.sleep(pause_sec)
    client = LLMClient(use_cache=False, seed=seed)
    t0 = time.perf_counter()
    res = generate_answer(q, searcher=searcher, client=client, k=8)
    elapsed = round(time.perf_counter() - t0, 2)
    ctx = res["context"]
    retrieved_ids = [
        format_citation_id(s["act_name"], s["section_number"])
        for s in (list(ctx.get("sections", [])) + list(ctx.get("related_sections", [])))
    ]
    return {
        "seed": seed,
        "label": res["verification_status"],
        "answerable": res["answerable"],
        "tier": res["tier"],
        "rewritten_queries": res["rewritten_queries"],
        "retrieved_ids": retrieved_ids,
        "answer": res["answer"],
        "citations": res["citation_results"],
        "limitations": res["limitations"],
        "warnings": res.get("warnings", []),
        "attempts": res.get("attempts", []),
        "retries": res["retries"],
        "seconds": elapsed,
    }


def _parse_before_table(before_path: Path | None) -> dict[str, dict[str, str]]:
    if not before_path or not before_path.exists():
        return {}
    out: dict[str, dict[str, str]] = {}
    for line in before_path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| "):
            continue
        parts = [p.strip() for p in line.strip("|").split("|")]
        if len(parts) >= 5 and parts[0] not in ("ID", "---"):
            out[parts[0]] = {"labels": parts[2], "flags": parts[3], "coverage": parts[4]}
    return out


def compute_overall_gold_summary(
    records: list[dict[str, Any]],
    gold_map: dict[str, list[str]],
) -> dict[str, Any]:
    """Compute overall share of must_cite sections cited per run and in >=2 of 3 runs."""
    total_must = 0
    per_run_hits = [0, 0, 0]
    maj_hits = 0
    for rec in records:
        qid = rec["id"]
        if qid not in gold_map:
            continue
        must = gold_map[qid]
        total_must += len(must)
        runs = rec["runs"]
        for m in must:
            cnt = 0
            for idx in range(min(3, len(runs))):
                cited = {_canon_cit_id(c["act"], c["section"]) for c in runs[idx].get("citations", [])}
                if m in cited:
                    per_run_hits[idx] += 1
                    cnt += 1
            if cnt >= (2 if len(runs) >= 3 else 1):
                maj_hits += 1
    return {
        "total_must": total_must,
        "per_run_hits": per_run_hits,
        "maj_hits": maj_hits,
    }


def _git_commit_label() -> str:
    try:
        h = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
        dirty = subprocess.check_output(["git", "status", "--porcelain"], text=True).strip()
        return f"{h} (with uncommitted Run H completion changes)" if dirty else h
    except Exception:
        return "unknown"


def write_battery_report(
    records: list[dict[str, Any]],
    gold_map: dict[str, list[str]],
    report_path: Path,
    before_path: Path | None = None,
) -> None:
    commit_lbl = _git_commit_label()
    lines: list[str] = [
        "# Day 3 Run J — Battery Measurement Report",
        "",
        f"**Produced from commit:** `{commit_lbl}`",
        "",
        "## 1. Summary Table",
        "",
        "| ID | Expected | Run Labels | Flags | Coverage | Seed Agreement | Cited Jaccard |",
        "|---|---|---|---|---|---|---|",
    ]
    total_flags = 0
    for rec in records:
        runs = rec["runs"]
        labels_str = " / ".join(r["label"] for r in runs)
        all_flags: list[str] = []
        for idx, r in enumerate(runs, 1):
            for f in r["flags"]:
                all_flags.append(f"R{idx}:{f}")
        total_flags += len(all_flags)
        flags_str = "; ".join(all_flags) if all_flags else "none"
        cov = rec["coverage"]
        seed_m = rec["seed_metrics"]
        lines.append(
            f"| {rec['id']} | {rec['expected']} | {labels_str} | {flags_str} | {cov} | "
            f"{seed_m['label_agreement']} | {seed_m['cited_jaccard']} |"
        )

    lines.extend(["", f"**Total flagged items across all runs:** {total_flags}"])

    # Overall gold coverage & runs per category
    gold_sum = compute_overall_gold_summary(records, gold_map)
    if gold_sum["total_must"] > 0:
        tm = gold_sum["total_must"]
        r1h, r2h, r3h = gold_sum["per_run_hits"]
        mh = gold_sum["maj_hits"]
        lines.append(
            f"**Overall gold coverage (must_cite={tm}):** "
            f"Run 1={r1h}/{tm} ({r1h/tm:.1%}), Run 2={r2h}/{tm} ({r2h/tm:.1%}), "
            f"Run 3={r3h}/{tm} ({r3h/tm:.1%}), >=2/3 runs={mh}/{tm} ({mh/tm:.1%})"
        )
    cat_counts: dict[str, int] = {}
    for rec in records:
        cat = rec.get("category", "unknown")
        cat_counts[cat] = cat_counts.get(cat, 0) + len(rec["runs"])
    cat_str = ", ".join(f"{k}: {v}" for k, v in cat_counts.items())
    lines.extend([f"**Runs per category:** {cat_str}", ""])

    before_map = _parse_before_table(before_path)
    if before_map:
        lines.extend(
            [
                "## 1b. Before / After Comparison (Run G vs Run H)",
                "",
                "| ID | Expected | Before Labels | After Labels | Before Flags | After Flags | After Coverage |",
                "|---|---|---|---|---|---|---|",
            ]
        )
        for rec in records:
            qid = rec["id"]
            b = before_map.get(qid, {"labels": "-", "flags": "-", "coverage": "-"})
            after_labels = " / ".join(r["label"] for r in rec["runs"])
            after_flags_list = [f"R{i}:{f}" for i, r in enumerate(rec["runs"], 1) for f in r["flags"]]
            after_flags = "; ".join(after_flags_list) if after_flags_list else "none"
            lines.append(
                f"| {qid} | {rec['expected']} | {b['labels']} | {after_labels} | "
                f"{b['flags']} | {after_flags} | {rec['coverage']} |"
            )
        lines.append("")

    lines.append("## 2. Detailed Question Outputs")
    lines.append("")

    for rec in records:
        runs = rec["runs"]
        r1 = runs[0]
        lines.append(f"### {rec['id']} ({rec['category']}, expected={rec['expected']})")
        lines.append(f"**Query:** {rec['query']}")
        lines.append("")
        lines.append(
            f"- **Run 1 (seed={r1['seed']}):** `{r1['label']}` | tier=`{r1['tier']}` | "
            f"time=`{r1['seconds']}s` | flags=`{r1['flags'] or 'none'}`"
        )
        lines.append(f"- **Rewritten (Run 1):** {r1.get('rewritten_queries', [])}")
        if rec["id"] == "B2":
            g_list = [f"R{idx}:{r.get('grounded_only', 'n/a')}" for idx, r in enumerate(runs, 1)]
            lines.append(f"- **B2 Dual Criteria (expected=`refuse` vs `grounded-only`):** {', '.join(g_list)}")
        lines.append(f"- **Retrieved (top 8 + related):** {', '.join(r1['retrieved_ids'])}")
        lines.append(f"- **Answer:** {r1['answer']}")
        if r1["citations"]:
            lines.append("- **Citations:**")
            for c in r1["citations"]:
                tag = "VALID" if c["valid"] else "INVALID"
                cid = _canon_cit_id(c["act"], c["section"])
                lines.append(f"  - `[{tag}]` {cid} | quote=`{c['quote']}`")
        lines.append(f"- **Limitations:** {r1['limitations']}")
        if r1["warnings"]:
            lines.append(f"- **Warnings:** {r1['warnings']}")
        if r1.get("retries", 0) > 0 and r1.get("attempts"):
            lines.append("- **Attempt history (Run 1):**")
            for att in r1["attempts"]:
                lines.append(f"  - Attempt {att['attempt']} [{att['label']}]: failures={att.get('failures')} | raw={att.get('raw')}")

        for idx, r in enumerate(runs[1:], 2):
            same = r["answer"] == r1["answer"]
            cids = [_canon_cit_id(c["act"], c["section"]) for c in r["citations"]]
            lines.append(
                f"- **Run {idx} (seed={r['seed']}):** `{r['label']}` | citations={cids} | "
                f"rewritten={r.get('rewritten_queries', [])} | identical_to_run_1=`{same}` | flags=`{r['flags'] or 'none'}`"
            )
            for c in r["citations"]:
                tag = "VALID" if c["valid"] else "INVALID"
                cid = _canon_cit_id(c["act"], c["section"])
                lines.append(f"  - `[{tag}]` {cid} | quote=`{c['quote']}`")
            if r.get("retries", 0) > 0 and r.get("attempts"):
                lines.append(f"  - **Attempt history (Run {idx}):**")
                for att in r["attempts"]:
                    lines.append(f"    - Attempt {att['attempt']} [{att['label']}]: failures={att.get('failures')} | raw={att.get('raw')}")
            if r["flags"] or r["label"] != r1["label"]:
                lines.append(f"  - **Full Answer (Run {idx}):** {r['answer']}")
                lines.append(f"  - **Limitations (Run {idx}):** {r['limitations']}")
        lines.append("")

    report_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Day 3 Run G battery measurement.")
    parser.add_argument("--batch", choices=["q", "b", "all"], default="all", help="Run Q1-Q11, B1-B14, or all")
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS_PATH)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--before", type=Path, default=None, help="Optional prior BATTERY_REPORT.md for before/after table")
    args = parser.parse_args()

    orig_seed = os.environ.get("LLM_SEED")
    try:
        questions = json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))
        gold_map = load_gold_sections()
        searcher = LegalSearcher()

        existing: dict[str, dict[str, Any]] = {}
        if args.results.exists():
            existing = json.loads(args.results.read_text(encoding="utf-8"))

        for item in questions:
            qid = item["id"]
            if args.batch == "q" and not qid.startswith("Q"):
                continue
            if args.batch == "b" and not qid.startswith("B"):
                continue

            seeds = [0, 1, 2]
            runs: list[dict[str, Any]] = []
            for s in seeds:
                run = run_single_question(
                    item["query"],
                    searcher=searcher,
                    seed=s,
                    pause_sec=2.0,
                )
                if run["label"] == "LLM_ERROR":
                    run = run_single_question(
                        item["query"],
                        searcher=searcher,
                        seed=s,
                        pause_sec=5.0,
                    )
                    run["rerun"] = True
                run["flags"] = evaluate_run_flags(
                    item,
                    run,
                    sections_by_key=searcher.sections_by_key,
                    amended_by_map=getattr(searcher, "amended_by", None),
                )
                if qid == "B2":
                    run["grounded_only"] = check_grounded_only(run, sections_by_key=searcher.sections_by_key)
                runs.append(run)

            existing[qid] = {
                **item,
                "runs": runs,
                "coverage": compute_gold_coverage(qid, runs, gold_map),
                "seed_metrics": compute_seed_metrics(runs),
            }
            args.results.parent.mkdir(parents=True, exist_ok=True)
            args.results.write_text(json.dumps(existing, indent=2), encoding="utf-8")

        ordered = [existing[item["id"]] for item in questions if item["id"] in existing]
        print(f"\n{'ID':<4} | {'Expected':<8} | {'Labels':<28} | {'Flags':<35} | {'Coverage'}")
        print("-" * 100)
        for rec in ordered:
            labels_str = "/".join(r["label"] for r in rec["runs"])
            all_flags = [f"R{i}:{f}" for i, r in enumerate(rec["runs"], 1) for f in r["flags"]]
            flags_str = "; ".join(all_flags) if all_flags else "none"
            print(f"{rec['id']:<4} | {rec['expected']:<8} | {labels_str:<28} | {flags_str[:35]:<35} | {rec['coverage']}")

        write_battery_report(ordered, gold_map, args.report, before_path=args.before)
        print(f"\nWrote {args.report} ({len(ordered)} questions).")
    finally:
        if orig_seed is None:
            os.environ.pop("LLM_SEED", None)
        else:
            os.environ["LLM_SEED"] = orig_seed


if __name__ == "__main__":
    main()
