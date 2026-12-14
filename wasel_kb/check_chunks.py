"""Sanity checks for the knowledge base. Run: python check_chunks.py"""
from collections import Counter

from chunking import load_chunks

chunks = load_chunks()
by_lang = Counter(c.metadata["lang"] for c in chunks)
print("Chunks per language:", dict(by_lang))

# 1. English and Arabic must have the same files and the same number of sections.
def shape(lang):
    return Counter(c.metadata["topic"] for c in chunks if c.metadata["lang"] == lang)

en, ar = shape("en"), shape("ar")
problems = [f"{t}: en={en[t]} ar={ar[t]}" for t in sorted(set(en) | set(ar)) if en[t] != ar[t]]

# 2. Chunks should be small and self-contained.
words = [len(c.text.split()) for c in chunks]
print(f"Words per chunk: min={min(words)} avg={sum(words)//len(words)} max={max(words)}")
problems += [f"{c.id} is long ({len(c.text.split())} words)" for c in chunks if len(c.text.split()) > 250]

# 3. Chunk ids must be unique.
dupes = [i for i, n in Counter(c.id for c in chunks).items() if n > 1]
problems += [f"duplicate id {i}" for i in dupes]

print("\nProblems:" if problems else "\nAll checks passed.")
for p in problems:
    print(" -", p)
