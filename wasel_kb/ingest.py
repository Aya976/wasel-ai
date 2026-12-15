"""Embed the chunks and store them in ChromaDB.

Setup:
    ollama pull bge-m3            # multilingual embeddings (Arabic + English)
    pip install langchain-chroma langchain-ollama chromadb

Run:
    python ingest.py
"""
from pathlib import Path

from langchain_chroma import Chroma
from langchain_ollama import OllamaEmbeddings

from chunking import load_chunks

COLLECTION = "wasel_kb"
# Absolute path, so the store is found no matter which folder Python runs from
# (the agent runs from wasel_agent, not from wasel_kb).
PERSIST_DIR = str(Path(__file__).parent / "chroma_db")


def get_store() -> Chroma:
    return Chroma(
        collection_name=COLLECTION,
        embedding_function=OllamaEmbeddings(model="bge-m3"),
        persist_directory=PERSIST_DIR,
    )


def ingest() -> Chroma:
    store = get_store()
    store.reset_collection()  # re-running replaces the old data
    chunks = load_chunks()
    store.add_texts(
        texts=[c.text for c in chunks],
        metadatas=[c.metadata for c in chunks],
        ids=[c.id for c in chunks],
    )
    print(f"Stored {len(chunks)} chunks")
    return store


def search(query: str, lang: str | None = None, k: int = 5):
    """Retrieve the k best chunks. Pass lang="en" or "ar" to search one language only
    (use the language the user wrote in)."""
    flt = {"lang": lang} if lang else None
    return get_store().similarity_search(query, k=k, filter=flt)


if __name__ == "__main__":
    ingest()
    for q, lang in [("How much does it cost to cancel?", "en"), ("ماذا يحدث لو المستلم مردش؟", "ar")]:
        print("\n>>", q)
        for doc in search(q, lang, k=3):
            print("  -", doc.metadata["section"])
