# HTTP API

Interactive documentation of each service: http://localhost:8000/docs (backend) and
http://localhost:8001/docs (AI service).

## Backend (`:8000`), used by the website

All routes except sign up, log in and health need the `access_token` cookie (set at log in) or an
`Authorization: Bearer <token>` header. Without it: `401`.

| Method and path | Body / query | Returns |
|---|---|---|
| `POST /api/auth/register` | `{name, email, password}` | `201` user; logs in (sets the cookie) |
| `POST /api/auth/login` | `{email, password}` | user; sets the cookie |
| `POST /api/auth/logout` | | `204`; clears the cookie |
| `GET /api/auth/me` | | the logged-in user |
| `GET /api/recipes/top` | `?limit=10` | recipe cards, most opened first |
| `GET /api/recipes/facets` | | `{categories, books}` with counts |
| `GET /api/recipes/{id}` | | full recipe; counts a view |
| `POST /api/search` | see below | answer, recipes, citations, trace |
| `GET /api/judgements/{query_id}` | | judge status and scores |
| `POST /api/chat` | `{messages: [{role, content}]}` | `{reply, recipes, tool_calls}` |
| `GET /api/health` | | backend status and the AI service's |

Search body:

```json
{"mode": "ingredients", "ingredients": ["eggs", "harissa"],
 "filters": {"vegetarian": true, "max_heat": 3, "max_time_minutes": 45, "category": "egg dish"}}
```

or `{"mode": "name", "query": "makroud"}`. Filters are optional.

Errors keep the AI service's status: `422` invalid request, `502` language model unavailable (Groq key,
model or rate limit), `503` AI service not running.

## AI service (`:8001`), internal

The same paths without `/api` (`/recipes/top`, `/recipes/facets`, `/recipes/{id}`, `POST /recipes/{id}/views`,
`/search`, `/judgements/{id}`, `/chat`, `/health`), plus:

| Path | What |
|---|---|
| `POST /mcp` | MCP endpoint (Streamable HTTP, JSON-RPC). See [mcp-and-agent.md](mcp-and-agent.md) |
