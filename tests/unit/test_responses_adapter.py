import httpx
import pytest

from certcascade.executors import api_llm
from certcascade.executors.api_llm import ResponsesAPIError, responses_completion

KW = dict(model="grok-4-6", messages=[{"role": "user", "content": "2+3?"}],
          api_base="https://example.test/grok/v1", api_key="k", timeout=5, max_tokens=64)


def _post(status, body, seen=None):
    def post(url, json, headers, timeout):
        if seen is not None:
            seen.update(url=url, body=json, auth=headers["Authorization"])
        return httpx.Response(status, json=body, request=httpx.Request("POST", url))
    return post


def test_maps_output_and_usage(monkeypatch):
    seen = {}
    body = {"model": "grok-4.6", "status": "completed",
            "output": [{"type": "reasoning", "summary": []},
                       {"type": "message", "content": [{"type": "output_text", "text": "5"}]}],
            "usage": {"input_tokens": 12, "output_tokens": 34}}
    monkeypatch.setattr(httpx, "post", _post(200, body, seen))
    r = responses_completion(**KW, reasoning_effort="low")
    assert r.choices[0].message.content == "5" and r.choices[0].finish_reason == "stop"
    assert (r.usage.prompt_tokens, r.usage.completion_tokens) == (12, 34)
    assert r.model == "grok-4.6"
    assert seen["url"] == "https://example.test/grok/v1/responses"
    assert seen["body"]["stream"] is False and seen["body"]["reasoning"] == {"effort": "low"}
    assert seen["auth"] == "Bearer k"


def test_http_and_body_errors_raise_with_status(monkeypatch):
    monkeypatch.setattr(httpx, "post", _post(402, {"msg": "insufficient credits"}))
    with pytest.raises(ResponsesAPIError) as e:
        responses_completion(**KW)
    assert e.value.status_code == 402
    monkeypatch.setattr(httpx, "post", _post(200, {"code": 401, "msg": "bad key"}))
    with pytest.raises(ResponsesAPIError) as e:
        responses_completion(**KW)
    assert e.value.status_code == 401


def test_network_errors_are_transient(monkeypatch):
    def boom(*a, **k):
        raise httpx.ReadError("connection reset")
    monkeypatch.setattr(httpx, "post", boom)
    with pytest.raises(ResponsesAPIError) as e:
        responses_completion(**KW)
    assert any(t in type(e.value).__name__ for t in api_llm.TRANSIENT)  # retried, not fatal
