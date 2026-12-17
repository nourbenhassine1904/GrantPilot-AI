"""Explicit chat providers. Constructing a client never runs or downloads a model."""

import asyncio
import re
from dataclasses import dataclass, replace

import httpx
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from grantpilot.config import Settings


class LocalError(RuntimeError):
    """Safe, stable errors for the UI and the offline evaluation ledger."""

    def __init__(self, code: str):
        self.code = code
        self.status, message = {
            "server": (503, "Ollama is unreachable. Start the local server and check its port."),
            "missing": (503, "Local model missing. Check the installed tag with ollama list."),
            "timeout": (504, "Ollama exceeded the time limit. Check available RAM and the timeout."),
            "tool": (502, "Ollama produced an invalid tool call. Check model tool support."),
            "invalid": (502, "Ollama returned an empty, truncated or malformed response."),
            "context": (502, "Ollama reached its context limit. Try a shorter question or increase the window."),
        }[code]
        super().__init__(message)


def validate_local(s: Settings):
    if not re.fullmatch(r"http://(?:127\.0\.0\.1|localhost):[0-9]{1,5}", s.ollama_url):
        raise ValueError("Ollama requires a loopback HTTP URL with an explicit port.")
    if not 1 <= int(s.ollama_url.rsplit(":", 1)[1]) <= 65535:
        raise ValueError("Invalid Ollama port.")
    if (not re.fullmatch(r"[\w./-]+:[\w.-]+", s.ollama_model, re.ASCII)
            or "cloud" in s.ollama_model.lower()):
        raise ValueError("Use a local Ollama model with an explicit tag.")
    if not (2048 <= s.ollama_context <= 131072 and 1 <= s.ollama_predict <= s.ollama_context // 2
            and 1 <= s.ollama_timeout <= 900):
        raise ValueError("Invalid Ollama context, token cap or timeout.")


def inventory(s: Settings):
    """GET only. Verify a local artifact before allowing a chat request."""
    validate_local(s)
    try:
        res = httpx.get(s.ollama_url + "/api/tags", timeout=4, trust_env=False, follow_redirects=False)
        res.raise_for_status()
        for entry in res.json()["models"]:
            if entry["name"] == s.ollama_model and not (entry.get("remote_model") or entry.get("remote_host")):
                if "capabilities" in entry and "tools" not in entry["capabilities"]:
                    raise LocalError("tool")
                return entry
    except httpx.TimeoutException:
        raise LocalError("timeout") from None
    except httpx.HTTPError:
        raise LocalError("server") from None
    except (ValueError, TypeError, KeyError, AttributeError):
        raise LocalError("invalid") from None
    raise LocalError("missing")


def check_message(reply, specs, settings):
    if not isinstance(reply, AIMessage):
        raise LocalError("invalid")
    meta = reply.response_metadata
    if meta.get("done_reason") == "length" or meta.get("done") is False:
        raise LocalError("invalid")
    if (meta.get("prompt_eval_count") or 0) >= settings.ollama_context:
        raise LocalError("context")
    if reply.invalid_tool_calls or len(reply.tool_calls) > 6:
        raise LocalError("tool")
    if not reply.tool_calls and (not isinstance(reply.content, str) or not reply.content.strip()):
        raise LocalError("invalid")
    if isinstance(reply.content, str) and re.search(r"<tool_call>|^\s*\{[\s\S]*?\"(?:tool_calls|arguments)\"", reply.content):
        raise LocalError("tool")
    seen = set()
    for call in reply.tool_calls:
        schema = specs.get(call["name"])
        if (schema is None or not call.get("id") or call["id"] in seen
                or not isinstance(call["args"], dict)
                or not set(schema.get("required", ())) <= call["args"].keys()
                or call["args"].keys() - schema.get("properties", {}).keys()):
            raise LocalError("tool")
        seen.add(call["id"])
    return reply


def mapped_error(exc):
    if isinstance(exc, (httpx.TimeoutException, TimeoutError)):
        return LocalError("timeout")
    if isinstance(exc, (ConnectionError, httpx.TransportError)):
        return LocalError("server")
    if getattr(exc, "status_code", None) == 404:
        return LocalError("missing")
    if "tool" in str(exc).lower():
        return LocalError("tool")
    if "context" in str(exc).lower():
        return LocalError("context")
    return LocalError("invalid")


@dataclass(frozen=True)
class LocalChat:
    settings: Settings
    client: object
    specs: dict | None = None

    def bind_tools(self, tools):
        specs = {t["function"]["name"]: t["function"]["parameters"] for t in tools}
        return replace(self, client=self.client.bind_tools(tools, stream=False), specs=specs)

    async def ainvoke(self, messages):
        await asyncio.to_thread(inventory, self.settings)
        try:
            async with asyncio.timeout(self.settings.ollama_timeout):
                reply = await self.client.ainvoke(messages)
        except Exception as exc:
            raise mapped_error(exc) from None
        return check_message(reply, self.specs or {}, self.settings)

    def with_structured_output(self, schema, **kwargs):
        # The standalone RAG chain uses JSON schema. Tool routing belongs to the agent.
        bound = self.client.with_structured_output(schema, method="json_schema")
        def invoke(prompt):
            inventory(self.settings)
            try:
                return bound.invoke(prompt, stream=False)
            except Exception as exc:
                raise mapped_error(exc) from None
        return RunnableLambda(invoke)


def chat_model(settings: Settings):
    if settings.provider == "groq":
        from grantpilot.mcp_client import groq_model
        return groq_model(settings)
    if settings.provider != "ollama":
        raise ValueError("Generation disabled. Choose Ollama explicitly. Only historical Groq uses GROQ_API_KEY.")
    validate_local(settings)
    from langchain_ollama import ChatOllama
    return LocalChat(settings, ChatOllama(
        model=settings.ollama_model, base_url=settings.ollama_url, temperature=0, seed=42,
        num_ctx=settings.ollama_context, num_predict=settings.ollama_predict, keep_alive="2m",
        disable_streaming=True, validate_model_on_init=False,
        client_kwargs={"timeout": settings.ollama_timeout, "trust_env": False, "follow_redirects": False},
    ))
