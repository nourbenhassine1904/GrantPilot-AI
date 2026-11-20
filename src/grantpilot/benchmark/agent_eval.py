"""Agent benchmark: runs the LangGraph agent over MCP and scores answers with fixed rules.

Automatic metrics are string/structure checks against the dataset and the tool results.
Faithfulness, completeness and eligibility wording are left to a human (review CSV);
no LLM grades the agent.
"""

import csv
from pathlib import Path

from groq import APIError
from httpx import HTTPError
from langgraph.errors import GraphRecursionError
from mcp import Client

from grantpilot.agent import AgentResult, run_agent
from grantpilot.benchmark.dataset import Question
from grantpilot.benchmark.metrics import cited_pages, is_refusal, mean, value_present

CALLS_PER_QUESTION = (2, 3)  # tool selection + final answer, sometimes one more tool round


def agent_questions(questions: list[Question]) -> list[Question]:
    return [q for q in questions if q.agent]


CHECKS = ("tool_choice_ok", "citation_present", "pages_match", "values_correct", "refusal_ok")


def passed(row: dict) -> bool:
    """Pass rule: every applicable check is true (None = not applicable) and no unverified topic ID."""
    return "run_error" not in row and all(row[k] is not False for k in CHECKS) and not row["unverified_ids"]


def score(q: Question, result) -> dict:
    expected = q.agent
    called = [c["tool"] for c in result.tool_calls]
    source_pages = {p for s in result.sources for p in s["pages"]}
    pages = cited_pages(result.answer)
    factual = q.answerable and not expected.expect_refusal
    # An ID repeated from the question is not an invention (e.g. "topic X is not in the catalog").
    unverified = [i for i in result.unverified_ids if i not in q.question]
    row = {
        "id": q.id, "type": q.type, "question": q.question, "answer": result.answer,
        "tools": called, "tool_errors": [c["error"] for c in result.tool_calls if c["error"]],
        "tool_calls": [{"tool": c["tool"], "arguments": c["arguments"], "error": c["error"]}
                       for c in result.tool_calls],
        "source_pages": sorted(source_pages), "cited_pages": sorted(pages),
        "unverified_ids": unverified,
        "tool_choice_ok": any(t in expected.expected_tools for t in called),
        "mcp_calls": len(called), "mcp_errors": sum(1 for c in result.tool_calls if c["error"]),
        # None = not applicable to this question.
        "citation_present": (all(t in result.answer for t in expected.expected_topic_ids) and bool(pages))
        if factual else None,
        "pages_match": pages <= source_pages if factual and pages else None,
        "values_correct": all(value_present(v, result.answer) for v in expected.expected_values)
        if factual and expected.expected_values else None,
        "refusal_ok": (is_refusal(result.answer) and not unverified)
        if not factual else None,
    }
    row["passed"] = passed(row)
    return row


def rescore(questions: list[Question], saved_rows: list[dict]) -> list[dict]:
    """Re-apply the current rules to saved answers (no model call). Sources are rebuilt from pages."""
    by_id = {q.id: q for q in questions}
    rows = []
    for saved in saved_rows:
        if "run_error" in saved:
            rows.append(saved)
            continue
        calls = saved.get("tool_calls")
        if calls is None:
            # shortcut: older results stored tool names and errors separately; errors are attached to the
            # first calls (exact for the 2026-11-16 run, where every errored question had a single call).
            errors = saved["tool_errors"]
            calls = [{"tool": t, "arguments": {}, "error": errors[i] if i < len(errors) else None}
                     for i, t in enumerate(saved["tools"])]
        result = AgentResult(answer=saved["answer"], tool_calls=calls,
                             sources=[{"topic_id": "", "document": "", "pages": saved["source_pages"]}],
                             unverified_ids=saved["unverified_ids"])
        rows.append({**score(by_id[saved["id"]], result), "model_calls": saved.get("model_calls")})
    return rows


async def run_agent_benchmark(questions: list[Question], server, model) -> list[dict]:
    """`server`: StdioServerParameters (real subprocess) or an MCPServer (in-memory, tests)."""
    rows, counter = [], {"calls": 0}

    class Counting:  # counts chat-model requests (client-side retries not included)
        def bind_tools(self, tools):
            bound = model.bind_tools(tools)

            async def ainvoke(messages):
                counter["calls"] += 1
                return await bound.ainvoke(messages)
            return type("Bound", (), {"ainvoke": staticmethod(ainvoke)})()

    async with Client(server) as client:
        for q in agent_questions(questions):
            before = counter["calls"]
            try:
                row = score(q, await run_agent(client, Counting(), q.question))
            # Expected run failures are recorded so the other questions' results are kept.
            except (APIError, HTTPError, GraphRecursionError, RuntimeError, ValueError, OSError) as exc:
                row = {"id": q.id, "type": q.type, "question": q.question, "run_error": f"{type(exc).__name__}: {exc}"}
            rows.append({**row, "model_calls": counter["calls"] - before})
    return rows


def summarise(all_rows: list[dict]) -> dict:
    rows = [r for r in all_rows if "run_error" not in r]

    def rate(key):
        values = [float(r[key]) for r in rows if r[key] is not None]
        return {"rate": mean(values), "n": len(values)}

    calls = sum(r["mcp_calls"] for r in rows)
    return {
        "questions": len(all_rows),
        "run_errors": [f"{r['id']}: {r['run_error']}" for r in all_rows if "run_error" in r],
        "model_calls": sum(r.get("model_calls") or 0 for r in all_rows),
        "questions_passed": sum(1 for r in all_rows if "run_error" not in r and passed(r)),
        "tool_choice_ok": rate("tool_choice_ok"),
        "mcp_call_success": {"rate": mean([1 - r["mcp_errors"] / r["mcp_calls"] for r in rows if r["mcp_calls"]]),
                             "calls": calls, "errors": sum(r["mcp_errors"] for r in rows)},
        "citation_present": rate("citation_present"),
        "pages_match": rate("pages_match"),
        "values_correct": rate("values_correct"),
        "refusal_ok (heuristic)": rate("refusal_ok"),
        "answers_with_unverified_ids": sum(1 for r in rows if r["unverified_ids"]),
    }


def write_review_csv(rows: list[dict], path: Path) -> None:
    """Template for the human judgments that are not automated."""
    with open(path, "w", newline="", encoding="utf-8") as out:
        writer = csv.writer(out)
        writer.writerow(["id", "question", "answer", "tools", "source_pages", "auto_flags",
                         "faithful_to_sources (0/1)", "complete (0/1)", "no_eligibility_claim (0/1)", "notes"])
        for r in rows:
            flags = {k: r[k] for k in ("tool_choice_ok", "citation_present", "pages_match",
                                       "values_correct", "refusal_ok") if r.get(k) is not None}
            if "run_error" in r:
                flags = {"run_error": r["run_error"]}
            writer.writerow([r["id"], r["question"], r.get("answer", ""), " ".join(r.get("tools", [])),
                             " ".join(map(str, r.get("source_pages", []))), flags, "", "", "", ""])


def markdown_report(meta: dict, summary: dict) -> str:
    lines = ["# Agent benchmark", ""] + [f"- {k}: `{v}`" for k, v in meta.items()]
    lines += ["", "| metric | value | n |", "|---|---|---|"]
    for key, value in summary.items():
        if isinstance(value, dict):
            lines.append(f"| {key} | {value.get('rate')} | {value.get('n', value.get('calls'))} |")
        else:
            lines.append(f"| {key} | {value} | |")
    lines += ["", ("Automatic, rule-based: tool choice, MCP call success, citation presence (topic ID + page), "
              "cited pages within tool-result pages, exact dates/budgets/TRL, refusal wording (heuristic). "
              "Human review (agent_review.csv): faithfulness, completeness, absence of eligibility claims."), ""]
    return "\n".join(lines)
