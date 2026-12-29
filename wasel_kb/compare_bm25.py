"""Comparison only: would adding BM25 (keyword search) improve our retrieval? NOT used by the chatbot.

Compares, on our two question sets: our search (bge-m3 embeddings), BM25 alone, and both merged
(hybrid, reciprocal rank fusion), each with and without the package-rules step the chatbot uses.
Result: BM25 lowered recall, so the chatbot keeps semantic search.

Run from this folder (Ollama running):  python compare_bm25.py
"""
import csv
import math
import re
import sys
import time
from collections import Counter
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(PROJECT / "wasel_kb"), str(PROJECT / "wasel_agent")]

from chunking import load_chunks  # noqa: E402
from ingest import get_store  # noqa: E402
from knowledge_tools import _asks_about_sending, _pick_language  # noqa: E402

K = 5


def words(text):
    """Cut text into words. Arabic letter forms are unified so more words match."""
    text = re.sub("[\u064b-\u065f]", "", text.lower())          # remove harakat
    text = re.sub("[أإآ]", "ا", text).replace("ة", "ه").replace("ى", "ي")
    return [w[2:] if w.startswith("ال") and len(w) > 4 else w for w in re.findall(r"\w+", text)]


class BM25:
    def __init__(self, chunks, k1=1.5, b=0.75):
        self.ids = [c.id for c in chunks]
        self.docs = [Counter(words(c.text)) for c in chunks]
        lengths = [sum(d.values()) for d in self.docs]
        average = sum(lengths) / len(lengths)
        self.norm = [k1 * (1 - b + b * n / average) for n in lengths]
        seen = Counter(w for d in self.docs for w in d)
        n = len(self.docs)
        self.idf = {w: math.log(1 + (n - f + 0.5) / (f + 0.5)) for w, f in seen.items()}   # rare = heavier
        self.k1 = k1

    def rank(self, query):
        q = set(words(query))
        scores = [sum(self.idf[w] * d[w] * (self.k1 + 1) / (d[w] + norm) for w in q if w in d)
                  for d, norm in zip(self.docs, self.norm)]
        order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        return [self.ids[i] for i in order if scores[i] > 0]


def fuse(*rankings):
    """Reciprocal rank fusion: each list gives a chunk 1 / (60 + its position)."""
    total = Counter()
    for ranking in rankings:
        for position, chunk_id in enumerate(ranking, 1):
            total[chunk_id] += 1 / (60 + position)
    return [chunk_id for chunk_id, _ in total.most_common()]


def main():
    chunks = load_chunks()
    text_to_id = {c.text: c.id for c in chunks}
    index = {lang: BM25([c for c in chunks if c.metadata["lang"] == lang]) for lang in ("en", "ar")}
    rules = {lang: [c.id for c in chunks if c.metadata["lang"] == lang and c.metadata["topic"] == "package-rules"]
             for lang in ("en", "ar")}
    store = get_store()

    for filename in ("eval_knowledge_new.csv", "eval_new_questions.csv"):
        with open(PROJECT / "wasel_kb" / filename, encoding="utf-8-sig", newline="") as f:
            questions = list(csv.DictReader(f))
        results = {}
        for q in questions:
            lang = _pick_language(q["question"], None)     # exactly how the chatbot chooses
            dense = [text_to_id[d.page_content]
                     for d in store.similarity_search(q["question"], k=20, filter={"lang": lang})]
            sparse = index[lang].rank(q["question"])[:20]
            extra = rules[lang] if _asks_about_sending(q["question"]) else []
            expected = [e.strip() for e in q["expected_chunks"].split(";")]
            for name, top in (("current (embeddings)", dense[:K]), ("BM25 only", sparse[:K]),
                              ("hybrid (both)", fuse(dense, sparse)[:K])):
                for label, got in ((name, top), (name + " + item rules", top + extra)):
                    keys = {i.split("/", 1)[1] for i in got}
                    hit = [e for e in expected if e in keys]
                    r = results.setdefault(label, [0, 0, 0, []])
                    r[0] += len(hit)
                    r[1] += len(expected)
                    r[2] += len(hit) == len(expected)
                    if len(hit) < len(expected):
                        r[3].append(q["id"])
        print(f"\n{filename}: {len(questions)} questions, top {K}")
        for label, (found, total, complete, missed) in sorted(results.items(), key=lambda x: "item" in x[0]):
            print(f"  {label:36} recall {found}/{total} ({found / total:.1%})  complete {complete}/{len(questions)}"
                  f"  missed {' '.join(missed)}")

    t = time.perf_counter()
    for _ in range(100):
        index["en"].rank("how much does it cost to cancel my order")
    print(f"\nBM25 time per search: {(time.perf_counter() - t) * 10:.2f} ms")


if __name__ == "__main__":
    main()
