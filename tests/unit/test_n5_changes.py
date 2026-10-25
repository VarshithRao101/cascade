"""P6 parts 6.1-6.2: fingerprints, change detection, localized revocation, fail-safe map."""

import pytest

from certcascade.certificate.changes import check_changes
from certcascade.certificate.fingerprint import (
    CANARIES,
    FingerprintStore,
    metadata_fp,
    normalize,
    probe,
)
from certcascade.certificate.registry import SqliteCellRegistry
from certcascade.config.schema import MockParams
from certcascade.core.types import CellKey, CellState
from certcascade.executors.mock import MockExecutor
from certcascade.storage.db import Database


class SilentSwap(MockExecutor):
    """Same name and same reported metadata, different behavior (E6)."""

    def __init__(self, original: MockExecutor, params: MockParams) -> None:
        super().__init__(original.id, original.model, params)
        self._meta = original.fingerprint()

    def fingerprint(self) -> str:
        return self._meta


@pytest.mark.parametrize("kind,text,want", [
    ("numeric", "The answer is 72 km/h.", "72"), ("numeric", "397.80", "397.8"),
    ("mc", "Answer: B", "B"), ("text", "  Jupiter!", "jupiter"),
    ("text", "Jupiter is the largest.", "jupiter is the largest"),
])
def test_normalize(kind, text, want):
    assert normalize(kind, text) == want


def test_canary_answers_are_correct_references():
    assert len(CANARIES) == 16 and all(c.answer for c in CANARIES)


def test_probe_is_stable_and_detects_silent_substitution():
    ex = MockExecutor("m", "m-v1", MockParams(skill=0.8, difficulty_slope=0.05))
    fp1, a1, _ = probe(ex)
    assert probe(ex)[0] == fp1 and len(a1) == len(CANARIES)
    swapped = SilentSwap(ex, MockParams(skill=0.3, difficulty_slope=0.05))
    assert metadata_fp(swapped) == metadata_fp(ex)  # metadata cannot see it
    assert probe(swapped)[0] != fp1  # behavior can


def _registry():
    db = Database(":memory:")
    reg = SqliteCellRegistry(db, 0.05, 0.1)
    order = ["s", "m", "l"]
    for i, e in enumerate(order):
        deps = {e: "meta:old-" + e, "policy": "p1"}
        if e == "s":
            deps["m"] = "meta:old-m"  # s escalates to m (N1 path)
        reg.upsert(CellState(key=CellKey(task_type="t", executor_id=e, verifier_id="none",
                                         band=str(i)), state="CERTIFIED", epsilon=0.05,
                             delta=0.1, deps=deps, epoch=1))
    return db, reg, order


def test_localized_revocation_follows_dependencies():
    db, reg, order = _registry()
    cur = {"s": "meta:old-s", "m": "meta:NEW-m", "l": "meta:old-l", "policy": "p1"}
    rep = check_changes(reg, cur)
    assert set(rep.revoked["m"]) == {"t|s|none|0", "t|m|none|1"}  # path dep included
    assert reg.lookup(CellKey(task_type="t", executor_id="l", verifier_id="none",
                              band="2")).state == "CERTIFIED"
    ev = db.query("SELECT kind, component, cells_revoked FROM change_events")
    assert [tuple(r) for r in ev] == [("model", "m", 2)]
    assert check_changes(reg, cur).changed == {}  # idempotent


def test_like_with_like_and_policy_change():
    db, reg, order = _registry()
    # a probe fingerprint is not compared with stored metadata deps
    assert check_changes(reg, {"s": "probe:abc"}).changed == {}
    rep = check_changes(reg, {"policy": "p2"})
    assert len(rep.revoked["policy"]) == 3
    assert db.query("SELECT kind FROM change_events")[0][0] == "router"


def test_failsafe_map_cheapest_certified_above():
    db, reg, order = _registry()
    reg.revoke("s", "meta:x", "swap")
    t = reg.failsafe_for(CellKey(task_type="t", executor_id="s", verifier_id="none",
                                 band="0"), order)
    assert t.key.executor_id == "m"
    reg.revoke("m", "meta:x", "swap")
    t = reg.failsafe_for(CellKey(task_type="t", executor_id="s", verifier_id="none",
                                 band="0"), order)
    assert t.key.executor_id == "l"
    reg.revoke("l", "meta:x", "swap")
    assert reg.failsafe_for(CellKey(task_type="t", executor_id="s", verifier_id="none",
                                    band="0"), order) is None


def test_fingerprint_store_history():
    db = Database(":memory:")
    st = FingerprintStore(db)
    st.record("m", "meta:a", "meta")
    st.record("m", "probe:b", "probe")
    st.record("m", "meta:c", "meta")
    assert st.latest("m") == "meta:c" and st.latest("m", "probe") == "probe:b"


def test_executor_change_revokes_cells_whose_verifier_calls_it():
    """D-113 (real swap D-112): t1b's cell is checked by agree-t1a, so a t1a change revokes it;
    a placeholder tiebreak dep is adopted, not treated as a change."""
    from certcascade.config.schema import VerifierConfig

    db = Database(":memory:")
    reg = SqliteCellRegistry(db, 0.05, 0.1)
    for e, v in (("t1a", "agree-t1b"), ("t1b", "agree-t1a"), ("t3a", "none")):
        deps = {e: f"meta:old-{e}", "tiebreak": "local"}
        if v != "none":
            deps[f"verifier:{v}"] = "cfg"
        reg.upsert(CellState(key=CellKey(task_type="t", executor_id=e, verifier_id=v, band="0"),
                             state="CERTIFIED", epsilon=0.05, delta=0.1, deps=deps, epoch=1))
    vs = [VerifierConfig(id="agree-t1a", kind="agreement", executor="t1a"),
          VerifierConfig(id="agree-t1b", kind="agreement", executor="t1b")]
    cur = {"t1a": "meta:NEW", "t1b": "meta:old-t1b", "t3a": "meta:old-t3a",
           "verifier:agree-t1a": "cfg", "verifier:agree-t1b": "cfg", "tiebreak": "abc123"}
    rep = check_changes(reg, cur, vs)
    states = {s.key.executor_id: s.state for s in reg.list_cells()}
    assert states == {"t1a": "REVOKED", "t1b": "REVOKED", "t3a": "CERTIFIED"}
    assert set(rep.changed) == {"t1a"}
    assert all(s.deps["tiebreak"] == "abc123" for s in reg.list_cells() if s.state != "REVOKED")
