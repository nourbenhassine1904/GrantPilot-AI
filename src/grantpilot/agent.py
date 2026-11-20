"""LangGraph agent: Groq picks MCP catalog tools, reads their results, then answers.

    START -> model --(tool calls?)--> tools -> model -> ... -> END

Run: python -m grantpilot.agent "Which topics close before 2027?"
Sources are printed from the tool results by code, never from the model's text.
"""

import argparse
import asyncio
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import tools_condition
from mcp import Client

from grantpilot.compliance import ANNEXES
from grantpilot.config import Settings
from grantpilot.mcp_client import (
    DEFAULT_DB,
    groq_model,
    server_parameters,
    tool_output,
    tool_specs,
)

SYSTEM = """You are GrantPilot, an assistant for Horizon Europe funding topics.
Rules:
- For questions about specific topics or calls (dates, budgets, requirements), call the catalog tools.
- For questions about programme rules or document content (eligibility rules, funding rates, page limits,
  evaluation, TRL definitions, topic scope), call search_documents and cite passages as (document, p. N),
  e.g. (general_annexes.pdf, p. 31). Use only what the passages actually say.
- State only facts present in tool results; cite each fact as (topic_id, p. N), where N is a page listed for
  that exact field in field_pages, or the page of that field's evidence_quotes entry. Never cite a page only
  because it appears in source_pages, and never pick the first page of a list by default.
  Never cite JSON field names, list indexes or 【】 markers.
- A call ID (e.g. HORIZON-CL5-2026-09) groups several topics; a topic ID adds a suffix (e.g. HORIZON-CL5-2026-09-D4-01).
  get_funding_call accepts topic IDs only. For a question about a call, use search_funding_calls with the call ID
  as keyword. If a tool returns an error, read it and retry with what it suggests before answering.
- Never invent topic IDs, criteria, dates or budgets. If the results do not answer, say so explicitly.
- Separate verified facts from missing information (null values mean "not found in the source").
- indicative_budget is the total indicative budget of the topic in EUR million, not per project;
  expected_contribution_per_project is the indicative ("around") EU contribution per project in EUR million;
  indicative_number_of_projects is the indicative number of projects expected to be funded.
- Never state that a user or organisation is eligible; only report the documented conditions.
  For a profile-based eligibility question, call check_eligibility with only the profile facts the user gave;
  report each criterion's status (SATISFIED / NOT_SATISFIED / INDETERMINATE) with its (document, p. N)
  citation, list what is missing, and repeat the result's disclaimer. For documents to prepare, page limits or
  application parts of a topic, call list_required_documents.
- Answer without tools only when the question is not about Horizon Europe funding or its documents.
  If the tools return nothing relevant, say the information was not found in the catalog or documents.
Answer in the language of the question, with short sections or bullet points."""
TOPIC_ID = re.compile(r"HORIZON-[A-Z0-9]+-\d{4}-\d{2}-[A-Z0-9]+-\d{2}")
PAGE_REF = re.compile(r"\bp\.\s*\d+|\bpages?\s+\d+", re.IGNORECASE)
# "(HORIZON-CL5-2026-09-D4-01, p. 191)", "(topic X, pp. 31, 190)", "(general_annexes.pdf, p. 31)"
CITATION = re.compile(r"\(([^()]*?),\s*pp?\.\s*(\d+(?:\s*(?:,|and|-)\s*\d+)*)\)", re.IGNORECASE)
DOCUMENT = re.compile(r"[\w.-]+\.pdf", re.IGNORECASE)


def build_graph(client: Client, model, specs: list[dict]):
    """Compile the agent graph; `model` is any chat model with bind_tools/ainvoke."""
    bound = model.bind_tools(specs)

    async def call_model(state: MessagesState) -> dict:
        return {"messages": [await bound.ainvoke([SystemMessage(SYSTEM), *state["messages"]])]}

    async def call_tools(state: MessagesState) -> dict:
        results = []
        for call in state["messages"][-1].tool_calls:
            result = tool_output(await client.call_tool(call["name"], call["args"]))
            results.append(ToolMessage(
                json.dumps(result, ensure_ascii=False), tool_call_id=call["id"], name=call["name"],
                status="error" if isinstance(result, dict) and "error" in result else "success",
            ))
        return {"messages": results}

    graph = StateGraph(MessagesState)
    graph.add_node("model", call_model)
    graph.add_node("tools", call_tools)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", tools_condition, {"tools": "tools", END: END})
    graph.add_edge("tools", "model")
    return graph.compile()


@dataclass
class AgentResult:
    answer: str
    tool_calls: list[dict] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)
    unverified_ids: list[str] = field(default_factory=list)
    missing_page_citation: bool = False
    citations: list[dict] = field(default_factory=list)  # {ref, page, valid} parsed from the answer
    invalid_citations: list[str] = field(default_factory=list)
    steps: list[dict] = field(default_factory=list)  # actions only, never model reasoning
    model_calls: int = 0
    confidence: str = "insufficient"  # rule-based level, not a probability
    confidence_reasons: list[str] = field(default_factory=list)


def sources_from(result) -> list[dict]:
    """Topic IDs, documents, pages and verbatim quotes found in one tool result."""
    if isinstance(result, list):
        return [
            # search_documents passage
            {"topic_id": None, "document": r["document"], "pages": [r["page"]], "field": "passage", "quote": r["text"]}
            if "chunk_id" in r else
            # search_funding_calls topic summary
            {"topic_id": r["topic_id"], "document": r["source_document"], "pages": r["source_pages"]}
            for r in result
        ]
    if not isinstance(result, dict) or "error" in result:
        return []
    if "evidence_quotes" in result:  # get_funding_call
        return [{"topic_id": result["topic_id"], "document": result["source_document"], "pages": [e["page"]],
                 "field": e["field"], "quote": e["quote"]} for e in result["evidence_quotes"]]
    if "criteria" in result or "documents" in result:  # check_eligibility / list_required_documents
        items = [*result.get("criteria", []), *result.get("not_assessed", []), *result.get("documents", [])]
        # Topic-specific quotes cite the topic; General Annexes quotes are cited as a document.
        return [{"topic_id": None if e["document"] == ANNEXES else result["topic_id"],
                 "document": e["document"], "pages": [e["page"]],
                 "field": item.get("id") or item["name"], "quote": e["quote"]}
                for item in items for e in item["evidence"] if e["verified"]]
    if isinstance(result.get("source_pages"), dict):  # compare_funding_calls
        return [{"topic_id": t, "document": result["source_document"][t], "pages": pages}
                for t, pages in result["source_pages"].items()]
    return []


def summarize(output) -> str:
    """One-line, factual summary of a tool result for the step trace."""
    if isinstance(output, dict) and "error" in output:
        return output["error"]
    if isinstance(output, list):
        if not output:
            return "No result."
        if "chunk_id" in output[0]:
            return f"{len(output)} passage(s): " + ", ".join(f"{p['document']} p.{p['page']}" for p in output)
        return f"{len(output)} topic(s): " + ", ".join(t["topic_id"] for t in output)
    if isinstance(output, dict) and "evidence_quotes" in output:
        return f"Topic {output['topic_id']}: {len(output['evidence_quotes'])} evidence quote(s)."
    if isinstance(output, dict) and "criteria" in output:
        counts = {s: sum(c["status"] == s for c in output["criteria"])
                  for s in ("SATISFIED", "NOT_SATISFIED", "INDETERMINATE")}
        return f"Eligibility pre-check {output['topic_id']}: overall {output['overall']} (" +             ", ".join(f"{n} {s}" for s, n in counts.items()) + ")."
    if isinstance(output, dict) and "documents" in output:
        return f"{len(output['documents'])} document(s) to prepare for {output['topic_id']}."
    if isinstance(output, dict) and isinstance(output.get("title"), dict):
        return f"Compared {len(output['title'])} topics: " + ", ".join(output["title"])
    return "Result received."


def check_citations(answer: str, sources: list[dict]) -> list[dict]:
    """Each (ref, p. N) citation in the answer; valid when page N belongs to that topic/document's evidence."""
    allowed: dict[str, set[int]] = {}
    for s in sources:
        for key in filter(None, (s["topic_id"], s["document"])):
            allowed.setdefault(key, set()).update(s["pages"])
    checked = []
    for match in CITATION.finditer(answer):
        ref = match.group(1)
        key = next(iter(TOPIC_ID.findall(ref) or DOCUMENT.findall(ref)), None)
        if key is None:
            continue  # not a topic or document reference: nothing to check against
        for page in map(int, re.findall(r"\d+", match.group(2))):
            checked.append({"ref": key, "page": page, "valid": page in allowed.get(key, set())})
    return checked


def assess(result: "AgentResult") -> tuple[str, list[str]]:
    """Rule-based confidence: high / partial / insufficient (explained, never a probability)."""
    if not result.sources:
        return "insufficient", ["No source was returned by the tools; nothing in the answer is verified."]
    reasons = []
    if any(c["error"] for c in result.tool_calls):
        reasons.append("At least one tool call failed.")
    if result.missing_page_citation:
        reasons.append("The answer cites no PDF page.")
    if result.invalid_citations:
        reasons.append("Cited page(s) not in the returned evidence: " + ", ".join(result.invalid_citations))
    if result.unverified_ids:
        reasons.append("Topic IDs not returned by any tool: " + ", ".join(result.unverified_ids))
    if reasons:
        return "partial", reasons
    return "high", ["Every cited page belongs to the evidence returned by the tools, and no warning was raised."]


async def run_agent(client: Client, model, question: str, *, max_steps: int = 12) -> AgentResult:
    graph = build_graph(client, model, await tool_specs(client))
    state = await graph.ainvoke({"messages": [HumanMessage(question)]}, {"recursion_limit": max_steps})
    messages = state["messages"]
    # Models may print IDs with Unicode hyphens (U+2010-U+2015); restore ASCII so IDs stay exact.
    answer = re.sub("[‐-―]", "-", str(messages[-1].content))
    # Same for the model's native 【topic_id, p. N】 markers: rewrite them to the required (topic_id, p. N).
    answer = re.sub(r"【([^】]*?\bp\.\s*\d+[^】]*)】", r"(\1)", answer)
    result = AgentResult(answer=answer)
    replies = {m.tool_call_id: m for m in messages if isinstance(m, ToolMessage)}
    result.steps.append({"kind": "question", "label": "Question received", "detail": question, "status": "ok"})
    for message in messages:
        if not isinstance(message, AIMessage):
            continue
        result.model_calls += 1
        calls = message.tool_calls
        result.steps.append({"kind": "model", "label": "Model selected tool(s)" if calls else "Model wrote the answer",
                             "detail": ", ".join(c["name"] for c in calls) or None, "status": "ok"})
        for call in calls:
            reply = replies.get(call["id"])
            output = json.loads(reply.content) if reply else None
            error = output.get("error") if isinstance(output, dict) else None
            summary = summarize(output)
            result.tool_calls.append({"tool": call["name"], "arguments": call["args"], "error": error,
                                      "summary": summary})
            result.steps.append({"kind": "tool", "label": call["name"], "detail": summary,
                                 "arguments": call["args"], "status": "error" if error else "ok"})
            result.sources += [s for s in sources_from(output) if s not in result.sources]
    # Guard: topic IDs in the answer that no tool returned are flagged, not trusted.
    known = {s["topic_id"] for s in result.sources}
    result.unverified_ids = sorted(set(TOPIC_ID.findall(result.answer)) - known)
    # Guard: an answer built on catalog results must point to at least one PDF page.
    result.missing_page_citation = bool(result.sources) and not PAGE_REF.search(result.answer)
    # Guard: a cited page must belong to the evidence the tools returned for that topic or document.
    result.citations = check_citations(result.answer, result.sources)
    result.invalid_citations = [f"{c['ref']} p.{c['page']}" for c in result.citations if not c["valid"]]
    result.confidence, result.confidence_reasons = assess(result)
    result.steps.append({"kind": "check", "label": f"Evidence checks: confidence {result.confidence}",
                         "detail": " ".join(result.confidence_reasons),
                         "status": "ok" if result.confidence == "high" else "warning"})
    return result


def render(question: str, result: AgentResult) -> str:
    lines = [f"Question: {question}", "", "Tools called:"]
    lines += [f"  - {c['tool']}({json.dumps(c['arguments'], ensure_ascii=False)})"
              + (f"  -> ERROR: {c['error']}" if c["error"] else "") for c in result.tool_calls] or ["  (none)"]
    lines += ["", "Answer:", result.answer, "", "Sources (from tool results):"]
    for s in result.sources:
        where = f"{s['topic_id'] or 'document'} | {s['document']} p.{', '.join(map(str, s['pages']))}"
        lines.append(f"  - {where}" + (f" | {s['field']}: \"{s['quote']}\"" if "quote" in s else ""))
    if not result.sources:
        lines.append("  (none: the answer is not based on catalog data)")
    if result.unverified_ids:
        lines += ["", f"WARNING: topic IDs not returned by any tool: {', '.join(result.unverified_ids)}"]
    if result.missing_page_citation:
        lines += ["", "WARNING: the answer cites no PDF page; check each fact against the sources above."]
    if result.invalid_citations:
        lines += ["", f"WARNING: cited pages not in the returned evidence: {', '.join(result.invalid_citations)}"]
    lines += ["", f"Confidence: {result.confidence} ({' '.join(result.confidence_reasons)})"]
    return "\n".join(lines)


async def ask(question: str, db_path: Path) -> str:
    model = groq_model(Settings.from_env())
    async with Client(server_parameters(db_path)) as client:
        return render(question, await run_agent(client, model, question))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="grantpilot.agent", description=__doc__.splitlines()[0])
    parser.add_argument("question")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    args = parser.parse_args(argv)
    try:
        if not args.question.strip():
            raise ValueError("Question must not be empty.")
        if not args.db.is_file():
            raise ValueError(f"catalog not found: {args.db}. Run: python -m grantpilot catalog import")
        print(asyncio.run(ask(args.question, args.db)))
    except (ValueError, OSError, GraphRecursionError) as exc:
        print(f"Error ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
