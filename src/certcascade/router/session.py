"""N2 session routing with hysteresis (docs/03 N2, docs/08 §6).

One pure step function is shared by the online pipeline (S4) and by offline calibration /
replay, so what is certified is exactly what runs.
  turn 1:  s̄ = s;  entry index = TaskPolicy.route(s, u)   (entry boundaries + margin rule)
  turn t:  s̄ = α s + (1-α) s̄_prev;  from the current index k:
           up   while k < last and s̄ > cuts[k] + γ_up
           down while k > 0    and s̄ < cuts[k-1] - γ_down
γ_up = γ_down = 0 and α = 1 reproduce plain per-turn routing ("threshold-only").
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from certcascade.router.policy import TaskPolicy


@dataclass(frozen=True)
class SessionParams:
    alpha: float = 1.0
    gamma_up: float = 0.0
    gamma_down: float = 0.0
    pinned: bool = False  # baseline: never switch after turn 1
    fallback_strongest: bool = False  # no certified parameters: strongest after turn 1

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class SessionState:
    index: int | None = None  # current executor index (None before the first turn)
    smoothed: float | None = None
    switches: int = 0
    turns: int = 0


def session_step(tp: TaskPolicy, state: SessionState, score: float, uncertainty: float,
                 params: SessionParams) -> tuple[int, SessionState, bool]:
    """(executor index for this turn, new state, switched?)."""
    if state.index is None:
        idx, _ = tp.route(score, uncertainty)
        return idx, SessionState(idx, score, 0, 1), False
    sbar = params.alpha * score + (1.0 - params.alpha) * (state.smoothed or score)
    k = state.index
    if params.fallback_strongest:
        k = len(tp.executors) - 1
    elif not params.pinned:
        last = len(tp.executors) - 1
        while k < last and sbar > tp.cuts[k] + params.gamma_up:
            k += 1
        while k > 0 and sbar < tp.cuts[k - 1] - params.gamma_down:
            k -= 1
    switched = k != state.index
    return k, SessionState(k, sbar, state.switches + int(switched), state.turns + 1), switched


def compact_history(messages: list, max_tokens: int, keep_last: int = 4) -> tuple[list, int]:
    """Extractive handoff summary: keep the system prompt and the last `keep_last` messages
    verbatim; older turns are shortened to their first sentence until the history fits
    `max_tokens` (chars/4 estimate). Returns (messages, tokens removed). No model call, so
    the summary itself costs nothing; the tokens it sends are counted as generation input."""
    def toks(ms) -> int:
        return sum(len(m.content) for m in ms) // 4

    before = toks(messages)
    if before <= max_tokens:
        return list(messages), 0
    head = [m for m in messages[:1] if m.role == "system"]
    body = messages[len(head):]
    old, recent = body[:-keep_last] if len(body) > keep_last else [], body[-keep_last:]
    short = []
    for m in old:
        first = m.content.split(". ")[0][:200]
        short.append(m.model_copy(update={"content": first + (" …" if first != m.content
                                                              else "")}))
    out = head + short + recent
    while toks(out) > max_tokens and short:
        short.pop(0)
        out = head + short + recent
    return out, max(0, before - toks(out))
