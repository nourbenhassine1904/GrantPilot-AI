"""MCP client: launches the catalog server over stdio, discovers and calls its tools.

Demo without LLM:   python -m grantpilot.mcp_client
LLM tool choice:    python -m grantpilot.mcp_client --ask "Which topics close before 2027?"
Everything goes through the MCP protocol; the catalog is never imported here.
"""

import argparse
import asyncio
import json
import logging
import os
import sys
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from mcp import Client
from mcp.client.stdio import StdioServerParameters, get_default_environment

from grantpilot.config import Settings

DEFAULT_DB = Path("data/processed/catalog.db")
log = logging.getLogger("grantpilot.mcp")
SYSTEM = (
    "You answer questions about Horizon Europe funding topics. Call the catalog tool(s) needed "
    "to answer; never invent topic IDs, dates or budgets."
)


# The SDK passes only a safe whitelist (PATH, TEMP, ...) to the server; add the server's own settings
# so a shell override (e.g. QDRANT_URL) reaches it. GROQ_API_KEY is not needed there and is not passed.
SERVER_ENV = ("QDRANT_URL", "QDRANT_COLLECTION", "QDRANT_API_KEY", "HF_HOME", "HF_HUB_OFFLINE",
              "PYTHON_DOTENV_DISABLED")


def server_parameters(db_path: Path = DEFAULT_DB) -> StdioServerParameters:
    env = get_default_environment() | {k: os.environ[k] for k in SERVER_ENV if k in os.environ}
    if os.getenv("GRANTPILOT_MODE") == "live" or os.getenv("GRANTPILOT_PROVIDER") == "ollama":
        # Local tools already receive the index settings and need no model credentials.
        env["PYTHON_DOTENV_DISABLED"] = "1"
    return StdioServerParameters(
        command=sys.executable, args=["-m", "grantpilot.mcp_server", "--db", str(Path(db_path).resolve())],
        env=env,
    )


def tool_output(result) -> Any:
    """Structured result of a tool call, or its error text."""
    if result.is_error:
        return {"error": " ".join(getattr(block, "text", "") for block in result.content)}
    data = result.structured_content
    return data["result"] if isinstance(data, dict) and set(data) == {"result"} else data


class SessionUnavailable(RuntimeError):
    """The persistent MCP session could not be opened (the cause's type is in the message)."""


class PersistentSession:
    """One MCP client session shared by all requests of a long-running process (the API).

    anyio requires a Client to be entered and exited by the same task, so a dedicated owner task keeps
    it open; request tasks only send calls over it (MCP multiplexes concurrent requests by JSON-RPC id).
    If the session dies (e.g. the server subprocess exits), the next `get()` opens a new one.
    """

    def __init__(self, connect: Callable[[], Client],
                 warmup: Callable[[Client], Awaitable[Any]] | None = None) -> None:
        self._connect, self._warmup = connect, warmup
        self._task: asyncio.Task | None = None
        self._client: Client | None = None
        self._ready = self._stop = None
        self.error: BaseException | None = None
        self._warm = False
        self.starts = 0  # successful openings, for tests and /health

    def start(self) -> None:
        """Open the session in the background if it is not open or opening (no await: race-free)."""
        if self._task is None or self._task.done():
            self.error, self._ready, self._stop = None, asyncio.Event(), asyncio.Event()
            self._task = asyncio.create_task(self._own())

    async def _own(self) -> None:
        try:
            async with self._connect() as client:
                self._warm = False
                self._warm_failed = False
                self._client = client
                self.starts += 1
                self._ready.set()
                if self._warmup is not None:
                    started = time.perf_counter()
                    result = await self._warmup(client)
                    if getattr(result, "is_error", False):
                        self._warm_failed = True
                        log.warning("Document search failed to warm up; catalog tools remain available")
                        await self._stop.wait()
                        return
                    log.info("MCP warm-up done in %.1f s", time.perf_counter() - started)
                self._warm = True
                await self._stop.wait()
        except Exception as exc:  # noqa: BLE001 - supervisor boundary: kept and reported by get()/status()
            self.error = exc
            log.warning("MCP session closed by %s", type(exc).__name__)
        finally:
            self._client = None
            self._ready.set()  # wake waiters so they see the failure

    async def get(self) -> Client:
        self.start()
        await self._ready.wait()
        if self._client is None:
            name = type(self.error).__name__ if self.error else "closed"
            raise SessionUnavailable(f"MCP server unavailable ({name}); it will be restarted on the next request.")
        return self._client

    def status(self) -> str:
        if self._client is not None:
            if self._warm_failed:
                return "degraded (document search)"
            return "ready" if self._warm else "starting"
        if self._task is not None and not self._task.done():
            return "starting"
        return f"error ({type(self.error).__name__})" if self.error else "stopped"

    async def close(self) -> None:
        if self._task is not None and not self._task.done():
            self._stop.set()
            await self._task


def warm_document_search(client: Client):
    """Load MiniLM and the BM25 index once, at startup, instead of on the first user question."""
    return client.call_tool("search_documents", {"query": "warm-up", "top_k": 1})


def show(title: str, data: Any) -> None:
    print(f"\n=== {title} ===")
    print(json.dumps(data, ensure_ascii=False, indent=2))


async def demo(client: Client) -> None:
    tools = (await client.list_tools()).tools
    print("Tools:", ", ".join(tool.name for tool in tools))
    for tool in tools:
        print(f"- {tool.name}({', '.join(tool.input_schema.get('properties', {}))})")

    found = tool_output(await client.call_tool("search_funding_calls", {"keyword": "energy"}))
    print("\n=== search_funding_calls(keyword='energy') ===")
    for call in found:
        print(f"{call['topic_id']} | deadline {call['deadline']} | EUR {call['indicative_budget']} M "
              f"| pages {call['source_pages']} | {call['title'][:60]}")

    record = tool_output(await client.call_tool("get_funding_call", {"topic_id": found[0]["topic_id"]}))
    print(f"\n=== get_funding_call({found[0]['topic_id']!r}) ===")
    print(f"{record['title']}\n{record['domain']} | {record['action_type']} | "
          f"{record['opening_date']} -> {record['deadline']}")
    for evidence in record["evidence_quotes"]:
        if evidence["field"] == "requirements":
            print(f"  - p.{evidence['page']}: {evidence['quote'][:110]}")

    ids = [call["topic_id"] for call in found[:2]]
    compared = tool_output(await client.call_tool("compare_funding_calls", {"topic_ids": ids}))
    show(f"compare_funding_calls({ids})", {
        field: compared[field] for field in ("action_type", "deadline", "indicative_budget")
    })


async def tool_specs(client: Client) -> list[dict]:
    """MCP tool listing in the function-calling format accepted by `bind_tools`."""
    return [
        {"type": "function", "function": {
            "name": tool.name, "description": tool.description or "", "parameters": tool.input_schema,
        }}
        for tool in (await client.list_tools()).tools
    ]


async def ask_with_tools(client: Client, question: str, model) -> tuple[str, list[dict]]:
    """Let the chat model pick MCP tools for a question, then run its calls over MCP."""
    bound = model.bind_tools(await tool_specs(client))
    reply = await bound.ainvoke([("system", SYSTEM), ("human", question)])
    calls = []
    for call in reply.tool_calls:
        result = await client.call_tool(call["name"], call["args"])
        calls.append({"tool": call["name"], "arguments": call["args"], "result": tool_output(result)})
    return reply.content, calls


def groq_model(settings: Settings):
    if not settings.groq_api_key:
        raise ValueError("GROQ_API_KEY is required for --ask; the demo without --ask needs no key.")
    from langchain_groq import ChatGroq

    # Bounded: 2 SDK retries, which honour Retry-After on 429; then the API reports the 429 to the user.
    return ChatGroq(model=settings.groq_model, api_key=settings.groq_api_key, temperature=0, timeout=60,
                    max_retries=2)


async def run(args: argparse.Namespace) -> None:
    from grantpilot.llm import chat_model
    model = chat_model(Settings.from_env()) if args.ask else None
    async with Client(server_parameters(args.db)) as client:
        if model is None:
            await demo(client)
            return
        text, calls = await ask_with_tools(client, args.ask, model)
        if not calls:
            print(f"The model chose no tool. Reply: {text}")
        for call in calls:
            show(f"LLM chose {call['tool']}({json.dumps(call['arguments'], ensure_ascii=False)})", call["result"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="grantpilot.mcp_client", description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--ask", help="Question for which the configured model picks the MCP tools")
    args = parser.parse_args(argv)
    if not args.db.is_file():
        print(f"Error: catalog not found: {args.db}. Run: python -m grantpilot catalog import", file=sys.stderr)
        return 1
    try:
        asyncio.run(run(args))
    except (ValueError, OSError, RuntimeError) as exc:
        print(f"Error ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
