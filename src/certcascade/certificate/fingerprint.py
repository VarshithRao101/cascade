"""N5 change detection, part 1: fingerprints (docs/03 N5 mechanism 2a/2b, docs/08 §7).

Two kinds of executor fingerprint:
  metadata    what the provider reports (model name; not the volatile system_fingerprint,
              D-075); free, but blind to
              a silent substitution behind the same name
  behavioral  NORMALIZED final answers to a fixed canary set; catches silent substitutions
              that change answers. Costs one small batch of calls per probe (paid on real
              providers -> `cascade check-changes --probe --dry-run` first).
Canary answers are normalized to the final answer (number / option letter / first line), so
harmless wording changes do not count as a change. Real models are not deterministic
(measured 2026-10-03: 3 of 4 API models changed some canary answers between two probes
minutes apart), so behavior is compared STATISTICALLY against a baseline of repeated probes
(D-077, `behavior_pvalue`): each canary gets a flip rate estimated from the baseline, and a
change is declared only if the number of flipped answers is improbable under those rates.
Truncated or empty answers are MISSING and never count as a flip.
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
# Reasoning models spend hidden tokens before answering: 64 tokens truncated t1b/t2a/t3a and
# produced half answers that looked like behavior changes (2026-10-03).
PROBE_MAX_TOKENS = 1024
MISSING = "<missing>"  # truncated / empty answer: excluded from comparisons
PROBE_ALPHA = 0.01  # false-alarm level of one behavioral comparison
BASELINE_RUNS = 2  # probes taken to start a baseline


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
            query_id=f"canary-{PROBE_SET_HASH}-{i}", max_tokens=PROBE_MAX_TOKENS,
            messages=[Message(role="system", content=PROBE_SYSTEM),
                      Message(role="user", content=c.prompt)],
            meta={"answer": c.answer, "difficulty": c.difficulty}))
        ans = normalize(c.kind, res.text)
        if not ans or res.finish_reason == "length":
            ans = MISSING
        answers.append(ans)
        results.append(res)
    return "probe:" + sha("|".join(answers), 16), answers, results


def behavior_pvalue(history: list[list[str]], new: list[str]) -> tuple[float, int, int]:
    """(p-value, flips, compared) of "the executor still behaves like its baseline".

    For canary i the baseline answer is the most frequent non-missing answer in `history`;
    its flip probability is the Jeffreys posterior mean (d_i + 1/2) / (n_i + 1), where d_i of
    the n_i baseline answers differ from that answer. Under "no change" the number of flipped
    canaries in `new` is Poisson-binomial with these probabilities; the p-value is its upper
    tail at the observed count. Missing answers (new or historical) are skipped. Every probe
    that passes is appended to the baseline, so flip rates sharpen and power grows."""
    probs: list[float] = []
    flips = 0
    for i, a in enumerate(new):
        if a == MISSING:
            continue
        seen = [h[i] for h in history if i < len(h) and h[i] != MISSING]
        if not seen:
            continue
        mode = max(set(seen), key=lambda x: (seen.count(x), x))
        d = sum(1 for x in seen if x != mode)
        probs.append((d + 0.5) / (len(seen) + 1))
        flips += a != mode
    dist = [1.0]  # Poisson-binomial distribution of the flip count
    for p in probs:
        nxt = [0.0] * (len(dist) + 1)
        for k, v in enumerate(dist):
            nxt[k] += v * (1 - p)
            nxt[k + 1] += v * p
        dist = nxt
    return min(1.0, sum(dist[flips:])), flips, len(probs)


def select_canaries(answers: dict[str, dict[str, str]], k: int = 48) -> list[str]:
    """Data-driven canaries (D-083): the item ids on which the deployed executors disagree
    most (most distinct normalized answers). Fixed easy canaries cannot tell two competent
    models apart (measured 2026-10-05: t1a and t1b answered all 16 built-in canaries
    identically, so a silent swap between them had p = 1); items where real executors
    already disagree can. `answers` = {item_id: {executor: normalized answer}}."""
    scored = []
    for iid, row in answers.items():
        vals = [a for a in row.values() if a and a != MISSING]
        if len(vals) >= 2 and len(set(vals)) >= 2:
            scored.append((-len(set(vals)), iid))
    return [iid for _, iid in sorted(scored)[:k]]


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

    # ---- behavioral baselines (D-077)
    def current_baseline(self, component: str) -> str | None:
        rows = self.db.query("SELECT baseline_id FROM probe_runs WHERE component=? AND "
                             "probe_set=? ORDER BY rowid DESC LIMIT 1",
                             (component, PROBE_SET_HASH))
        return rows[0][0] if rows else None

    def baseline_runs(self, component: str, baseline_id: str) -> list[list[str]]:
        rows = self.db.query("SELECT answers FROM probe_runs WHERE component=? AND "
                             "baseline_id=? ORDER BY rowid", (component, baseline_id))
        return [json.loads(r[0]) for r in rows]

    def record_run(self, component: str, baseline_id: str, answers: list[str]) -> None:
        self.db.execute("INSERT INTO probe_runs VALUES (?,?,?,?,?)",
                        (component, now_iso(), PROBE_SET_HASH, baseline_id,
                         json.dumps(answers)))

    def latest(self, component: str, method: str | None = None) -> str | None:
        q = "SELECT fp FROM fingerprints WHERE component=?"
        args: tuple = (component,)
        if method:
            q += " AND method=?"
            args += (method,)
        rows = self.db.query(q + " ORDER BY rowid DESC LIMIT 1", args)
        return rows[0][0] if rows else None
