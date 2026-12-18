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
from datetime import date
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import tools_condition
from mcp import Client

from grantpilot import compliance
from grantpilot.compliance import ANNEXES
from grantpilot.config import Settings
from grantpilot.mcp_client import (
    DEFAULT_DB,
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
- Name a document only by its exact file name from the tool results (the "document" or "source_document" field,
  e.g. cluster5.pdf), never by a title such as "Cluster 5" or "General Annex B". A topic page that says
  "see General Annex B" is still a page of that topic: cite (topic_id, p. N), not the General Annexes.
- For questions about dates ("close before 2027", "deadline after June 2026"), call search_funding_calls with
  deadline_from / deadline_to as YYYY-MM-DD dates and no keyword: "before 2027" is deadline_to='2026-12-31',
  "in 2027" is deadline_from='2027-01-01' and deadline_to='2027-12-31'. Never put a filter inside keyword.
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
  leave every other field unset (unset = unknown); never guess a consortium, a country or an organisation type;
  report each criterion's status (SATISFIED / NOT_SATISFIED / INDETERMINATE / NOT_APPLICABLE; NOT_APPLICABLE
  means the rule does not concern the profile, never that it is met) with its (document, p. N)
  citation, list what is missing, and repeat the result's disclaimer. For documents to prepare, page limits or
  application parts of a topic, call list_required_documents.
- Answer without tools only when the question is not about Horizon Europe funding or its documents.
  Never answer factual questions (contacts, e-mail addresses, names, figures, dates) from memory.
  If the tools return nothing relevant, say the information was not found in the catalog or documents.
- Never repeat a tool call with the same arguments. Passages about another subject do not answer the question:
  after at most 2 searches without a relevant passage, stop and say the information was not found in the
  documents consulted.
Answer in the language of the question, with short sections or bullet points."""
MAX_SEARCHES = 3  # search_documents calls per question; later ones are not run
DUPLICATE_NOTE = ("Not run: same tool and arguments as an earlier call, whose result is above. Answer from it, "
                  "or say the information was not found.")
SEARCH_LIMIT_NOTE = (f"Not run: search limit reached ({MAX_SEARCHES} searches). Answer from the passages above, "
                     "or say the information was not found in the documents consulted.")
NOT_FOUND = ("The information was not found in the catalog or the documents consulted, so no answer can be given "
             "from them.")
# Specific details (e-mail, link, number) in an answer that no tool supported: oot-04 invented an e-mail address.
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
SPECIFIC = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+|https?://|www\.|\d")
TOPIC_ID = re.compile(r"HORIZON-[A-Z0-9]+-\d{4}-\d{2}-[A-Z0-9]+-\d{2}")
# "(HORIZON-CL5-2026-09-D4-01, p. 191)", "(topic X, pp. 31, 190)", "(general_annexes.pdf, p. 31)"
CITATION = re.compile(r"\(([^()]*?),\s*pp?\.\s*(\d+(?:\s*(?:,|and|[-–—])\s*\d+)*)\)", re.IGNORECASE)
DOCUMENT = re.compile(r"[\w.-]+\.pdf", re.IGNORECASE)


# --- profile guard: check_eligibility only receives facts the question states (elp-01, elp-04 invented them) ---
PROFILE_GUARD_REASON = "not stated in the question: left unknown, so the related criteria stay INDETERMINATE"
# Match complete names only (e.g. Austrian must not establish Australia).
DEMONYMS = {"german": "Germany", "italian": "Italy", "austrian": "Austria", "russian": "Russia",
            "french": "France", "spanish": "Spain", "dutch": "Netherlands", "danish": "Denmark",
            "swedish": "Sweden", "finnish": "Finland", "polish": "Poland", "greek": "Greece", "irish": "Ireland",
            "portuguese": "Portugal", "czech": "Czechia", "slovak": "Slovakia", "british": "United Kingdom",
            "swiss": "Switzerland", "turkish": "Türkiye", "maltese": "Malta", "cypriot": "Cyprus",
            "luxembourgish": "Luxembourg", "chinese": "China", "norwegian": "Norway", "icelandic": "Iceland"}
STATED = {
    "organisation_type": re.compile(
        r"universit|college|school|research|institut|laborator|compan|enterprise|business|firm|\bsmes?\b|"
        r"start-?up|industr|public|ministr|municipal|authorit|agency|\bngos?\b|non-?profit|association|foundation|"
        r"charity|organi[sz]ation|\bbody\b", re.IGNORECASE),
    "consortium_countries": re.compile(r"consorti|partner", re.IGNORECASE),
}
# Require explicit declarations for booleans. A question about a rule is not a declaration.
DECLARATIONS = {
    "has_gender_equality_plan": (
        r"\b(?:we have|we do have|with) (?:a |an )?(?:gender equality plan|GEP)\b",
        r"\b(?:we have no|without|we do not have|we don't have) (?:a |an )?(?:gender equality plan|GEP)\b",
    ),
    "controlled_by_china": (
        r"\bwe are controlled by China\b",
        r"\bwe are not controlled by China\b",
    ),
    "uses_satellite_data": (
        r"\bwe use satellite data\b",
        r"\bwe (?:do not|don't) use satellite data\b",
    ),
}


def country_stated(country: str, question: str) -> bool:
    """The country, or its adjective, appears in the question ("Germany"/"German", "France"/"French")."""
    q, c = question.casefold(), country.strip().casefold()
    if not c:
        return False
    names = [c, *(word for word, name in DEMONYMS.items() if name.casefold() == c)]
    return any(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", q) for name in names)


def guard_profile(args: dict, question: str) -> tuple[dict, dict]:
    """(arguments to send, ignored arguments): profile facts the question does not state are dropped.

    A consortium list is all or nothing: one unstated country would make it a different consortium.
    shortcut: textual matching only; a fact stated in an earlier conversation turn is not seen (single-turn agent).
    """
    kept, removed = {}, {}
    for name, value in args.items():
        if value is None or name == "topic_id":
            ok = True
        elif name == "country":
            ok = country_stated(str(value), question)
        elif name == "consortium_countries":
            ok = bool(STATED[name].search(question)) and all(
                country_stated(str(c), question) for c in value)
        elif name in DECLARATIONS:
            yes, no = DECLARATIONS[name]
            statements = " ".join(s for s in re.findall(r"[^.!?]+(?:[.!?]|$)", question) if not s.endswith("?"))
            matches = (bool(re.search(yes, statements, re.I)), bool(re.search(no, statements, re.I)))
            ok = isinstance(value, bool) and matches == (value, not value)
        elif name in STATED:
            ok = bool(STATED[name].search(question))
        else:
            ok = True  # unknown names are left to the tool's own validation
        (kept if ok else removed)[name] = value
    return kept, removed


# Soft allowance for serialized tool content, independent of the provider's hard token guard.
TOOL_CHARS = 5600


def select_passages(passages: list[dict], seen: set[str], remaining: int) -> list[dict]:
    """Keep a ranked prefix of new, whole passages. Always allow the first new hit."""
    selected = []
    for passage in passages:
        if passage["chunk_id"] in seen:
            continue
        size = len(json.dumps(passage, ensure_ascii=False)) + 2
        if selected and size > remaining:
            break
        selected.append(passage)
        seen.add(passage["chunk_id"])
        remaining -= size
    return selected


def build_graph(client: Client, model, specs: list[dict]):
    """Compile the agent graph; `model` is any chat model with bind_tools/ainvoke."""
    bound = model.bind_tools(specs)

    async def call_model(state: MessagesState) -> dict:
        return {"messages": [await bound.ainvoke([SystemMessage(SYSTEM), *state["messages"]])]}

    seen: set[str] = set()  # one graph per question: tool calls already run for it
    searches = [0]
    seen_chunks: set[str] = set()
    remaining = TOOL_CHARS

    async def call_tools(state: MessagesState) -> dict:
        nonlocal remaining
        results = []
        for call in state["messages"][-1].tool_calls:
            key = json.dumps([call["name"], call["args"]], sort_keys=True, ensure_ascii=False, default=str)
            if key in seen:
                result = {"note": DUPLICATE_NOTE}
            elif call["name"] == "search_documents" and searches[0] >= MAX_SEARCHES:
                result = {"note": SEARCH_LIMIT_NOTE}
            else:
                seen.add(key)
                searches[0] += call["name"] == "search_documents"
                args, removed = call["args"], {}
                if call["name"] == "check_eligibility":
                    args, removed = guard_profile(call["args"], str(state["messages"][0].content))
                result = tool_output(await client.call_tool(call["name"], args))
                if call["name"] == "search_documents" and isinstance(result, list) and result:
                    result = select_passages(result, seen_chunks, remaining) or {
                        "message": "All returned passages already appear above. Use only relevant evidence."
                    }
                if removed and isinstance(result, dict) and "error" not in result:
                    result["profile_guard"] = {"ignored": removed, "reason": PROFILE_GUARD_REASON}
            content = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
            remaining -= len(content)
            results.append(ToolMessage(
                content, tool_call_id=call["id"], name=call["name"],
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
    citation_problems: list[str] = field(default_factory=list)  # unknown refs, altered quotes, figures not on page
    steps: list[dict] = field(default_factory=list)  # actions only, never model reasoning
    model_calls: int = 0
    confidence: str = "insufficient"  # rule-based level, not a probability
    confidence_reasons: list[str] = field(default_factory=list)
    stopped: str | None = None  # why the run was cut short (step limit, invalid tool call); answer is then NOT_FOUND
    unsourced_specifics: bool = False  # no evidence, yet the answer gives numbers, e-mails or links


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
    if output is None:
        return "Not run (the agent stopped first)."
    if isinstance(output, dict) and "error" in output:
        return output["error"]
    if isinstance(output, dict) and "note" in output:
        return output["note"]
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
                  for s in ("SATISFIED", "NOT_SATISFIED", "INDETERMINATE", "NOT_APPLICABLE")}
        ignored = output.get("profile_guard", {}).get("ignored")
        return (f"Eligibility pre-check {output['topic_id']}: overall {output['overall']} ("
                + ", ".join(f"{n} {s}" for s, n in counts.items()) + ")."
                + (f" Ignored (not stated in the question): {', '.join(ignored)}." if ignored else ""))
    if isinstance(output, dict) and "documents" in output:
        return f"{len(output['documents'])} document(s) to prepare for {output['topic_id']}."
    if isinstance(output, dict) and isinstance(output.get("title"), dict):
        return f"Compared {len(output['title'])} topics: " + ", ".join(output["title"])
    return "Result received."


def citation_pages(spec: str) -> list[int]:
    """Expand inclusive ranges. Reject reversed, malformed or excessively large spans."""
    pages = []
    for part in re.split(r",|and", spec, flags=re.IGNORECASE):
        bounds = re.split("[-–—]", part)
        if len(bounds) > 2 or any(len(n.strip()) > 6 for n in bounds):
            return []
        start, end = int(bounds[0]), int(bounds[-1])
        if not 1 <= start <= end or len(pages) + end - start + 1 > 100:
            return []
        pages.extend(range(start, end + 1))
    return pages


def _alnum(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.casefold())


def known_documents(sources: list[dict], pdf_dir=compliance.DEFAULT_PDF_DIR) -> set[str]:
    """Corpus PDF names: those the tools returned plus those on disk."""
    names = {s["document"] for s in sources if s.get("document")}
    try:
        names |= {p.name for p in Path(pdf_dir).glob("*.pdf")}
    except OSError:
        pass
    return names


def resolve_ref(ref: str, documents: set[str]) -> tuple[str | None, bool]:
    """(canonical key, via_alias) for a citation's reference text; (None, False) when unknown or ambiguous.

    Canonical: a topic ID or an exact .pdf name. Alias: a title whose letters and digits start with a single
    document's stem ("Cluster 5" -> cluster5.pdf, "General Annex B" -> general_annexes.pdf), or a 4+ character
    prefix of it. Two candidate documents ("General") is ambiguous and stays unresolved.
    """
    key = next(iter(TOPIC_ID.findall(ref) or DOCUMENT.findall(ref)), None)
    if key:
        return key, False
    norm = _alnum(ref)
    if not norm:
        return None, False
    hits = []
    for doc in documents:
        base = re.sub(r"e?s$", "", _alnum(Path(doc).stem))  # general_annexes -> generalannex
        if norm.startswith(base) or (len(norm) >= 4 and base.startswith(norm)):
            hits.append(doc)
    return (hits[0], True) if len(hits) == 1 else (None, False)


def evidence_pages(sources: list[dict]) -> dict[str, set[int]]:
    allowed: dict[str, set[int]] = {}
    for s in sources:
        for key in filter(None, (s["topic_id"], s["document"])):
            allowed.setdefault(key, set()).update(s["pages"])
    return allowed


def check_citations(answer: str, sources: list[dict], pdf_dir=compliance.DEFAULT_PDF_DIR) -> list[dict]:
    """Each (ref, p. N) citation in the answer; valid when page N belongs to that topic/document's evidence.

    Valid means the reference exists in the returned evidence, not that the sentence is supported by the page.
    """
    allowed = evidence_pages(sources)
    documents = known_documents(sources, pdf_dir)
    checked = []
    for match in CITATION.finditer(answer):
        key, alias = resolve_ref(match.group(1), documents)
        if key is None:
            continue  # not a topic or document reference: reported by citation_problems
        for page in citation_pages(match.group(2)):
            entry = {"ref": key, "page": page, "valid": page in allowed.get(key, set())}
            if alias:
                entry["cited_as"] = match.group(1).strip()
            checked.append(entry)
    return checked


QUOTED = re.compile(r"[\"“”]([^\"“”\n]{20,500})[\"“”]")
ID_LIKE = re.compile(r"HORIZON-[A-Z0-9-]+|\bpp?\.\s*\d+(?:\s*[-–,]\s*\d+)*", re.IGNORECASE)
# Figures worth checking: decimals, ranges and numbers of 2+ digits (a lone digit is too ambiguous).
ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
FIGURE = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?(?:\s*-\s*\d+)?(?![\w])")


def _plain(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub("[‐-―−]", "-", text)).strip().casefold()


def citation_problems(answer: str, sources: list[dict], pdf_dir=compliance.DEFAULT_PDF_DIR) -> list[str]:
    """Problems the page check cannot see, one line each (empty list: none found).

    - a "(ref, p. N)" whose ref is neither a known topic ID nor a .pdf document;
    - a quoted extract (20+ chars, same line as its citation) that is not on the cited page (dashes, spaces and
      case ignored; any other change counts);
    - figures written just before a citation (since the previous one on that line) that are not on the cited page.
    shortcut: a claim without figures or quotes is not checked against its page (e.g. "at least three").
    """
    documents = {s["topic_id"]: s["document"] for s in sources if s["topic_id"]}
    corpus = known_documents(sources, pdf_dir)
    allowed = evidence_pages(sources)
    # Citations that directly follow each other, "(a, p. 27)(b, p. 4)", support the same claim together.
    groups: list[list] = []
    for match in CITATION.finditer(answer):
        if groups and re.fullmatch(r"[\s,;.–-]*", answer[groups[-1][-1].end():match.start()]):
            groups[-1].append(match)
        else:
            groups.append([match])
    problems, last_end = [], 0
    for group in groups:
        start = group[0].start()
        segment = answer[max(answer.rfind("\n", 0, start) + 1, last_end):start]
        last_end = group[-1].end()
        texts, label = [], ", ".join(f"{m.group(1).strip()} p. {m.group(2)}" for m in group)
        for match in group:
            cited = f"({match.group(1).strip()}, p. {match.group(2)})"
            key, alias = resolve_ref(match.group(1), corpus)
            if key is None:
                problems.append(f"Unknown or ambiguous document or topic in citation: {cited}")
                continue
            pages = citation_pages(match.group(2))
            if not pages:
                problems.append(f"Invalid page range: {key} pp. {match.group(2)}")
            if alias:
                wrong = [p for p in pages if p not in allowed.get(key, set())]
                if wrong:
                    # Never re-point the citation: only say where the evidence for that page came from.
                    owners = sorted({k for k, ps in allowed.items() if k.endswith(".pdf") and set(wrong) & ps})
                    problems.append(f"Citation {cited} names {key}, but p. {', '.join(map(str, wrong))} is not in its "
                                    "returned evidence" + (f" (that page is evidence from {', '.join(owners)})"
                                                           if owners else "") + "; not corrected automatically")
                    continue
            for p in pages:
                text = compliance.page_text(str(pdf_dir), documents.get(key, key), p)
                if text:
                    texts.append(text)
                else:
                    problems.append(f"Page unavailable for verification: {key} p. {p}")
        if not texts:
            continue  # page text unavailable here: nothing to compare with
        page = _plain(" ".join(texts))
        for quote in QUOTED.findall(segment):
            if _plain(quote) not in page:
                problems.append(f"Quoted text not found verbatim on {label}: \"{quote[:60]}\"")
        missing = []
        for iso in ISO_DATE.findall(segment):  # "2026-05-05" in the answer, "5 May 2026" on the page
            try:
                d = date.fromisoformat(iso)
            except ValueError:
                problems.append(f"Invalid date: {iso}")
                continue
            if not any(form.casefold() in page for form in (iso, f"{d.day} {d:%b %Y}", f"{d:%d %b %Y}")):
                missing.append(iso)
        figures = [f for f in FIGURE.findall(ID_LIKE.sub(" ", ISO_DATE.sub(" ", segment))) if len(f) > 1]
        missing += [f for f in dict.fromkeys(figures) if not re.search(
            rf"(?<![\d.]){re.escape(_plain(f)).replace(r'\ ', r'\s*')}(?![\d])", page)]
        if missing:
            problems.append(f"Figure(s) {', '.join(missing)} not found on {label}")
    return problems


def assess(result: "AgentResult") -> tuple[str, list[str]]:
    """Rule-based confidence: high / partial / insufficient (explained, never a probability)."""
    if result.stopped:
        return "insufficient", [f"The agent stopped before answering ({result.stopped}); no answer is given."]
    if result.unsourced_specifics and result.sources:
        return "insufficient", ["An e-mail address was absent from the returned evidence. The answer was withheld."]
    if not result.sources:
        reasons = ["No source was returned by the tools; nothing in the answer is verified."]
        if result.unsourced_specifics:
            reasons.append("The model proposed unverified specific details. The answer was withheld.")
        return "insufficient", reasons
    reasons = []
    if any(c["error"] for c in result.tool_calls):
        reasons.append("At least one tool call failed.")
    if result.missing_page_citation:
        reasons.append("The answer cites no PDF page.")
    if result.sources and not result.missing_page_citation and not result.citations:
        reasons.append("No page reference could be linked to a document or topic.")
    if result.invalid_citations:
        reasons.append("Cited page(s) not in the returned evidence: " + ", ".join(result.invalid_citations))
    if result.citation_problems:
        reasons.append("Citation problems: " + "; ".join(result.citation_problems))
    if result.unverified_ids:
        reasons.append("Topic IDs not returned by any tool: " + ", ".join(result.unverified_ids))
    if reasons:
        return "partial", reasons
    return "high", ["Every cited page belongs to the evidence returned by the tools, and no warning was raised. "
                    "This checks references, quotes and figures; other wording is not verified against the page."]


def invalid_tool_call(exc: BaseException) -> bool:
    """Groq's 400 'tool_use_failed': the model generated tool arguments that break the declared schema."""
    return type(exc).__name__ == "BadRequestError" and "tool_use_failed" in str(exc)


async def run_agent(client: Client, model, question: str, *, max_steps: int = 12) -> AgentResult:
    graph = build_graph(client, model, await tool_specs(client))
    start = {"messages": [HumanMessage(question)]}
    state, stopped = start, None
    try:
        # Streaming keeps the last state, so the trace survives a stop.
        async for state in graph.astream(start, {"recursion_limit": max_steps}, stream_mode="values"):
            pass
    except GraphRecursionError:
        stopped = f"step limit of {max_steps} reached"
    except Exception as exc:
        if not invalid_tool_call(exc):
            raise
        stopped = "the model produced a tool call that does not match the tool schema"
    messages = state["messages"]
    if stopped:
        answer = NOT_FOUND
    else:
        # Models may print IDs with Unicode hyphens (U+2010-U+2015); restore ASCII so IDs stay exact.
        answer = re.sub("[‐-―]", "-", str(messages[-1].content))
        # Same for the model's native 【topic_id, p. N】 markers: rewrite them to the required (topic_id, p. N).
        answer = re.sub(r"【([^】]*?\bp\.\s*\d+[^】]*)】", r"(\1)", answer)
    result = AgentResult(answer=answer, stopped=stopped)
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
            trace = {"tool": call["name"], "arguments": call["args"], "error": error, "summary": summary}
            if reply is None or (isinstance(output, dict) and "note" in output):
                trace["executed"] = False
            result.tool_calls.append(trace)
            result.steps.append({"kind": "tool", "label": call["name"], "detail": summary,
                                 "arguments": call["args"], "status": "error" if error else "ok"})
            result.sources += [s for s in sources_from(output) if s not in result.sources]
    if stopped:
        result.steps.append({"kind": "check", "label": "Run stopped", "detail": stopped, "status": "warning"})
    # Keep IDs for diagnostics, but do not publish unsupported facts alongside a warning.
    known = {s["topic_id"] for s in result.sources}
    result.unverified_ids = sorted(set(TOPIC_ID.findall(answer)) - known)
    emails = {e.casefold() for s in result.sources for e in EMAIL.findall(s.get("quote", ""))}
    missing_email = any(e.casefold() not in emails for e in EMAIL.findall(answer))
    result.unsourced_specifics = not stopped and (missing_email or (not result.sources and bool(SPECIFIC.search(answer))))
    if result.unsourced_specifics:
        result.answer = "Unverified: " + NOT_FOUND
        if result.unverified_ids:
            result.answer += "\nUnverified topic IDs: " + ", ".join(result.unverified_ids)
    # Guard: an answer built on catalog results must point to at least one PDF page.
    # Guard: a cited page must belong to the evidence the tools returned for that topic or document.
    result.citations = check_citations(result.answer, result.sources)
    result.missing_page_citation = bool(result.sources) and not result.citations
    result.invalid_citations = [f"{c['ref']} p.{c['page']}" for c in result.citations if not c["valid"]]
    # Guard: unknown documents, altered quotes and figures absent from the cited page.
    result.citation_problems = [] if stopped else citation_problems(result.answer, result.sources)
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
    from grantpilot.llm import chat_model
    model = chat_model(Settings.from_env())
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
    except (ValueError, OSError, RuntimeError, GraphRecursionError) as exc:
        print(f"Error ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
