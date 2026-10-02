"""P0 smoke suite: 20 mixed mock queries through Setup A, itemized report (docs/13 P0)."""

from __future__ import annotations

from pathlib import Path

from certcascade.core.types import Message, TaskRequest
from certcascade.ledger.report import format_summary, run_summary
from certcascade.runtime import Runtime
from certcascade.verifiers.mock import mock_is_correct

# (task_type, question, gold answer, true difficulty 0-10)
SMOKE_QUERIES: list[tuple[str, str, str, float]] = [
    ("chat", "hi there", "Hello! How can I help?", 0.2),
    ("chat", "thanks, that's all", "You're welcome.", 0.3),
    ("math", "What is 17 * 23?", "391", 1.5),
    ("math", "Solve 2x + 6 = 20.", "x = 7", 2.0),
    ("math", "Derivative of x^3 * sin(x)?", "3x^2 sin(x) + x^3 cos(x)", 4.5),
    ("math", "Sum of the first 100 odd numbers?", "10000", 3.0),
    ("math", "Probability of two heads in three fair coin flips?", "3/8", 4.0),
    ("math", "Integral of 1/(1+x^2) from 0 to 1?", "pi/4", 5.5),
    ("factual", "Capital of Australia?", "Canberra", 1.0),
    ("factual", "Who wrote 'On the Origin of Species'?", "Charles Darwin", 1.2),
    ("factual", "Chemical symbol of tungsten?", "W", 2.5),
    ("factual", "Year the Berlin Wall fell?", "1989", 1.8),
    ("code", "Python one-liner to reverse a string s?", "s[::-1]", 2.0),
    ("code", "Big-O of binary search?", "O(log n)", 2.5),
    ("code", "Write a function returning the nth Fibonacci number.", "def fib(n): ...", 5.0),
    ("reasoning", "If all bloops are razzies and all razzies are lazzies, are all bloops "
                  "lazzies?", "Yes", 3.5),
    ("reasoning", "A bat and ball cost $1.10; the bat costs $1 more. Ball price?", "$0.05", 4.0),
    ("reasoning", "Schedule 5 talks into 3 rooms with given conflicts (hard).", "plan-A", 8.5),
    ("math", "Prove there are infinitely many primes (sketch).", "Euclid's argument", 7.0),
    ("code", "Design a lock-free MPMC queue in C++ (outline).", "outline-B", 9.0),
]


def run_smoke(rt: Runtime, out_dir: str | Path | None = None) -> dict:
    rid = rt.pipeline.start_run(setup="A", profile="cascade", meta={"suite": "smoke"})
    correct = 0
    per_task: dict[str, list[int]] = {}
    for i, (task_type, q, gold, diff) in enumerate(SMOKE_QUERIES):
        req = TaskRequest(
            query_id=f"{rid}_q{i:02d}", source="eval",
            messages=[Message(role="user", content=q)],
            meta={"answer": gold, "difficulty": diff, "task_type": task_type},
        )
        resp = rt.pipeline.handle(req)
        ok = mock_is_correct(resp.text, gold)
        correct += ok
        per_task.setdefault(task_type, []).append(int(ok))
    rt.pipeline.finish_run()
    n_rows, cost = rt.ledger.reconcile(rid)  # raises if SQLite and JSONL disagree
    summary = run_summary(rt.db, rid)
    summary.update({
        "accuracy": correct / len(SMOKE_QUERIES),
        "accuracy_by_task": {k: sum(v) / len(v) for k, v in per_task.items()},
        "ledger_rows": n_rows, "ledger_reconciled": True,
    })
    text = format_summary(summary) + "\n" + (
        f"Accuracy (mock ground truth): {summary['accuracy']:.2%}  by task: "
        + ", ".join(f"{k}={v:.0%}" for k, v in summary["accuracy_by_task"].items())
        + f"\nLedger: {n_rows} rows, SQLite == JSONL (reconciled)"
        + "\nNOTE: mock executors and MOCK prices. These numbers test the plumbing, not models."
    )
    summary["text"] = text
    out = Path(out_dir or rt.ledger.runs_dir) / rid
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.md").write_text("```\n" + text + "\n```\n", encoding="utf-8")
    summary["report_path"] = str(out / "report.md")
    return summary
