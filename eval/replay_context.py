"""Count archived MCP contexts with the local tokenizer, without constructing a chat client."""
import asyncio
import json

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_groq.chat_models import _convert_message_to_dict
from mcp import Client
from transformers import AutoTokenizer

from grantpilot import agent
from grantpilot.mcp_client import server_parameters, tool_specs
from phase3_generation import RAW, TOKENIZER, count, rows


def context(row, compact):
    messages = [SystemMessage(agent.SYSTEM), HumanMessage(row["question"])]
    remaining = agent.TOOL_CHARS
    seen = set()
    for turn, trace in zip(row["model_outputs"], row["tool_trace"], strict=True):
        call, = turn["tool_calls"]
        assert trace["tool"] == call["name"] and not trace["is_error"]
        messages.append(AIMessage(content=turn["content"], tool_calls=[call]))
        output = trace["output"]
        if compact and trace["tool"] == "search_documents":
            output = agent.select_passages(output, seen, remaining)
            assert output
        content = json.dumps(output, ensure_ascii=False, separators=(",", ":") if compact else None)
        remaining -= len(content)
        messages.append(ToolMessage(content, tool_call_id=call["id"], name=trace["tool"]))
    return [_convert_message_to_dict(m) for m in messages]


async def main():
    tok = AutoTokenizer.from_pretrained(TOKENIZER, local_files_only=True, trust_remote_code=False)
    async with Client(server_parameters()) as client:
        tools = await tool_specs(client)
    checked = 0
    for row in rows(RAW):
        if not str(row["error"]).startswith("input guard"):
            continue
        before, after = [count(tok, dict(messages=context(row, compact), tools=tools)) for compact in (False, True)]
        print(row["id"], before, "->", after, "(including margin)")
        assert row["error"] == f"input guard ({before} including margin)" and after <= 4900
        checked += 1
    assert checked == 3


if __name__ == "__main__":
    asyncio.run(main())
