"""Phase 4B, run 2: the questions not finished by run 1, with a tokens-per-minute limiter.

Same agent, MCP server, scoring and recording as eval/groq_benchmark.py (imported, unchanged). Differences:
- only questions without a score in the run-1 raw.jsonl; run-1 files are never written;
- sliding 60 s window: before each request, tokens used in the last 60 s (actual prompt + completion of
  finished requests) + an estimate of the next request must stay <= TPM_TARGET (margin under the 8 000 limit);
  the estimate is the conversation size (chars / 3, conservative) + a completion reserve;
- after a 429: wait the reset given by the API (retry-after / x-ratelimit-reset-tokens headers, or the
  "try again in Xs" message) + 5 s; at least 60 s when none is given; 3 consecutive 429s stop the run;
- timeouts / connection errors are NOT retried (the request may have been processed): the incident and a
  worst-case cost are recorded, and that question ends with a run_error;
- every attempt counts towards --max-calls; the budget guard refuses a request that could exceed --budget.

    python eval/groq_benchmark_resume.py --run1 eval/results/phase4/groq_run_2026-11-24 \
        --out eval/results/phase4/groq_run_2026-11-24_part2 --max-calls 60 --budget 0.02
"""

import argparse
import asyncio
import json
import re
import time
from collections import deque
from datetime import UTC, datetime
from pathlib import Path

import groq_benchmark as g  # same folder (eval/)
from mcp import Client

from grantpilot.agent import SYSTEM, run_agent
from grantpilot.benchmark import agent_eval
from grantpilot.benchmark.dataset import dataset_hash, load_dataset
from grantpilot.config import Settings
from grantpilot.mcp_client import server_parameters

TPM_LIMIT = 8000
TPM_TARGET = 6500  # safety margin under the limit reported by the API
COMPLETION_RESERVE = 1500
NO_RESET_WAIT = 60.0
AMBIGUOUS = ("APITimeoutError", "APIConnectionError", "TimeoutError", "ReadTimeout")


class QuotaExhausted(g.Stop):
    """Repeated 429s despite waiting for the announced reset."""


def reset_seconds(exc) -> float | None:
    """Reset delay announced by the API for a 429, if any (headers first, then the message)."""
    headers = getattr(getattr(exc, "response", None), "headers", None) or {}
    candidates = []
    for name in ("retry-after", "x-ratelimit-reset-tokens", "x-ratelimit-reset-requests"):
        value = headers.get(name)
        if value:
            # "14.07s", "1m2.5s", "375ms" or plain seconds
            m = re.fullmatch(r"(?:(\d+(?:\.\d+)?)m(?!s))?(?:(\d+(?:\.\d+)?)s)?(?:(\d+(?:\.\d+)?)ms)?", value.strip())
            if m and any(m.groups()):
                candidates.append(float(m[1] or 0) * 60 + float(m[2] or 0) + float(m[3] or 0) / 1000)
            elif re.fullmatch(r"\d+(?:\.\d+)?", value.strip()):
                candidates.append(float(value))
    if m := re.search(r"try again in (\d+(?:\.\d+)?)(ms|s)", str(exc)):
        candidates.append(float(m[1]) / (1000 if m[2] == "ms" else 1))
    return max(candidates) if candidates else None


class Limiter:
    def __init__(self):
        self.window: deque[tuple[float, int]] = deque()  # (finish time, prompt + completion tokens)
        self.waits: list[dict] = []

    def used(self, now: float) -> int:
        while self.window and now - self.window[0][0] >= 60:
            self.window.popleft()
        return sum(t for _, t in self.window)

    async def wait_for(self, estimate: int, question: str) -> None:
        while True:
            now = time.monotonic()
            used = self.used(now)
            if used + estimate <= TPM_TARGET or not self.window:
                return
            delay = 60 - (now - self.window[0][0]) + 0.5
            self.waits.append({"question": question, "reason": "tpm_window", "used": used, "estimate": estimate,
                               "wait_s": round(delay, 2)})
            await asyncio.sleep(delay)

    def add(self, tokens: int) -> None:
        self.window.append((time.monotonic(), tokens))


def chars(obj) -> int:
    return len(json.dumps(obj, ensure_ascii=False, default=str))


class PacedModel:
    def __init__(self, model, meter: g.Meter, limiter: Limiter, incidents: list, max_429: int = 3):
        self.model, self.meter, self.limiter, self.incidents, self.max_429 = model, meter, limiter, incidents, max_429
        self.last_messages = None

    def bind_tools(self, tools):
        bound, outer = self.model.bind_tools(tools), self
        tools_chars = chars(tools)

        class Bound:
            async def ainvoke(self, messages):
                outer.last_messages = messages
                estimate = (chars([m.content for m in messages]) + tools_chars + len(SYSTEM)) // 3 + COMPLETION_RESERVE
                consecutive_429 = 0
                while True:
                    await outer.limiter.wait_for(estimate, outer.meter.question)
                    outer.meter.guard()
                    started = time.perf_counter()
                    try:
                        reply = await bound.ainvoke(messages)
                    except Exception as exc:
                        name = type(exc).__name__
                        latency = time.perf_counter() - started
                        outer.meter.record(None, latency, consecutive_429, f"{name}: {exc}"[:300])
                        if name == "RateLimitError":
                            consecutive_429 += 1
                            reset = reset_seconds(exc)
                            wait = NO_RESET_WAIT if reset is None else reset + 5
                            outer.limiter.waits.append({"question": outer.meter.question, "reason": "429",
                                                        "announced_reset_s": reset, "wait_s": round(wait, 2)})
                            if consecutive_429 >= outer.max_429:
                                raise QuotaExhausted(f"{consecutive_429} consecutive 429s") from exc
                            await asyncio.sleep(wait)
                            continue
                        if name in AMBIGUOUS or "timeout" in str(exc).lower():
                            # Possibly processed and billed: count a worst-case cost, never retry blindly.
                            worst = estimate * g.PRICE_IN + COMPLETION_RESERVE * g.PRICE_OUT
                            outer.meter.cost += worst
                            outer.incidents.append({"question": outer.meter.question, "error": f"{name}: {exc}"[:300],
                                                    "worst_case_cost_usd": round(worst, 6), "retried": False})
                        raise
                    outer.meter.record(reply, time.perf_counter() - started, consecutive_429)
                    last = outer.meter.calls[-1]
                    last["estimated_tokens"] = estimate
                    outer.limiter.add(last["prompt_tokens"] + last["completion_tokens"])
                    return reply
        return Bound()


def message_dump(messages) -> list[dict]:
    return [{"type": m.type, "content": m.content,
             **({"tool_calls": m.tool_calls} if getattr(m, "tool_calls", None) else {}),
             **({"tool_call_id": m.tool_call_id} if getattr(m, "tool_call_id", None) else {})} for m in messages or []]


async def run(args) -> int:
    done = {json.loads(line)["id"] for line in (args.run1 / "raw.jsonl").read_text(encoding="utf-8").splitlines()
            if "score" in json.loads(line)}
    questions = [q for p in g.DATASETS for q in agent_eval.agent_questions(load_dataset(p)) if q.id not in done]
    expected = ["una-04", "amb-01", "amb-02", "amb-03", *[f"oot-{i:02d}" for i in range(1, 10)]]
    if [q.id for q in questions] != expected:
        raise SystemExit(f"unexpected remaining questions: {[q.id for q in questions]}")
    settings = Settings.from_env()
    if not settings.groq_api_key:
        raise SystemExit("GROQ_API_KEY missing")
    from langchain_groq import ChatGroq

    model = ChatGroq(model=g.MODEL, api_key=settings.groq_api_key, temperature=0, timeout=60, max_retries=0)
    meter, limiter, incidents = g.Meter(args.max_calls, args.budget), Limiter(), []
    paced = PacedModel(model, meter, limiter, incidents)
    args.out.mkdir(parents=True, exist_ok=False)  # never overwrite a previous run
    raw_path = args.out / "raw.jsonl"
    rows, stopped = [], None
    started_at = datetime.now(UTC).isoformat(timespec="seconds")
    async with Client(server_parameters(args.db)) as client:
        warm = time.perf_counter()
        await client.call_tool("search_documents", {"query": "warm-up", "top_k": 1})
        warmup_s = round(time.perf_counter() - warm, 2)
        for q in questions:
            meter.question = q.id
            recorder = g.RecordingClient(client)
            first_call, waits_before, t0 = len(meter.calls), len(limiter.waits), time.perf_counter()
            record = {"id": q.id, "dataset": "questions.jsonl" if q.id.startswith("una") else "agent_questions_v2.jsonl",
                      "type": q.type, "tags": g.tags(q), "question": q.question}
            try:
                result = await run_agent(recorder, paced, q.question)
                row = agent_eval.score(q, result)
                record.update(score=row, answer=result.answer, analysis=g.analyse(q, result, recorder.trace, row))
            except g.Stop as exc:
                stopped = str(exc)
                record.update(run_error=f"stopped before completion: {exc}")
            except Exception as exc:  # noqa: BLE001 - recorded per question
                record.update(run_error=f"{type(exc).__name__}: {exc}"[:500])
            calls = meter.calls[first_call:]
            waits = limiter.waits[waits_before:]
            record.update(
                latency_s=round(time.perf_counter() - t0, 2),
                quota_wait_s=round(sum(w["wait_s"] for w in waits), 2), quota_waits=waits,
                active_latency_s=round(sum(c["latency_s"] for c in calls if not c["error"])
                                       + sum(t["latency_s"] for t in recorder.trace), 3),
                last_prompt_messages=message_dump(paced.last_messages),
                tool_trace=recorder.trace, model_calls=len(calls), model_call_usage=calls,
                prompt_tokens=sum(c["prompt_tokens"] for c in calls),
                completion_tokens=sum(c["completion_tokens"] for c in calls),
                cost_usd=round(sum(c["cost_usd"] for c in calls), 7))
            rows.append(record)
            with raw_path.open("a", encoding="utf-8") as out:
                out.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
            status = "ERR " + record["run_error"][:70] if "run_error" in record else (
                "PASS" if record["score"]["passed"] else "fail")
            print(f"{q.id} {status} | attempts {len(meter.calls)} | {meter.cost:.5f} USD | "
                  f"quota wait {record['quota_wait_s']}s", flush=True)
            if stopped:
                break
    (args.out / "model_calls.json").write_text(json.dumps(meter.calls, indent=2), encoding="utf-8")
    (args.out / "quota_waits.json").write_text(json.dumps(limiter.waits, indent=2), encoding="utf-8")
    meta = {"model": g.MODEL, "system_prompt": SYSTEM, "run1": str(args.run1),
            "price_usd_per_token": {"input": g.PRICE_IN, "output": g.PRICE_OUT,
                                    "source": "console.groq.com/docs/models, read 2026-11-24"},
            "tpm": {"limit": TPM_LIMIT, "target": TPM_TARGET, "completion_reserve": COMPLETION_RESERVE,
                    "no_reset_wait_s": NO_RESET_WAIT},
            "datasets": {str(p): dataset_hash(p) for p in g.DATASETS}, "started_at": started_at,
            "finished_at": datetime.now(UTC).isoformat(timespec="seconds"), "warmup_s": warmup_s,
            "max_calls": args.max_calls, "budget_usd": args.budget, "stopped": stopped,
            "ambiguous_incidents": incidents, "questions_planned": len(questions),
            "questions_finished": sum("run_error" not in r for r in rows)}
    summary = g.summarise(rows, meter)
    summary["totals"]["rate_limited_attempts"] = sum(1 for c in meter.calls if (c["error"] or "").startswith("RateLimit"))
    summary["totals"]["quota_wait_s"] = round(sum(w["wait_s"] for w in limiter.waits), 1)
    ok = sorted(c["latency_s"] for c in meter.calls if not c["error"])
    summary["totals"]["successful_request_latency_s"] = {
        "n": len(ok), "p50": ok[len(ok) // 2] if ok else None,
        "p95": ok[max(0, -(-len(ok) * 95 // 100) - 1)] if ok else None, "max": ok[-1] if ok else None}
    (args.out / "summary.json").write_text(json.dumps({"meta": meta, "summary": summary}, indent=2,
                                                      ensure_ascii=False), encoding="utf-8")
    g.write_review_csv(rows, args.out / "human_review.csv")
    print(json.dumps({"stopped": stopped, **summary["totals"]}, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run1", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--db", type=Path, default=Path("data/processed/catalog.db"))
    parser.add_argument("--max-calls", type=int, default=60)
    parser.add_argument("--budget", type=float, default=0.02)
    return asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
