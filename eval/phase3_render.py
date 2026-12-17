"""Replay completed AgentResult objects through FastAPI without new inference."""
import json
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from grantpilot.agent import AgentResult
from grantpilot.api import create_app

root = Path("eval/final_validation/phase3")
records = [json.loads(line) for line in (root / "raw.jsonl").read_bytes().splitlines()]
by_question = {r["question"]: r for r in records if r["answer"]}


async def recorded(question):
    return AgentResult(**by_question[question]["result"])


with TestClient(create_app(agent_runner=recorded)) as client:
    output = {}
    for question, row in by_question.items():
        response = client.post("/ask", json={"question": question})
        assert response.status_code == 200
        data = response.json()
        assert data["answer"] == row["answer"]
        for field in ["sources", "citations", "tool_calls", "steps", "model_calls"]:
            assert data[field] == row["result"][field]
        output[row["id"]] = data
subprocess.run(["node", "phase3-render.mjs"], cwd="frontend", input=json.dumps(output).encode(), check=True)
