"""FastAPI backend: search, consult and compare funding topics, and ask the GrantPilot agent.

Run: python -m grantpilot.api [--db data/processed/catalog.db] [--port 8000]   (binds 127.0.0.1)
Every catalog value comes with the PDF page(s) of its evidence (`field_pages`, `evidence_quotes`).
"""

import argparse
import logging
import os
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager, closing
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from groq import APIConnectionError, APIError, APITimeoutError, RateLimitError
from httpx import HTTPError
from langgraph.errors import GraphRecursionError
from mcp.shared.exceptions import MCPError
from pydantic import BaseModel, Field

from grantpilot import catalog, compliance
from grantpilot.agent import AgentResult, run_agent
from grantpilot.llm import LocalError, chat_model
from grantpilot.mcp_client import PersistentSession, SessionUnavailable

DEFAULT_DB = Path("data/processed/catalog.db")
SUMMARY_EXCLUDE = {"requirements", "evidence_quotes"}
DEV_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")  # Vite dev server


def cors_origins_from_env() -> list[str]:
    """GRANTPILOT_CORS_ORIGINS: comma-separated origins allowed to call the API from a browser."""
    raw = os.getenv("GRANTPILOT_CORS_ORIGINS")
    return [o.strip() for o in raw.split(",") if o.strip()] if raw is not None else list(DEV_ORIGINS)
AgentRunner = Callable[[str], Awaitable[AgentResult]]


class CompareRequest(BaseModel):
    topic_ids: list[str] = Field(min_length=2, max_length=10)


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


class ReplayRequest(BaseModel):
    id: str = Field(min_length=1, max_length=40, pattern=r"^[a-z]{3}-\d{2}$")


def default_model():
    from grantpilot.config import Settings
    return chat_model(Settings.from_env())


def mcp_session(db_path: Path) -> PersistentSession:
    """One MCP server subprocess for the API's lifetime; MiniLM and BM25 are loaded once, at startup."""
    from mcp import Client

    from grantpilot.mcp_client import server_parameters, warm_document_search

    return PersistentSession(lambda: Client(server_parameters(db_path)), warmup=warm_document_search)


def mcp_agent_runner(session: PersistentSession, model_factory: Callable = default_model) -> AgentRunner:
    """Default runner: chat model + the shared MCP session (no subprocess per question)."""
    async def runner(question: str) -> AgentResult:
        model = model_factory()  # Check configuration before starting MCP work.
        return await run_agent(await session.get(), model, question)
    return runner


def with_pages(record: catalog.CallRecord, exclude: set[str] | None = None) -> dict:
    return {**record.model_dump(mode="json", exclude=exclude), "field_pages": catalog.field_pages(record)}


def create_app(
    db_path: Path = DEFAULT_DB, agent_runner: AgentRunner | None = None, cors_origins: list[str] | None = None,
    session: PersistentSession | None = None, pdf_dir: Path = compliance.DEFAULT_PDF_DIR,
) -> FastAPI:
    """`session`: MCP session opened at startup and closed at shutdown (default: one MCP subprocess,
    unless a custom `agent_runner` is given without a session)."""
    db_path = Path(db_path)
    mode = os.getenv("GRANTPILOT_MODE")
    model_info = {}
    if mode == "live" and agent_runner is None:
        # Construct the client without sending a request. Never log configuration errors.
        try:
            model = default_model()
            if hasattr(model, "settings"):
                model_info = {"provider": "ollama", "model": model.settings.ollama_model,
                              "timeout_s": model.settings.ollama_timeout}
            elif type(model).__name__ == "ChatGroq":
                model_info = {"provider": "groq", "model": model.model_name}
        except Exception:
            raise RuntimeError("Live configuration invalid. Check the provider settings and dependencies.") from None
    if session is None and agent_runner is None:
        session = mcp_session(db_path)
    runner = agent_runner or mcp_agent_runner(session, (lambda: model) if mode == "live" else default_model)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if session is not None and db_path.is_file():
            session.start()  # background: catalog routes are served while MCP and MiniLM load
        yield
        if session is not None:
            await session.close()

    app = FastAPI(title="GrantPilot AI API", version="0.1.0", lifespan=lifespan)
    origins = cors_origins_from_env() if cors_origins is None else cors_origins
    if origins:
        # Read-only API without cookies: explicit origins, no credentials.
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"],
                           allow_headers=["Content-Type"])

    def require_catalog() -> None:
        if not db_path.is_file():  # open_catalog would silently create an empty database
            raise HTTPException(503, "Catalog not found. Run python -m grantpilot catalog import.")

    def with_catalog(action):
        # One connection per request, opened in the worker thread that uses it.
        require_catalog()
        with closing(catalog.open_catalog(db_path)) as db:
            return action(db)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "catalog": db_path.is_file(),
                **model_info, **({"generation": mode} if mode in ("offline", "live") else {}),
                "mcp": session.status() if session is not None else "external"}

    @app.get("/calls")
    def search_calls(
        keyword: Annotated[str | None, Query(max_length=200)] = None,
        programme: Annotated[str | None, Query(max_length=200)] = None,
        domain: Annotated[str | None, Query(max_length=200)] = None,
        action_type: Annotated[str | None, Query(max_length=200)] = None,
        deadline_from: date | None = None,
        deadline_to: date | None = None,
    ) -> dict:
        """Matching topics with their main fields, source pages and per-field evidence pages."""
        filters = {"keyword": keyword, "programme": programme, "domain": domain, "action_type": action_type,
                   "deadline_from": deadline_from, "deadline_to": deadline_to}
        results = with_catalog(lambda db: [with_pages(r, SUMMARY_EXCLUDE) for r in catalog.search_calls(db, filters)])
        return {"count": len(results), "results": results}

    @app.get("/calls/{topic_id}")
    def get_call(topic_id: str) -> dict:
        """Full record: requirements and verbatim evidence quotes with physical PDF pages."""
        def get(db):
            if (record := catalog.get_call(db, topic_id)) is None:
                raise HTTPException(404, catalog.unknown_topic_message(db, topic_id))
            return with_pages(record)
        return with_catalog(get)

    @app.post("/calls/compare")
    def compare_calls(request: CompareRequest) -> dict:
        """Field -> {topic_id: value}, plus field_pages per topic; missing values are null."""
        def compare(db):
            for topic_id in request.topic_ids:
                if catalog.get_call(db, topic_id) is None:
                    raise HTTPException(404, catalog.unknown_topic_message(db, topic_id))
            try:
                compared = catalog.compare_calls(db, request.topic_ids)
            except ValueError as exc:  # e.g. the same ID twice
                raise HTTPException(400, str(exc)) from exc
            compared["field_pages"] = {t: catalog.field_pages(catalog.get_call(db, t)) for t in compared["title"]}
            return compared
        return with_catalog(compare)

    def topic(db, topic_id: str) -> catalog.CallRecord:
        if (record := catalog.get_call(db, topic_id)) is None:
            raise HTTPException(404, catalog.unknown_topic_message(db, topic_id))
        return record

    @app.get("/eligibility/countries")
    def eligibility_countries() -> dict:
        """Countries eligible for funding, as listed in the General Annexes (with the verified source)."""
        return compliance.countries(pdf_dir)

    @app.post("/calls/{topic_id}/eligibility")
    def check_eligibility(topic_id: str, profile: compliance.EligibilityProfile) -> compliance.EligibilityResult:
        """Indicative pre-check: SATISFIED / NOT_SATISFIED / INDETERMINATE per criterion, with verified quotes."""
        return with_catalog(lambda db: compliance.check_eligibility(topic(db, topic_id), profile, pdf_dir))

    @app.get("/calls/{topic_id}/documents")
    def required_documents(topic_id: str) -> compliance.DocumentsResult:
        """Documents to prepare, with status, stage, page limit and format when stated, and verified quotes."""
        return with_catalog(lambda db: compliance.required_documents(topic(db, topic_id), pdf_dir))

    @app.post("/ask")
    async def ask(request: AskRequest) -> dict:
        """Agent answer, tools called, sources (topic, document, pages, quotes) and guard warnings."""
        if not request.question.strip():
            raise HTTPException(422, "Question must not be empty.")
        if mode == "offline":
            raise HTTPException(503, "Offline mode. Live generation is disabled; use a recorded replay scenario.")
        require_catalog()
        try:
            result = await runner(request.question)
        except LocalError as exc:
            raise HTTPException(exc.status, str(exc)) from None
        except RateLimitError as exc:
            # Free-tier quota reached after the SDK's bounded retries: surface it, never switch provider.
            retry = exc.response.headers.get("retry-after")
            raise HTTPException(429, "Groq rate limit reached (free tier). Wait and retry, or use Ollama or a "
                                     "replay scenario.", headers={"Retry-After": retry} if retry else None) from None
        except APITimeoutError:
            raise HTTPException(504, "Groq did not answer within 60 s. Retry later.") from None
        except APIConnectionError:
            raise HTTPException(503, "Groq is unreachable. Check the network connection.") from None
        except SessionUnavailable as exc:  # generated locally from the exception type only
            raise HTTPException(503, str(exc)) from exc
        except ValueError as exc:
            # Validation errors from model clients can include their configuration.
            raise HTTPException(503, "Check the model configuration. Only legacy Groq requires GROQ_API_KEY.") from exc
        except (APIError, HTTPError, GraphRecursionError, OSError, MCPError, ExceptionGroup) as exc:
            # Groq, network, step limit, MCP session or subprocess failures (anyio wraps the latter in an
            # ExceptionGroup). Upstream details may be verbose or sensitive: report the type only.
            raise HTTPException(502, f"Agent failed ({type(exc).__name__}).") from exc
        return response_body(request.question, result)

    @app.get("/replay/scenarios")
    def replay_scenarios() -> dict:
        """Recorded questions whose model turns can be replayed against fresh MCP results."""
        from grantpilot import replay as recordings
        try:
            return {"recording": recordings.recording(), "scenarios": recordings.scenarios()}
        except (OSError, ValueError, KeyError) as exc:
            raise HTTPException(503, "Replay archive unavailable.") from exc

    @app.post("/replay")
    async def replay(request: ReplayRequest | None = None) -> dict:
        """Recorded model turns (no inference), fresh local MCP tool calls and fresh citation checks."""
        if session is None:
            raise HTTPException(409, "Replay needs the local MCP session.")
        require_catalog()
        from grantpilot import replay as recordings
        scenario = request.id if request else recordings.DEFAULT_ID
        try:
            question, recorded = recordings.recorded(scenario)
        except KeyError:
            raise HTTPException(404, f"Unknown replay scenario: {scenario}") from None
        except (OSError, ValueError) as exc:
            raise HTTPException(503, "Replay archive unavailable.") from exc
        try:
            result = await run_agent(await session.get(), recorded, question)
        except SessionUnavailable as exc:
            raise HTTPException(503, "Local tools are not ready.") from exc
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, MCPError, ExceptionGroup) as exc:
            raise HTTPException(502, "Replay failed. Check the archive and local evidence.") from exc
        return {**response_body(question, result), "generation": "replay", "scenario": scenario,
                "recording": recordings.recording()}

    def response_body(question: str, result: AgentResult) -> dict:
        data = asdict(result)
        return {
            "question": question, "answer": data["answer"], "tool_calls": data["tool_calls"],
            "sources": data["sources"],
            "warnings": {"unverified_topic_ids": data["unverified_ids"],
                         "missing_page_citation": data["missing_page_citation"],
                         "invalid_citations": data["invalid_citations"],
                         "stopped": data["stopped"], "unsourced_specifics": data["unsourced_specifics"],
                         "citation_problems": data["citation_problems"]},
            "citations": data["citations"],
            "steps": data["steps"],
            "model_calls": data["model_calls"],
            "confidence": {"level": data["confidence"], "reasons": data["confidence_reasons"],
                           "note": "Rule-based level from the evidence checks, not a probability."},
        }

    return app


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="grantpilot.api", description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s - %(message)s")
    uvicorn.run(create_app(args.db), host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
