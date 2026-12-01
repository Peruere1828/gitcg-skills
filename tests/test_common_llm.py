"""Accounting and ``finish_reason`` exposure of the LLM client (no network).

Regression guard: the provider bills every response, including one whose
``content`` is empty (hidden reasoning ate ``max_tokens``) or truncated with
``finish_reason="length"``. Those responses used to take an error branch before
``usage`` was accumulated, so run-level cost audits read ``0 calls, $0.0000``
while the trace's ``list_cost`` showed the real spend.
"""

from __future__ import annotations

import io
import json

import pytest

import common.llm as llm
from common.llm import LLMClient, LLMConfig, LLMReply


class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _config(**overrides) -> LLMConfig:
    base = dict(
        base_url="https://example.test/v1",
        model="deepseek-v4.1-flash",
        api_key="unit-test-placeholder",
        timeout=5.0,
        session_id="ses_unit",
        reasoning_effort="none",
        user_agent="gitcg-skills/test",
    )
    base.update(overrides)
    return LLMConfig(**base)


def _response(payload: dict) -> _FakeResponse:
    return _FakeResponse(json.dumps(payload).encode())


def _body(content: str, *, finish_reason: str = "stop", prompt: int = 10,
          completion: int = 3, cached: int = 0, cost: float = 0.0) -> _FakeResponse:
    return _response({
        "choices": [{"message": {"content": content}, "finish_reason": finish_reason}],
        "usage": {
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "prompt_tokens_details": {"cached_tokens": cached},
            "cost": cost,
        },
    })


def test_empty_content_still_accumulates_usage(monkeypatch):
    monkeypatch.setattr(llm.urllib.request, "urlopen", lambda *a, **k: _body(
        "", finish_reason="length", prompt=1200, completion=256,
        cached=900, cost=0.0063,
    ))
    client = LLMClient(_config())
    assert client.chat([{"role": "user", "content": "hi"}]) is None
    usage = client.usage.as_dict()
    assert usage["errors"] == 1                     # still treated as a failure
    assert usage["calls"] == 1                      # ...but the call is accounted
    assert usage["prompt_tokens"] == 1200
    assert usage["completion_tokens"] == 256
    assert usage["cached_tokens"] == 900
    assert usage["cost_usd"] == pytest.approx(0.0063)


def test_length_truncation_accumulates_and_exposes_finish_reason(monkeypatch):
    monkeypatch.setattr(llm.urllib.request, "urlopen", lambda *a, **k: _body(
        '{"skills": [', finish_reason="length", prompt=2000, completion=8192,
        cost=0.012,
    ))
    client = LLMClient(_config())
    reply = client.chat([{"role": "user", "content": "hi"}])
    assert reply == '{"skills": ['
    assert isinstance(reply, LLMReply)              # str subclass, not a wrapper
    assert reply.finish_reason == "length"
    assert client.last_finish_reason == "length"
    usage = client.usage.as_dict()
    assert usage["errors"] == 0
    assert usage["calls"] == 1
    assert usage["prompt_tokens"] == 2000
    assert usage["completion_tokens"] == 8192
    assert usage["cost_usd"] == pytest.approx(0.012)


def test_normal_response_behaviour_unchanged(monkeypatch):
    monkeypatch.setattr(llm.urllib.request, "urlopen", lambda *a, **k: _body(
        '{"choice": 1}', finish_reason="stop", prompt=1000, completion=12,
        cached=800, cost=0.00002,
    ))
    client = LLMClient(_config())
    reply = client.chat([{"role": "user", "content": "hi"}])
    assert reply == '{"choice": 1}'
    assert json.loads(reply) == {"choice": 1}
    assert reply.strip() == '{"choice": 1}'
    assert llm.extract_json_object(reply) == {"choice": 1}
    assert reply.finish_reason == "stop"
    usage = client.usage.as_dict()
    assert usage["errors"] == 0
    assert usage["calls"] == 1
    assert usage["prompt_tokens"] == 1000
    assert usage["completion_tokens"] == 12
    assert usage["cached_tokens"] == 800
    assert usage["cost_usd"] == pytest.approx(0.00002)


def test_malformed_response_usage_is_accounted(monkeypatch):
    """Account before classification: even an unparseable body was billed."""
    monkeypatch.setattr(llm.urllib.request, "urlopen", lambda *a, **k: _response({
        "choices": [],
        "usage": {"prompt_tokens": 500, "completion_tokens": 7,
                  "opencode": {"list_cost": 0.0011}},
    }))
    client = LLMClient(_config())
    assert client.chat([{"role": "user", "content": "hi"}]) is None
    usage = client.usage.as_dict()
    assert usage["errors"] == 1
    assert usage["calls"] == 1
    assert usage["prompt_tokens"] == 500
    assert usage["cost_usd"] == pytest.approx(0.0011)  # opencode.list_cost fallback


def test_response_without_usage_is_not_invented(monkeypatch):
    monkeypatch.setattr(llm.urllib.request, "urlopen", lambda *a, **k: _response({
        "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
    }))
    client = LLMClient(_config())
    assert client.chat([{"role": "user", "content": "hi"}]) == "ok"
    assert client.usage.as_dict()["calls"] == 0
    assert client.usage.as_dict()["cost_usd"] == 0.0


def test_qoder_omits_temperature_and_records_credits(monkeypatch):
    """Qoder bills in credits and rejects ``temperature``; both must be handled."""
    payloads: list[dict] = []
    usages = [
        {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0,
         "credits": 0.5, "total_credits": 0.5},
        {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0,
         "total_credits": 0.25},
    ]

    def fake_urlopen(request, *args, **kwargs):
        payloads.append(json.loads(request.data.decode("utf-8")))
        return _response({
            "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
            "usage": usages.pop(0),
        })

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    client = LLMClient(_config(provider="qoder_sdk", supports_temperature=False))
    assert client.chat([{"role": "user", "content": "hi"}], temperature=0.7) == "ok"
    assert client.chat([{"role": "user", "content": "hi"}]) == "ok"

    assert len(payloads) == 2
    for payload in payloads:
        assert "temperature" not in payload          # even when the caller passes one
        assert payload["max_tokens"] == 256          # max_tokens is never dropped
    usage = client.usage.as_dict()
    assert usage["calls"] == 2
    assert usage["prompt_tokens"] == 0
    assert usage["credits"] == pytest.approx(0.75)   # usage.credits + total_credits

    # A temperature-capable provider keeps the old payload shape.
    payloads.clear()
    usages.append({"prompt_tokens": 1, "completion_tokens": 1})
    plain = LLMClient(_config())
    chat = plain.chat([{"role": "user", "content": "hi"}], temperature=0.3)
    assert chat == "ok"
    assert payloads[0]["temperature"] == pytest.approx(0.3)
    assert plain.usage.credits == 0.0
