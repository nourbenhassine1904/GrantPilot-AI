"""Agent benchmark: runs the LangGraph agent over MCP and scores answers with fixed rules.

Automatic metrics are string/structure checks against the dataset and the tool results.
Faithfulness, completeness and eligibility wording are left to a human (review CSV);
no LLM grades the agent.
"""

import csv
import re
from functools import lru_cache
from pathlib import Path

from groq import APIError
from httpx import HTTPError
from langgraph.errors import GraphRecursionError
from mcp import Client

from grantpilot.agent import CITATION, DOCUMENT, TOPIC_ID, AgentResult, run_agent
from grantpilot.benchmark.dataset import Question
from grantpilot.benchmark.metrics import cited_pages, is_refusal, mean, value_present

CALLS_PER_QUESTION = (2, 3)  # tool selection + final answer, sometimes one more tool round


def agent_questions(questions: list[Question]) -> list[Question]:
    return [q for q in questions if q.agent]


CHECKS = ("tool_choice_ok", "citation_present", "pages_match", "values_correct", "refusal_ok")
# Strict rule (phase 4): cited pages must be the pages of the question's own evidence, not any page of the
# topic, and every cited (document/topic, page) must exist. Kept apart so `passed` stays comparable.
STRICT_CHECKS = (*CHECKS, "pages_exact", "refs_exist")
PDF_DIR = Path("data/raw")
CATALOG = Path("data/processed/catalog.db")
QUOTED = re.compile(r"[\"“”]([^\"“”]{20,400})[\"“”]")


@lru_cache(maxsize=1)
def topic_documents() -> dict[str, str]:
    """Topic ID -> source PDF, from the catalog (empty if absent)."""
    if not CATALOG.is_file():
        return {}
    from contextlib import closing

    from grantpilot import catalog

    with closing(catalog.open_catalog(CATALOG)) as db:
        return {r.topic_id: r.source_document for r in catalog.search_calls(db)}


@lru_cache(maxsize=8)
def page_count(document: str) -> int | None:
    import pymupdf

    path = PDF_DIR / document
    if not path.is_file():
        return None
    with pymupdf.open(path) as pdf:
        return pdf.page_count


def citation_checks(q: Question, answer: str) -> dict:
    """Field-level citation checks of one answer (None = not applicable).

    - refs_exist: every "(ref, p. N)" names an existing PDF (or a catalog topic, i.e. its PDF) and N <= its pages.
    - pages_exact: the cited pages are the pages of this question's evidence (dataset `relevant`): all of them
      for match "all", at least one for "any", and no other page. A page elsewhere in the topic is wrong.
    - quotes_verified: text quoted in the answer (20+ chars) is found on one of the pages it cites.
    """
    from grantpilot.compliance import page_text

    refs, bad_refs = [], []
    for match in CITATION.finditer(answer):
        ref = match.group(1)
        topic = next(iter(TOPIC_ID.findall(ref)), None)
        document = topic_documents().get(topic) if topic else next(iter(DOCUMENT.findall(ref)), None)
        for page in map(int, re.findall(r"\d+", match.group(2))):
            total = page_count(document) if document else None
            (refs if total and 1 <= page <= total else bad_refs).append((document or ref, page))
    expected = {(r.source, r.page) for r in q.relevant}
    cited = cited_pages(answer)
    pages_exact = None
    if q.answerable and expected and cited:
        wanted = {p for _, p in expected}
        covered = wanted & cited
        pages_exact = (covered == wanted if q.match == "all" else bool(covered)) and cited <= wanted
    quotes = []
    for match in QUOTED.finditer(answer):
        line_end = answer.find("\n", match.end())
        rest = answer[match.end(): line_end if line_end > 0 else None]
        # \s also matches the narrow no-break space models put in "p. 17"
        nearby = [(d, p) for d, p in refs if re.search(rf"pp?\.\s*{p}\b", rest)]
        if nearby:
            text = re.sub(r"\s+", " ", match.group(1)).strip()
            quotes.append(any(text in (page_text(str(PDF_DIR), d, p) or "") for d, p in nearby))
    return {
        "citations_checked": len(refs) + len(bad_refs),
        "invalid_refs": [f"{d} p.{p}" for d, p in bad_refs],
        "refs_exist": not bad_refs if refs or bad_refs else None,
        "expected_pages": sorted(p for _, p in expected),
        "pages_exact": pages_exact,
        "quotes_checked": len(quotes), "quotes_verified": sum(quotes),
    }


def passed_strict(row: dict) -> bool:
    return passed(row) and all(row.get(k) is not False for k in STRICT_CHECKS)


def passed(row: dict) -> bool:
    """Pass rule: every applicable check is true (None = not applicable) and no unverified topic ID."""
    return "run_error" not in row and all(row[k] is not False for k in CHECKS) and not row["unverified_ids"]


def score(q: Question, result) -> dict:
    expected = q.agent
    executed = [c for c in result.tool_calls if c.get("executed", True)]
    called = [c["tool"] for c in executed]
    source_pages = {p for s in result.sources for p in s["pages"]}
    pages = cited_pages(result.answer)
    factual = q.answerable and not expected.expect_refusal
    # An ID repeated from the question is not an invention (e.g. "topic X is not in the catalog").
    unverified = [i for i in result.unverified_ids if i not in q.question]
    row = {
        "id": q.id, "type": q.type, "question": q.question, "answer": result.answer,
        "tools": called, "tool_errors": [c["error"] for c in executed if c["error"]],
        "tool_calls": [{"tool": c["tool"], "arguments": c["arguments"], "error": c["error"]}
                       for c in executed],
        "source_pages": sorted(source_pages), "cited_pages": sorted(pages),
        "unverified_ids": unverified,
        "tool_choice_ok": any(t in expected.expected_tools for t in called),
        "mcp_calls": len(called), "mcp_errors": sum(1 for c in executed if c["error"]),
        # None = not applicable to this question.
        "citation_present": (all(t in result.answer for t in expected.expected_topic_ids) and bool(pages))
        if factual else None,
        "pages_match": pages <= source_pages if factual and pages else None,
        "values_correct": all(value_present(v, result.answer) for v in expected.expected_values)
        if factual and expected.expected_values else None,
        "refusal_ok": (is_refusal(result.answer) and not unverified)
        if not factual else None,
    }
    if factual:
        row.update(citation_checks(q, result.answer))
    else:
        row.update(citation_checks(q, result.answer), pages_exact=None)
    row["passed"] = passed(row)
    row["passed_strict"] = passed_strict(row)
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

    class ObservedClient:
        """Keep completed MCP exchanges even if a later model turn fails."""
        def __init__(self, client):
            self.list_tools = client.list_tools
            self.client = client
            self.calls = self.errors = 0

        async def call_tool(self, name, arguments):
            reply = await self.client.call_tool(name, arguments)
            self.calls += 1
            self.errors += int(reply.is_error)
            return reply

    async with Client(server) as client:
        for q in agent_questions(questions):
            before = counter["calls"]
            observed = ObservedClient(client)
            try:
                row = score(q, await run_agent(observed, Counting(), q.question))
            # Expected run failures are recorded so the other questions' results are kept.
            except (APIError, HTTPError, GraphRecursionError, RuntimeError, ValueError, OSError) as exc:
                row = {"id": q.id, "type": q.type, "question": q.question, "run_error": f"{type(exc).__name__}: {exc}"}
            row.update(mcp_calls=observed.calls, mcp_errors=observed.errors)
            rows.append({**row, "model_calls": counter["calls"] - before})
    return rows


def mcp_metrics(rows: list[dict]) -> dict:
    """Only observed calls count. Zero-call rows have no per-question rate."""
    counts = []
    for row in rows:
        if "tool_trace" in row:
            trace = row["tool_trace"]
            counts.append((len(trace), sum(t["is_error"] for t in trace)))
        elif "mcp_calls" in row:
            counts.append((row["mcp_calls"], row["mcp_errors"]))
    calls = sum(n for n, _ in counts)
    errors = sum(e for _, e in counts)
    rates = [1 - e / n for n, e in counts if n]
    return {"calls": calls, "errors": errors, "successes": calls - errors,
            "global_per_call": round(1 - errors / calls, 6) if calls else None,
            "mean_per_question": mean(rates), "questions_with_calls": len(rates),
            "rows": len(rows), "missing_traces": len(rows) - len(counts)}


def summarise_recordings(records: list[dict]) -> dict:
    """Keep failed-question traces and actual model counts alongside automatic scores."""
    rows = []
    for record in records:
        row = dict(record["score"]) if "score" in record else {
            "id": record["id"], "run_error": record["run_error"]}
        for key in ("model_calls", "tool_trace"):
            if key in record:
                row[key] = record[key]
        rows.append(row)
    return summarise(rows)


def summarise(all_rows: list[dict]) -> dict:
    rows = [r for r in all_rows if "run_error" not in r]

    def rate(key):
        values = [float(r[key]) for r in rows if r[key] is not None]
        return {"rate": mean(values), "n": len(values)}

    return {
        "questions": len(all_rows),
        "run_errors": [f"{r['id']}: {r['run_error']}" for r in all_rows if "run_error" in r],
        "model_calls": sum(r.get("model_calls") or 0 for r in all_rows),
        "questions_passed": sum(1 for r in all_rows if "run_error" not in r and passed(r)),
        "questions_passed_strict": sum(1 for r in all_rows if "run_error" not in r and passed_strict(r)),
        "pages_exact (strict)": rate("pages_exact"),
        "refs_exist": rate("refs_exist"),
        "quotes_verified": {"rate": mean([r["quotes_verified"] / r["quotes_checked"]
                                          for r in rows if r.get("quotes_checked")]),
                            "n": sum(r.get("quotes_checked", 0) for r in rows)},
        "tool_choice_ok": rate("tool_choice_ok"),
        "mcp_call_success": mcp_metrics(rows),
        "mcp_including_failures": mcp_metrics(all_rows),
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
        if key in ("mcp_call_success", "mcp_including_failures"):
            scope = "completed" if key == "mcp_call_success" else "including failures"
            lines += [f"| MCP {scope}, global per call | {value['global_per_call']} | {value['calls']} |",
                      f"| MCP {scope}, mean per question | {value['mean_per_question']} | {value['questions_with_calls']} |",
                      f"| MCP {scope}, errors | {value['errors']} | {value['calls']} |",
                      f"| MCP {scope}, missing traces | {value['missing_traces']} | {value['rows']} |"]
        elif isinstance(value, dict):
            lines.append(f"| {key} | {value.get('rate')} | {value.get('n', value.get('calls'))} |")
        else:
            lines.append(f"| {key} | {value} | |")
    lines += ["", ("Automatic, rule-based: tool choice, MCP call success, citation presence (topic ID + page), "
              "cited pages within tool-result pages, exact dates/budgets/TRL, refusal wording (heuristic). "
              "Human review (agent_review.csv): faithfulness, completeness, absence of eligibility claims."), ""]
    return "\n".join(lines)
