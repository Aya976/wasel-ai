# Wasel AI chatbot

## What is in this folder

| File | What it is |
| --- | --- |
| `agent.py` | The chatbot (LangGraph): router, system prompt, yes/no confirmation |
| `api.py` | FastAPI endpoint for the website |
| `knowledge_tools.py` | `search_knowledge_base` (RAG over `wasel_kb`) |
| `orders_tools.py` | `get_order`, `list_orders` |
| `order_actions.py` | `cancel_order`, `change_destination` (preview, then execute after "yes") |
| `pricing_tools.py` | `calculate_price` |
| `map_tools.py` + `map_data.json` | Road map and shortest-route distances |

## How to run it

1. Open Docker Desktop and Ollama.
2. Start the database: `cd wasel_db` then `docker compose up -d`
3. Once: `cd wasel_agent` then `pip install -r requirements.txt`
4. Chat in the terminal: `python agent.py` (user 1 = Sara, `python agent.py 2` = Omar, `python agent.py 3` = Mona)
5. Or run the API: `python -m uvicorn api:app --reload` and open http://127.0.0.1:8000/docs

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

## Changing the map

Edit `map_data.json`: the places, the roads, and `km_per_unit` (the scale). Nothing else needs to change.
