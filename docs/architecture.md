# Architecture

## Three services

```mermaid
flowchart TB
    browser([Browser])
    subgraph frontend["frontend: Next.js, port 3000"]
        pages["Home, log in, sign up<br/>Recipes: top 10 + search<br/>Recipe page, Ask the chef"]
    end
    subgraph backend["backend: FastAPI, port 8000"]
        auth["Auth: sign up, log in<br/>JWT in an httpOnly cookie"]
        gateway["Gateway: checks the login,<br/>forwards to the AI service"]
    end
    subgraph ai["AI service: FastAPI, port 8001"]
        rag["RAG pipeline<br/>(LangGraph)"]
        agent["Chef agent<br/>(LangGraph, MCP client)"]
        mcp["MCP server<br/>/mcp"]
        judge["LLM judge"]
    end
    mongo[(MongoDB<br/>users only)]
    qdrant[(Qdrant<br/>recipes + vectors + metadata)]
    groq{{Groq API<br/>key 1: generator, agent<br/>key 2: judge}}

    browser --> frontend
    frontend -- "/api/* (same origin, cookie)" --> backend
    auth --> mongo
    gateway -- "HTTP, internal" --> ai
    rag --> qdrant
    mcp --> rag
    agent -- "MCP over HTTP" --> mcp
    rag --> groq
    agent --> groq
    judge --> groq
```

- **frontend** only talks to the backend. Next.js forwards `/api/*` to it, so the browser sees one origin:
  the login cookie works and no CORS setup is needed.
- **backend** owns users (MongoDB) and authentication. Every recipe, search and chat route requires a
  logged-in user, then forwards the call to the AI service. It never touches recipes itself.
- **AI service** owns the knowledge base (Qdrant) and every model. It is internal: only the backend
  calls its REST API. Its MCP endpoint can also be used by local MCP clients (see [mcp-and-agent.md](mcp-and-agent.md)).

## A search, step by step

```mermaid
sequenceDiagram
    participant B as Browser
    participant F as Backend
    participant A as AI service
    participant Q as Qdrant
    participant G as Groq
    B->>F: POST /api/search {mode, query or ingredients, filters}
    F->>F: check the login cookie
    F->>A: POST /search
    A->>Q: vector search + keyword search (with filters)
    A->>A: RRF fusion, rerank, ingredient fit, top 5
    A->>G: generator (key 1): answer with [n] citations
    A->>A: check node: retry once if the answer is wrong
    A-->>F: answer, recipes, citations, pipeline trace
    F-->>B: same
    A->>G: judge (key 2), after the response
    B->>F: GET /api/judgements/{id} (every 2 s)
    F->>A: GET /judgements/{id}
```

## Folder layout and layers

```
AI/ai/
  config.py, schemas.py      settings (AI/.env) and every data shape (Pydantic)
  factory.py                 the only place that builds and wires components
  knowledge_base/            Qdrant: collection setup, reads and writes, metadata rules
  rag/                       pure RAG logic: retrievers, fusion, reranker, prompts, LLM layer,
                             generator, judge, citations, the LangGraph pipeline
  agent/                     the chef: a LangGraph tool-calling agent (MCP client)
  mcp_server/                the MCP server (tools over the knowledge base)
  services/                  use cases called by the API: recipes, search + background judging
  api/app.py                 HTTP API (REST + /mcp)
  ingestion/                 offline scripts: PDFs -> JSON -> Qdrant
AI/evaluation/               test set, retrieval and generation evaluation, benchmark
backend/app/
  core/ db/ schemas/ repositories/ services/ api/
frontend/src/
  app/ (pages), components/, hooks/, lib/ (API client, types, display helpers)
```

Dependencies point inwards: `api` -> `services` -> `rag` / `agent` -> `knowledge_base`. The RAG code never
imports FastAPI; models are injected through `factory.py`, which is why every test can swap Groq and the
Hugging Face models for stand-ins and run everything else for real.
