"""Command-line interface: RAG (ingest, search, ask) and the funding-call catalog."""

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from datetime import date
from pathlib import Path

from groq import APIError
from httpx import HTTPError
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from grantpilot import catalog
from grantpilot.config import Settings
from grantpilot.embeddings import load_embedder
from grantpilot.hybrid import MENTION, HybridIndex, hybrid_search
from grantpilot.index import connect, ingest_directory, search
from grantpilot.rag import answer_question

# Topics verified by hand in the Cluster 5 work programme; others can be passed with --topic.
DEFAULT_TOPICS = (
    "HORIZON-CL5-2026-09-D4-01",
    "HORIZON-CL5-2026-09-D4-03",
    "HORIZON-CL5-2027-02-D3-24",
    "HORIZON-CL5-2027-05-D4-06",
)


def add_catalog_parser(commands) -> None:
    parser = commands.add_parser("catalog", help="Evidence-backed SQLite catalog of funding topics")
    actions = parser.add_subparsers(dest="catalog_command", required=True)
    subs = {name: actions.add_parser(name) for name in ("import", "list", "show", "search", "compare")}
    for sub in subs.values():
        sub.add_argument("--db", type=Path, default=Path("data/processed/catalog.db"))
    subs["import"].add_argument("--pdf", type=Path, default=Path("data/raw/cluster5.pdf"))
    subs["import"].add_argument("--topic", action="append", help="Topic ID (repeatable)")
    subs["show"].add_argument("topic_id")
    subs["search"].add_argument("keyword")
    for name in ("programme", "domain", "action-type"):
        subs["search"].add_argument(f"--{name}")
    for name in ("deadline-from", "deadline-to"):
        subs["search"].add_argument(f"--{name}", type=date.fromisoformat, help="YYYY-MM-DD")
    subs["compare"].add_argument("topic_ids", nargs="+")


def run_catalog(args: argparse.Namespace) -> None:
    def show(data) -> None:
        print(json.dumps(data, ensure_ascii=False, indent=2))

    with closing(catalog.open_catalog(args.db)) as db:
        if args.catalog_command == "import":
            topics = args.topic or DEFAULT_TOPICS
            for topic_id in topics:
                catalog.save_call(db, catalog.extract_topic(args.pdf, topic_id))
            print(f"{len(topics)} topics imported into {args.db}.")
        elif args.catalog_command in ("list", "search"):
            filters = {} if args.catalog_command == "list" else {
                "keyword": args.keyword, "programme": args.programme, "domain": args.domain,
                "action_type": args.action_type, "deadline_from": args.deadline_from,
                "deadline_to": args.deadline_to,
            }
            show([
                record.model_dump(mode="json", include={
                    "topic_id", "title", "action_type", "deadline", "indicative_budget",
                })
                for record in catalog.search_calls(db, filters)
            ])
        elif args.catalog_command == "show":
            if (record := catalog.get_call(db, args.topic_id)) is None:
                raise ValueError(f"Unknown topic in catalog: {args.topic_id}")
            show(record.model_dump(mode="json"))
        else:
            show(catalog.compare_calls(db, args.topic_ids))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="grantpilot", description="PDF retrieval and evidence-grounded RAG")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("ingest", help="Index PDFs recursively")
    ingest.add_argument("--data-dir", type=Path, default=Path("data/raw"))
    for command in ("search", "ask"):
        sub = commands.add_parser(command)
        sub.add_argument("question")
        sub.add_argument("-k", "--top-k", type=int, default=5)
        sub.add_argument("--score-threshold", type=float, default=0.25)
        sub.add_argument("--mode", choices=["hybrid", "vector"], default="hybrid",
                         help="hybrid: BM25 + vectors (default, see docs/EVALUATION.md); vector: MiniLM only")
    add_catalog_parser(commands)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "catalog":
            # Catalog commands are local: no Qdrant, embedding model or Groq.
            run_catalog(args)
            return 0
        settings = Settings.from_env()
        if args.command != "ingest":
            if not args.question.strip():
                raise ValueError("Question must not be empty.")
            if args.top_k < 1 or not -1 <= args.score_threshold <= 1:
                raise ValueError("Require top_k >= 1 and a cosine threshold between -1 and 1.")
        with closing(connect(settings)) as client:
            model = load_embedder()
            if args.command == "ingest":
                count = ingest_directory(client, settings.collection, model, args.data_dir)
                print(f"{count} chunks indexed in {settings.collection}.")
                return 0
            if args.mode == "hybrid":
                hits = hybrid_search(client, settings.collection, model, args.question, top_k=args.top_k)
                # Same gate as vector mode: nothing is returned when no chunk is semantically close enough.
                if max((h.document.metadata.get("vector_score") or -1 for h in hits), default=-1) < args.score_threshold:
                    hits = []
            elif MENTION.search(args.question) and not HybridIndex.from_collection(
                client, settings.collection
            ).has_sections(args.question):
                hits = []
            else:
                hits = search(
                    client, settings.collection, model, args.question,
                    top_k=args.top_k, score_threshold=args.score_threshold,
                )
            if args.command == "ask":
                print(answer_question(args.question, hits, settings))
            else:
                print(json.dumps([
                    {"score": hit.score, "text": hit.document.page_content, **hit.document.metadata}
                    for hit in hits
                ], ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, RuntimeError, ImportError, APIError, HTTPError,
            ResponseHandlingException, UnexpectedResponse, sqlite3.Error) as exc:
        print(f"Error ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1
