# MCP server and chef agent

## What MCP is

The **Model Context Protocol** is an open standard that lets an LLM application (the *client*) discover and
call *tools* offered by a *server*, over JSON-RPC. The server describes each tool (name, description, input
schema); the client's model decides when to call it. Any MCP client can use any MCP server: here the app's
own agent, but also Claude Desktop, Cursor or the MCP Inspector.

In this project the cookbook knowledge base is an **MCP server**, and the chef assistant is an **MCP client**.

```mermaid
flowchart LR
    user([User]) --> page["Ask the chef page"] --> backend["backend /api/chat"] --> chat["AI service /chat"]
    chat --> agent
    subgraph agent["Chef agent (LangGraph)"]
        model["agent node<br/>ChatGroq + tools"] -- "tool calls" --> tools["tools node<br/>ToolNode"]
        tools -- "results" --> model
    end
    tools -- "MCP over HTTP" --> server["MCP server /mcp"]
    desktop([Claude Desktop, Inspector...]) -- "MCP (stdio or HTTP)" --> server
    server --> kb["RAG retrieval + Qdrant"]
```

## The server

Code: `AI/ai/mcp_server/server.py` (FastMCP, from the official `mcp` Python SDK). All tools are read-only and
use no LLM: they return data, and the client's model writes the answer.

| Tool | Arguments | Returns |
|---|---|---|
| `search_recipes_by_name` | `name`, optional filters, `limit` | Recipe summaries (id, title, category, book and page, time, heat, vegetarian, ingredients) |
| `search_recipes_by_ingredients` | `ingredients` (list), optional filters, `limit` | Summaries, plus `you_have` and `you_still_need` for each recipe |
| `get_recipe` | `recipe_id` | The full recipe: ingredients with quantities, steps, servings, time, book, chapter, pages |
| `top_recipes` | `limit` | The most opened recipes |
| `list_categories` | none | Dish types and books with their number of recipes |

Filters: `category`, `vegetarian`, `max_heat` (0 to 5), `max_time_minutes`. The search tools run the same
hybrid retrieval and reranking as the website's search (`RAGPipeline.retrieve`).

It is served two ways:

- **Streamable HTTP**, inside the AI service, at `http://localhost:8001/mcp` (stateless, JSON responses).
  Requests are refused if their `Host` header is not a local or Docker name, or if they come from a web page
  other than the MCP Inspector: this protects the endpoint against DNS-rebinding attacks from websites.
- **stdio**, on its own: `python -m ai.mcp_server` (from the `AI` folder; needs Qdrant with the recipes, no
  Groq key).

## The chef agent

Code: `AI/ai/agent/chef.py`. A LangGraph graph with two nodes and a loop:

```mermaid
flowchart TD
    start([start]) --> agent
    agent -. "tool calls" .-> tools
    tools --> agent
    agent -. "final answer" .-> done([end])
```

- At each conversation turn, the agent opens an MCP session (`langchain-mcp-adapters`), **discovers the
  tools from the server**, and binds them to the chat model. It does not import any search code: plugging
  in another MCP server would give it new abilities without changing the agent.
- The `agent` node is a Groq model with tool calling (`AGENT_MODEL`); the `tools` node is LangGraph's
  `ToolNode`, which runs the calls through the MCP session.
- The system prompt makes it recommend only recipes found with the tools, open a recipe before giving its
  steps or claiming what it contains, and write each recipe's id in brackets. The reply lists the recipes it
  cites and every tool call it made; the website shows both.
- A step limit (`MAX_STEPS = 12`) stops a model that keeps calling tools; the user then gets a clear error.

Example: "My guest doesn't eat meat, I have chickpeas and harissa" leads to
`search_recipes_by_ingredients(ingredients=["chickpeas", "harissa"], vegetarian=true)`, then `get_recipe`
on the best result, then an answer citing it.

## Using the server from other MCP clients

### MCP Inspector (good for the demo)

With the AI service running:

```powershell
npx @modelcontextprotocol/inspector
```

In the page that opens, choose **Streamable HTTP**, URL `http://localhost:8001/mcp`, then **Connect**. The
**Tools** tab lists the five tools; you can call them with your own arguments.

### Claude Desktop

Claude Desktop starts local servers over stdio. Add this to its configuration file
(Settings, Developer, Edit config), with your own paths:

```json
{
  "mcpServers": {
    "tunisian-recipes": {
      "command": "C:\\path\\to\\recipe-app\\AI\\venv\\Scripts\\python.exe",
      "args": ["-m", "ai.mcp_server"],
      "env": { "PYTHONPATH": "C:\\path\\to\\recipe-app\\AI" }
    }
  }
}
```

Restart Claude Desktop; the tools appear in the chat's tools menu. Qdrant must be running.
