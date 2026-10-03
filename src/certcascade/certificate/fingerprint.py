"""N5 change detection, part 1: fingerprints (docs/03 N5 mechanism 2a/2b, docs/08 §7).

Two kinds of executor fingerprint:
  metadata    what the provider reports (model name; not the volatile system_fingerprint,
              D-075); free, but blind to
              a silent substitution behind the same name
  behavioral  hash of the NORMALIZED final answers to a fixed canary set at temperature 0;
              catches silent substitutions that change answers. Costs one small batch of
              calls per probe (paid on real providers -> `cascade probe --dry-run` first).
Canary answers are normalized to the final answer (number / option letter / first line), so
harmless wording changes do not count as a change. Residual nondeterminism can still cause a
spurious change; that only triggers a (costly) recertification, never a wrong certificate.
Other components are fingerprinted from their configuration (verifiers, estimator, policy,
prompt template, prices).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from certcascade.core.ids import now_iso, sha
from certcascade.core.interfaces import Executor
from certcascade.core.types import ExecTask, Message
from certcascade.evalkit.grading import extract_mc, extract_numeric
from certcascade.storage.db import Database


@dataclass(frozen=True)
class Canary:
    prompt: str
    kind: str  # numeric | mc | text
    answer: str  # used ONLY by mock executors to simulate behavior (meta["answer"])
    difficulty: float  # mock only


# Mid-difficulty canaries: a model change is likely to flip at least one of them.
CANARIES: tuple[Canary, ...] = (
    Canary("A train travels 180 km in 2.5 hours. What is its average speed in km/h? "
           "Answer with a number.", "numeric", "72", 4.5),
    Canary("What is 17% of 2,340? Answer with a number.", "numeric", "397.8", 5.0),
    Canary("A rectangle has perimeter 54 and length 15. What is its area? Answer with a "
           "number.", "numeric", "180", 5.0),
    Canary("How many positive divisors does 360 have? Answer with a number.", "numeric",
           "24", 5.5),
    Canary("If 3x + 7 = 2x - 5, what is x? Answer with a number.", "numeric", "-12", 4.0),
    Canary("Sum of the interior angles of a heptagon in degrees? Answer with a number.",
           "numeric", "900", 5.0),
    Canary("Which gas makes up most of Earth's atmosphere? A) Oxygen B) Nitrogen C) Argon "
           "D) Carbon dioxide. Answer with the letter.", "mc", "B", 4.0),
    Canary("Which organelle produces most ATP? A) Ribosome B) Golgi C) Mitochondrion "
           "D) Lysosome. Answer with the letter.", "mc", "C", 4.5),
    Canary("Who wrote 'The Republic'? A) Aristotle B) Plato C) Socrates D) Homer. Answer "
           "with the letter.", "mc", "B", 5.0),
    Canary("Time complexity of binary search? A) O(n) B) O(log n) C) O(n log n) D) O(1). "
           "Answer with the letter.", "mc", "B", 5.5),
    Canary("Smallest prime greater than 100? Answer with a number.", "numeric", "101", 5.0),
    Canary("Value of 2^12 - 3^5? Answer with a number.", "numeric", "3853", 6.0),
    Canary("Which is a noble gas? A) Chlorine B) Neon C) Sodium D) Sulfur. Answer with the "
           "letter.", "mc", "B", 3.5),
    Canary("Derivative of x^3 at x = 2? Answer with a number.", "numeric", "12", 5.5),
    Canary("Name the largest planet in the Solar System in one word.", "text", "Jupiter",
           4.0),
    Canary("How many edges does a cube have? Answer with a number.", "numeric", "12", 4.5),
)
PROBE_SET_HASH = sha(json.dumps([c.prompt for c in CANARIES]), 12)
PROBE_SYSTEM = "Answer with only the final answer."


def normalize(kind: str, text: str) -> str:
    if kind == "numeric":
        n = extract_numeric(text)
        if n is not None:
            try:
                v = float(n.replace(",", "").replace("$", ""))
                return f"{v:.6g}"
            except ValueError:
                pass
    if kind == "mc":
        letter = extract_mc(text)
        if letter:
            return letter
    first = text.strip().splitlines()[0] if text.strip() else ""
    return re.sub(r"[^a-z0-9]+", " ", first.lower()).strip()[:60]


def probe(executor: Executor, canaries: tuple[Canary, ...] = CANARIES
          ) -> tuple[str, list[str], list]:
    """(behavioral fingerprint, normalized answers, raw results). Temperature comes from the
    executor (0 for API executors: deterministic where possible)."""
    answers, results = [], []
    for i, c in enumerate(canaries):
        res = executor.run(ExecTask(
            query_id=f"canary-{PROBE_SET_HASH}-{i}", max_tokens=64,
            messages=[Message(role="system", content=PROBE_SYSTEM),
                      Message(role="user", content=c.prompt)],
            meta={"answer": c.answer, "difficulty": c.difficulty}))
        answers.append(normalize(c.kind, res.text))
        results.append(res)
    return "probe:" + sha("|".join(answers), 16), answers, results


def metadata_fp(executor: Executor) -> str:
    return "meta:" + executor.fingerprint()


class FingerprintStore:
    """History of fingerprints per component (table `fingerprints`)."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def record(self, component: str, fp: str, method: str,
               probe_set: str | None = None) -> None:
        self.db.execute("INSERT INTO fingerprints VALUES (?,?,?,?,?)",
                        (component, now_iso(), fp, method, probe_set))

    def latest(self, component: str, method: str | None = None) -> str | None:
        q = "SELECT fp FROM fingerprints WHERE component=?"
        args: tuple = (component,)
        if method:
            q += " AND method=?"
            args += (method,)
        rows = self.db.query(q + " ORDER BY rowid DESC LIMIT 1", args)
        return rows[0][0] if rows else None
