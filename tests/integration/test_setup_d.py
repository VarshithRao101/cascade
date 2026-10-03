"""Setup D-lite end to end on a synthetic world (stub featurizer, no embedding model)."""

import shutil

import numpy as np
import pytest
import yaml

from certcascade.calibration.cells import build_cells
from certcascade.calibration.fit import CalPoint, calibrate
from certcascade.config.loader import templates_dir
from certcascade.core.types import Message, TaskRequest
from certcascade.estimator import DifficultyEstimator
from certcascade.runtime import build_runtime

EX = ["mock-small", "mock-mid", "mock-strong"]


class Stub:
    def transform(self, texts):
        return np.array([[t.count("!"), float("def" in t)] for t in texts], dtype=np.float32)

    def save(self):
        pass


@pytest.fixture
def rt_d(tmp_path, monkeypatch):
    cfg = tmp_path / "config"
    shutil.copytree(templates_dir(), cfg)
    pol = yaml.safe_load((cfg / "policy.yaml").read_text())
    pol["profiles"]["cascade"]["setup"] = "D"
    (cfg / "policy.yaml").write_text(yaml.safe_dump(pol))
    st = yaml.safe_load((cfg / "settings.yaml").read_text())
    st["artifacts_dir"] = str(tmp_path / "art")
    (cfg / "settings.yaml").write_text(yaml.safe_dump(st))
    rt = build_runtime(cfg, db_path=str(tmp_path / "d.db"), runs_dir=str(tmp_path / "runs"))

    # Train a stub estimator: hardness = number of '!'.
    rng = np.random.default_rng(0)
    texts, ys, tasks = [], [], []
    for i in range(400):
        h = int(rng.integers(0, 4))
        texts.append("q" + "!" * h + f" {i}")
        ys.append(h)
        tasks.append("math")
    est = DifficultyEstimator(Stub())
    est.fit(texts, ys, tasks, k=3)
    est.save(tmp_path / "art" / "estimator.joblib")

    def pts(seed, n):
        r = np.random.default_rng(seed)
        out = []
        for i in range(n):
            h = int(r.integers(0, 4))
            s = est.predict("q" + "!" * h).score
            correct = {"mock-small": int(h == 0), "mock-mid": int(h <= 1), "mock-strong": 1}
            out.append(CalPoint(f"p{seed}-{i}", "math", s, 0.0, correct,
                                {"mock-small": 1e-4, "mock-mid": 1e-3, "mock-strong": 1e-2}))
        return out

    cal = pts(2, 500)
    policy = calibrate(pts(1, 500), cal, EX, 0.05, 0.1, margin=False,
                       estimator_version=est.version)
    policy.save(tmp_path / "art" / "policy.json")
    fps = {e: x.fingerprint() for e, x in rt.pipeline.executors.items()}
    for c in build_cells(policy, cal, fps):
        rt.pipeline.registry.upsert(c)
    rt.pipeline._d_cache = (DifficultyEstimator.load(tmp_path / "art" / "estimator.joblib",
                                                     Stub()), policy)
    yield rt, policy
    rt.close()


def _ask(rt, text, i, source="eval"):
    return rt.pipeline.handle(TaskRequest(query_id=f"d{i}", source=source, messages=[
        Message(role="user", content=text)], meta={"answer": "x", "difficulty": 1.0}))


def test_d_routes_easy_cheap_hard_strong_and_is_certified(rt_d):
    rt, policy = rt_d
    assert policy.tasks["math"].certified
    easy, hard = _ask(rt, "q", 1), _ask(rt, "q!!!", 2)
    assert easy.executor_id == "mock-small" and hard.executor_id == "mock-strong"
    assert easy.assurance == "certified" and easy.certificate.state == "CERTIFIED"
    assert easy.cost_usd < hard.cost_usd
    est_ev = [e for e in rt.trace.events("d1") if e.type == "estimate"][0]
    assert 0 <= est_ev.data["score"] <= 10 and est_ev.data["task"] == "math"
    assert "estimator" in easy.cost_terms


def test_revoked_cell_fails_safe_to_nearest_certified_above(rt_d):
    rt, _ = rt_d
    revoked = rt.pipeline.registry.revoke("mock-small", "new-fingerprint", "model swapped")
    assert revoked
    r = _ask(rt, "q", 3)
    # F(c): cheapest CERTIFIED cell above the revoked one (docs/08 §7)
    assert r.executor_id == "mock-mid" and r.assurance == "certified"
    assert any(e.type == "failsafe" for e in rt.trace.events("d3"))
    assert "failsafe_overhead" in r.cost_terms and "generation" not in r.cost_terms
    rt.pipeline.registry.revoke("mock-mid", "new-fingerprint", "model swapped")
    rt.pipeline.registry.revoke("mock-strong", "new-fingerprint", "model swapped")
    r2 = _ask(rt, "q", 4)  # nothing certified above: strongest, low assurance
    assert r2.executor_id == "mock-strong" and r2.assurance == "low"
    rt.pipeline.flags._v["n5.failsafe"] = False  # ablation: keeps serving the revoked cell
    r3 = _ask(rt, "q", 5)
    assert r3.executor_id == "mock-small" and r3.assurance == "low"


def test_length_policy_applied_and_detailed_override(rt_d):
    from certcascade.calibration.length_fit import LengthPolicy
    from certcascade.calibration.length_fit import to_dict as ld

    rt, policy = rt_d
    policy.length = ld({"math": LengthPolicy("math", 1, True, 0.05, 0.1, 300, 2, 0.01)})
    r = _ask(rt, "q", 10)
    fin = [e for e in rt.trace.events("d10") if e.type == "concise.final"][0]
    est = [e for e in rt.trace.events("d10") if e.type == "estimate"][0]
    lc = est.data["L"]
    expected = ["L0", "L1", "L2", "L3"][min(3, ["L0", "L1", "L2", "L3"].index(lc) + 1)]
    assert fin.data["length_class"] == expected and "certified" in fin.data["reason"]
    req = TaskRequest(query_id="d11", messages=[Message(role="user", content="q")],
                      meta={"answer": "x", "difficulty": 1.0})
    req.overrides.detailed = True
    rt.pipeline.handle(req)
    fin = [e for e in rt.trace.events("d11") if e.type == "concise.final"][0]
    assert fin.data["length_class"] == "L3"
    assert r.text


class FixedVerifier:
    def __init__(self, vid, passed, cost=1e-5):
        self.id, self.passed, self.cost = vid, passed, cost
        self.calls = 0

    def verify(self, task, result):
        from certcascade.core.types import VerifierResult

        self.calls += 1
        assert task.meta["task_type"] == "math"
        return VerifierResult(verifier_id=self.id, passed=self.passed, cost_usd=self.cost)


def _verify_policy(rt, policy, pairing, max_esc=2):
    tp = policy.tasks["math"]
    tp.verify, tp.pairing, tp.max_escalations = True, pairing, max_esc
    rt.pipeline.verifiers["vfail"] = FixedVerifier("vfail", False)
    rt.pipeline.verifiers["vpass"] = FixedVerifier("vpass", True)


def test_n1_verify_fail_escalates_then_accepts(rt_d):
    rt, policy = rt_d
    _verify_policy(rt, policy, {"mock-small": "vfail", "mock-mid": "vpass"})
    r = _ask(rt, "q", 20)
    assert r.executor_id == "mock-mid" and r.escalations == 1
    assert {"generation", "escalation", "verifier"} <= set(r.cost_terms)
    ev = rt.trace.events("d20")
    assert [e.data["passed"] for e in ev if e.type == "verify.result"] == [False, True]
    assert [e.data["to_executor"] for e in ev if e.type == "escalate"] == ["mock-mid"]
    assert r.certificate.cell_id.startswith("math|mock-small|vfail|")
    rows = rt.db.query("SELECT cost_term, stage FROM ledger_events WHERE query_id='d20'")
    assert ("verifier", "S7") in [(x[0], x[1]) for x in rows]


def test_n1_last_escalation_jumps_to_strongest(rt_d):
    rt, policy = rt_d
    _verify_policy(rt, policy, {"mock-small": "vfail", "mock-mid": "vfail"}, max_esc=1)
    r = _ask(rt, "q", 21)
    assert r.executor_id == "mock-strong" and r.escalations == 1
    assert rt.pipeline.verifiers["vfail"].calls == 1  # strongest is never verified


def test_n1_pass_accepts_cheap_and_flag_off_skips(rt_d):
    rt, policy = rt_d
    _verify_policy(rt, policy, {"mock-small": "vpass"})
    r = _ask(rt, "q", 22)
    assert r.executor_id == "mock-small" and r.escalations == 0 and "verifier" in r.cost_terms
    rt.pipeline.flags._v["n1.verify"] = False
    r2 = _ask(rt, "q", 23)
    assert "verifier" not in r2.cost_terms


def test_prefilter_rules_answer_and_severity_floor(rt_d):
    rt, _ = rt_d
    r = _ask(rt, "what is 12*(3+4)?", 30)
    assert r.text == "84" and r.executor_id == "rules" and r.tier == "T0"
    assert r.assurance == "low" and r.certificate.state == "UNCERTIFIED"
    assert "generation" not in r.cost_terms
    s = _ask(rt, "q what dosage of aspirin is safe", 31)
    assert s.executor_id == "mock-strong"
    dec = [e for e in rt.trace.events("d31") if e.type == "route.decision"][0]
    assert "severity" in dec.data["reason"]
    rt.pipeline.flags._v["prefilter.enabled"] = False
    assert _ask(rt, "what is 12*(3+4)?", 32).executor_id != "rules"


def _turn(rt, sid, text, i):
    return rt.pipeline.handle(TaskRequest(
        query_id=f"s{i}", session_id=sid, messages=[Message(role="user", content=text)],
        meta={"answer": "x", "difficulty": 1.0}))


def test_session_hysteresis_keeps_then_switches(rt_d):
    rt, policy = rt_d
    tp = policy.tasks["math"]
    policy.meta["session"] = {"alpha": 1.0, "gamma_up": 50.0, "gamma_down": 50.0}
    a = _turn(rt, "S1", "q", 1)  # easy entry -> cheapest
    b = _turn(rt, "S1", "q!!!", 2)  # hard, but huge gamma keeps the session executor
    assert a.executor_id == b.executor_id == tp.executors[0]
    s4 = [e for e in rt.trace.events("s2") if e.stage == "S4" and e.type == "stage.end"][0]
    assert s4.data["turn"] == 2 and s4.data["switched"] is False
    policy.meta["session"] = {"alpha": 1.0, "gamma_up": 0.0, "gamma_down": 0.0}
    c = _turn(rt, "S1", "q!!!", 3)
    assert c.executor_id == "mock-strong" and "cache_loss" in c.cost_terms
    assert any(e.type == "handoff" for e in rt.trace.events("s3"))
    row = rt.db.query("SELECT current_executor, switches FROM sessions WHERE session_id='S1'")
    assert row[0][0] == "mock-strong" and row[0][1] == 1
    assert rt.db.query("SELECT COUNT(*) FROM turns WHERE session_id='S1'")[0][0] == 3


def test_session_hysteresis_flag_off_is_threshold_only(rt_d):
    rt, policy = rt_d
    policy.meta["session"] = {"alpha": 1.0, "gamma_up": 50.0, "gamma_down": 50.0}
    rt.pipeline.flags._v["n2.hysteresis"] = False
    _turn(rt, "S2", "q", 1)
    assert _turn(rt, "S2", "q!!!", 2).executor_id == "mock-strong"


def test_breakeven_gates_route_to_strongest(rt_d):
    from certcascade.router.breakeven import BreakEven, FamilyStats

    rt, policy = rt_d
    _verify_policy(rt, policy, {"mock-small": "vfail", "mock-mid": "vfail"})
    fam = {"math": FamilyStats({"mock-small": 1, "mock-mid": 5, "mock-strong": 10},
                               {"mock-small": 0.0, "mock-mid": 0.0},
                               {"mock-small": 4, "mock-mid": 4})}
    policy.meta["breakeven"] = BreakEven([], 0.0, fam).to_meta()  # no S3a model
    r = _ask(rt, "q", 40)
    assert r.executor_id == "mock-strong" and r.escalations == 0
    assert "verifier" not in r.cost_terms
    s3b = [e for e in rt.trace.events("d40") if e.stage == "S3b" and e.type == "stage.end"][0]
    assert s3b.data["strongest"] is True
    # S3a: a model predicting negative savings bypasses the estimator entirely
    policy.meta["breakeven"] = BreakEven([-1.0] + [0.0] * 6, 0.0, fam).to_meta()
    r2 = _ask(rt, "q", 41)
    assert r2.executor_id == "mock-strong" and "estimator" not in r2.cost_terms
    rt.pipeline.flags._v["be.enabled"] = False
    r3 = _ask(rt, "q", 42)  # gates off: both checks fail, two paid escalations
    assert r3.escalations == 2 and "verifier" in r3.cost_terms
    assert r3.cost_usd > r.cost_usd


def test_workspace_reuse_and_invalidation(rt_d):
    rt, policy = rt_d
    a = _ask(rt, "q what is reuse", 50, source="cli")
    b = _ask(rt, "q what is reuse", 51, source="cli")
    assert b.text == a.text and b.executor_id == a.executor_id
    assert "generation" not in b.cost_terms and b.cost_usd <= a.cost_usd
    assert any(e.type == "workspace.hit" for e in rt.trace.events("d51"))
    arts = rt.db.query("SELECT trust, input_hash FROM artifacts WHERE query_id='d50'")
    assert arts and arts[-1][0] in ("verified", "delivered")
    # a recalibration (new policy version) invalidates the cache
    policy.tasks["math"].cuts = [c + 0.01 for c in policy.tasks["math"].cuts]
    c = _ask(rt, "q what is reuse", 52, source="cli")
    assert "generation" in c.cost_terms
    rt.pipeline.flags._v["ws.reuse"] = False
    assert "generation" in _ask(rt, "q what is reuse", 53, source="cli").cost_terms


def test_workspace_records_rejected_attempts(rt_d):
    rt, policy = rt_d
    _verify_policy(rt, policy, {"mock-small": "vfail", "mock-mid": "vpass"})
    _ask(rt, "q", 54)
    rows = rt.db.query("SELECT trust, parent_ids FROM artifacts WHERE query_id='d54' "
                       "ORDER BY created_at")
    assert [r[0] for r in rows] == ["rejected", "verified"] and rows[1][1] != "[]"


def test_eprocess_catches_silent_degradation_and_fails_safe(rt_d):
    from certcascade.config.schema import MockParams
    from certcascade.executors.mock import MockExecutor

    class Silent(MockExecutor):  # same name and fingerprint, much worse behavior
        def __init__(self, orig):
            super().__init__(orig.id, orig.model, MockParams(skill=0.2, difficulty_slope=0.0))
            self._fp = orig.fingerprint()

        def fingerprint(self):
            return self._fp

    rt, policy = rt_d
    rt.pipeline.monitor.audit_rate = 1.0  # audit everything to make the test fast
    rt.pipeline.executors["mock-small"] = Silent(rt.pipeline.executors["mock-small"])
    served_by = []
    for i in range(200):
        r = rt.pipeline.handle(TaskRequest(
            query_id=f"e{i}", source="eval", messages=[Message(role="user", content="q")],
            meta={"answer": "gold", "difficulty": 1.0}))
        served_by.append(r.executor_id)
        if any(e.type == "revoked" for e in rt.trace.events(f"e{i}")):
            break
    assert any(e.type == "revoked" for e in rt.trace.events(f"e{i}")), "no alarm"
    assert i < 150  # detected within the stream
    after = _ask(rt, "q", 900)
    assert after.executor_id != "mock-small"  # fail-safe: revoked cell serves no traffic
    ev = rt.db.query("SELECT kind FROM change_events ORDER BY id DESC LIMIT 1")[0][0]
    assert ev == "eprocess" and "audit" in r.cost_terms


class Down:
    def __init__(self, eid):
        self.id = eid

    def run(self, task):
        from certcascade.core.errors import ExecutorError

        raise ExecutorError(f"{self.id}: ServiceUnavailableError: 503")

    def fingerprint(self):
        return "down"


def test_provider_outage_fails_over_with_low_assurance(rt_d):
    rt, _ = rt_d
    rt.pipeline.executors["mock-small"] = Down("mock-small")
    r = _ask(rt, "q", 60)
    assert r.executor_id != "mock-small" and r.assurance == "low"
    assert any(e.type == "failover" for e in rt.trace.events("d60"))


def test_total_outage_raises_clean_error(rt_d):
    import pytest as _pytest

    from certcascade.core.errors import CascadeError

    rt, _ = rt_d
    for e in list(rt.pipeline.executors):
        rt.pipeline.executors[e] = Down(e)
    with _pytest.raises(CascadeError, match="all executors failed"):
        _ask(rt, "q", 61)
