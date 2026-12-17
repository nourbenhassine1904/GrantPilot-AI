"""Offline evaluation plan by default. --run enables real local inference only."""

import argparse
import asyncio
import hashlib
import json
import os
import platform
import time
from collections import Counter
from dataclasses import asdict
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from statistics import median

import httpx
from mcp import Client

from grantpilot.agent import run_agent
from grantpilot.benchmark.agent_eval import agent_questions, score, summarise
from grantpilot.benchmark.dataset import load_dataset
from grantpilot.config import Settings
from grantpilot.llm import LocalError, chat_model, inventory
from grantpilot.mcp_client import server_parameters

DATA = [Path("eval/questions.jsonl"), Path("eval/agent_questions_v2.jsonl")]
TARGETS = {
    "dat-06": "get_funding_call", "dat-02": "search_funding_calls",
    "mul-02": "compare_funding_calls", "elp-01": "check_eligibility",
    "doc-04": "list_required_documents", "oot-01": "search_documents",
}
PILOT = [*TARGETS, "elp-06", "amb-01", "una-01", "tec-01"]
ROOT = Path("eval/results/ollama")


def plan(stage):
    items = agent_questions([q for path in DATA for q in load_dataset(path)])
    by_id = {q.id: q for q in items}
    if len(by_id) != 50 or len(items) != 50:
        raise ValueError("Expected exactly 50 frozen agent questions.")
    ids = {"smoke": ["dat-06"], "tools": TARGETS, "pilot": PILOT, "full": by_id}[stage]
    return [by_id[key] for key in ids]


def save(path, data):
    # The per-question file is the commit point. A partial .tmp is never a result.
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8")
    tmp.replace(path)


def metadata(settings, entry):
    files = [*DATA, Path("eval/final_validation/corpus.json"), Path("data/processed/catalog.db"),
             *sorted(Path("data/raw").glob("*.pdf")), Path(__file__).resolve().relative_to(Path.cwd()),
             *sorted(Path("src/grantpilot").rglob("*.py"))]
    return {
        "provider": "ollama", "model": settings.ollama_model, "digest": entry["digest"],
        "quantization": entry.get("details", {}).get("quantization_level"),
        "ollama": httpx.get(settings.ollama_url + "/api/version", timeout=5, trust_env=False)
                      .raise_for_status().json()["version"],
        "url": settings.ollama_url, "context": settings.ollama_context,
        "max_tokens": settings.ollama_predict, "timeout_s": settings.ollama_timeout,
        "temperature": 0, "seed": 42, "collection": settings.collection,
        "hardware": {"cpu": os.getenv("GP_CPU") or platform.processor(), "threads": os.cpu_count(),
                     "os": platform.platform(), "ram_bytes": os.getenv("GP_RAM"), "gpu": os.getenv("GP_GPU")},
        "python": platform.python_version(),
        "packages": {p: version(p) for p in ("langchain-core", "langchain-ollama", "ollama", "langgraph", "mcp")},
        "sha256": {p.as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
    }


def check_run(folder, meta):
    folder.mkdir(exist_ok=True, parents=True)
    manifest = folder / "manifest.json"
    if manifest.exists():
        if json.loads(manifest.read_bytes()) != meta:
            raise ValueError("Run configuration changed. Choose another run ID.")
    else:
        if any(folder.glob("*-??.json")):
            raise ValueError("Cannot resume without the manifest.")
        save(manifest, meta)


def smoke_ok(result):
    return (any(t["tool"] == "get_funding_call" and not t.get("error") and t.get("executed", True)
                for t in result.tool_calls)
            and "15.75" in result.answer.replace(",", ".")
            and any(s["document"] == "cluster5.pdf" and 191 in s["pages"] and "15.75" in (s.get("quote") or "")
                    for s in result.sources)
            and any(c["valid"] and c["page"] == 191 and c["ref"] in
                    ("cluster5.pdf", "HORIZON-CL5-2026-09-D4-01") for c in result.citations)
            and not result.invalid_citations and not result.citation_problems)


async def measure(client, model, q):
    start = time.perf_counter()
    row = {"id": q.id, "question": q.question, "time_utc": datetime.now(UTC).isoformat()}
    try:
        result = await run_agent(client, model, q.question)
        row.update(result=asdict(result), model_calls=result.model_calls)
        if result.stopped or not result.answer.strip():
            row["run_error"] = "graph_stop" if result.stopped else "empty"
        else:
            row["score"] = score(q, result)
            if q.id == "dat-06":
                row["smoke_ok"] = smoke_ok(result)
    except LocalError as exc:
        row["run_error"] = exc.code
    except Exception as exc:
        row["run_error"] = type(exc).__name__
    row["latency_s"] = round(time.perf_counter() - start, 3)
    return row


def report(folder, questions):
    rows = []
    for q in questions:
        p = folder / (q.id + ".json")
        if p.exists():
            r = json.loads(p.read_bytes())
            if r["id"] != q.id or r["question"] != q.question:
                raise ValueError("Saved row does not match its frozen question.")
            rows.append(r)
    successful = [r for r in rows if "score" in r]
    latency = sorted(r["latency_s"] for r in successful)
    observed = {t["tool"] for r in rows for t in r.get("result", {}).get("tool_calls", [])
                if t.get("executed", True) and not t.get("error")}
    scored = [{**r.get("score", {}), "model_calls": r.get("model_calls"), "id": r["id"],
               **({"run_error": r["run_error"]} if "run_error" in r else {})} for r in rows]
    return {
        "planned": len(questions), "attempted": len(rows), "answered": len(successful),
        "pending": len(questions) - len(rows), "errors": dict(Counter(r["run_error"] for r in rows if "run_error" in r)),
        "median_answer_s": median(latency) if latency else None,
        "p95_answer_s": latency[(95 * len(latency) + 99) // 100 - 1] if latency else None,
        "successful_tools": sorted(observed), "missing_tools": sorted(set(TARGETS.values()) - observed),
        "target_hit": {r["id"]: any(t["tool"] == TARGETS[r["id"]] and t.get("executed", True)
                                    and not t.get("error") for t in r.get("result", {}).get("tool_calls", []))
                       for r in rows if r["id"] in TARGETS},
        "smoke_ok": next((r.get("smoke_ok", False) for r in rows if r["id"] == "dat-06"), None),
        "automatic": summarise(scored),
    }


async def run(stage, questions, folder, settings):
    if settings.provider != "ollama":
        raise ValueError("Only local Ollama is allowed.")
    check_run(folder, metadata(settings, inventory(settings)))
    pending = [q for q in questions if not (folder / (q.id + ".json")).exists()]
    if pending:
        model = chat_model(settings)
        async with Client(server_parameters()) as client:
            if {t.name for t in (await client.list_tools()).tools} != set(TARGETS.values()):
                raise ValueError("Expected the six GrantPilot tools.")
            for q in pending:
                row = await measure(client, model, q)
                save(folder / (q.id + ".json"), row)
                print(q.id, row.get("run_error", "answered"), row["latency_s"], flush=True)
                if row.get("run_error") in ("missing", "server", "timeout"):
                    break
    summary = report(folder, questions)
    save(folder / f"summary_{stage}.json", summary)
    print(json.dumps(summary, indent=2))
    return int(bool(summary["errors"] or summary["pending"] or summary["smoke_ok"] is False
                    or (stage == "tools" and summary["missing_tools"])))


def main():
    import re
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=("smoke", "tools", "pilot", "full"), default="smoke")
    parser.add_argument("--run-id", default="qwen-local")
    parser.add_argument("--run", action="store_true", help="Allow real local model calls")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,60}", args.run_id):
        parser.error("Invalid run ID")
    questions = plan(args.stage)
    print(args.stage, len(questions), [q.id for q in questions])
    if not args.run:
        print("Plan only. No model or tool execution.")
        return 0
    os.environ.update(GRANTPILOT_PROVIDER="ollama", GRANTPILOT_MODE="live", PYTHON_DOTENV_DISABLED="1",
                      HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", LANGSMITH_TRACING="false",
                      LANGCHAIN_TRACING="false", LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING_V2="false",
                      HF_HOME=str(Path(".cache/huggingface").resolve()), QDRANT_URL="http://127.0.0.1:6333")
    os.environ.setdefault("QDRANT_COLLECTION", "grantpilot_minilm_final_v1")  # Test-GrantPilotOllama.ps1 sets it
    for key in ("GROQ_API_KEY", "OLLAMA_API_KEY"):
        os.environ.pop(key, None)
    folder = ROOT / args.run_id
    folder.mkdir(parents=True, exist_ok=True)
    # OS lock is released even if the worker dies.
    import filelock
    with filelock.FileLock(folder / ".run.lock", timeout=0):
        return asyncio.run(run(args.stage, questions, folder, Settings.from_env()))


if __name__ == "__main__":
    raise SystemExit(main())
