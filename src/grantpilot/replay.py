"""Fixed dat-06 replay. Only the model turns are recorded."""

import json
from pathlib import Path

from langchain_core.messages import AIMessage, ToolMessage

ARCHIVE = Path("eval/final_validation/phase3/raw.jsonl")
TOPIC = "HORIZON-CL5-2026-09-D4-01"


class RecordedBudget:
    def __init__(self, turns):
        self.turns = iter(turns)

    def bind_tools(self, tools):
        if len(tools) != 6:
            raise ValueError("Unexpected MCP configuration")
        return self

    async def ainvoke(self, messages):
        turn = next(self.turns, None)
        if not turn:
            raise ValueError("Replay ended unexpectedly")
        if turn["tool_calls"]:
            if [(c["name"], c["args"]) for c in turn["tool_calls"]] != [
                ("get_funding_call", {"topic_id": TOPIC})
            ]:
                raise ValueError("Unexpected recorded tool")
        elif (not isinstance(messages[-1], ToolMessage)
              or json.loads(messages[-1].content).get("indicative_budget") != 15.75):
            raise ValueError("Budget evidence changed")
        return AIMessage(content=turn["content"], tool_calls=turn["tool_calls"])


def recorded_budget():
    for row in map(json.loads, ARCHIVE.read_bytes().splitlines()):
        if row["id"] == "dat-06":
            return row["question"], RecordedBudget(row["model_outputs"])
    raise ValueError("Missing dat-06")
