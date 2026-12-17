"""Benchmark CLI.

python -m grantpilot.benchmark validate     # dataset schema + distribution (offline)
python -m grantpilot.benchmark resolve      # fill/refresh evidence chunk IDs from Qdrant
python -m grantpilot.benchmark retrieval [--mode vector|bm25|hybrid-rrf|hybrid]  # Recall, P@5, MRR, latency (no Groq)
python -m grantpilot.benchmark agent        # prints the planned Groq calls; add --confirm to run
python -m grantpilot.benchmark rescore      # re-apply current scoring rules to saved agent answers (no Groq)
"""

import argparse
import asyncio
import json
import sys
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from grantpilot.benchmark import agent_eval, retrieval
from grantpilot.benchmark.dataset import (
    DEFAULT_DATASET,
    dataset_hash,
    load_dataset,
    resolve_chunk_ids,
    save_dataset,
)
from grantpilot.config import EMBEDDING_MODEL, Settings

RESULTS = Path("eval/results")


def write(out_dir: Path, name: str, content) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, indent=2)
    (out_dir / name).write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {out_dir / name}")


def check_resolution(questions, chunks) -> None:
    """Stored chunk IDs must match the current index, otherwise metrics would be meaningless."""
    stored = {(q.id, i): item.chunk_ids for q in questions for i, item in enumerate(q.relevant)}
    problems = resolve_chunk_ids(questions, chunks)
    drift = [qid for (qid, i), ids in stored.items()
             if ids != next(q for q in questions if q.id == qid).relevant[i].chunk_ids]
    if problems or drift:
        raise ValueError(f"Dataset and index disagree ({problems or sorted(set(drift))}); "
                         "re-ingest the PDFs or run: python -m grantpilot.benchmark resolve")


def catalog_topics(db: Path) -> list[str]:
    """Topic IDs of the catalog (for per-topic metrics); empty if the catalog is absent."""
    if not db.is_file():
        return []
    from grantpilot import catalog

    with closing(catalog.open_catalog(db)) as connection:
        return [r.topic_id for r in catalog.search_calls(connection)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="grantpilot.benchmark", description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["validate", "resolve", "retrieval", "agent", "rescore"])
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--out", type=Path, default=RESULTS)
    parser.add_argument("--db", type=Path, default=Path("data/processed/catalog.db"))
    parser.add_argument("--confirm", action="store_true", help="agent: actually call Groq")
    parser.add_argument("--mode", choices=list(retrieval.MODES), default="vector",
                        help="vector; bm25 (BM25 alone); hybrid-rrf (BM25 + vectors, RRF); hybrid (+ entity filter on named IDs)")
    args = parser.parse_args(argv)
    try:
        questions = load_dataset(args.dataset)
        if args.command == "validate":
            print(f"{len(questions)} valid questions; by type: {dict(Counter(q.type for q in questions))}; "
                  f"agent subset: {len(agent_eval.agent_questions(questions))}")
            return 0
        if args.command == "agent":
            return run_agent_command(args, questions)
        if args.command == "rescore":
            return run_rescore_command(args, questions)
        from grantpilot.embeddings import load_embedder
        from grantpilot.index import connect

        settings = Settings.from_env()
        with closing(connect(settings)) as client:
            chunks = retrieval.scroll_chunks(client, settings.collection)
            if args.command == "resolve":
                problems = resolve_chunk_ids(questions, chunks)
                if problems:
                    raise ValueError("; ".join(problems))
                save_dataset(questions, args.dataset)
                print(f"chunk IDs resolved for {len(questions)} questions -> {args.dataset}")
                return 0
            check_resolution(questions, chunks)
            rows = retrieval.run_retrieval(questions, client, settings.collection, load_embedder(), args.mode,
                                           topics=catalog_topics(args.db))
        summary = retrieval.summarise(rows)
        summary["extended"] = retrieval.extended_summary(rows)
        meta = {"dataset": str(args.dataset), "dataset_sha256": dataset_hash(args.dataset),
                "collection": settings.collection, "indexed_chunks": len(chunks),
                "embedding_model": EMBEDDING_MODEL, "top_k": max(retrieval.KS), "mode": args.mode,
                "run_at": datetime.now(UTC).isoformat(timespec="seconds")}
        meta["abstention_curve"] = retrieval.abstention_curve(rows)
        # One file per mode; the original retrieval_results.json reference run is never overwritten.
        write(args.out, f"retrieval_results_{args.mode}.json", {"meta": meta, "summary": summary, "questions": rows})
        write(args.out, f"retrieval_report_{args.mode}.md", retrieval.markdown_report(meta, summary, rows))
        print(json.dumps(summary["overall"], indent=2))
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Error ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1


def run_agent_command(args, questions) -> int:
    subset = agent_eval.agent_questions(questions)
    low, high = (len(subset) * n for n in agent_eval.CALLS_PER_QUESTION)
    print(f"Agent benchmark: {len(subset)} questions, about {low}-{high} Groq chat calls "
          f"(model from GROQ_MODEL); MCP tools run locally.")
    if not args.confirm:
        print("Nothing sent. Re-run with --confirm to execute.")
        return 0
    from grantpilot.mcp_client import groq_model, server_parameters

    if not args.db.is_file():
        raise ValueError(f"catalog not found: {args.db}")
    settings = Settings.from_env()
    if settings.provider != "groq":
        raise ValueError("Historical Groq benchmark disabled. For local evaluation use eval/ollama_benchmark.py.")
    model = groq_model(settings)
    rows = asyncio.run(agent_eval.run_agent_benchmark(questions, server_parameters(args.db), model))
    summary = agent_eval.summarise(rows)
    meta = {"dataset_sha256": dataset_hash(args.dataset), "model": Settings.from_env().groq_model,
            "run_at": datetime.now(UTC).isoformat(timespec="seconds")}
    write(args.out, "agent_results.json", {"meta": meta, "summary": summary, "questions": rows})
    write(args.out, "agent_report.md", agent_eval.markdown_report(meta, summary))
    agent_eval.write_review_csv(rows, args.out / "agent_review.csv")
    print(json.dumps(summary, indent=2))
    return 0


def run_rescore_command(args, questions) -> int:
    """Raw results stay untouched; the re-scored copy is written next to them."""
    raw = json.loads((args.out / "agent_results.json").read_text(encoding="utf-8"))
    rows = agent_eval.rescore(questions, raw["questions"])
    summary = agent_eval.summarise(rows)
    initial = sum(1 for r in raw["questions"] if "run_error" not in r and agent_eval.passed(
        {**r, "unverified_ids": r["unverified_ids"]}))
    meta = {**raw["meta"], "rescored_with_dataset_sha256": dataset_hash(args.dataset),
            "rescored_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "initial_questions_passed": initial}
    write(args.out, "agent_results_rescored.json", {"meta": meta, "summary": summary, "questions": rows})
    write(args.out, "agent_report_rescored.md", agent_eval.markdown_report(meta, summary))
    changed = [f"{r['id']}: {o['passed'] if 'passed' in o else agent_eval.passed(o)} -> {r['passed']}"
               for o, r in zip(raw["questions"], rows, strict=True)
               if "run_error" not in r and agent_eval.passed(o) != r["passed"]]
    print(f"passed: {initial} -> {summary['questions_passed']} / {len(rows)}; changed: {changed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
