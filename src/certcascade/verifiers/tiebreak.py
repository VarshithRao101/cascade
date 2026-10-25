"""Local tie-break voter (D-089).

When the two cheap answers disagree (their symmetric agreement check failed), a free local
model answers the same question; if its answer agrees with exactly one of the two, that answer
is delivered (2 of 3 agree) instead of escalating to the strongest model. With no majority the
item escalates as before. The certificate covers this path end to end: calibration replays the
recorded votes (`tiebreak_labels`) and keeps the tie-break mode only where it certifies.

The voter gets its own prompt: a small model must be allowed to reason (the shared "shortest
form" pre-prompt made a 3B model answer 3 of 3 smoke-test items wrong, 2026-10-06).
API cost is 0; GPU energy is an ESTIMATE (latency x GPU_WATTS), labelled as such.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from certcascade.concise.style import SHARED_PREPROMPT
from certcascade.core.ids import sha
from certcascade.core.interfaces import Executor
from certcascade.core.types import ExecTask, Message
from certcascade.evalkit.prompts import _FORMAT_V1 as FORMAT_HASHED
from certcascade.evalkit.prompts import FORMAT
from certcascade.ledger.costs import Pricer
from certcascade.verifiers.answers import answers_agree, question_of

REASON = "Work through the problem step by step, briefly, then finish as instructed. "
PROMPT_HASH = sha(json.dumps({"reason": REASON, "fmt": FORMAT_HASHED}, sort_keys=True))
GPU_WATTS = 45.0  # ESTIMATE: RTX 3050 Laptop GPU under LLM load (not measured)


@dataclass
class TieVote:
    choice: str | None  # "a", "b", or None (no majority)
    text: str
    cost_usd: float
    tokens_in: int
    tokens_out: int
    latency_ms: float
    energy_j: float


def reasoned(messages: list[Message]) -> list[Message]:
    """Same conversation, but the system prompt asks for brief step-by-step work."""
    out: list[Message] = []
    has_system = False
    for m in messages:
        if m.role == "system" and not has_system:
            rest = m.content.replace(SHARED_PREPROMPT, "").strip()
            out.append(Message(role="system", content=REASON + rest))
            has_system = True
        else:
            out.append(m)
    if not has_system:
        out.insert(0, Message(role="system", content=REASON.strip()))
    return out


def benchmark_messages(item) -> list[Message]:
    """Voter prompt for a benchmark item (identical to the D-089 pilot collection)."""
    return [Message(role="system", content=REASON + FORMAT[item.grading]),
            Message(role="user", content=item.question)]


def choose(task_type: str, question: str, vote_text: str, a_text: str,
           b_text: str) -> str | None:
    """'a' / 'b' when the vote agrees with exactly that answer, else None."""
    ag_a = answers_agree(task_type, vote_text, a_text, question) is True
    ag_b = answers_agree(task_type, vote_text, b_text, question) is True
    if ag_a and not ag_b:
        return "a"
    if ag_b and not ag_a:
        return "b"
    return None


class TieBreaker:
    def __init__(self, executor: Executor, pricer: Pricer, max_tokens: int = 2048) -> None:
        self.executor = executor
        self.pricer = pricer
        self.max_tokens = max_tokens

    @property
    def id(self) -> str:
        return self.executor.id

    def answer(self, task: ExecTask, messages: list[Message] | None = None):
        from certcascade.pipeline.execution import execute_with_guard

        t = task.model_copy(update={"query_id": f"{task.query_id}|tiebreak",
                                    "messages": messages or reasoned(task.messages),
                                    "max_tokens": max(task.max_tokens, self.max_tokens)})
        res, rounds = execute_with_guard(self.executor, t)
        tin = sum(r.tokens_in for r in rounds)
        tout = sum(r.tokens_out for r in rounds)
        lat = sum(r.latency_ms for r in rounds)
        cost = self.pricer.cost(self.executor.id, tin, tout)
        return res.text, cost, tin, tout, lat, lat / 1000.0 * GPU_WATTS

    def vote(self, task: ExecTask, a_text: str, b_text: str) -> TieVote:
        text, cost, tin, tout, lat, ej = self.answer(task)
        task_type = str(task.meta.get("task_type", "other"))
        return TieVote(choose(task_type, question_of(task), text, a_text, b_text), text, cost,
                       tin, tout, lat, ej)


def build_tiebreaker(cfg, pricer: Pricer | None = None) -> TieBreaker | None:
    tb = cfg.models.tiebreak
    if tb is None:
        return None
    from certcascade.executors import build_executor

    return TieBreaker(build_executor(tb, cfg.models.providers[tb.provider]),
                      pricer or Pricer(cfg.prices))
