# Wasel knowledge base

Topic-based knowledge base for the Wasel AI chatbot (RAG part).

- `docs/en/`, `docs/ar/`: the same 11 topic files in English and Arabic. Each `## ` section is one chunk.
- `chunking.py`: splits the files into chunks (page title + section), with `lang`/`topic`/`section` metadata.
- `check_chunks.py`: checks that EN and AR match and that chunks are small.
- `ingest.py`: embeds the chunks with `bge-m3` (Ollama) and stores them in ChromaDB.
- `agent_config/`: chatbot rules (system prompt) and the orders table (orders tool). These are not in the RAG data.
- `mkdocs.yml`: optional, to browse the docs as a site (`mkdocs serve`).

Rules for editing the docs: one fact in one place, every section understandable on its own,
and keep `en/` and `ar/` in sync (same file names, same sections in the same order).
