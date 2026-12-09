"""Repository secret scanner for working tree, data/cache/, and full git history.

Outputs only counts and file paths/commit hashes — never matched secret text or key values.
Run from repository root:
    python -m scripts.security_scan
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("google_aiza", re.compile(r"AIza[0-9A-Za-z_-]{35}")),
    ("sk_prefix", re.compile(r"\bsk-(?:proj-|ant-)?[0-9A-Za-z_-]{20,}")),
]
_LLM_API_KEY_ASSIGN_RE = re.compile(r"LLM_API_KEY[ \t]*=[ \t]*([^\s#]+)")
ALLOWED_LLM_API_KEY_PLACEHOLDERS: set[str] = {"", "your_key_here"}


def _run_git(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _scan_text(text: str, env_key: str) -> list[str]:
    hits: list[str] = []
    for name, pat in SECRET_PATTERNS:
        if pat.search(text):
            hits.append(name)
    for m in _LLM_API_KEY_ASSIGN_RE.finditer(text):
        val = m.group(1).strip().strip("\"'`.,;)")
        if val not in ALLOWED_LLM_API_KEY_PLACEHOLDERS:
            hits.append("nonempty_llm_api_key")
            break
    if env_key and env_key in text:
        hits.append("env_llm_api_key_value")
    return hits


def main() -> int:
    load_dotenv()
    env_key = os.getenv("LLM_API_KEY", "").strip()

    # 1. Confirm .env and data/cache/ are untracked and ignored
    tracked_secrets = _run_git(["ls-files", ".env", "data/cache/"]).stdout.strip()
    ignored_env = _run_git(["check-ignore", ".env"]).returncode == 0
    ignored_cache = _run_git(["check-ignore", "data/cache/"]).returncode == 0

    print(f".env tracked: {bool('.env' in tracked_secrets.splitlines())}, ignored: {ignored_env}")
    print(f"data/cache/ tracked: {bool(any(p.startswith('data/cache') for p in tracked_secrets.splitlines()))}, ignored: {ignored_cache}")

    # 2. Scan tracked files in working tree
    tracked_files = [
        line.strip()
        for line in _run_git(["ls-files"]).stdout.splitlines()
        if line.strip()
    ]
    wt_findings: list[tuple[str, list[str]]] = []
    for rel in tracked_files:
        p = Path(rel)
        if not p.is_file():
            continue
        # Skip binary files
        if p.suffix.lower() in {".pdf", ".pkl", ".sqlite3", ".bin", ".png", ".jpg"}:
            continue
        content = p.read_text(encoding="utf-8", errors="replace")
        hits = _scan_text(content, env_key)
        if hits:
            wt_findings.append((rel, hits))

    # 3. Scan data/cache/ files
    cache_dir = Path("data/cache")
    cache_files = list(cache_dir.glob("*")) if cache_dir.exists() else []
    cache_findings: list[tuple[str, list[str]]] = []
    for p in cache_files:
        if p.is_file():
            content = p.read_text(encoding="utf-8", errors="replace")
            hits = _scan_text(content, env_key)
            if hits:
                cache_findings.append((str(p).replace("\\", "/"), hits))

    # 4. Scan full git history (git log -p --all)
    hist_proc = _run_git(["log", "-p", "--all", "--format=COMMIT:%H"])
    current_commit = "unknown"
    hist_findings: list[tuple[str, list[str]]] = []
    commit_hits: set[str] = set()
    for line in hist_proc.stdout.splitlines():
        if line.startswith("COMMIT:"):
            if commit_hits:
                hist_findings.append((current_commit, sorted(commit_hits)))
                commit_hits = set()
            current_commit = line.split(":", 1)[1].strip()
            continue
        for hit in _scan_text(line, env_key):
            commit_hits.add(hit)
    if commit_hits:
        hist_findings.append((current_commit, sorted(commit_hits)))

    print(f"Env LLM_API_KEY loaded for check: {'yes' if env_key else 'no'}")
    print(f"Tracked files scanned: {len(tracked_files)} | findings: {len(wt_findings)}")
    for path, hits in wt_findings:
        print(f"  [WORKTREE] {path}: patterns={hits}")

    print(f"Cache files scanned: {len(cache_files)} | findings: {len(cache_findings)}")
    for path, hits in cache_findings:
        print(f"  [CACHE] {path}: patterns={hits}")

    print(f"Git history commits with findings: {len(hist_findings)}")
    for commit_hash, hits in hist_findings:
        print(f"  [HISTORY] commit={commit_hash}: patterns={hits}")

    ok = (
        not tracked_secrets
        and ignored_env
        and ignored_cache
        and len(wt_findings) == 0
        and len(cache_findings) == 0
        and len(hist_findings) == 0
    )
    print(f"SECURITY SCAN: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
