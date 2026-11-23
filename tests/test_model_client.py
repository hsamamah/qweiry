"""Offline tests for `qweiry.model_client`. The Ollama server is replaced by a fake transport, so no model runs."""

import urllib.error

import pytest

from qweiry.model_client import FakeClient, OllamaClient

MESSAGES = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
CHAT_REPLY = {
    "message": {
        "role": "assistant",
        "content": '{"action": "answer"}',
        "thinking": "Let me see.",
    },
    "done_reason": "stop",
    "prompt_eval_count": 120,
    "eval_count": 15,
}


class FakeServer:
    """Records each request and answers from a script; an exception in the script is raised instead."""

    def __init__(self, *script):
        self.script, self.requests = list(script), []

    def __call__(self, url, payload, timeout_s):
        self.requests.append((url, payload))
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def http_error(code):
    return urllib.error.HTTPError("http://x", code, "error", {}, None)


def client(server, **kw):
    return OllamaClient(
        model="qwen3:8b", seed=7380, transport=server, sleep=lambda s: None, **kw
    )


def test_sends_every_setting_and_the_messages():
    server = FakeServer(CHAT_REPLY)
    client(server, think=True).complete(MESSAGES)
    url, payload = server.requests[0]
    assert url == "http://localhost:11434/api/chat"
    assert payload == {
        "model": "qwen3:8b",
        "stream": False,
        "options": {"temperature": 0.0, "seed": 7380, "num_ctx": 8192},
        "think": True,
        "messages": MESSAGES,
    }


def test_num_predict_is_sent_only_when_set():
    server = FakeServer(CHAT_REPLY, CHAT_REPLY)
    client(server, num_predict=8192).complete(MESSAGES)
    assert server.requests[0][1]["options"]["num_predict"] == 8192
    client(server).complete(MESSAGES)
    assert "num_predict" not in server.requests[1][1]["options"]


def test_sampling_settings_are_sent_only_when_set():
    server = FakeServer(CHAT_REPLY)
    client(server, temperature=0.6, top_p=0.95, top_k=20, min_p=0.0).complete(MESSAGES)
    assert server.requests[0][1]["options"] == {
        "temperature": 0.6,
        "seed": 7380,
        "num_ctx": 8192,
        "top_p": 0.95,
        "top_k": 20,
        "min_p": 0.0,
    }


def test_think_is_left_out_when_not_set():
    server = FakeServer(CHAT_REPLY)
    client(server).complete(MESSAGES)
    assert "think" not in server.requests[0][1]


def test_completion_keeps_the_raw_reply_and_usage():
    c = client(FakeServer(CHAT_REPLY), think=True).complete(MESSAGES)
    assert c.text == '{"action": "answer"}'
    assert c.thinking == "Let me see."
    assert c.stop_reason == "stop"
    assert c.usage == {"input_tokens": 120, "output_tokens": 15}
    assert c.attempts == 1
    assert "messages" not in c.request and c.request["options"]["seed"] == 7380


def test_a_server_error_is_retried():
    server = FakeServer(urllib.error.URLError("refused"), http_error(503), CHAT_REPLY)
    c = client(server).complete(MESSAGES)
    assert c.attempts == 3 and len(server.requests) == 3


def test_retries_run_out():
    server = FakeServer(*[urllib.error.URLError("refused")] * 4)
    with pytest.raises(urllib.error.URLError):
        client(server, retries=3).complete(MESSAGES)
    assert len(server.requests) == 4


def test_a_client_error_is_not_retried():
    server = FakeServer(http_error(404), CHAT_REPLY)
    with pytest.raises(urllib.error.HTTPError):
        client(server).complete(MESSAGES)
    assert len(server.requests) == 1


def test_describe_records_version_and_digest_once():
    server = FakeServer(
        {"version": "0.12.0"},
        {
            "models": [
                {"name": "qwen3:8b", "digest": "abc123"},
                {"name": "other", "digest": "zzz"},
            ]
        },
    )
    c = client(server)
    assert c.describe() == {
        "provider": "ollama",
        "model": "qwen3:8b",
        "server_version": "0.12.0",
        "model_digest": "abc123",
    }
    assert c.describe() == c.describe() and len(server.requests) == 2  # asked once


def test_fake_client_replies_in_order_and_keeps_what_it_was_sent():
    fake = FakeClient(["first", "second"])
    assert fake.complete(MESSAGES).text == "first"
    assert fake.complete(MESSAGES).text == "second"
    assert fake.calls == [MESSAGES, MESSAGES]
    with pytest.raises(RuntimeError):
        fake.complete(MESSAGES)


def test_the_waits_outlast_an_ollama_restart():
    waits = []
    server = FakeServer(
        http_error(500), ConnectionError(), ConnectionError(), CHAT_REPLY
    )
    c = OllamaClient(
        model="qwen3:8b", seed=7380, transport=server, sleep=waits.append
    ).complete(MESSAGES)
    assert c.attempts == 4 and waits == [2, 4, 8]
    assert (
        sum(2**a for a in range(1, OllamaClient.retries + 1)) >= 60
    )  # Ollama restarts in about 5-10 s


def test_a_timed_out_call_is_not_retried():
    for error in (TimeoutError(), urllib.error.URLError(TimeoutError())):
        server = FakeServer(error, CHAT_REPLY)
        with pytest.raises(type(error)):
            client(server).complete(MESSAGES)
        assert len(server.requests) == 1
