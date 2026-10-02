import pytest

from certcascade.config.loader import templates_dir
from certcascade.core.types import Message, TaskRequest
from certcascade.executors.mock import WRONG_TEXT
from certcascade.runtime import build_runtime


@pytest.fixture
def rt(tmp_path):
    r = build_runtime(templates_dir(), db_path=str(tmp_path / "p.db"),
                      runs_dir=str(tmp_path / "runs"))
    yield r
    r.close()


def _req(i: int, **meta) -> TaskRequest:
    return TaskRequest(query_id=f"q{i}",
                       messages=[Message(role="user", content="What is two plus two?")],
                       source="eval", meta={"answer": "4", "difficulty": 2.0, **meta})


def test_setup_a_uses_strong_tier_and_writes_ledger(rt):
    rid = rt.pipeline.start_run()
    resp = rt.pipeline.handle(_req(1))
    assert resp.tier == "T3" and resp.executor_id == "mock-strong"
    assert resp.assurance == "low" and resp.certificate.state == "UNCERTIFIED"
    n, cost = rt.ledger.reconcile(rid)
    assert n >= 2 and cost == pytest.approx(resp.cost_usd)
    assert resp.cost_terms.keys() >= {"router", "generation"}


def test_trace_covers_every_stage(rt):
    rt.pipeline.start_run()
    rt.pipeline.handle(_req(2))
    stages = {e.stage for e in rt.trace.events("q2")}
    assert {"S0", "S1", "S2", "S3a", "S3b", "S4", "S5", "S6", "S7", "S8", "S9",
            "S10", "S11"} <= stages
    assert rt.trace.events("q2")[-1].type == "done"


def test_truncation_guard_stitches_full_answer(rt):
    rt.pipeline.start_run()
    # mock-strong truncates 10% of the time; find queries that truncate and check stitching.
    truncated = 0
    for i in range(200):
        resp = rt.pipeline.handle(_req(100 + i, answer="the answer is forty-two"))
        rounds = [e for e in rt.trace.events(f"q{100 + i}") if e.type == "exec.end"]
        if len(rounds) > 1:
            truncated += 1
            assert rounds[0].data["finish_reason"] == "length"
            assert resp.text in ("the answer is forty-two", WRONG_TEXT)  # stitched, not cut
        assert not any(e.type == "error" for e in rt.trace.events(f"q{100 + i}"))
    assert truncated > 5


def test_run_metadata_recorded(rt):
    rid = rt.pipeline.start_run(meta={"purpose": "test"})
    row = rt.db.query("SELECT config_hash, price_version, fingerprints FROM runs WHERE run_id=?",
                      (rid,))[0]
    assert row["config_hash"] and row["price_version"] == "mock-2026-10-02"
    assert "mock-strong" in row["fingerprints"]
