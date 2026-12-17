"""Only fixtures and frozen questions. No model invocation."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from eval import ollama_benchmark as bench
from grantpilot.llm import LocalError


def test_frozen_local_subsets():
    runs = [bench.plan(stage) for stage in ("smoke", "tools", "pilot", "full")]
    assert [len(group) for group in runs] == [1, 6, 10, 50]
    assert len(set(bench.TARGETS.values())) == 6
    assert all({q.id for q in a} <= {q.id for q in b} for a, b in zip(runs, runs[1:]))
    assert all(bench.TARGETS[q.id] in q.agent.expected_tools for q in runs[1])


def test_preserve_completed_row_on_resume(tmp_path, monkeypatch):
    questions = bench.plan("smoke")
    bench.check_run(tmp_path, {"digest": "a"})
    with pytest.raises(ValueError):
        bench.check_run(tmp_path, {"digest": "b"})
    q = questions[0]
    path = tmp_path / "dat-06.json"
    bench.save(path, {"id": q.id, "question": q.question, "run_error": "timeout"})
    before = path.read_bytes()
    monkeypatch.setattr(bench, "inventory", lambda s: {})
    monkeypatch.setattr(bench, "metadata", lambda s, entry: {"digest": "a"})
    monkeypatch.setattr(bench, "chat_model", lambda s: pytest.fail("Duplicate inference"))
    code = asyncio.run(bench.run("smoke", questions, tmp_path, SimpleNamespace(provider="ollama")))
    assert code and path.read_bytes() == before
    summary = json.loads((tmp_path / "summary_smoke.json").read_bytes())
    assert summary["errors"] == {"timeout": 1} and summary["answered"] == 0


def test_interrupted_row_and_provider_failure(tmp_path, monkeypatch):
    qs = bench.plan("tools")
    (tmp_path / "dat-06.tmp").write_text("{")
    assert bench.report(tmp_path, qs)["pending"] == 6

    async def fail(*args):
        raise LocalError("tool")

    monkeypatch.setattr(bench, "run_agent", fail)
    row = asyncio.run(bench.measure(None, None, qs[0]))
    assert row["run_error"] == "tool" and "score" not in row and row["latency_s"] >= 0
