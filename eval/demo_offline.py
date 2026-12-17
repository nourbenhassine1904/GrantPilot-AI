"""Read-only defence check: real stdio MCP, local retrieval and scripted LangGraph."""
import asyncio
import json
import os
from pathlib import Path

from langchain_core.messages import AIMessage, ToolMessage
from mcp import Client

from grantpilot.agent import run_agent
from grantpilot.mcp_client import DEFAULT_DB, server_parameters, tool_output

TOPIC = "HORIZON-CL5-2026-09-D4-01"
OTHER = "HORIZON-CL5-2026-09-D4-03"


class RecordedBudget:
    """Replay only the two archived model turns. The tool runs again locally."""

    def __init__(self, turns):
        self.turns = iter(turns)

    def bind_tools(self, tools):
        assert len(tools) == 6
        return self

    async def ainvoke(self, messages):
        turn = next(self.turns)
        if turn["tool_calls"]:
            assert [(c["name"], c["args"]) for c in turn["tool_calls"]] == [
                ("get_funding_call", {"topic_id": TOPIC})
            ]
        else:
            assert isinstance(messages[-1], ToolMessage)
            assert json.loads(messages[-1].content)["indicative_budget"] == 15.75
        return AIMessage(content=turn["content"], tool_calls=turn["tool_calls"])


async def main():
    if not DEFAULT_DB.is_file():
        raise FileNotFoundError("Local catalogue required")
    os.environ.update(HF_HUB_OFFLINE="1", PYTHON_DOTENV_DISABLED="1", QDRANT_URL="http://127.0.0.1:6333",
                      QDRANT_COLLECTION="grantpilot_minilm_final_v1", LANGSMITH_TRACING="false",
                      LANGCHAIN_TRACING_V2="false")
    os.environ.setdefault("HF_HOME", str(Path(".cache/huggingface").resolve()))
    archive = Path("eval/final_validation/phase3/raw.jsonl")
    rows = {r["id"]: r for r in map(json.loads, archive.read_bytes().splitlines())}
    async with Client(server_parameters()) as client:
        tools = [t.name for t in (await client.list_tools()).tools]
        print("MCP stdio:", ", ".join(tools), flush=True)
        assert len(tools) == 6

        async def call(name, **params):
            reply = await client.call_tool(name, params)
            assert not reply.is_error, name
            return tool_output(reply)

        found = await call("search_funding_calls")
        assert len(found) == 4
        item = await call("get_funding_call", topic_id=TOPIC)
        assert item["indicative_budget"] == 15.75
        comparison = await call("compare_funding_calls", topic_ids=[TOPIC, OTHER])
        assert set(comparison["title"]) == {TOPIC, OTHER}
        docs = await call("list_required_documents", topic_id=TOPIC)
        assert docs["documents"]
        print("Catalogue:", len(found), "topics |", comparison["action_type"], "| documents:", len(docs["documents"]))
        for key, expected in [("elp-01", "NOT_SATISFIED"), ("elp-04", "NOT_SATISFIED"), ("elp-06", "SATISFIED")]:
            args = rows[key]["tool_trace"][0]["arguments"]
            check = await call("check_eligibility", **args)
            assert check["overall"] == expected
            print(key, expected, {c["id"]: c["status"] for c in check["criteria"]}, flush=True)
        hits = await call("search_documents", query=f"total indicative budget {TOPIC}", top_k=5)
        assert any("15.75" in h["text"] for h in hits)
        for h in hits:
            print(h["document"], h["page"], h["chunk_id"], h["text"][:75].strip())
        assert await call("search_documents", query="deadline HORIZON-CL5-2028-01-D4-01") == []
        print("Unknown topic: no passages")
        row = rows["dat-06"]
        print("REPLAY dat-06 | recorded model turns, real LangGraph and MCP")
        result = await run_agent(client, RecordedBudget(row["model_outputs"]), row["question"])
        assert result.model_calls == 2 and result.citations and not result.invalid_citations
        print(" -> ".join(step["label"] for step in result.steps))
        print(result.answer, result.citations)


if __name__ == "__main__":
    asyncio.run(main())
