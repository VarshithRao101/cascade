"""N2 multi-turn labels and the switch matrix (D-126), on mock executors (free)."""

import pytest

from certcascade.config.loader import templates_dir
from certcascade.evalkit.sessions import (
    PROMPT_HASH,
    Session,
    collect_session_labels,
    f1,
    format_matrix,
    grade_turn,
    messages,
    plan_for,
    switch_matrix,
    switch_turn,
)
from certcascade.runtime import build_runtime

TURNS = 4


def _sessions(n=6):
    return [Session(f"s{i}", f"Story number {i} about a white cat named Cotton.",
                    [(f"q{t}?", ["white", "a barn", "no", "Cotton"][t]) for t in range(TURNS)])
            for i in range(n)]


@pytest.fixture
def rt(tmp_path):
    r = build_runtime(templates_dir(), db_path=str(tmp_path / "s.db"),
                      runs_dir=str(tmp_path / "runs"))
    yield r
    r.close()


def test_f1_and_grading():
    assert f1("The white one", "white") == pytest.approx(2 / 3)
    assert grade_turn("in the barn\nextra reasoning line", "a barn") is True
    assert grade_turn("no", "yes") is False
    assert grade_turn("", "unknown") is False


def test_messages_carry_the_story_once_and_the_given_history():
    s = _sessions(1)[0]
    m = messages(s, 3, ["A1", "A2"])
    assert [x.role for x in m] == ["system", "user", "assistant", "user", "assistant", "user"]
    assert "Story:" in m[1].content and all("Story:" not in x.content for x in m[3:])
    assert m[2].content == "A1" and m[4].content == "A2" and m[5].content == "Question: q2?"


def test_switch_turn_is_stable_and_never_the_first():
    ts = {switch_turn(f"s{i}", "a", "b", TURNS) for i in range(50)}
    assert ts <= set(range(2, TURNS + 1)) and len(ts) > 1
    assert switch_turn("s1", "a", "b", TURNS) == switch_turn("s1", "a", "b", TURNS)


def test_collect_is_complete_resumable_and_feeds_the_matrix(rt):
    ss = _sessions()
    ex = list(rt.pipeline.executors)
    k = len(ex)
    est = plan_for(rt, ss, ex, TURNS)
    assert est.total_calls == len(ss) * k * TURNS + len(ss) * k * (k - 1)
    s1 = collect_session_labels(rt, ss, ex, TURNS, workers=3)
    assert s1.errors == 0 and s1.done == est.total_calls
    n = rt.db.query("SELECT COUNT(*) FROM session_labels WHERE prompt_hash=?", (PROMPT_HASH,))
    assert n[0][0] == est.total_calls
    s2 = collect_session_labels(rt, ss, ex, TURNS, workers=3)
    assert s2.done == 0 and s2.skipped == est.total_calls  # resumable: nothing redone
    m = switch_matrix(rt, ex, ss, TURNS)
    assert len(m.pairs) == k * (k - 1)
    assert all(r["n"] == len(ss) for r in m.pairs.values())
    assert 0.0 <= m.drift_down <= 1.0 and 0.0 <= m.drift_up <= 1.0
    assert m.n_down + m.n_up == len(ss) * k * (k - 1)
    assert "session_drift_down" in format_matrix(m, "2026-11-01")
