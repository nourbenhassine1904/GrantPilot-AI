from types import SimpleNamespace

import pytest
from groq import APIConnectionError
from httpx import Request
from qdrant_client.http.exceptions import ResponseHandlingException

from grantpilot import cli
from grantpilot.rag import MISSING_EVIDENCE


def test_cli_help():
    parser = cli.build_parser()
    assert parser.parse_args(["ingest"]).data_dir.as_posix() == "data/raw"
    assert parser.parse_args(["search", "research", "-k", "2"]).top_k == 2


def test_cli_search_and_empty_ask_without_groq(monkeypatch, capsys, embedder):
    monkeypatch.setattr(cli, "connect", lambda settings: SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(cli, "load_embedder", lambda: embedder)
    monkeypatch.setattr(cli, "search", lambda *args, **kwargs: [])
    assert cli.main(["search", "research"]) == 0
    assert capsys.readouterr().out.strip() == "[]"
    assert cli.main(["ask", "research"]) == 0
    assert MISSING_EVIDENCE in capsys.readouterr().out


def test_cli_invalid_limit_fails_before_loading_model(monkeypatch, capsys):
    def unexpected():
        raise AssertionError("model must not load")
    monkeypatch.setattr(cli, "load_embedder", unexpected)
    assert cli.main(["search", "research", "-k", "0"]) == 1
    assert "top_k" in capsys.readouterr().err


@pytest.mark.parametrize("error", [
    OSError("PDF cannot be read"),
    ValueError("Invalid configuration"),
    RuntimeError("Embedding model failed"),
    ResponseHandlingException(OSError("Qdrant unavailable")),
    APIConnectionError(request=Request("POST", "https://api.groq.com")),
])
def test_cli_expected_operational_errors_keep_exit_code_and_stderr(monkeypatch, capsys, error):
    def fail(settings):
        raise error
    monkeypatch.setattr(cli, "connect", fail)
    assert cli.main(["search", "research"]) == 1
    captured = capsys.readouterr()
    assert not captured.out
    assert f"Error ({type(error).__name__}):" in captured.err


def test_cli_does_not_hide_unexpected_programming_errors(monkeypatch):
    def fail(settings):
        raise AssertionError("Unexpected programming defect")
    monkeypatch.setattr(cli, "connect", fail)
    with pytest.raises(AssertionError, match="Unexpected programming defect"):
        cli.main(["search", "research"])
