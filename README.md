# Tunisian Table: recipe RAG app

Log in, browse the 10 most opened Tunisian recipes, open one to see how to cook it, or search
**by name** (typos are fine) or **by the ingredients you have**, with filters (dish type, time, heat,
vegetarian). Answers are written by an LLM using only recipes from the cookbooks, cite the book and page
of every source, and get a quality score from a second LLM. Or **ask the chef**: an agent that searches the
cookbooks by calling tools on the app's own MCP server.

- **RAG**: hybrid retrieval (vectors + keywords, RRF), cross-encoder reranking, a LangGraph pipeline with a
  check-and-retry step, numbered citations, LLM as a judge.
- **LangChain / LangGraph**: the pipeline and the agent are LangGraph graphs; models and prompts use LangChain.
- **MCP**: the cookbooks are an MCP server (5 tools), used by the chef agent and by any MCP client.
- **Benchmark**: 54 labeled queries; retrieval and generation variants compared, with tables and charts,
  plus Ragas metrics (faithfulness, answer relevancy, context precision).

Full documentation: [docs/](docs/README.md).

```
 frontend (Next.js, :3000)      what the user sees
      |  /api/*  (same origin, login cookie)
 backend (FastAPI, :8000)       sign up / log in, protects every route, forwards to the AI service
      |  MongoDB: user accounts only
      |  HTTP (internal)
 AI (FastAPI, :8001)            RAG pipeline (LangGraph), LLM judge, chef agent, MCP server at /mcp,
      |                         PDF extraction, ingestion
      |  Qdrant: recipes + embeddings + metadata     Groq: generator and agent (key 1) + judge (key 2)
```

## Folders

```
recipe-app/
  AI/
    ai/
      config.py, schemas.py, factory.py    settings, data shapes, wiring
      knowledge_base/                       Qdrant setup, every read/write on recipes, metadata rules
      rag/                                  ingredients, embeddings, retrievers, fusion, reranker, title index,
                                            prompts, LangChain LLM layer, generator, judge, citations,
                                            pipeline.py (the LangGraph graph)
      agent/chef.py                         the chef: LangGraph tool-calling agent, MCP client
      mcp_server/                           the MCP server (tools); `python -m ai.mcp_server` for stdio
      services/                             use cases: top recipes, search, background judging
      api/app.py                            the AI service's HTTP API (+ /mcp)
      ingestion/
        extract_pdfs.py                     SCRIPT 1: PDFs -> data/extracted/*.json
        ingest.py                           SCRIPT 2: JSON files -> Qdrant
        layout_parser.py, llm_extractor.py, recipe_merge.py
    data/pdfs/                              your two cookbooks
    data/recipes/                           tunisian_home_kitchen.json (31 recipes, ready to load)
    data/extracted/                         spicy_tunisian_food.json (51 recipes, already extracted)
    evaluation/                             test set (54 queries), retrieval + generation evaluation, benchmark
    tests/
  backend/
    app/  core/ db/ schemas/ repositories/ services/ api/   (auth + gateway)
    tests/
  frontend/
    src/app/  home, login, signup, recipes (top 10 + search), recipes/[id] (how to cook it), chef
    src/components/, src/hooks/, src/lib/
  e2e/                                      full-app test in a real browser
  docs/                                     architecture, pipeline, data, MCP, evaluation, API, decisions
```

## Before you start

- Python 3.11+, Node.js 20+, Docker Desktop (for Qdrant), MongoDB running on your machine (the one in Compass).
- The `.env` files are already filled in: `AI/.env` (Qdrant, Groq keys and models) and `backend/.env`
  (MongoDB, JWT secret, AI service address). `frontend/.env.local` points to the backend.
- **Stop the old project first** (its containers use ports 3000, 8000 and an old Qdrant collection).
  In the old `recipe-rag` folder: `docker compose down`.

## First run

**1. Start Qdrant** (once; it restarts with Docker afterwards)

```powershell
docker run -d --name tunisian-qdrant --restart unless-stopped -p 6333:6333 -v tunisian_qdrant:/qdrant/storage qdrant/qdrant
```

**2. The AI service** (terminal 1)

```powershell
cd AI
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m ai.ingestion.ingest --drop       # loads the 31 + 51 recipes into Qdrant (downloads the embedding model once)
uvicorn ai.api.app:app --port 8001 --reload
```

**3. The backend** (terminal 2)

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --port 8000 --reload
```

**4. The website** (terminal 3)

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:3000, create an account, open a recipe, try a search, then **Ask the chef**.
Check that everything is connected: http://localhost:8000/api/health shows `"ai": {"status": "ok", "recipes": 82}`.

**Updating an existing install?** New libraries were added (LangChain, LangGraph, MCP), and recipes now carry
metadata. In `AI`: `pip install -r requirements.txt`, then `python -m ai.ingestion.ingest --drop`.

## MCP server

The AI service serves its MCP server at `http://localhost:8001/mcp`. Try it with the MCP Inspector:
`npx @modelcontextprotocol/inspector`, choose Streamable HTTP and that URL. To use the cookbooks from
Claude Desktop (stdio), see [docs/mcp-and-agent.md](docs/mcp-and-agent.md).

## Adding cookbooks (PDF)

```powershell
cd AI
python -m ai.ingestion.extract_pdfs        # SCRIPT 1: every PDF in data/pdfs not extracted yet
python -m ai.ingestion.ingest              # SCRIPT 2: load the new recipes into Qdrant
```

`extract_pdfs` first tries the **layout parser** (free and exact for books with clear
INGREDIENTS / METHOD sections, like Spicy Tunisian Food). If a book's text is out of order
(like the BookSumo cookbook), it uses the **Groq LLM**, 3 pages at a time, then merges duplicates and
saves `data/extracted/<book>.json`. Check that file before ingesting.

- Groq rate limit? Progress is saved after every page window: run the same command later to continue.
- Already extracted most of the BookSumo book in the old project? Copy the old progress file
  (`backend\data\extracted\tunisian_cookbook_enjoy.progress.json`) to
  `AI\data\extracted\tunisian_cookbook_booksumo.progress.json`, and only the missing pages will be read.
- Dense book with skipped recipes? `--reextract --window-pages 2`.

## Tests

```powershell
cd AI;      pytest      # 56 tests: extraction, metadata, LangGraph pipeline, citations, Qdrant store,
                        #   full AI service API, MCP server (in memory and over HTTP), chef agent, benchmark, Ragas
cd backend; pytest      # 8 tests: auth, route protection, forwarding to the AI service, errors
```

**Full app in a browser, without Groq or MongoDB** (stand-in models, in-memory users, real everything else,
including the MCP endpoint the chef agent calls over HTTP):

```powershell
pip install playwright; playwright install chromium
python e2e/run_ai_with_fakes.py                   # terminal 1 (port 8001)
python e2e/run_backend_with_memory_users.py       # terminal 2 (port 8000)
cd frontend; npm run build; npm start             # terminal 3 (port 3000)
python e2e/browser_test.py                        # 12 checks: sign up, top 10, recipe page, searches with
                                                  #   citations and filters, judge, chef, log out/in, mobile
```

## Benchmark

```powershell
cd AI
python -m evaluation.benchmark --skip-generation   # retrieval: vector_only vs hybrid vs hybrid_rerank (no Groq call)
python -m evaluation.benchmark --gen-cases 20      # + generation with and without the check step, judged
python -m evaluation.ragas_eval --cases 10         # Ragas (install first: see docs/evaluation.md)
```

Tables and charts are written to `AI/reports/benchmark/` (add `--out ..\docs\benchmark` to keep them in the
repository). Details, metrics and Groq cost: [docs/evaluation.md](docs/evaluation.md).

## How a search works

A LangGraph graph (`ai/rag/pipeline.py`, drawn in [docs/rag-pipeline.md](docs/rag-pipeline.md)):

1. **Retrieve**: vector search in Qdrant + keyword search (fuzzy titles for names; ingredient overlap for
   ingredients), with the metadata filters, merged with Reciprocal Rank Fusion.
2. **Rerank** the ~50 candidates with a cross-encoder.
3. **Ingredient fit** (ingredient search): blends relevance with how much of the recipe you can make
   and how many of your ingredients it uses.
4. **Generate** the answer from the top 5 recipes (Groq, generator key), citing them as [1], [2]...
5. **Check**: a wrong "no match" or an invalid citation sends the answer back to the generator once.
6. **Judge** the answer in the background (Groq, judge key); the website polls for the score.

## Troubleshooting

| Problem | Fix |
|---|---|
| `/api/health` shows `"ai": {"status": "down"}` | Start the AI service (terminal 1). |
| Top 10 is empty | `python -m ai.ingestion.ingest --drop` in `AI`. |
| Search error 502 "language model is unavailable" | Groq key, model name (`AI/.env`) or rate limit. Models: https://console.groq.com/docs/models |
| Chef error 502 "The chef is unavailable" | Same, for `AGENT_MODEL` (it must support tool calling). |
| Chef error about the MCP server | `MCP_URL` in `AI/.env` must point to this service's port (default `http://127.0.0.1:8001/mcp`). |
| `ModuleNotFoundError: langgraph` (or `mcp`, `langchain_groq`) | `pip install -r requirements.txt` in `AI`. |
| Filters or sources missing on the website | Recipes ingested before the update: `python -m ai.ingestion.ingest --drop`. |
| `ServerSelectionTimeoutError` in the backend | MongoDB isn't running: `Start-Service MongoDB` (as Administrator). |
| Port already in use | Old containers or terminals still running: `docker ps`, then stop them. |
| Malformed recipe warnings in the AI log | Old data in Qdrant: re-run the ingest with `--drop`. |

**Security:** the Groq keys and JWT secret in the `.env` files were shared in a chat. Create new keys in the
Groq console and a new secret (`python -c "import secrets; print(secrets.token_hex(64))"`), and never commit `.env` files.
