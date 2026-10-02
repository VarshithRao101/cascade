import shutil

import pytest
import yaml
from tests.fakes.fake_openai_server import FULL, FakeServer

from certcascade.config import load_config
from certcascade.config.loader import templates_dir
from certcascade.config.schema import ProviderConfig, SubModelConfig
from certcascade.core.errors import ExecutorError
from certcascade.core.types import ExecTask, Message, TaskRequest
from certcascade.executors.api_llm import LiteLLMExecutor
from certcascade.runtime import build_runtime


@pytest.fixture(scope="module")
def server():
    with FakeServer() as s:
        yield s


def _exec(server, env="CASCADE_TEST_KEY") -> LiteLLMExecutor:
    return LiteLLMExecutor(
        SubModelConfig(id="t2a", provider="agg", model="fake-mid"),
        ProviderConfig(kind="openai_compatible", base_url=server.base_url, api_key_env=env),
        num_retries=0, timeout_s=10)


def _task(text: str) -> ExecTask:
    return ExecTask(query_id="q1", messages=[Message(role="user", content=text)])


def test_roundtrip_usage_and_key(server, monkeypatch):
    monkeypatch.setenv("CASCADE_TEST_KEY", "sk-test-123")
    r = _exec(server).run(_task("hello"))
    assert r.text == "echo: hello" and r.finish_reason == "stop"
    assert (r.tokens_in, r.tokens_out, r.cached_tokens) == (11, 7, 3)
    assert r.provenance["reported_model"].startswith("fake-mid")
    assert server.seen_auth[-1] == "Bearer sk-test-123"


def test_fingerprint_tracks_reported_model(server, monkeypatch):
    monkeypatch.setenv("CASCADE_TEST_KEY", "k")
    ex = _exec(server)
    before = ex.fingerprint()
    ex.run(_task("x"))
    assert ex.fingerprint() != before  # learned reported model + system_fingerprint


def test_missing_key_is_clear_error(server, monkeypatch):
    monkeypatch.delenv("CASCADE_TEST_KEY", raising=False)
    with pytest.raises(ExecutorError, match="CASCADE_TEST_KEY is not set"):
        _exec(server).run(_task("x"))


def test_provider_error_never_leaks_key(server, monkeypatch):
    monkeypatch.setenv("CASCADE_TEST_KEY", "sk-secret-999")
    with pytest.raises(ExecutorError) as ei:
        _exec(server).run(_task("FAIL500"))
    assert "sk-secret-999" not in str(ei.value)


def test_pipeline_truncation_guard_with_real_adapter(server, tmp_path, monkeypatch):
    monkeypatch.setenv("CASCADE_TEST_KEY", "k")
    cfg_dir = tmp_path / "config"
    shutil.copytree(templates_dir(), cfg_dir)
    m = yaml.safe_load((cfg_dir / "models.yaml").read_text())
    m["providers"]["agg"] = {"kind": "openai_compatible", "base_url": server.base_url,
                             "api_key_env": "CASCADE_TEST_KEY"}
    m["tiers"]["T3"]["submodels"][0].update(provider="agg", model="fake-strong")
    m["tiers"]["T3"]["submodels"][0].pop("mock")
    (cfg_dir / "models.yaml").write_text(yaml.safe_dump(m))
    assert load_config(cfg_dir).models.providers["agg"].kind == "openai_compatible"
    rt = build_runtime(cfg_dir, db_path=str(tmp_path / "x.db"), runs_dir=str(tmp_path / "r"))
    try:
        rid = rt.pipeline.start_run()
        resp = rt.pipeline.handle(TaskRequest(
            query_id="qt", messages=[Message(role="user", content="please TRUNCATE")]))
        assert resp.text == FULL
        rounds = [e for e in rt.trace.events("qt") if e.type == "exec.end"]
        assert [e.data["finish_reason"] for e in rounds] == ["length", "stop"]
        rows, cost = rt.ledger.reconcile(rid)
        assert cost > 0  # priced from prices.yaml entry for mock-strong id
    finally:
        rt.close()
