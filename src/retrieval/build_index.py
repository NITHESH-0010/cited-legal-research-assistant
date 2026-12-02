"""Build persistent ChromaDB vector index and BM25 keyword index from sections.json.

Run from repository root:
    python -m src.retrieval.build_index [--rebuild]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pickle
import re
import time
from pathlib import Path
from typing import Any

import chromadb
from dotenv import load_dotenv
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer

from src.retrieval.units import SECTIONS_PATH, build_units, load_sections

INDEX_DIR = Path("data/index")
CHROMA_DIR = INDEX_DIR / "chroma"
BM25_PATH = INDEX_DIR / "bm25.pkl"
MANIFEST_PATH = INDEX_DIR / "manifest.json"
COLLECTION_NAME = "legal_units"

DEFAULT_EMBED_MODEL = "BAAI/bge-small-en-v1.5"
FALLBACK_EMBED_MODEL = "all-MiniLM-L6-v2"

STOPWORDS = frozenset(
    {
        "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
        "of", "to", "in", "for", "on", "with", "at", "by", "from", "as",
        "or", "and", "that", "this", "it", "its", "which", "who", "whom",
        "shall", "may", "such", "any", "into", "under", "other", "than",
    }
)


def tokenize_bm25(text: str) -> list[str]:
    """Lowercase alphanumeric tokenizer preserving tokens like '43a' and '66a'."""
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return [t for t in tokens if t not in STOPWORDS]


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_embed_model(preferred_model: str) -> tuple[SentenceTransformer, str]:
    """Load the configured SentenceTransformer model, falling back if needed."""
    try:
        return SentenceTransformer(preferred_model), preferred_model
    except Exception as exc:
        if preferred_model != FALLBACK_EMBED_MODEL:
            print(f"Warning: failed to load {preferred_model} ({exc}); falling back to {FALLBACK_EMBED_MODEL}")
            return SentenceTransformer(FALLBACK_EMBED_MODEL), FALLBACK_EMBED_MODEL
        raise


def build_index(rebuild: bool = False) -> None:
    load_dotenv()
    preferred_model = os.getenv("EMBED_MODEL", DEFAULT_EMBED_MODEL).strip() or DEFAULT_EMBED_MODEL
    sections_hash = file_sha256(SECTIONS_PATH)

    if not rebuild and MANIFEST_PATH.exists() and CHROMA_DIR.exists() and BM25_PATH.exists():
        try:
            manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
            if (
                manifest.get("sections_sha256") == sections_hash
                and manifest.get("requested_model") == preferred_model
            ):
                print(
                    f"Index is up to date (model={manifest.get('embed_model')}, "
                    f"sections={manifest.get('num_sections')}, units={manifest.get('num_units')}). "
                    f"Use --rebuild to force."
                )
                return
        except Exception:
            pass

    t0 = time.perf_counter()
    sections = load_sections(SECTIONS_PATH)
    units = build_units(sections)

    model, active_model_name = load_embed_model(preferred_model)
    texts = [u["embed_text"] for u in units]
    embeddings = model.encode(
        texts,
        normalize_embeddings=True,
        show_progress_bar=False,
        batch_size=32,
    )

    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        pass

    collection = client.create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )
    collection.add(
        ids=[u["unit_id"] for u in units],
        documents=texts,
        embeddings=[e.tolist() for e in embeddings],
        metadatas=[
            {
                "act_name": u["act_name"],
                "section_number": u["section_number"],
                "status": u["status"],
                "parent_key": u["parent_key"],
            }
            for u in units
        ],
    )

    tokenized_corpus = [tokenize_bm25(t) for t in texts]
    bm25 = BM25Okapi(tokenized_corpus)
    with BM25_PATH.open("wb") as f:
        pickle.dump({"bm25": bm25, "units": units}, f)

    elapsed = time.perf_counter() - t0

    secs_by_act: dict[str, int] = {}
    for s in sections:
        secs_by_act[s["act_name"]] = secs_by_act.get(s["act_name"], 0) + 1
    units_by_act: dict[str, int] = {}
    for u in units:
        units_by_act[u["act_name"]] = units_by_act.get(u["act_name"], 0) + 1

    manifest_data: dict[str, Any] = {
        "sections_sha256": sections_hash,
        "requested_model": preferred_model,
        "embed_model": active_model_name,
        "num_sections": len(sections),
        "num_units": len(units),
        "sections_by_act": secs_by_act,
        "units_by_act": units_by_act,
        "build_seconds": round(elapsed, 2),
    }
    MANIFEST_PATH.write_text(json.dumps(manifest_data, indent=2), encoding="utf-8")

    print("=== INDEX BUILD SUMMARY ===")
    print(f"  Model:         {active_model_name}")
    print(f"  Total:         {len(sections)} sections -> {len(units)} units")
    for act in secs_by_act:
        print(f"  {act}: {secs_by_act[act]} sections -> {units_by_act.get(act, 0)} units")
    print(f"  Build time:    {elapsed:.2f}s")
    print(f"  ChromaDB path: {CHROMA_DIR}")
    print(f"  BM25 path:     {BM25_PATH}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build ChromaDB and BM25 indices.")
    parser.add_argument("--rebuild", action="store_true", help="Force rebuild even if unchanged.")
    args = parser.parse_args()
    build_index(rebuild=args.rebuild)


if __name__ == "__main__":
    main()
