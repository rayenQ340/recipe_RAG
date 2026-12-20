# Documentation

| Document | What it explains |
|---|---|
| [architecture.md](architecture.md) | The three services, how a request flows, the folder layout and its layers |
| [rag-pipeline.md](rag-pipeline.md) | The RAG pipeline as a LangGraph graph: retrieval, reranking, generation, check and retry, citations, judge |
| [data-and-metadata.md](data-and-metadata.md) | From cookbook PDFs to Qdrant: extraction, merging, metadata, filters |
| [mcp-and-agent.md](mcp-and-agent.md) | The MCP server, its tools, the chef agent that calls them, and how to use the server from Claude Desktop |
| [evaluation.md](evaluation.md) | Test set, metrics, the benchmark and how to read its results |
| [api.md](api.md) | Every HTTP endpoint of the backend and of the AI service |
| [decisions.md](decisions.md) | Design choices and the alternatives that were rejected |

## Course requirements, and where each one is met

| Requirement | Where |
|---|---|
| Document management: RAG | [rag-pipeline.md](rag-pipeline.md), `AI/ai/rag/` |
| Document management: metadata | [data-and-metadata.md](data-and-metadata.md), `AI/ai/knowledge_base/metadata.py` |
| Document management: citations | [rag-pipeline.md](rag-pipeline.md#citations), `AI/ai/rag/citations.py` |
| Document management: documentation | this folder, the README, docstrings in every module |
| Tool calling / MCP | [mcp-and-agent.md](mcp-and-agent.md), `AI/ai/mcp_server/`, `AI/ai/agent/` |
| LangChain / LangGraph | LangGraph pipeline `AI/ai/rag/pipeline.py`, LangGraph agent `AI/ai/agent/chef.py`, LangChain models and prompts `AI/ai/rag/llm.py`, `AI/ai/rag/prompts.py` |
| Benchmarking: retrieval and generation | [evaluation.md](evaluation.md), `AI/evaluation/` |
| Web interface | `frontend/` (Next.js) |
