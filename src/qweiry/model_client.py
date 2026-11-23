"""The one place a model is called: `ModelClient` and its implementations (T6).

Every client has one method, `complete(messages)`, and returns a `Completion` that keeps the raw reply, the raw stop
reason, token usage and every setting sent (D4, D7). Nothing is categorised here: whether a reply is valid is
`PromptTemplate.validate`'s job, and scoring happens later, from the log.

* `OllamaClient` calls a local Ollama server. The hosted-API client (D4) comes later and returns the same shape.
* `FakeClient` returns scripted replies, so tests and runner checks need no model and no network.

Retries cover a server that is unreachable or failing (a connection error or an HTTP 5xx), never a reply the model
gave: a bad reply is data, not a failure to retry. A call that times out is not retried either: it was too slow, and
the same call would be again.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

__all__ = ["Completion", "FakeClient", "ModelClient", "OllamaClient"]

Messages = list[dict[str, str]]


@dataclass(frozen=True)
class Completion:
    """One model call, as it happened. Everything is JSON-native, so a record can store it directly (D7)."""

    text: str  # the reply content, exactly as returned
    thinking: str | None  # the reasoning trace, when the model returned one (D30)
    stop_reason: str | None  # the provider's own value, unchanged
    usage: dict[str, int | None]  # {"input_tokens": ..., "output_tokens": ...}
    latency_s: float
    attempts: int  # 1 unless a server error was retried
    request: dict[
        str, Any
    ]  # every setting sent, messages excluded (the runner stores those once, D7)


class ModelClient(Protocol):
    """What the runner needs from any model."""

    def complete(self, messages: Messages) -> Completion: ...

    def describe(self) -> dict[str, Any]:
        """Who answered: provider, model, and whatever identifies the exact model and server (D7)."""
        ...


Transport = Callable[[str, dict[str, Any] | None, float], dict[str, Any]]


def _http_json(
    url: str, payload: dict[str, Any] | None, timeout_s: float
) -> dict[str, Any]:
    """POST `payload` as JSON (or GET when it is None) and return the decoded reply."""
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        return json.load(resp)


@dataclass
class OllamaClient:
    """A model served by a local Ollama, through its `/api/chat` endpoint.

    `think` is sent only when it is set (D30): `True` for models that support thinking (qwen3), `None` for models that
    do not (qwen2.5-coder), which would reject the field. Temperature, seed and context length are always sent, so a
    run never depends on Ollama's defaults (notebook 06 found `num_ctx` unrecorded).
    """

    model: str
    seed: int
    num_ctx: int = 8192
    num_predict: int | None = (
        None  # most tokens one reply may have (thinking included); None = no cap
    )
    temperature: float = 0.0
    top_p: float | None = None  # the sampling settings below are sent only when set
    top_k: int | None = None
    min_p: float | None = None
    think: bool | None = None
    host: str = "http://localhost:11434"
    timeout_s: float = 300.0
    retries: int = 6  # extra attempts after a server error: Ollama killed for memory restarts in about 5-10 s
    transport: Transport = _http_json  # replaced in tests
    sleep: Callable[[float], None] = time.sleep  # replaced in tests
    _described: dict[str, Any] | None = field(default=None, init=False, repr=False)

    def _request(self) -> dict[str, Any]:
        req: dict[str, Any] = {
            "model": self.model,
            "stream": False,
            "options": {
                "temperature": self.temperature,
                "seed": self.seed,
                "num_ctx": self.num_ctx,
            },
        }
        for name in ("top_p", "top_k", "min_p", "num_predict"):
            if getattr(self, name) is not None:
                req["options"][name] = getattr(self, name)
        if self.think is not None:
            req["think"] = self.think
        return req

    def complete(self, messages: Messages) -> Completion:
        request = self._request()
        payload = {**request, "messages": messages}
        for attempt in range(1, self.retries + 2):
            start = time.monotonic()
            try:
                data = self.transport(f"{self.host}/api/chat", payload, self.timeout_s)
                break
            except urllib.error.HTTPError as e:
                if e.code < 500 or attempt > self.retries:
                    raise  # a 4xx (unknown model, bad field) will not fix itself
            except TimeoutError:
                raise  # the call ran out of time: the same call would too (2026-11-22, qwen3:14b retried for 3.5 h)
            except (urllib.error.URLError, ConnectionError) as e:
                if (
                    isinstance(getattr(e, "reason", None), TimeoutError)
                    or attempt > self.retries
                ):
                    raise
            self.sleep(2**attempt)  # 2, 4, 8, 16, 32, 64 s: about 2 minutes in all
        message = data.get("message", {})
        return Completion(
            text=message.get("content", ""),
            thinking=message.get("thinking") or None,
            stop_reason=data.get("done_reason"),
            usage={
                "input_tokens": data.get("prompt_eval_count"),
                "output_tokens": data.get("eval_count"),
            },
            latency_s=round(time.monotonic() - start, 3),
            attempts=attempt,
            request=request,
        )

    def describe(self) -> dict[str, Any]:
        """Provider, Ollama version and the model's digest, asked once per client (metadata only, no model call)."""
        if self._described is None:
            version = self.transport(f"{self.host}/api/version", None, 10).get(
                "version"
            )
            tags = self.transport(f"{self.host}/api/tags", None, 10).get("models", [])
            digest = next(
                (m.get("digest") for m in tags if m.get("name") == self.model), None
            )
            self._described = {
                "provider": "ollama",
                "model": self.model,
                "server_version": version,
                "model_digest": digest,
            }
        return self._described


@dataclass
class FakeClient:
    """Returns `replies` in order, one per call, and keeps every message list it was sent. For tests only."""

    replies: list[str]
    model: str = "fake"
    calls: list[Messages] = field(default_factory=list)

    def complete(self, messages: Messages) -> Completion:
        if len(self.calls) >= len(self.replies):
            raise RuntimeError(
                f"FakeClient has only {len(self.replies)} scripted replies"
            )
        self.calls.append([dict(m) for m in messages])
        return Completion(
            text=self.replies[len(self.calls) - 1],
            thinking=None,
            stop_reason="stop",
            usage={"input_tokens": None, "output_tokens": None},
            latency_s=0.0,
            attempts=1,
            request={"model": self.model},
        )

    def describe(self) -> dict[str, Any]:
        return {"provider": "fake", "model": self.model}
