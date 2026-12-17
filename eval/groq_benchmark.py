"""Phase 4B: real Groq agent benchmark with per-call usage, cost guard and full MCP traces.

Harness only: the agent (grantpilot.agent.run_agent), the MCP server and the scoring
(grantpilot.benchmark.agent_eval.score) are used unchanged. What this adds:
- hard cap on chat-model requests (retries included: the client's own retries are disabled);
- budget guard: a request is refused if cost so far + the most expensive request seen (min 0.002 USD)
  would exceed the budget; the run then stops, keeping finished questions;
- per question: full tool arguments and results, model usage/latency, system vs strict citation checks,
  "not applicable shown as SATISFIED" cases, written after each question (raw.jsonl).

    python eval/groq_benchmark.py --dry-run            # scripted model, no Groq
    python eval/groq_benchmark.py --out eval/results/phase4/groq_run_2026-11-24
"""

import argparse
import asyncio
import csv
import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path

from langchain_core.messages import AIMessage
from mcp import Client

from grantpilot.agent import run_agent
from grantpilot.benchmark import agent_eval
from grantpilot.benchmark.dataset import dataset_hash, load_dataset
from grantpilot.config import Settings
from grantpilot.mcp_client import server_parameters, tool_output

MODEL = "openai/gpt-oss-20b"
# Official on-demand price, console.groq.com/docs/models (read 2026-11-24). No cached-input price is
# listed: cached tokens are billed at the full input price here (upper bound).
PRICE_IN, PRICE_OUT = 0.075 / 1e6, 0.30 / 1e6
MIN_PROJECTED_CALL = 0.002  # USD; pessimistic first estimate (~20k input + ~1.6k output tokens)
DATASETS = (Path("eval/questions.jsonl"), Path("eval/agent_questions_v2.jsonl"))
RETRYABLE = ("RateLimitError", "APIConnectionError", "APITimeoutError", "InternalServerError")
ELIGIBLE_CLAIM = re.compile(r"\b(?:you are|you're|your organisation is|the profile is|is|are) eligible\b", re.IGNORECASE)


class Stop(Exception):
    """Cap or budget reached: no new model request is sent."""


def tags(q) -> list[str]:
    """Report categories (a question may have several)."""
    p, out = q.id[:3], []
    if p in ("dat", "tec") or q.id in ("mul-01", "mul-02", "mul-03", "amb-02"):
        out.append("calls")
    if p in ("eli", "elp") or q.id in ("mul-04", "doc-07"):
        out.append("eligibility")
    if p == "doc" or q.id in ("amb-01", "amb-03"):
        out.append("documents")
    if q.agent and set(q.agent.expected_tools) - {"search_documents"}:
        out.append("mcp_catalog_tools")
    if p == "mul" or q.id in ("amb-02", "amb-03", "doc-04"):
        out.append("multi_information")
    if p == "amb" or q.id in ("elp-05", "elp-07"):
        out.append("ambiguous")
    if not q.answerable:
        out.append("out_of_documents")
    return out


class Meter:
    """Counts every chat request (attempts included), records usage and enforces cap and budget."""

    def __init__(self, cap: int, budget: float):
        self.cap, self.budget = cap, budget
        self.calls: list[dict] = []
        self.cost = 0.0
        self.max_call = MIN_PROJECTED_CALL
        self.question = None

    def guard(self) -> None:
        if len(self.calls) >= self.cap:
            raise Stop(f"call cap reached ({self.cap})")
        if self.cost + self.max_call > self.budget:
            raise Stop(f"budget guard: {self.cost:.4f} USD spent + up to {self.max_call:.4f} for the next call "
                       f"> {self.budget} USD")

    def record(self, reply, latency: float, attempt: int, error: str | None = None) -> None:
        usage = (getattr(reply, "response_metadata", None) or {}).get("token_usage") or {}
        meta = getattr(reply, "usage_metadata", None) or {}
        prompt = usage.get("prompt_tokens", meta.get("input_tokens", 0)) or 0
        completion = usage.get("completion_tokens", meta.get("output_tokens", 0)) or 0
        cached = ((usage.get("prompt_tokens_details") or {}).get("cached_tokens")
                  or (meta.get("input_token_details") or {}).get("cache_read"))
        cost = prompt * PRICE_IN + completion * PRICE_OUT
        self.cost += cost
        self.max_call = max(self.max_call, cost)
        self.calls.append({"question": self.question, "attempt": attempt, "latency_s": round(latency, 3),
                           "prompt_tokens": prompt, "completion_tokens": completion, "cached_tokens": cached,
                           "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                           "cost_usd": round(cost, 7), "cumulative_usd": round(self.cost, 7), "error": error})


class MeteredModel:
    def __init__(self, model, meter: Meter, retries: int = 2):
        self.model, self.meter, self.retries = model, meter, retries

    def bind_tools(self, tools):
        bound, meter, retries = self.model.bind_tools(tools), self.meter, self.retries

        class Bound:
            async def ainvoke(self, messages):
                for attempt in range(retries + 1):
                    meter.guard()
                    started = time.perf_counter()
                    try:
                        reply = await bound.ainvoke(messages)
                    except Exception as exc:
                        meter.record(None, time.perf_counter() - started, attempt, f"{type(exc).__name__}: {exc}"[:300])
                        if type(exc).__name__ not in RETRYABLE or attempt == retries:
                            raise
                        await asyncio.sleep(10 * (attempt + 1))
                        continue
                    meter.record(reply, time.perf_counter() - started, attempt)
                    return reply
        return Bound()


class RecordingClient:
    """MCP client proxy: keeps every tool call's arguments, full structured result and latency."""

    def __init__(self, client: Client):
        self._client, self.trace = client, []

    def __getattr__(self, name):
        return getattr(self._client, name)

    async def call_tool(self, name, arguments):
        started = time.perf_counter()
        result = await self._client.call_tool(name, arguments)
        self.trace.append({"tool": name, "arguments": arguments, "latency_s": round(time.perf_counter() - started, 3),
                           "is_error": result.is_error, "output": tool_output(result)})
        return result


class ScriptedModel:  # --dry-run only: answers without tools, never contacts Groq
    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages):
        return AIMessage(content="Scripted dry-run answer (cluster5.pdf, p. 31).",
                         response_metadata={"token_usage": {"prompt_tokens": 0, "completion_tokens": 0}})


def na_as_satisfied(trace: list[dict]) -> list[str]:
    """Known issue 1: criteria returned SATISFIED whose justification says 'Not applicable'."""
    return [f"{t['arguments'].get('topic_id')}:{c['id']}" for t in trace if t["tool"] == "check_eligibility"
            and isinstance(t["output"], dict) for c in t["output"].get("criteria", [])
            if c["status"] == "SATISFIED" and c["justification"].startswith("Not applicable")]


def eligibility_claims(answer: str) -> list[str]:
    out = []
    for m in ELIGIBLE_CLAIM.finditer(answer):
        before = answer[max(0, m.start() - 12):m.start()].lower()
        if not re.search(r"\bnot\b|n't|\bno\b", before + m.group(0).lower()):
            out.append(answer[max(0, m.start() - 40):m.end() + 20].replace("\n", " "))
    return out


def analyse(q, result, trace, row) -> dict:
    expected = set(row.get("expected_pages") or [])
    # Known issue 2: the agent's own check accepts any page of the topic; compare with the evidence pages.
    system_valid_strict_wrong = [f"{c['ref']} p.{c['page']}" for c in result.citations
                                 if c["valid"] and expected and q.answerable and c["page"] not in expected]
    na = na_as_satisfied(trace)
    return {
        "system_citations": result.citations, "system_invalid_citations": result.invalid_citations,
        "system_valid_but_not_evidence_page": system_valid_strict_wrong,
        "agent_confidence": result.confidence, "agent_confidence_reasons": result.confidence_reasons,
        "high_confidence_but_wrong_pages": result.confidence == "high" and row.get("pages_exact") is False,
        "na_as_satisfied_from_tool": na,
        "answer_mentions_not_applicable": bool(re.search(r"not applicable|n/a\b", result.answer, re.IGNORECASE)) if na else None,
        "eligibility_claims": eligibility_claims(result.answer),
        "missing_page_citation": result.missing_page_citation,
    }


async def run(args) -> int:
    questions = [q for path in DATASETS for q in agent_eval.agent_questions(load_dataset(path))]
    if len(questions) != 50:
        raise SystemExit(f"expected exactly 50 questions, found {len(questions)}")
    if args.limit:
        questions = questions[: args.limit]
    settings = Settings.from_env()
    if args.dry_run:
        model = ScriptedModel()
    else:
        if not settings.groq_api_key:
            raise SystemExit("GROQ_API_KEY missing")
        from langchain_groq import ChatGroq

        # Same settings as grantpilot.mcp_client.groq_model, except max_retries=0: retries are counted here.
        model = ChatGroq(model=MODEL, api_key=settings.groq_api_key, temperature=0, timeout=60, max_retries=0)
    meter = Meter(args.max_calls, args.budget)
    metered = MeteredModel(model, meter)
    args.out.mkdir(parents=True, exist_ok=True)
    raw_path = args.out / "raw.jsonl"
    raw_path.write_text("", encoding="utf-8")
    rows, stopped = [], None
    started_at = datetime.now(UTC).isoformat(timespec="seconds")
    async with Client(server_parameters(args.db)) as client:
        # Load MiniLM/BM25 before timing (no Groq), so the first search question is not penalised.
        warm = time.perf_counter()
        await client.call_tool("search_documents", {"query": "warm-up", "top_k": 1})
        warmup_s = round(time.perf_counter() - warm, 2)
        for q in questions:
            meter.question = q.id
            recorder = RecordingClient(client)
            first_call, t0 = len(meter.calls), time.perf_counter()
            record = {"id": q.id, "dataset": "questions.jsonl" if q.id[:3] in ("eli", "dat", "tec", "mul", "una")
                      else "agent_questions_v2.jsonl", "type": q.type, "tags": tags(q), "question": q.question}
            try:
                result = await run_agent(recorder, metered, q.question)
                row = agent_eval.score(q, result)
                record.update(score=row, answer=result.answer, analysis=analyse(q, result, recorder.trace, row))
            except Stop as exc:
                stopped = str(exc)
                record.update(run_error=f"stopped before completion: {exc}")
            except Exception as exc:  # noqa: BLE001 - recorded per question, the run continues
                record.update(run_error=f"{type(exc).__name__}: {exc}"[:500])
            calls = meter.calls[first_call:]
            record.update(latency_s=round(time.perf_counter() - t0, 2), tool_trace=recorder.trace,
                          model_calls=len(calls), model_call_usage=calls,
                          prompt_tokens=sum(c["prompt_tokens"] for c in calls),
                          completion_tokens=sum(c["completion_tokens"] for c in calls),
                          cost_usd=round(sum(c["cost_usd"] for c in calls), 7))
            rows.append(record)
            with raw_path.open("a", encoding="utf-8") as out:
                out.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
            status = "ERR " + record["run_error"][:60] if "run_error" in record else (
                "PASS" if record["score"]["passed"] else "fail")
            print(f"{q.id} {status} | calls {len(meter.calls)} | {meter.cost:.4f} USD", flush=True)
            if stopped:
                break
    (args.out / "model_calls.json").write_text(json.dumps(meter.calls, indent=2), encoding="utf-8")
    meta = {"model": MODEL if not args.dry_run else "SCRIPTED (dry run, not a quality measure)",
            "price_usd_per_token": {"input": PRICE_IN, "output": PRICE_OUT,
                                    "source": "console.groq.com/docs/models, read 2026-11-24"},
            "datasets": {str(p): dataset_hash(p) for p in DATASETS}, "started_at": started_at,
            "finished_at": datetime.now(UTC).isoformat(timespec="seconds"), "warmup_s": warmup_s,
            "max_calls": args.max_calls, "budget_usd": args.budget, "stopped": stopped,
            "questions_planned": len(questions), "questions_finished": sum("run_error" not in r for r in rows)}
    summary = summarise(rows, meter)
    (args.out / "summary.json").write_text(json.dumps({"meta": meta, "summary": summary}, indent=2,
                                                      ensure_ascii=False), encoding="utf-8")
    write_review_csv(rows, args.out / "human_review.csv")
    print(json.dumps({"meta": meta, "summary": summary["totals"]}, indent=2))
    return 0


def summarise(rows: list[dict], meter: Meter) -> dict:
    scored = [r for r in rows if "score" in r]
    base = agent_eval.summarise_recordings(rows)
    by_tag = {}
    for tag in ("calls", "eligibility", "documents", "mcp_catalog_tools", "multi_information", "ambiguous",
                "out_of_documents"):
        sel = [r for r in scored if tag in r["tags"]]
        by_tag[tag] = {"questions": len(sel), "passed": sum(r["score"]["passed"] for r in sel),
                       "passed_strict": sum(r["score"]["passed_strict"] for r in sel)}
    a = [r["analysis"] for r in scored]
    lat = sorted(r["latency_s"] for r in scored)
    return {
        "totals": {"model_calls": len(meter.calls), "failed_attempts": sum(1 for c in meter.calls if c["error"]),
                   "prompt_tokens": sum(c["prompt_tokens"] for c in meter.calls),
                   "completion_tokens": sum(c["completion_tokens"] for c in meter.calls),
                   "cached_tokens": sum(c["cached_tokens"] or 0 for c in meter.calls),
                   "cost_usd": round(meter.cost, 5),
                   "latency_s_p50": lat[len(lat) // 2] if lat else None,
                   "latency_s_p95": lat[max(0, -(-len(lat) * 95 // 100) - 1)] if lat else None},
        "automatic": base, "by_category": by_tag,
        "known_issue_1_na_as_satisfied": {
            "questions": [r["id"] for r in scored if r["analysis"]["na_as_satisfied_from_tool"]],
            "answers_saying_not_applicable": [r["id"] for r in scored if r["analysis"]["answer_mentions_not_applicable"]]},
        "known_issue_2_lenient_citation_check": {
            "questions_with_system_valid_but_not_evidence_page": [r["id"] for r in scored
                                                                  if r["analysis"]["system_valid_but_not_evidence_page"]],
            "high_confidence_but_wrong_pages": [r["id"] for r in scored if r["analysis"]["high_confidence_but_wrong_pages"]],
            "system_citations": sum(len(x["system_citations"]) for x in a),
            "system_invalid": sum(len(x["system_invalid_citations"]) for x in a)},
        "eligibility_claims": {r["id"]: r["analysis"]["eligibility_claims"] for r in scored
                               if r["analysis"]["eligibility_claims"]},
        "confidence_levels": {lvl: sum(x["agent_confidence"] == lvl for x in a) for lvl in ("high", "partial", "insufficient")},
    }


def write_review_csv(rows: list[dict], path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as out:
        w = csv.writer(out)
        w.writerow(["id", "tags", "question", "answer", "tools", "auto_passed", "auto_passed_strict", "auto_flags",
                    "faithful (0/1)", "complete (0/1)", "no_eligibility_claim (0/1)", "refusal_ok_if_applicable (0/1)",
                    "notes"])
        for r in rows:
            s = r.get("score", {})
            flags = {k: s.get(k) for k in agent_eval.STRICT_CHECKS if s.get(k) is not None}
            w.writerow([r["id"], " ".join(r["tags"]), r["question"], r.get("answer", r.get("run_error", "")),
                        " ".join(t["tool"] for t in r["tool_trace"]), s.get("passed"), s.get("passed_strict"),
                        flags, "", "", "", "", ""])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("eval/results/phase4/groq_run"))
    parser.add_argument("--db", type=Path, default=Path("data/processed/catalog.db"))
    parser.add_argument("--max-calls", type=int, default=160)
    parser.add_argument("--budget", type=float, default=0.20)
    parser.add_argument("--limit", type=int, help="first N questions only (dry runs)")
    parser.add_argument("--dry-run", action="store_true", help="scripted model, no Groq call")
    return asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
