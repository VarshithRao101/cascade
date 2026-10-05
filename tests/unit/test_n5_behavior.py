"""D-077: noise-calibrated behavioral fingerprints. Real API models are not deterministic
(2026-10-03: 3 of 4 changed some canary answers between two probes minutes apart), so a
behavior change must be improbable under a baseline of repeated probes, not just any flip."""

import random

from certcascade.certificate.changes import check_changes, probe_against_baseline
from certcascade.certificate.fingerprint import (
    CANARIES,
    MISSING,
    PROBE_ALPHA,
    FingerprintStore,
    behavior_pvalue,
)
from certcascade.certificate.registry import SqliteCellRegistry
from certcascade.config.schema import MockParams
from certcascade.core.types import CellKey, CellState, ExecResult
from certcascade.executors.mock import MockExecutor
from certcascade.storage.db import Database

REF = [c.answer.lower() if c.kind == "text" else c.answer for c in CANARIES]


class Scripted:
    """Executor answering the canaries from a script; `noise` flips that many random
    canaries per probe; `truncate` returns cut-off answers for those canaries."""

    def __init__(self, answers, noise=0, truncate=(), seed=0):
        self.id, self.answers, self.noise = "x", list(answers), noise
        self.truncate, self.rng, self._i = set(truncate), random.Random(seed), 0
        self._flip: set[int] = set()

    def fingerprint(self) -> str:
        return "same-name"

    def run(self, task):
        i = self._i % len(CANARIES)
        if i == 0:
            self._flip = set(self.rng.sample(range(len(CANARIES)), self.noise))
        self._i += 1
        if i in self.truncate:
            return ExecResult(executor_id="x", text="Let me think", finish_reason="length")
        text = "999" if i in self._flip and CANARIES[i].kind == "numeric" else self.answers[i]
        if i in self._flip and CANARIES[i].kind == "mc":
            text = "D" if self.answers[i] != "D" else "A"
        return ExecResult(executor_id="x", text=text)


def test_pvalue_identical_and_many_flips():
    hist = [REF, REF]
    p, flips, n = behavior_pvalue(hist, REF)
    assert p == 1.0 and flips == 0 and n == len(CANARIES)
    wrong = ["0"] * len(CANARIES)
    p, flips, _ = behavior_pvalue(hist, wrong)
    assert flips == len(CANARIES) and p < 1e-6


def test_missing_answers_never_count_as_flips():
    new = [MISSING] * 5 + REF[5:]
    p, flips, n = behavior_pvalue([REF, REF], new)
    assert flips == 0 and n == len(CANARIES) - 5 and p == 1.0


def test_one_noisy_flip_is_not_a_change():
    new = list(REF)
    new[0] = "71"
    p, flips, _ = behavior_pvalue([REF, REF], new)
    assert flips == 1 and p > PROBE_ALPHA


def _reg():
    db = Database(":memory:")
    reg = SqliteCellRegistry(db, 0.05, 0.1)
    reg.upsert(CellState(key=CellKey(task_type="t", executor_id="x", verifier_id="none",
                                     band="0"), state="CERTIFIED", epsilon=0.05, delta=0.1,
                         deps={"x": "meta:a", "policy": "p"}, epoch=1))
    return db, reg, FingerprintStore(db)


def test_noisy_executor_does_not_trigger_false_alarms():
    """A model that randomly changes 1 canary answer per probe, and truncates two, is
    checked 30 times: no revocation (the exact-hash method would revoke every time)."""
    db, reg, store = _reg()
    ex = Scripted(REF, noise=1, truncate={3, 7}, seed=1)
    alarms = 0
    for _ in range(30):
        fp = probe_against_baseline(store, "x", ex)
        rep = check_changes(reg, {"x@probe": fp})
        alarms += bool(rep.changed)
    assert alarms == 0
    cell = reg.list_cells()[0]
    assert cell.state == "CERTIFIED" and "x@probe" in cell.deps  # baseline adopted


def test_real_substitution_is_detected_and_revokes():
    db, reg, store = _reg()
    ex = Scripted(REF, noise=1, seed=2)
    for _ in range(3):
        check_changes(reg, {"x@probe": probe_against_baseline(store, "x", ex)})
    swapped = Scripted(["0"] * len(CANARIES))  # same name, different behavior
    rep = check_changes(reg, {"x@probe": probe_against_baseline(store, "x", swapped)})
    assert "x@probe" in rep.changed and reg.list_cells()[0].state == "REVOKED"


def test_mock_silent_swap_still_detected():
    """The P6 E6 scenario on the deterministic mock: a weaker model behind the same name."""
    db, reg, store = _reg()
    ex = MockExecutor("x", "x-v1", MockParams(skill=0.95, difficulty_slope=0.02))
    check_changes(reg, {"x@probe": probe_against_baseline(store, "x", ex)})
    weak = MockExecutor("x", "x-v1", MockParams(skill=0.2, difficulty_slope=0.05))
    rep = check_changes(reg, {"x@probe": probe_against_baseline(store, "x", weak)})
    assert "x@probe" in rep.changed


def test_data_canaries_pick_disagreement_items_and_detect_a_swap():
    """D-083: fixed easy canaries cannot separate two competent models; items where the
    executors already disagree can."""
    from certcascade.certificate.fingerprint import select_canaries
    from certcascade.evalkit.n5_real import data_canary_pvalue

    answers = {f"i{k}": {"a": str(k), "b": str(k + (k % 2)), "c": str(k)} for k in range(60)}
    answers["easy"] = {"a": "1", "b": "1", "c": "1"}
    ids = select_canaries(answers, k=40)
    assert "easy" not in ids and len(ids) == 30  # only items with disagreement
    extracted = {(i, e): a for i, row in answers.items() for e, a in row.items()}
    p_swap, flips = data_canary_pvalue(extracted, ids, "a", "b")
    p_same, _ = data_canary_pvalue(extracted, ids, "a", "c")
    assert p_swap < 1e-6 and flips == "30/30" and p_same == 1.0
