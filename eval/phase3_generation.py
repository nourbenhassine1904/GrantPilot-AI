"""One campaign only. Default preflight is offline. Use --run only after checking prices and limits."""
import argparse
import asyncio
import hashlib
import json
import os
import time
from dataclasses import asdict
from email.utils import parsedate_to_datetime
from pathlib import Path

import httpx
from langchain_groq import ChatGroq
from mcp import Client
from transformers import AutoTokenizer

from grantpilot.agent import SYSTEM, run_agent
from grantpilot.benchmark.agent_eval import score
from grantpilot.benchmark.dataset import Question
from grantpilot.config import Settings
from grantpilot.mcp_client import server_parameters, tool_specs
from groq_benchmark import RecordingClient

ROOT = Path("eval/final_validation/phase3")
LOG = ROOT / "attempts.jsonl"
RAW = ROOT / "raw.jsonl"
MODEL = "openai/gpt-oss-20b"
WORST_MICRO = 1390  # 5000 * .17 + 1500 * .36
TOKENIZER = Path(".cache/gpt-oss-20b-tokenizer")


class Stop(Exception):
    pass


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()] if path.exists() else []


def save(path, row):
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def retry_seconds(value):
    try:
        return max(1, float(value)) + 1
    except (ValueError, TypeError):
        try:
            return max(1, parsedate_to_datetime(value).timestamp() - time.time()) + 1
        except (ValueError, TypeError, AttributeError):
            return 65


def count(tok, body):
    # Count both the Harmony rendering and the serialized messages + all tools.
    messages = []
    for m in body["messages"]:
        if m.get("tool_calls"):
            for c in m["tool_calls"]:
                fn = dict(c["function"])
                if isinstance(fn["arguments"], str):
                    fn["arguments"] = json.loads(fn["arguments"])
                messages.append(dict(role="assistant", content="", tool_calls=[{"function": fn}]))
        else:
            messages.append(m)
    rendered = tok.apply_chat_template(messages, tools=body["tools"], tokenize=False, add_generation_prompt=True)
    wire = json.dumps([body["messages"], body["tools"]], ensure_ascii=False)
    return max(len(tok.encode(s, add_special_tokens=False)) for s in (rendered, wire)) + 512



class Meter:
    def __init__(self, tok):
        self.tok = tok
        self.calls = rows(LOG)
        self.halt = None
        self.active = None
        self.error = None

    async def before(self, request):
        body = json.loads(request.content)
        size = count(self.tok, body)
        if (str(request.url) != "https://api.groq.com/openai/v1/chat/completions"
                or body["model"] != MODEL or body["max_tokens"] != 1500 or body.get("stream")):
            self.halt = "unexpected request"
        starts = [r for r in self.calls if r["event"] == "reserve"]
        n = len(starts) + 1
        # One additional non-generative GET counted. Even timeouts retain the full reservation.
        if n > 30 or n + 1 > 60 or n * WORST_MICRO > 50000:
            self.halt = "campaign cap"
        if self.halt or size > 4900:
            self.error = self.halt or f"input guard ({size} including margin)"
            raise Stop(self.error)
        ends = {r["n"]: r for r in self.calls if r["event"] == "end"}
        # Conservative sliding window. Keep unknown attempts at their maximum.
        latest = self.calls[-1] if self.calls else {}
        headers = latest.get("limits", {})
        tpm = min(6400, int(headers.get("limit-tokens", 8000)))
        if int(headers.get("remaining-requests", 1)) < 1 or tpm < size + 1500 or n >= int(headers.get("limit-requests", 100)):
            self.error = self.halt = "account limit"
            raise Stop(self.error)
        until = latest.get("time", 0) + latest.get("delay", 0)
        if int(headers.get("remaining-tokens", 8000)) < size + 1500:
            until = max(until, latest["time"] + 61)
        while True:
            now = time.time()
            recent = [ends.get(s["n"], s) for s in starts if now - ends.get(s["n"], s)["time"] < 61]
            if len(recent) >= 8 or sum(r.get("total", 6500) for r in recent) + size + 1500 > tpm:
                until = max(until, recent[0]["time"] + 61)
            if until <= now:
                break
            if until - now > 180:
                self.error = self.halt = "long retry-after"
                raise Stop(self.error)
            await asyncio.sleep(until - now + .1)
        self.active = dict(event="reserve", id=self.qid, n=n, time=time.time(), input_bound=size,
                           max_output=1500, cumulative_max_micro_usd=n * WORST_MICRO)
        save(LOG, self.active)
        self.calls.append(self.active)
        print(self.qid, n, size, flush=True)

    async def after(self, response):
        self.headers = {k.removeprefix("x-ratelimit-"): v for k, v in response.headers.items()
                        if k.startswith("x-ratelimit-") or k == "retry-after"}
        self.status = response.status_code

    def finish(self, reply=None, error=None):
        if self.active is None:
            return
        r = dict(event="end", id=self.qid, n=self.active["n"], time=time.time(), status=self.status,
                 limits=self.headers, error=error, latency_s=round(time.time()-self.active["time"], 3))
        if self.status == 429:
            r["delay"] = retry_seconds(self.headers.get("retry-after"))
        if reply is not None:
            u = reply.usage_metadata or {}
            a, b = u.get("input_tokens"), u.get("output_tokens")
            if a is None or b is None or a > self.active["input_bound"] or b > 1500:
                self.halt = "usage mismatch"
            if a is not None and b is not None:
                r.update(prompt=a, completion=b, total=a+b, usd=(17*a+36*b)/100000000)
        save(LOG, r)
        self.calls.append(r)
        self.active = None


class Guarded:
    def __init__(self, model, meter):
        self.model, self.meter = model, meter
        self.outputs = []

    def bind_tools(self, tools):
        self.bound = self.model.bind_tools(tools)
        return self

    async def ainvoke(self, messages):
        m = self.meter
        for trial in range(2):
            m.headers, m.status, m.error = {}, None, None
            try:
                reply = await self.bound.ainvoke(messages)
            except Exception as exc:
                m.finish(error=type(exc).__name__)
                if m.status == 429 and trial == 0 and m.headers.get('retry-after'):
                    if retry_seconds(m.headers['retry-after']) > 180:
                        m.halt = 'long retry-after'
                        raise
                    continue
                if m.status == 429:
                    m.halt = 'rate limit'
                elif m.status != 400 and not m.error:
                    m.halt = "transport or authentication failure"
                raise
            m.finish(reply)
            self.outputs.append(dict(content=reply.content, tool_calls=reply.tool_calls,
                                     finish=reply.response_metadata.get("finish_reason")))
            if m.halt or self.outputs[-1]["finish"] == "length":
                m.error = m.halt or "truncated"
                raise Stop(m.error)
            return reply


async def campaign(client, tok, questions, settings):
    meter = Meter(tok)
    completed = {r["id"] for r in rows(RAW)}
    if any(r["id"] not in completed for r in meter.calls):
        raise Stop("unreconciled attempt, inspect ledger before resuming")
    async with httpx.AsyncClient(follow_redirects=False, event_hooks={
            "request": [meter.before], "response": [meter.after]}) as http:
        llm = ChatGroq(api_key=settings.groq_api_key, model=MODEL, temperature=0, max_tokens=1500,
                       timeout=60, max_retries=0, http_async_client=http, base_url="https://api.groq.com")
        for q in questions:
            if q.id in completed or meter.halt:
                continue
            meter.qid, meter.error = q.id, None
            start = time.perf_counter()
            rec, model = RecordingClient(client), Guarded(llm, meter)
            row = dict(id=q.id, question=q.question, reference=q.model_dump(), answer=None, error=None)
            try:
                result = await run_agent(rec, model, q.question)
                row["result"] = asdict(result)
                if result.stopped or not str(result.answer).strip():
                    row["error"] = result.stopped or "empty"
                else:
                    row.update(answer=result.answer, score=score(q, result))
            except Exception as exc:
                row["error"] = meter.error or type(exc).__name__
            usage = [r for r in meter.calls if r["id"] == q.id and r["event"] == "end"]
            row.update(tool_trace=rec.trace, model_outputs=model.outputs, usage=usage,
                       usd_known=sum(r.get("usd", 0) for r in usage), latency_s=round(time.perf_counter()-start, 3))
            save(RAW, row)
            print(q.id, row["error"] or "answered", meter.halt, flush=True)


async def main(run):
    protocol = ROOT / "protocol.json"
    if hashlib.sha256(protocol.read_bytes()).hexdigest() != "75ea959c83db558318a36ff930a1a6b3866fe3167cc491a5af96b600d34e2a0e":
        raise Stop("protocol changed")
    questions = [Question.model_validate(q) for q in json.loads(protocol.read_bytes())["questions"]]
    settings = Settings.from_env()
    tok = AutoTokenizer.from_pretrained(TOKENIZER, local_files_only=True, trust_remote_code=False)
    async with Client(server_parameters()) as client:
        tools = await tool_specs(client)
        sizes = {q.id: count(tok, dict(messages=[dict(role="system", content=SYSTEM),
                                                 dict(role="user", content=q.question)], tools=tools)) for q in questions}
        print(len(tools), sizes, flush=True)
        if len(tools) != 6 or max(sizes.values()) > 5000:
            raise Stop("preflight")
        if run:
            if settings.groq_model != MODEL or not settings.groq_api_key:
                raise Stop("model or key missing")
            await campaign(client, tok, questions, settings)


if __name__ == "__main__":
    os.environ.update(HF_HUB_OFFLINE="1", LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false")
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", action="store_true")
    run = parser.parse_args().run
    lock = ROOT / ".campaign.lock"
    if run:
        lock.touch(exist_ok=False)
    try:
        asyncio.run(main(run))
    finally:
        if run:
            lock.unlink()
