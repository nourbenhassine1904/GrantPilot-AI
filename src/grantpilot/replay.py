"""Offline replay: recorded model turns, fresh MCP tool execution through the same LangGraph agent.

Only the model's outputs come from the archive. Tools run again on the local catalog and index, and the
citation checks run on the fresh evidence, so a changed catalog shows up as warnings, not as hidden drift.
"""

import json
from functools import cache
from pathlib import Path

from langchain_core.messages import AIMessage, ToolMessage

ARCHIVE = Path("eval/final_validation/phase3/raw.jsonl")
PROTOCOL = ARCHIVE.with_name("protocol.json")
TOPIC = "HORIZON-CL5-2026-09-D4-01"
DEFAULT_ID = "dat-06"


class RecordedModel:
    """Returns the archived turns in order; refuses to run past them."""

    def __init__(self, turns, check=None):
        self.turns = iter(turns)
        self.check = check

    def bind_tools(self, tools):
        if len(tools) != 6:
            raise ValueError("Unexpected MCP configuration")
        return self

    async def ainvoke(self, messages):
        turn = next(self.turns, None)
        if not turn:
            raise ValueError("Replay ended unexpectedly")
        if self.check:
            self.check(turn, messages)
        return AIMessage(content=turn["content"], tool_calls=turn["tool_calls"])


def _budget_check(turn, messages):
    """dat-06 keeps its stricter historical guard: same tool, same budget evidence."""
    if turn["tool_calls"]:
        if [(c["name"], c["args"]) for c in turn["tool_calls"]] != [("get_funding_call", {"topic_id": TOPIC})]:
            raise ValueError("Unexpected recorded tool")
    elif (not isinstance(messages[-1], ToolMessage)
          or json.loads(messages[-1].content).get("indicative_budget") != 15.75):
        raise ValueError("Budget evidence changed")


@cache
def _rows() -> dict[str, dict]:
    rows = (json.loads(line) for line in ARCHIVE.read_bytes().splitlines() if line.strip())
    # Runs stopped by the input guard or campaign cap never produced a complete answer: not replayable.
    return {r["id"]: r for r in rows if not r.get("error") and r.get("model_outputs")}


@cache
def recording() -> dict:
    protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    return {"model": protocol["model"], "provider": "groq", "recorded_utc": protocol["created_utc"],
            "archive": ARCHIVE.as_posix()}


def scenarios() -> list[dict]:
    return [{"id": r["id"], "question": r["question"], "model_turns": len(r["model_outputs"])}
            for r in _rows().values()]


def recorded(scenario_id: str = DEFAULT_ID) -> tuple[str, RecordedModel]:
    row = _rows().get(scenario_id)
    if row is None:
        raise KeyError(scenario_id)
    check = _budget_check if scenario_id == DEFAULT_ID else None
    return row["question"], RecordedModel(row["model_outputs"], check)


def recorded_budget():
    return recorded(DEFAULT_ID)


if __name__ == "__main__":  # self-check: every listed scenario loads with its recorded turns
    assert scenarios() and all(recorded(s["id"])[0] == s["question"] for s in scenarios())
    print(recording(), *(f"{s['id']}: {s['question']}" for s in scenarios()), sep="\n")
