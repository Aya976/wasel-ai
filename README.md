# Wasel AI

A chatbot for Wasel, a self-driving package delivery service in Greater Cairo. It answers questions
from a knowledge base (RAG) and can read, cancel and edit a customer's orders.

The project has three parts:

| Folder | What it is |
| --- | --- |
| `wasel_kb/` | Knowledge base: the docs (English + Arabic), chunking, embedding into ChromaDB, retrieval evaluation |
| `wasel_db/` | PostgreSQL database in Docker: schema and fake sample data (3 users, 13 orders) |
| `wasel_agent/` | The chatbot (LangGraph), its tools, the map, and the FastAPI endpoint |

## How it works

- The user writes a message. The agent decides whether to search the knowledge base, look up an order,
  estimate a price, or start a cancel or destination change.
- Cancel and change are two steps: the bot shows what will happen (fee, new price) and asks for a yes or no.
  The action only runs in code after a clear "yes", and the rules are checked again before it runs.
- The model never sees or chooses the user ID. It comes from the command line or the API header,
  and the order tools only return orders that belong to that user.
- Replies come in the user's language (Arabic or English).

## Folders in detail

### `wasel_kb/`

- `docs/en/`, `docs/ar/`: the same 11 topic files in English and Arabic. Each `## ` section is one chunk.
- `chunking.py`: splits the files into chunks (page title + section), with `lang`/`topic`/`section` metadata.
- `check_chunks.py`: checks that EN and AR match and that chunks are small.
- `ingest.py`: embeds the chunks with `bge-m3` (Ollama) and stores them in ChromaDB (`chroma_db/`, not in git).
- `eval_retrieval.py`, `eval_knowledge_new.csv`, `eval_new_questions.csv`: retrieval evaluation (50 + 18 questions).
- `agent_config/`: chatbot rules and the orders table. These are not in the RAG data.
- `mkdocs.yml`: optional, to browse the docs as a site (`mkdocs serve`).

Rules for editing the docs: one fact in one place, every section understandable on its own,
and keep `en/` and `ar/` in sync (same file names, same sections in the same order).

### `wasel_db/`

- `docker-compose.yml`, `sql/01_schema.sql`, `sql/02_seed.sql`, `db.py`.
- Copy `.env.example` to `.env` and change the password. Never put `.env` on GitHub.
- The seed only runs when the database is first created. To reseed:
  `docker compose down -v` then `docker compose up -d`.

### `wasel_agent/`

| File | What it is |
| --- | --- |
| `agent.py` | The chatbot (LangGraph): router, system prompt, yes/no confirmation |
| `api.py` | FastAPI endpoint for the website |
| `knowledge_tools.py` | `search_knowledge_base` (RAG over `wasel_kb`) |
| `orders_tools.py` | `get_order`, `list_orders` |
| `order_actions.py` | `cancel_order`, `change_destination` (preview, then execute after "yes") |
| `pricing_tools.py` | `calculate_price` |
| `map_tools.py` + `map_data.json` | Road map and shortest-route distances |

## First-time setup

1. Install Docker Desktop and Ollama, then pull the models:
   `ollama pull bge-m3` and `ollama pull qwen3:4b-instruct`
2. Install the Python packages:
   `pip install -r wasel_db/requirements.txt` and `pip install -r wasel_agent/requirements.txt`
3. Create the database settings: in `wasel_db`, copy `.env.example` to `.env` and set a password.
4. Build the knowledge base once: in `wasel_kb`, run `python ingest.py`.

## How to run it

1. Open Docker Desktop and Ollama.
2. Start the database: `cd wasel_db` then `docker compose up -d`
3. Chat in the terminal: `cd wasel_agent` then `python agent.py`
   (user 1 = Sara, `python agent.py 2` = Omar, `python agent.py 3` = Mona)
4. Or run the API: `python -m uvicorn api:app --reload` and open http://127.0.0.1:8000/docs
   (send the header `X-User-Id: 1`)

Orders 1003 and 1004 are for trying cancel and edit. Run `python test_helpers.py` to put them
back (1003 = inside the 15-minute window, 1004 = outside it).

## How to test it

From `wasel_agent`:

| Command | What it checks | Needs |
| --- | --- | --- |
| `python test_pricing_tools.py` | prices | nothing |
| `python test_orders_tools.py` | reading orders | Docker |
| `python test_order_actions.py` | cancel, change destination, map | Docker |
| `python test_knowledge_tools.py` | RAG search tool | Ollama |
| `python eval_agent.py` | 24 full conversations, end to end | Docker + Ollama |

From `wasel_kb`: `python check_chunks.py` (docs) and `python eval_retrieval.py` (retrieval quality).

## Changing the map

Edit `wasel_agent/map_data.json`: the places, the roads, and `km_per_unit` (the scale). Nothing else needs to change.

## Not built yet

- Real login (the API trusts the `X-User-Id` header for now)
- Chat history is kept in memory only
- Receiver tracking (order ID + phone)
- Outside the chatbot: website, payments, photo check, admin review, OTP and notifications, car integration
