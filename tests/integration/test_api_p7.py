"""P7 part 7.2: UI backend endpoints (events, ledger overview, models config, keys, settings)."""

import shutil

import pytest
import yaml
from fastapi.testclient import TestClient

from certcascade.config import secrets
from certcascade.config.loader import templates_dir
from certcascade.core.types import Message, TaskRequest
from certcascade.runtime import build_runtime
from certcascade.server.app import create_app


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.delenv("CASCADE_LOCAL_TOKEN", raising=False)
    monkeypatch.chdir(tmp_path)
    cfg = tmp_path / "config"
    shutil.copytree(templates_dir(), cfg)
    models = yaml.safe_load((cfg / "models.yaml").read_text())
    models["providers"]["agg"] = {"kind": "openai_compatible", "base_url": "http://x/v1",
                                  "api_key_env": "CASCADE_TEST_KEY"}
    (cfg / "models.yaml").write_text(yaml.safe_dump(models))
    rt = build_runtime(cfg, db_path=str(tmp_path / "p7.db"), runs_dir=str(tmp_path / "runs"))
    rt.pipeline.start_run()
    yield rt, TestClient(create_app(rt)), cfg
    rt.close()


def test_events_and_ledger_overview(world):
    rt, c, _ = world
    rt.pipeline.handle(TaskRequest(query_id="q1", messages=[Message(role="user",
                                                                     content="Hi, explain X")]))
    rt.pipeline.registry.revoke("mock-small", "meta:new", "test swap")
    ev = c.get("/cascade/v1/events").json()
    assert "changes" in ev and "history" in ev
    ov = c.get("/cascade/v1/ledger/overview").json()
    assert ov["queries"] >= 1 and ov["usd_per_1k"] >= 0 and "latency_p95_ms" in ov


def test_models_config_get_and_validated_put(world):
    rt, c, cfg = world
    got = c.get("/cascade/v1/config/models").json()
    assert got["editable"] and got["keys"]["CASCADE_TEST_KEY"] in ("missing", "env", "keyring")
    assert "api_key" not in str(got["models"]).replace("api_key_env", "")
    bad = dict(got["models"])
    bad["tiers"] = {"T1": {"submodels": [{"id": "new-model", "provider": "mock", "model": "m"}]}}
    r = c.put("/cascade/v1/config/models", json=bad)
    assert r.status_code == 422 and "prices" in r.text  # no price -> refused
    ok = dict(got["models"])
    ok["tiers"]["T1"]["submodels"][0]["ctx"] = 4096
    r = c.put("/cascade/v1/config/models", json=ok)
    assert r.status_code == 200 and r.json()["restart_required"]
    assert yaml.safe_load((cfg / "models.yaml").read_text())["tiers"]["T1"]["submodels"][0][
        "ctx"] == 4096


def test_keys_are_write_only(world, monkeypatch):
    rt, c, _ = world
    monkeypatch.setattr(secrets, "_keyring", lambda: None)  # force the .env path in tmp
    r = c.post("/cascade/v1/keys", json={"name": "CASCADE_TEST_KEY", "value": "x" * 12 + "123"})
    assert r.status_code == 200 and r.json() == {"stored": "env-file", "name": "CASCADE_TEST_KEY"}
    assert "x" * 12 not in r.text
    for path in ("/cascade/v1/config/models", "/cascade/v1/settings", "/cascade/v1/health"):
        assert "x" * 12 not in c.get(path).text
    assert c.post("/cascade/v1/keys", json={"name": "OTHER_KEY", "value": "y" * 12}
                  ).status_code == 422
    secrets.delete_key("CASCADE_TEST_KEY")


def test_settings_has_mcp_snippet(world):
    _, c, cfg = world
    s = c.get("/cascade/v1/settings").json()
    assert s["mcp"]["claude_code"].startswith("claude mcp add cascade -- cascade mcp")
    assert "flags" in s and s["paths"]["config"] == str(cfg.resolve())


def test_templates_are_read_only(tmp_path, monkeypatch):
    monkeypatch.delenv("CASCADE_LOCAL_TOKEN", raising=False)
    rt = build_runtime(templates_dir(), db_path=str(tmp_path / "t.db"),
                       runs_dir=str(tmp_path / "runs"))
    try:
        c = TestClient(create_app(rt))
        assert c.put("/cascade/v1/config/models", json={}).status_code == 409
    finally:
        rt.close()


def test_foreign_artifacts_are_ignored(tmp_path):
    """A policy calibrated for other executors (e.g. the mock world) must never route."""
    import json

    from certcascade.router.policy import CalibratedPolicy, TaskPolicy

    art = tmp_path / "art"
    art.mkdir()
    CalibratedPolicy({"math": TaskPolicy("math", ["other-a", "other-b"], [5.0])},
                     "est").save(art / "policy.json")
    (art / "estimator.joblib").write_bytes(b"not used")
    cfg = tmp_path / "config"
    shutil.copytree(templates_dir(), cfg)
    st = yaml.safe_load((cfg / "settings.yaml").read_text())
    st["artifacts_dir"] = str(art)
    (cfg / "settings.yaml").write_text(yaml.safe_dump(st))
    rt = build_runtime(cfg, db_path=str(tmp_path / "f.db"), runs_dir=str(tmp_path / "runs"))
    try:
        assert rt.pipeline._d_components() is None
        assert json.loads((art / "policy.json").read_text())["tasks"]  # untouched
    finally:
        rt.close()


def test_outage_returns_503_not_traceback(world):
    from certcascade.core.errors import ExecutorError

    rt, c, _ = world

    class Down:
        def __init__(self, eid):
            self.id = eid

        def run(self, task):
            raise ExecutorError("503")

        def fingerprint(self):
            return "x"

    for e in list(rt.pipeline.executors):
        rt.pipeline.executors[e] = Down(e)
    r = c.post("/v1/chat/completions", json={"model": "cascade",
                                              "messages": [{"role": "user", "content": "hi you"}]})
    assert r.status_code == 503 and "all executors failed" in r.json()["detail"]
