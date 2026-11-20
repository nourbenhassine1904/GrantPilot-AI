"""Single-process deployment: the API under /api and the built React app under /.

Build the frontend first (cd frontend && npm run build), then:
    python -m grantpilot.serve [--port 8000] [--host 127.0.0.1] [--db data/processed/catalog.db]
The React app calls /api on the same origin, so no CORS is needed in this mode.
"""

import argparse
import logging
import sys
from pathlib import Path

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.staticfiles import StaticFiles

from grantpilot.api import DEFAULT_DB, create_app

DEFAULT_DIST = Path("frontend/dist")


class SinglePageApp(StaticFiles):
    """Static files with an index.html fallback, so client routes like /explorer survive a reload."""

    async def get_response(self, path: str, scope):
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            return await super().get_response("index.html", scope)


def create_site(dist: Path = DEFAULT_DIST, db_path: Path = DEFAULT_DB, api: FastAPI | None = None) -> FastAPI:
    if not (Path(dist) / "index.html").is_file():
        raise FileNotFoundError(f"Frontend build not found in {dist}. Run: cd frontend && npm run build")
    api = api or create_app(db_path, cors_origins=[])  # same origin: CORS not needed
    # Mounted apps do not run their own lifespan: forward it so the MCP session starts and stops with the site.
    site = FastAPI(title="GrantPilot AI", docs_url=None, redoc_url=None, openapi_url=None,
                   lifespan=lambda _site: api.router.lifespan_context(api))
    site.mount("/api", api)
    site.mount("/", SinglePageApp(directory=dist, html=True), name="frontend")
    return site


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="grantpilot.serve", description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--dist", type=Path, default=DEFAULT_DIST)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    try:
        site = create_site(args.dist, args.db)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s - %(message)s")
    print(f"GrantPilot AI on http://{args.host}:{args.port}  (API: /api, docs: /api/docs)")
    uvicorn.run(site, host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
