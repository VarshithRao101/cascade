import pytest
from fastapi.testclient import TestClient
from openai import OpenAI

from certcascade.config.loader import templates_dir
from certcascade.executors.mock import WRONG_TEXT
from certcascade.runtime import build_runtime
from certcascade.server.app import create_app


@pytest.fixture
def rt(tmp_path):
    r = build_runtime(templates_dir(), db_path=str(tmp_path / "a.db"),
                      runs_dir=str(tmp_path / "runs"))
    r.pipeline.start_run()
    yield r
    r.close()


@pytest.fixture
def client(rt, monkeypatch):
    monkeypatch.delenv("CASCADE_LOCAL_TOKEN", raising=False)
    return TestClient(create_app(rt))


def _sdk(client: TestClient, key: str = "local") -> OpenAI:
    return OpenAI(base_url="http://testserver/v1", api_key=key, http_client=client)


def test_openai_sdk_roundtrip(client, rt):
    r = _sdk(client).chat.completions.create(
        model="cascade", messages=[{"role": "user", "content": "Capital of Australia?"}],
        extra_body={"metadata": {"answer": "Canberra", "difficulty": 1.0}})
    assert r.choices[0].message.content in ("Canberra", WRONG_TEXT)
    ext = r.model_extra["cascade"]
    assert ext["tier"] == "T3" and ext["assurance"] == "low"
    assert r.usage.total_tokens > 0
    trace = client.get(f"/cascade/v1/trace/{ext['trace_id']}").json()
    assert trace["events"][-1]["type"] == "done"
    rows, cost = rt.ledger.reconcile(rt.pipeline.run_id)
    assert rows >= 2 and cost == pytest.approx(ext["cost_usd"])


def test_openai_sdk_streaming(client):
    stream = _sdk(client).chat.completions.create(
        model="cascade", stream=True,
        messages=[{"role": "user", "content": "say hello"}],
        extra_body={"metadata": {"answer": "hello there friend", "difficulty": 0.0}})
    text = "".join(c.choices[0].delta.content or "" for c in stream if c.choices)
    assert text in ("hello there friend", WRONG_TEXT)  # full answer, reassembled


def test_models_and_unknown_model(client):
    ids = [m.id for m in _sdk(client).models.list().data]
    assert "cascade" in ids and "cascade:strict" in ids
    r = client.post("/v1/chat/completions",
                    json={"model": "gpt-x", "messages": [{"role": "user", "content": "hi"}]})
    assert r.status_code == 404


def test_local_token_enforced(rt, monkeypatch):
    monkeypatch.setenv("CASCADE_LOCAL_TOKEN", "t0ken")
    c = TestClient(create_app(rt))
    assert c.get("/v1/models").status_code == 401
    assert c.get("/v1/models", headers={"Authorization": "Bearer t0ken"}).status_code == 200
    assert c.get("/cascade/v1/health").status_code == 200  # health stays open


def test_ledger_summary_and_health(client):
    _sdk(client).chat.completions.create(
        model="cascade", messages=[{"role": "user", "content": "x"}])
    s = client.get("/cascade/v1/ledger/summary").json()
    assert s["queries"] == 1 and "generation" in s["by_term_usd"]
    h = client.get("/cascade/v1/health").json()
    assert h["status"] == "ok" and "mock-strong" in h["executors"]
