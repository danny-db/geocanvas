"""One chat completion on a Databricks Foundation Model API endpoint.

The body is the OpenAI-compatible chat format on /serving-endpoints/{name}/invocations,
sent with the WorkspaceClient's credentials (the app service principal in production, a
CLI profile locally). Claude 5 endpoints reject `temperature`, so it is never sent. A
timeout, a connection failure or a 5xx on the primary endpoint is retried once on the
fallback, so the worst case (2 x 45 s) stays inside the Apps request limit of about 120 s.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

import requests
from databricks.sdk import WorkspaceClient
from pydantic import JsonValue

TIMEOUT_S = 45.0
MAX_TOKENS = 8192


@dataclass(frozen=True, slots=True)
class RawToolCall:
    id: str
    name: str
    arguments: str
    """The JSON text exactly as the model wrote it. agent.parse_completion parses it."""


@dataclass(frozen=True)
class ModelReply:
    model: str
    """The endpoint that answered, which is the fallback if the primary failed."""
    content: JsonValue
    """Message content as returned: a list of reasoning and text blocks, a string, or None."""
    text: str | None
    """The text blocks joined. None for a tool-only turn."""
    tool_calls: tuple[RawToolCall, ...]
    usage: dict[str, int] | None
    finish_reason: str | None
    elapsed_ms: int


class ModelError(Exception):
    def __init__(self, message: str, *, status: int | None = None, retryable: bool = False) -> None:
        super().__init__(message)
        self.status = status
        self.retryable = retryable


def _text(content: Any) -> str | None:
    if isinstance(content, str):
        text = content
    elif isinstance(content, list):
        text = "".join(b.get("text") or "" for b in content if isinstance(b, dict) and b.get("type") == "text")
    else:
        text = ""
    return text.strip() or None


def parse_reply(body: Mapping[str, Any], *, model: str, elapsed_ms: int) -> ModelReply:
    """The OpenAI chat-completion body to a ModelReply. Raises ModelError on a body with no choice."""
    try:
        choice = body["choices"][0]
        message = choice["message"]
    except (KeyError, IndexError, TypeError) as e:
        raise ModelError(f"{model} returned no message: {json.dumps(body)[:300]}") from e
    calls = []
    for raw in message.get("tool_calls") or []:
        fn = raw.get("function") or {}
        args = fn.get("arguments")
        calls.append(RawToolCall(id=raw.get("id") or "", name=fn.get("name") or "",
                                 arguments=args if isinstance(args, str) else json.dumps(args if args is not None else {})))
    usage = body.get("usage")
    return ModelReply(
        model=model,
        content=message.get("content"),
        text=_text(message.get("content")),
        tool_calls=tuple(calls),
        usage={k: v for k, v in usage.items() if isinstance(v, int)} if isinstance(usage, dict) else None,
        finish_reason=choice.get("finish_reason"),
        elapsed_ms=elapsed_ms,
    )


class ModelClient:
    def __init__(self, client: WorkspaceClient, endpoint: str, fallback: str | None = None, *,
                 timeout_s: float = TIMEOUT_S, max_tokens: int = MAX_TOKENS) -> None:
        self._w = client
        self.endpoint = endpoint
        self.fallback = fallback
        self.timeout_s = timeout_s
        self.max_tokens = max_tokens

    def complete(self, messages: Sequence[Mapping[str, Any]], tools: Sequence[Mapping[str, Any]]) -> ModelReply:
        body = {"messages": list(messages), "tools": list(tools), "max_tokens": self.max_tokens}
        started = time.monotonic()
        endpoint = self.endpoint
        try:
            raw = self._post(endpoint, body)
        except ModelError as first:
            if not (first.retryable and self.fallback):
                raise
            endpoint = self.fallback
            try:
                raw = self._post(endpoint, body)
            except ModelError as second:
                raise ModelError(f"{self.endpoint}: {first}; then {endpoint}: {second}", status=second.status) from second
        return parse_reply(raw, model=endpoint, elapsed_ms=int((time.monotonic() - started) * 1000))

    def _post(self, endpoint: str, body: Mapping[str, Any]) -> Mapping[str, Any]:
        url = f"{self._w.config.host.rstrip('/')}/serving-endpoints/{endpoint}/invocations"
        try:
            resp = requests.post(url, json=body, headers=self._w.config.authenticate(), timeout=self.timeout_s)
        except requests.Timeout as e:
            raise ModelError(f"no reply within {self.timeout_s:g} s", retryable=True) from e
        except requests.ConnectionError as e:
            raise ModelError(f"could not reach the endpoint: {type(e).__name__}", retryable=True) from e
        if resp.status_code >= 400:
            try:
                detail = resp.json().get("message") or resp.text
            except ValueError:
                detail = resp.text
            raise ModelError(f"HTTP {resp.status_code}: {str(detail)[:500]}", status=resp.status_code,
                             retryable=resp.status_code >= 500)
        try:
            return resp.json()
        except ValueError as e:
            raise ModelError(f"reply was not JSON: {resp.text[:200]}", status=resp.status_code) from e
