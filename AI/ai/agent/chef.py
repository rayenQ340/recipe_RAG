"""
The chef assistant: a tool-calling agent built with LangGraph, whose tools come from the MCP server.

    START -> agent --(tool calls?)--> tools -> agent -> ... -> END
                   \--(no tool call: final answer)--------------> END

  agent   a LangChain chat model (Groq) with the MCP tools bound: it decides which tool to call, or answers
  tools   LangGraph's ToolNode runs the calls through the MCP client session (langchain-mcp-adapters)

The agent is an MCP CLIENT: it does not import the search code, it discovers the tools from the server at the
start of each conversation turn. Any other MCP server could be plugged in the same way.
"""
import json
import re
from collections.abc import Callable, Iterator
from contextlib import AbstractAsyncContextManager

import groq
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_mcp_adapters.tools import load_mcp_tools
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from mcp import ClientSession

from ai.rag.llm import LLMError, to_llm_error
from ai.schemas import ChatMessage, ChatReply, Recipe, RecipeSummary, ToolCall

# Opens a session with the MCP server (over HTTP in the app, in memory in tests).
SessionFactory = Callable[[], AbstractAsyncContextManager[ClientSession]]

MAX_STEPS = 12  # graph steps per turn (each tool round trip is 2): stops a model that loops

SYSTEM_PROMPT = """You are the chef assistant of a Tunisian recipe app. You help the user decide what to cook.

You can only recommend recipes found with your tools (the app's cookbooks). Never invent a recipe.
- Use search_recipes_by_ingredients when the user says what they have, search_recipes_by_name for a dish or
  an idea, and the filters (vegetarian, max_heat, max_time_minutes, category) for their constraints.
- Open a recipe with get_recipe before giving quantities or steps, or before claiming what it contains
  (for example that it has no meat).
- When you mention a recipe, write its id in square brackets right after its name, e.g. "Makroudh [tn_021]".
  The app turns it into a link with the book and page.
- If nothing fits, say so and suggest the closest recipes.
Answer in the user's language, briefly and warmly. Use short paragraphs or lists."""

RECIPE_ID = re.compile(r"\[([a-z0-9_]+)\]")


def build_agent_graph(model: BaseChatModel, tools: list):
    """The ReAct-style loop as an explicit LangGraph graph."""
    bound = model.bind_tools(tools)

    async def agent(state: MessagesState) -> dict:
        return {"messages": [await bound.ainvoke(state["messages"])]}

    graph = StateGraph(MessagesState)
    graph.add_node("agent", agent)
    graph.add_node("tools", ToolNode(tools))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")
    return graph.compile()


class ChefAgent:
    def __init__(self, model: BaseChatModel, open_session: SessionFactory):
        self._model = model
        self._open_session = open_session

    async def chat(self, messages: list[ChatMessage]) -> ChatReply:
        history: list[BaseMessage] = [SystemMessage(content=SYSTEM_PROMPT)] + [
            HumanMessage(content=m.content) if m.role == "user" else AIMessage(content=m.content) for m in messages]
        error: LLMError | None = None
        async with self._open_session() as session:
            tools = await load_mcp_tools(session)
            graph = build_agent_graph(self._model, tools)
            try:
                state = await graph.ainvoke({"messages": history}, {"recursion_limit": MAX_STEPS})
            except GraphRecursionError:
                error = LLMError("The chef took too many steps without answering. Try a more precise question.")
            except groq.APIError as exc:
                error = to_llm_error(exc, getattr(self._model, "model_name", "agent"))
        if error:  # raised outside the MCP session, so it isn't wrapped in the session's exception group
            raise error
        return to_reply(state["messages"][len(history):])


def to_reply(new_messages: list[BaseMessage]) -> ChatReply:
    """The final answer, the tools that were called, and the recipes the answer cites."""
    calls = [ToolCall(tool=c["name"], args=c["args"])
             for m in new_messages if isinstance(m, AIMessage) for c in m.tool_calls]
    seen: dict[str, RecipeSummary] = {}
    for m in new_messages:
        if isinstance(m, ToolMessage):
            for item in _json_objects(m):
                _collect_recipes(item, seen)
    reply = new_messages[-1].content if new_messages else ""
    reply = reply if isinstance(reply, str) else " ".join(p.get("text", "") for p in reply if isinstance(p, dict))
    cited = list(dict.fromkeys(i for i in RECIPE_ID.findall(reply) if i in seen))
    return ChatReply(reply=reply.strip(), recipes=[seen[i] for i in cited], tool_calls=calls)


def _json_objects(message: ToolMessage) -> Iterator:
    """Tool results arrive as text blocks holding JSON (MCP's text content)."""
    blocks = message.content if isinstance(message.content, list) else [message.content]
    for block in blocks:
        text = block.get("text", "") if isinstance(block, dict) else str(block)
        try:
            yield json.loads(text)
        except (json.JSONDecodeError, TypeError):
            continue


def _collect_recipes(item, seen: dict[str, RecipeSummary]) -> None:
    """Finds every recipe in a tool result (a list of summaries, a full recipe, or {"result": [...]})."""
    if isinstance(item, list):
        for sub in item:
            _collect_recipes(sub, seen)
    elif isinstance(item, dict):
        if "id" in item and "title" in item:
            seen[item["id"]] = _summary(item, seen.get(item["id"]))
        for value in item.values():
            if isinstance(value, (list, dict)):
                _collect_recipes(value, seen)


def _summary(item: dict, previous: RecipeSummary | None) -> RecipeSummary:
    """A RecipeSummary from a summary dict, or from a full recipe returned by get_recipe."""
    if "source" in item and "ingredients" in item and "steps" not in item:
        return RecipeSummary.model_validate(item)
    summary = RecipeSummary.from_recipe(Recipe.model_validate(item))  # a full recipe (get_recipe)
    if previous:  # keep what an ingredient search said the user has / needs
        summary = summary.model_copy(update={"you_have": previous.you_have, "you_still_need": previous.you_still_need})
    return summary
