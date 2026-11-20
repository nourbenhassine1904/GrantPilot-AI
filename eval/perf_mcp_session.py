"""Latency of /ask outside Groq generation: per-request MCP subprocess (before) vs persistent session (after).

Real components: MCP server subprocess, Qdrant, MiniLM, BM25, LangGraph agent, FastAPI routes.
Only the chat model is scripted (it calls search_documents, then answers), so no Groq call is made
and the measured /ask time excludes generation.

    python eval/perf_mcp_session.py --mode after --requests 5 --out eval/results/perf/after.json
"""

import argparse
import json
import os
import platform
import time
from pathlib import Path

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from mcp import Client

from grantpilot import api
from grantpilot.agent import run_agent
from grantpilot.config import Settings
from grantpilot.mcp_client import (
    PersistentSession,
    server_parameters,
    warm_document_search,
)

QUESTIONS = [
    "What is the page limit for proposals?",
    "Which TRL must HORIZON-CL5-2026-09-D4-01 projects reach?",
    "What is the maximum funding rate for Innovation Actions?",
    "Can the Joint Research Centre participate in the consortium?",
    "How is the lump sum contribution defined?",
    "What is the total indicative budget of HORIZON-CL5-2027-02-D3-24?",
    "Are entities controlled by China eligible?",
]


class SearchThenAnswer:
    """Scripted chat model: one search_documents call, then a final answer (no Groq)."""

    def __init__(self, query: str):
        self.replies = [
            AIMessage(content="", tool_calls=[{"name": "search_documents", "args": {"query": query, "top_k": 5},
                                                "id": "1"}]),
            AIMessage(content="Scripted answer (general_annexes.pdf, p. 1)."),
        ]

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages):
        return self.replies.pop(0)


def scripted_factory():
    queue = iter(QUESTIONS * 10)
    return lambda: SearchThenAnswer(next(queue))


def per_request_runner(db_path: Path):
    """The behaviour before the fix: a new MCP subprocess (and MiniLM + BM25 load) for each question."""
    factory = scripted_factory()

    async def runner(question: str):
        async with Client(server_parameters(db_path)) as client:
            return await run_agent(client, factory(), question)
    return runner


def measure(mode: str, db_path: Path, requests: int) -> dict:
    out = {"mode": mode, "qdrant_url": Settings.from_env().qdrant_url, "requests": requests,
           "platform": platform.platform(), "python": platform.python_version()}
    t0 = time.perf_counter()
    if mode == "after":
        session = PersistentSession(lambda: Client(server_parameters(db_path)), warmup=warm_document_search)
        app = api.create_app(db_path, api.mcp_agent_runner(session, scripted_factory()), session=session)
    else:
        session, app = None, api.create_app(db_path, per_request_runner(db_path))
    with TestClient(app) as client:
        out["api_startup_s"] = round(time.perf_counter() - t0, 3)
        if session is not None:
            # MCP init = subprocess + handshake; then the startup warm-up loads MiniLM and builds BM25.
            t = time.perf_counter()
            client.portal.call(session.get)
            out["mcp_session_ready_s"] = round(time.perf_counter() - t, 3)
            t = time.perf_counter()
            assert client.portal.call(_wait_warm, session)
            out["warmup_remaining_s"] = round(time.perf_counter() - t, 3)
        timings = []
        for i in range(requests):
            t = time.perf_counter()
            response = client.post("/ask", json={"question": QUESTIONS[i % len(QUESTIONS)]})
            timings.append(round(time.perf_counter() - t, 3))
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["tool_calls"][0]["tool"] == "search_documents" and not body["tool_calls"][0]["error"]
        out["ask_s"] = timings
        if session is not None:
            searches = []
            for q in QUESTIONS[:requests]:
                t = time.perf_counter()
                result = client.portal.call(_search, session, q)
                searches.append(round(time.perf_counter() - t, 3))
                assert not result.is_error
            out["search_documents_s"] = searches
    out["shutdown_total_s"] = round(time.perf_counter() - t0, 3)
    return out


async def _wait_warm(session: PersistentSession) -> bool:
    """The warm-up runs right after the session opens; a search waits behind it, so time one tiny call."""
    client = await session.get()
    result = await client.call_tool("search_documents", {"query": "warm-up check", "top_k": 1})
    return not result.is_error


async def _search(session: PersistentSession, query: str):
    return await (await session.get()).call_tool("search_documents", {"query": query, "top_k": 5})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["before", "after"], required=True)
    parser.add_argument("--requests", type=int, default=5)
    parser.add_argument("--db", type=Path, default=api.DEFAULT_DB)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    result = measure(args.mode, args.db, args.requests)
    text = json.dumps(result, indent=2)
    print(text)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
