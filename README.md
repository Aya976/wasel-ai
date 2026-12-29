# Wasel AI

Wasel is a self-driving package delivery service in Greater Cairo. This project has a website
(send a package, track it, admin photo review) and a chatbot (Wasel AI) that answers questions from a
knowledge base (RAG) and can read, cancel and edit a customer's orders. The website and the chatbot
share one PostgreSQL database.

The project has four parts:

| Folder | What it is |
| --- | --- |
| `wasel_kb/` | Knowledge base: the docs (English + Arabic), chunking, embedding into ChromaDB, retrieval evaluation |
| `wasel_db/` | PostgreSQL database in Docker: schema and fake sample data (4 users, one is an admin, and 13 orders) |
| `wasel_agent/` | The chatbot (LangGraph), its tools, the map, and the FastAPI endpoint |
| `wasel_web/` | The website: map, click-to-send, requests, tracking, OTP pop-up, photo review, Arabic/English, light/dark, and the chat bubble |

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

### `wasel_web/`

A website (plain HTML, CSS and JavaScript, no build step). **The website and the chatbot share one database**: the website keeps nothing about orders in the browser, it reads and writes them through the API (`wasel_agent/site_api.py`) into PostgreSQL. So an order cancelled in the chat shows as cancelled on the website, and the other way round. Only the language, the theme and the logged-in user id are kept in the browser.
- `index.html`, `style.css`: the page and the design (palette #0c0a08, #2a3723, #b9bba8, #e8e5dd, #dcbc98).
- `core.js`: languages (English and Arabic with RTL), the map drawing, the shortest path (Dijkstra, same graph as the backend), the price and the 15-minute rules.
- `pages.js`: the pages (home, login, new request, my orders, order details, receiver tracking, admin) and the router.
- `chat.js`: the Wasel AI chat bubble. It calls `POST /chat`, and after each answer the page looks at the database again.
- `map-data.js`: the map for the website, generated from `wasel_agent/map_data.json` by `build_map_data.py`. Run `python build_map_data.py` after changing the map.
- Run it: start the API (see below) and open http://127.0.0.1:8000/ . The API serves the website files itself.

## First-time setup (once per computer)

You need Python 3.11, Docker Desktop and Ollama. Then, from the project folder:

1. Pull the AI models: `ollama pull bge-m3` and `ollama pull qwen3:4b-instruct`
2. Install the Python packages:
   `pip install -r wasel_db/requirements.txt` and `pip install -r wasel_agent/requirements.txt`
3. Create the database settings: in `wasel_db`, copy `.env.example` to `.env` and set a password.
   (`.env` is not on GitHub, so every person makes their own.)
4. Build the knowledge base: in `wasel_kb`, run `python ingest.py`. (`chroma_db/` is not on GitHub either.)

Every computer has its own database, so orders made on one computer do not appear on another.

## How to run the website (every time)

1. Open **Docker Desktop** and **Ollama**. Wait until Docker is running.
2. Start the database (it can stay on afterwards):
   `cd wasel_db` then `docker compose up -d`
3. Start the server and leave the window open:
   `cd wasel_agent` then `python -m uvicorn api:app --reload`
4. Open http://127.0.0.1:8000/ in the browser. Log in with email and password. For the demo, the login page lists
   four ready accounts (Sara, Omar, Mona, and the admin who reviews photos): click one and press Log in
   (they all use the demo password `Wasel@2026`). Or sign up with your own email and a password of your own.
   The chat bubble is in the bottom corner.
5. To stop: press Ctrl+C in the server window.

Notes:
- The first chat answer can take a minute or two, because the model loads into memory. Later answers are faster.
- The server window prints a line for every request. This is normal. It never "finishes".
- http://127.0.0.1:8000/docs lists every API call (log in on the website first, the same browser cookie is used).
- To chat in the terminal instead: `cd wasel_agent` then `python agent.py` (user 1 = Sara, `python agent.py 2` = Omar, `python agent.py 3` = Mona).
- To start again with clean sample data: in `wasel_db`, run `docker compose down -v` then `docker compose up -d`.

The website API (`wasel_agent/site_api.py`) uses the same rules as the chatbot: prices from `pricing_tools.py`,
distances from `map_tools.py`, cancel and change from `order_actions.py`. The "Next step" demo button moves
an order forward without a real car (switch it off with the environment variable `WASEL_DEMO=0`, which also hides
the demo accounts on the login page).

**Login** (`auth.py`): passwords are stored only as salted scrypt hashes. A login gives the browser a random
session token in an HttpOnly cookie (the database keeps only its hash). Five wrong passwords lock that email for
5 minutes. Before putting the site online, serve it over HTTPS and set `WASEL_COOKIE_SECURE=1`.

**Chat history** (`agent.py`): a logged-in user has one saved conversation in PostgreSQL (LangGraph creates its own
`checkpoints` tables the first time). It survives a server restart and a page reload, and the "New chat" button in the
chat panel deletes it. Guests and the terminal chat (`python agent.py`) keep their conversation in memory only. A
cancel or change that is waiting for "yes" is forgotten after 10 minutes, so an old question is never answered later.

**Receiver email** (`mailer.py`): the receiver is identified by an email address, entered by the sender. When the
free 15-minute window after confirmation is over and the order is still going ahead (not cancelled or rejected),
the server sends ONE email to the receiver with the delivery code (OTP). The text is fixed, only the order number and
the code change, in English and Arabic. A background job checks every 30 seconds. The receiver then opens the tracking
page with the order number and that email, and types the code on the car's keypad. Without any settings the email is
written to a text file in `wasel_agent/outbox/` instead of being sent (nothing leaves your computer). To really send it,
add these lines to `wasel_db/.env` (never on GitHub): `WASEL_SMTP_HOST=smtp.gmail.com`, `WASEL_SMTP_USER=your address`,
`WASEL_SMTP_PASSWORD=a Gmail app password`, and optionally `WASEL_SMTP_PORT` and `WASEL_MAIL_FROM`.

**Photo check** (`photo_check.py`): the YOLO model `yolov8n` (file `wasel_agent/models/yolov8n.pt`) looks at the
photo on the server. A person or animal, a knife, fresh food or a very large object (chair, bicycle, ...) found
with 70% or more rejects the photo; 40% to 70%, or a blurry or dark photo, makes it unclear (retake, and after the
third time the admin looks). The two numbers are constants at the top of `photo_check.py` to tune. YOLO knows only
the 80 everyday object types of the COCO data set, so it cannot see cash, drugs or perfume: the sealed-package
weight check and the receiver's check cover those. To try a photo by itself: `python photo_check.py photo.jpg`.

Orders 1003 and 1004 are for trying cancel and edit, and order 1002 is waiting for the admin's photo review.
Run `python test_helpers.py` (in `wasel_agent`) to put them back (1003 = inside the 15-minute window,
1004 = outside it, 1002 = in review with a fresh 10-minute timer).

## How to test it

From `wasel_agent`:

| Command | What it checks | Needs |
| --- | --- | --- |
| `python test_pricing_tools.py` | prices | nothing |
| `python test_orders_tools.py` | reading orders | Docker |
| `python test_order_actions.py` | cancel, change destination, map | Docker |
| `python test_site_api.py` | the website API: login, orders, photo review, tracking, codes, receiver emails | Docker |
| `python test_chat_history.py` | the saved conversation (no Ollama needed) | Docker |
| `python test_photo_check.py` | the photo rules and the real YOLO model | none |
| `python test_knowledge_tools.py` | RAG search tool | Ollama |
| `python eval_agent.py` | 24 full conversations, end to end | Docker + Ollama |

From `wasel_kb`: `python check_chunks.py` (docs) and `python eval_retrieval.py` (retrieval quality).

## Changing the map

Edit `wasel_agent/map_data.json`: the places (names in English and Arabic), the roads, and `km_per_unit` (the scale). Then run `python wasel_web/build_map_data.py` so the website gets the same map.
The six places are: New Cairo, Zamalek, Maadi, Mokattam, 6th of October, Nasr City (nodes N1 to N6), plus the Garage where the car starts.

## Not built yet

- Password reset (needs email sending)
- Real payments (the website uses a demo payment on purpose). The only notification is the receiver's OTP email, no SMS and no emails to the sender
- The bot has no receiver mode (receivers use the website's tracking page with order ID + email)
- Car integration: the Raspberry Pi, sending the car along the route, and obstacle avoidance

## Products (multimodal search)

The **Products** page lets a logged-in user add a product (type, name, image, description of at least 2 sentences, price in EGP); anyone can browse. In the chat a buyer can type what they want, send a photo, or both.

- Words are matched with `bge-m3`, photos with CLIP (`openai/clip-vit-base-patch32`, about 600 MB, downloaded the first time). Install `transformers` (in `wasel_agent/requirements.txt`).
- Code: `wasel_agent/products.py`; table: `wasel_db/sql/03_products.sql` (created automatically).
- The match limits `TEXT_MIN` and `IMAGE_MIN` were set on a few test items only: check them with real photos.
- Test: `python test_products.py` (Docker + Ollama).

