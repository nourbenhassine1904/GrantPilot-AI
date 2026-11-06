"""Three commands for the working vertical slice."""

import argparse
import json
import sys
from contextlib import closing
from pathlib import Path

from groq import APIError
from httpx import HTTPError
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from grantpilot.config import Settings
from grantpilot.embeddings import load_embedder
from grantpilot.index import connect, ingest_directory, search
from grantpilot.rag import answer_question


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
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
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
            ResponseHandlingException, UnexpectedResponse) as exc:
        print(f"Error ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1
