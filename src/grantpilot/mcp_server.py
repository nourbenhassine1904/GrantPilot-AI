"""MCP server exposing GrantPilot's read-only tools (stdio transport).

Start: python -m grantpilot.mcp_server [--db data/processed/catalog.db]
Catalog tools use SQLite only; check_eligibility and list_required_documents also re-check their quotes
on the PDF pages (no model, no index). search_documents uses the Qdrant index (hybrid BM25 + MiniLM
retrieval), loaded on its first call. No tool writes data, runs SQL from the model, or calls Groq.
"""

import argparse
import re
import sys
import threading
from collections.abc import Callable
from contextlib import closing
from datetime import date
from pathlib import Path
from typing import Annotated, Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from grantpilot import catalog, compliance
from grantpilot.catalog import field_pages

DEFAULT_DB = Path("data/processed/catalog.db")
SUMMARY_EXCLUDE = {"requirements", "evidence_quotes"}
MIN_COSINE = 0.25  # same a-priori gate as the `search` command (--score-threshold default)
MAX_PASSAGES = 8
DocumentSearch = Callable[[str, int], list[dict]]


def qdrant_document_search() -> DocumentSearch:
    """Hybrid search over the indexed PDFs; client, model and BM25 index are built once, lazily.

    Sync tools run in worker threads: the lock stops two first calls from loading MiniLM twice.
    """
    state: dict = {}
    lock = threading.Lock()

    def run(query: str, top_k: int) -> list[dict]:
        from httpx import HTTPError
        from qdrant_client.http.exceptions import (
            ResponseHandlingException,
            UnexpectedResponse,
        )

        from grantpilot.config import Settings
        from grantpilot.embeddings import load_embedder
        from grantpilot.hybrid import HybridIndex, hybrid_search
        from grantpilot.index import connect

        try:
            with lock:
                if not state:
                    settings = Settings.from_env()
                    client = connect(settings)
                    index = HybridIndex.from_collection(client, settings.collection)
                    # Published only when complete, so a failure leaves nothing half-built.
                    state.update(client=client, collection=settings.collection, index=index,
                                 model=load_embedder())
                ready = dict(state)
            hits = hybrid_search(ready["client"], ready["collection"], ready["model"], query,
                                 top_k=top_k, index=ready["index"])
        except (OSError, HTTPError, ResponseHandlingException, UnexpectedResponse) as exc:
            with lock:
                state.clear()
            raise ValueError(f"Document search unavailable (is Qdrant running?): {type(exc).__name__}") from exc
        best = max((h.document.metadata.get("vector_score") or -1 for h in hits), default=-1)
        if best < MIN_COSINE:
            return []  # nothing semantically close enough: report no relevant passage
        return [{"document": h.document.metadata["source"], "page": h.document.metadata["page"],
                 "chunk_id": h.document.metadata["chunk_id"], "text": h.document.page_content} for h in hits]

    return run


def create_server(db_path: Path = DEFAULT_DB, document_search: DocumentSearch | None = None,
                  pdf_dir: Path = compliance.DEFAULT_PDF_DIR) -> MCPServer:
    db_path = Path(db_path)
    documents = document_search or qdrant_document_search()
    server = MCPServer(
        "grantpilot-catalog",
        instructions="Horizon Europe funding topics; every value cites a PDF page and verbatim quote.",
    )

    def run(action):
        # One connection per call: tools may run in worker threads, SQLite connections must not be shared.
        with closing(catalog.open_catalog(db_path)) as db:
            try:
                return action(db)
            except ValueError as exc:  # expected failures (unknown topic, bad filters) reach the client
                raise ToolError(str(exc)) from exc

    @server.tool()
    def search_funding_calls(
        keyword: Annotated[str | None, Field(
            description="Text searched in topic ID, call ID, title, domain, requirements. "
                        "A call ID such as HORIZON-CL5-2026-09 returns all topics of that call.",
        )] = None,
        programme: Annotated[str | None, Field(description="Substring, e.g. 'Horizon Europe'")] = None,
        domain: Annotated[str | None, Field(description="Substring of the destination title")] = None,
        action_type: Annotated[str | None, Field(description="Type or prefix, e.g. 'Innovation Actions'")] = None,
        deadline_from: Annotated[date | None, Field(description="Earliest deadline, YYYY-MM-DD")] = None,
        deadline_to: Annotated[date | None, Field(description="Latest deadline, YYYY-MM-DD")] = None,
    ) -> list[dict[str, Any]]:
        """Search funding topics. Returns main fields and pages; an empty list means no match.

        field_pages gives, for each field, the PDF page(s) of its evidence: cite those.
        source_pages only lists every page used for the topic.
        indicative_budget is the total indicative budget of the topic in EUR million.
        """
        # A model may write a filter into the text search ("deadline_to:2027"), which silently matches nothing.
        if keyword and (misplaced := re.match(r"\s*(deadline_from|deadline_to|programme|domain|action_type)\s*[:=]",
                                              keyword, re.IGNORECASE)):
            raise ToolError(f"'{misplaced.group(1)}' is a parameter, not a keyword. Call search_funding_calls again "
                            f"with {misplaced.group(1).lower()}=<value>, e.g. deadline_to='2026-12-31' for "
                            "'before 2027', and no keyword.")
        filters = {
            "keyword": keyword, "programme": programme, "domain": domain, "action_type": action_type,
            "deadline_from": deadline_from, "deadline_to": deadline_to,
        }
        return run(lambda db: [
            {**record.model_dump(mode="json", exclude=SUMMARY_EXCLUDE), "field_pages": field_pages(record)}
            for record in catalog.search_calls(db, filters)
        ])

    @server.tool()
    def get_funding_call(
        topic_id: Annotated[str, Field(
            description="Topic ID, e.g. HORIZON-CL5-2026-09-D4-01 (not a call ID such as HORIZON-CL5-2026-09)",
        )],
    ) -> catalog.CallRecord:
        """Full record of one topic: requirements and evidence quotes with physical PDF pages.

        Only topic IDs are accepted; for a call ID use search_funding_calls(keyword=<call ID>).
        """
        def get(db):
            if (record := catalog.get_call(db, topic_id)) is None:
                raise ValueError(catalog.unknown_topic_message(db, topic_id))
            return record
        return run(get)

    @server.tool()
    def compare_funding_calls(
        topic_ids: Annotated[list[str], Field(min_length=2, description="At least two topic IDs")],
    ) -> dict[str, dict[str, Any]]:
        """Compare topics side by side: field -> {topic_id: value}; missing values are null.

        field_pages -> {topic_id: {field: evidence pages}} gives the pages to cite for each value.
        """
        def compare(db):
            compared = catalog.compare_calls(db, topic_ids)  # validates the IDs first
            compared["field_pages"] = {t: field_pages(catalog.get_call(db, t)) for t in compared["title"]}
            return compared
        return run(compare)

    def topic(db, topic_id: str) -> catalog.CallRecord:
        if (record := catalog.get_call(db, topic_id)) is None:
            raise ValueError(catalog.unknown_topic_message(db, topic_id))
        return record

    @server.tool()
    def check_eligibility(
        topic_id: Annotated[str, Field(description="Topic ID, e.g. HORIZON-CL5-2026-09-D4-01")],
        country: Annotated[str | None, Field(max_length=100, description="Country of establishment")] = None,
        organisation_type: Annotated[compliance.OrgType | None, Field(description=(
            "Only if stated. SME or company -> private_for_profit; university -> higher_education"))] = None,
        has_gender_equality_plan: bool | None = None,
        controlled_by_china: Annotated[bool | None, Field(
            description="Directly or indirectly controlled by China or by an entity established in China")] = None,
        uses_satellite_data: Annotated[bool | None, Field(
            description="Project uses satellite-based earth observation, positioning, navigation or timing data")] = None,
        consortium_countries: Annotated[list[str] | None, Field(
            max_length=50, description="Country of each independent beneficiary, the applicant's included")] = None,
    ) -> compliance.EligibilityResult:
        """Indicative eligibility pre-check of a profile against the documented conditions of one topic.

        Pass only facts the user stated; leave every other field unset (unset = unknown -> INDETERMINATE).

        Each criterion is SATISFIED, NOT_SATISFIED, NOT_APPLICABLE (rule does not concern the profile; never
        report it as met) or INDETERMINATE (missing information or unverifiable
        evidence), with its justification and verified quotes (document, page). Omitted profile fields give
        INDETERMINATE. Never present the result as an official eligibility decision: report `disclaimer`.
        """
        profile = compliance.EligibilityProfile(
            country=country, organisation_type=organisation_type, has_gender_equality_plan=has_gender_equality_plan,
            controlled_by_china=controlled_by_china, uses_satellite_data=uses_satellite_data,
            consortium_countries=consortium_countries)
        return run(lambda db: compliance.check_eligibility(topic(db, topic_id), profile, pdf_dir))

    @server.tool()
    def list_required_documents(
        topic_id: Annotated[str, Field(description="Topic ID, e.g. HORIZON-CL5-2026-09-D4-01")],
    ) -> compliance.DocumentsResult:
        """Documents to prepare for one topic: status (MANDATORY, CONDITIONAL, OPTIONAL, UNDETERMINED), stage,
        page limit and format when the documents state them, with verified quotes (document, page).
        `missing` lists what the documents do not say.
        """
        return run(lambda db: compliance.required_documents(topic(db, topic_id), pdf_dir))

    @server.tool()
    def search_documents(
        query: Annotated[str, Field(min_length=3, max_length=500, description=(
            "Question or keywords about the official documents, e.g. 'maximum funding rate Innovation action'"))],
        # Groq rejects a whole generation whose arguments break the schema (top_k=10 with le=8 left 6 benchmark
        # questions without an answer): accept a wide range and cap it here instead.
        top_k: Annotated[int, Field(ge=1, le=50, description=(
            f"Number of passages; values above {MAX_PASSAGES} are reduced to {MAX_PASSAGES}"))] = 5,
    ) -> list[dict[str, Any]]:
        """Search the official Horizon Europe PDFs (General Introduction, General Annexes, Cluster 5 work
        programme) for rules, conditions and topic scope. Returns verbatim passages with document and
        physical page: cite them as (document, p. N). An empty list means no relevant passage was found.
        Passages about another subject do not answer the question: do not repeat the search, say it was not found.
        """
        try:
            return documents(query, min(top_k, MAX_PASSAGES))
        except ValueError as exc:
            raise ToolError(str(exc)) from exc

    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="grantpilot.mcp_server", description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    args = parser.parse_args(argv)
    if not args.db.is_file():
        # stdout carries the MCP protocol: diagnostics go to stderr only.
        print(f"Error: catalog not found: {args.db}. Run: python -m grantpilot catalog import", file=sys.stderr)
        return 1
    create_server(args.db).run("stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
