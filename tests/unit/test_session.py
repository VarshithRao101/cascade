"""P5 part 5.2: session step (hysteresis) and history compaction."""

from certcascade.core.types import Message
from certcascade.router.policy import TaskPolicy
from certcascade.router.session import SessionParams, SessionState, compact_history, session_step

TP = TaskPolicy("t", ["s", "m", "l"], [3.0, 6.0], margin=False)


def run(scores, params):
    st, out = SessionState(), []
    for s in scores:
        i, st, sw = session_step(TP, st, s, 0.0, params)
        out.append((i, sw))
    return out, st


def test_threshold_only_follows_scores():
    out, st = run([1, 4, 7, 2], SessionParams())
    assert [i for i, _ in out] == [0, 1, 2, 0] and st.switches == 3


def test_hysteresis_suppresses_small_moves():
    out, st = run([2.5, 3.5, 2.8, 3.9, 5.0], SessionParams(gamma_up=1.0, gamma_down=1.0))
    assert [i for i, _ in out] == [0, 0, 0, 0, 1] and st.switches == 1


def test_smoothing_and_pinned():
    out, _ = run([1, 9, 9], SessionParams(alpha=0.5))
    assert [i for i, _ in out] == [0, 1, 2]  # s̄: 1 -> 5 -> 7
    out, st = run([1, 9, 9], SessionParams(pinned=True))
    assert [i for i, _ in out] == [0, 0, 0] and st.switches == 0


def test_compact_history_fits_budget_and_keeps_recent():
    msgs = [Message(role="system", content="sys")] + [
        Message(role="user" if i % 2 == 0 else "assistant",
                content=f"Turn {i} first sentence. " + "x" * 400) for i in range(10)]
    out, removed = compact_history(msgs, max_tokens=500, keep_last=4)
    assert out[0].content == "sys" and out[-4:] == msgs[-4:]
    assert sum(len(m.content) for m in out) // 4 <= 500 and removed > 0
    same, r0 = compact_history(msgs[:3], max_tokens=10_000)
    assert same == msgs[:3] and r0 == 0
