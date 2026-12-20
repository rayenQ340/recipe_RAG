# Design decisions

| Decision | Why | Rejected alternative |
|---|---|---|
| **Recipes live in Qdrant only** (vector + full payload) | One source of truth for retrieval and display; no sync between two databases | Recipes in MongoDB and vectors in Qdrant: two writes per recipe, two reads per search |
| **MongoDB for users only** | Accounts are ordinary documents with a unique email index | Users in Qdrant: not what a vector database is for |
| **Hybrid retrieval with RRF** | Embeddings miss Tunisian names and typos ("kabkabou", "makroud"); keyword search misses descriptions ("creamy pudding"). RRF merges ranks, so the two scores need no calibration | Vector search alone (measured in the benchmark) |
| **Fuzzy title search in Python (rapidfuzz)** | Typo-tolerant, no extra service; 20,000 titles fit in about 1 MB | Elasticsearch or MongoDB Atlas Search: another service to run |
| **Cross-encoder reranking** | Reads query and recipe together: better ordering of the top candidates, run on about 50 pairs only | Reranking with the LLM: slower and costs tokens |
| **Pipeline as a LangGraph graph** | Each step is a node; the retrieval variants and the retry are edges, so the evaluation uses the exact same code as the app and the trace shows what ran | A fixed sequence of function calls with a hidden retry inside the generator |
| **One retry, decided by a check node** | Fixes two real failures (a wrong "no match", invalid citations) for at most one extra call | Unlimited self-correction loops: unpredictable cost and latency |
| **Numbered citations `[n]`** | Short for the model to write, easy to check, easy to link to a book page | Free-text sources, which cannot be checked |
| **Metadata by rules, not by an LLM** | Deterministic, free, testable, and any value can be fixed by hand in the recipe file | LLM tagging at ingest: costs tokens, can change between runs |
| **Judge from another model family, second key** | A model grading its own family's answers tends to be lenient; a second key keeps the judge from using the generator's rate limit | Same model as generator |
| **Judge after the response** | The user doesn't wait for it; the website polls for the score | Judging before answering: doubles the wait |
| **MCP server with read-only tools, no LLM inside** | Any MCP client can use the cookbooks safely; the client's model does the writing | Tools that generate answers: the LLM would run twice |
| **Agent discovers tools over MCP** (even in the same process) | The agent is a real MCP client: the same server serves Claude Desktop and the Inspector, and the agent could use other servers | Calling the search functions directly as LangChain tools: no MCP |
| **Browser calls only the backend** (`/api` rewrite) | One origin: httpOnly cookie, no CORS, the AI service stays internal | Browser calling the AI service: no authentication on it |
| **Stand-in models in tests** | Every test runs offline and fast, while Qdrant, LangChain, LangGraph, MCP and FastAPI run for real | Mocking whole services: tests that prove little |
