"""Retrieval evaluation for the Wasel knowledge base.

Runs every question in eval_knowledge_new.csv against the ChromaDB store and checks
whether the expected sections are in the top-k results. Read-only: it does not
re-ingest or change chroma_db.

Run (from this folder, with Ollama running and bge-m3 pulled):
    python eval_retrieval.py
    python eval_retrieval.py --k 3
"""
import argparse
import csv
from pathlib import Path

from chunking import load_chunks
from ingest import get_store

HERE = Path(__file__).parent
EVAL_FILE = HERE / "eval_knowledge_new.csv"


def section_key(chunk_id: str) -> str:
    """Language-agnostic key: 'en/pricing#3' and 'ar/pricing#3' both map to 'pricing#3'.
    The en/ and ar/ files have the same sections in the same order."""
    return chunk_id.split("/", 1)[1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--k", type=int, default=5, help="how many chunks to retrieve (default 5)")
    args = parser.parse_args()

    chunks = load_chunks()
    text_to_id = {c.text: c.id for c in chunks}
    store = get_store()
    print(f"Chunks in docs: {len(chunks)} | stored in ChromaDB: {store._collection.count()}\n")

    with open(EVAL_FILE, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    total_expected = total_found = all_hit = any_hit = 0
    for r in rows:
        # Questions tagged en/ar are searched in that language only; "mixed" searches both.
        lang = r["lang"] if r["lang"] in ("en", "ar") else None
        hits = store.similarity_search(
            r["question"], k=args.k, filter={"lang": lang} if lang else None
        )
        got_ids = [text_to_id.get(d.page_content, "?") for d in hits]
        got_keys = {section_key(i) for i in got_ids}
        expected = [e.strip() for e in r["expected_chunks"].split(";")]
        found = [e for e in expected if e in got_keys]

        total_expected += len(expected)
        total_found += len(found)
        all_hit += len(found) == len(expected)
        any_hit += len(found) > 0

        if len(found) < len(expected):
            missing = [e for e in expected if e not in got_keys]
            print(f"{r['id']:4} {r['lang']:5} {len(found)}/{len(expected)} missing={missing} top={got_ids}")

    n = len(rows)
    print(f"\nQuestions: {n}")
    print(f"All expected sections in top-{args.k}: {all_hit}/{n}")
    print(f"At least one expected section in top-{args.k}: {any_hit}/{n}")
    print(f"Expected-section recall@{args.k}: {total_found}/{total_expected} ({total_found / total_expected:.1%})")


if __name__ == "__main__":
    main()
