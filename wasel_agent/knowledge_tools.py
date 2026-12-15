"""knowledge_tools.py : the chatbot's tool for looking things up in the Wasel knowledge base.

WHAT IS IN HERE?
One tool (a plain Python function):
    search_knowledge_base(query, language=None)  -> the best matching sections of the docs

WHAT DID WE LEARN FROM THE TESTS (eval_retrieval.py)? This tool bakes it in:
  1. We retrieve 5 chunks, not 4 (it found more of the right sections).
  2. A question that mixes Arabic and English is searched in the ARABIC docs only.
     (Arabic-only search found more right answers than searching both languages.)
  3. "Can I send X?" questions often miss the item rules in plain search (phones,
     cash, cakes...). So when the question is about sending something, we ALWAYS
     add the package-rules sections. This is done in code, not left to search.

THINGS THIS TOOL DOES NOT DO (the agent / system prompt must):
  - Franco-Arabic ("3ayez a3raf...") looks like English to us. The agent should
    rewrite such questions in Arabic or English before calling this tool.
  - Decide what to answer when nothing relevant is found, or refuse off-topic questions.

WHERE DOES IT RUN?
On your computer, in Python. It needs Ollama running (with the bge-m3 model) and the
ChromaDB folder made by wasel_kb/ingest.py.

HOW TO TEST IT?
From the "wasel_agent" folder:
    python test_knowledge_tools.py
"""
import re
import sys
from pathlib import Path

# ingest.py lives in the sibling folder "wasel_kb" (same trick as orders_tools.py).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "wasel_kb"))
from ingest import get_store  # noqa: E402

K = 5                    # how many chunks the search returns
MAX_QUERY_CHARS = 500    # longer questions are cut (protects the embedding model)
ITEM_RULES_TOPIC = "package-rules"

ARABIC_LETTERS = re.compile(r"[؀-ۿ]")

# Words that mean "can I send / what is allowed". English words must match whole words.
_EN_SEND_WORDS = re.compile(
    r"\b(send|sending|ship|shipping|mail|deliver|carry|allowed|prohibited|banned|forbidden|permitted)\b",
    re.IGNORECASE,
)
# Arabic is matched after we unify the letter alef (أ إ آ -> ا), so one spelling covers all.
_AR_SEND_WORDS = ("ابعت", "ابعث", "نبعت", "يتبعت", "ارسل", "ارسال", "مسموح", "ممنوع", "محظور")


def _normalize_arabic(text: str) -> str:
    return re.sub("[أإآ]", "ا", text)


def _asks_about_sending(query: str) -> bool:
    if _EN_SEND_WORDS.search(query):
        return True
    arabic = _normalize_arabic(query)
    return any(word in arabic for word in _AR_SEND_WORDS)


def _pick_language(query: str, language: str | None) -> str:
    """Return "en" or "ar". Any Arabic letter in the question (even with English
    words mixed in) means we search the Arabic docs."""
    if language in ("en", "ar"):
        return language
    if language == "mixed":
        return "ar"
    return "ar" if ARABIC_LETTERS.search(query) else "en"


def _item_rule_chunks(store, lang: str) -> list:
    """ALL package-rules sections in this language, in document order.
    (We take the whole file, not single sections, so editing the docs cannot break this.)"""
    data = store.get(where={"$and": [{"lang": lang}, {"topic": ITEM_RULES_TOPIC}]})
    rows = list(zip(data["ids"], data["documents"], data["metadatas"]))
    rows.sort(key=lambda row: int(row[0].rsplit("#", 1)[1]))  # "en/package-rules#3" -> 3
    return [(doc, meta) for _id, doc, meta in rows]


def search_knowledge_base(query, language: str | None = None) -> dict:
    """Look up the docs.

    language: "en", "ar", "mixed", or None (then we detect it from the letters).
    Returns {"found": True, "language": "ar", "item_rules_added": False,
             "results": [{"source": "search" | "item_rules", "topic": ..., "section": ..., "text": ...}]}
    or      {"found": False, "reason": "empty_query" | "knowledge_base_unavailable", ...}
    """
    if not isinstance(query, str) or not query.strip():
        return {"found": False, "reason": "empty_query", "results": []}
    query = query.strip()[:MAX_QUERY_CHARS]
    lang = _pick_language(query, language)

    try:
        store = get_store()
        hits = store.similarity_search(query, k=K, filter={"lang": lang})
        add_item_rules = _asks_about_sending(query)
        item_rules = _item_rule_chunks(store, lang) if add_item_rules else []
    except Exception as error:  # Ollama stopped, database folder missing, ...
        return {
            "found": False,
            "reason": "knowledge_base_unavailable",
            "message": f"The knowledge base could not be searched ({type(error).__name__}).",
            "results": [],
        }

    results, seen = [], set()
    # Item rules first, so they are the first thing the agent reads.
    for source, chunks in (
        ("item_rules", item_rules),
        ("search", [(d.page_content, d.metadata) for d in hits]),
    ):
        for text, meta in chunks:
            if text in seen:
                continue
            seen.add(text)
            results.append(
                {"source": source, "topic": meta["topic"], "section": meta["section"], "text": text}
            )

    return {
        "found": bool(results),
        "language": lang,
        "item_rules_added": add_item_rules,
        "results": results,
    }
