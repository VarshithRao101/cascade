"""Visible-tests code verifier (N1, kind `code_tests`).

Uses ONLY what the user's prompt shows: doctest examples (`>>> f(x)` followed by the
expected output line) and `assert ...` lines. Hidden benchmark tests are never used here
(they are the grader). The answer's code plus the extracted checks runs in the isolated
runner (D-009). No visible tests or no code -> not applicable.
Known blind spot: visible examples are few, so wrong-but-plausible code often passes (β>0).
"""

from __future__ import annotations

import re
import time

from certcascade.core.types import ExecResult, ExecTask, VerifierResult
from certcascade.evalkit.grading import extract_code
from certcascade.executors.sandbox import run_python
from certcascade.verifiers.answers import question_of

_DEF = re.compile(r"^\s*def\s+(\w+)\s*\(", re.MULTILINE)


def visible_checks(question: str) -> list[str]:
    """Assert statements built from the prompt's doctests and assert lines."""
    checks: list[str] = []
    lines = question.splitlines()
    for i, line in enumerate(lines):
        s = line.strip()
        if s.startswith(">>>"):
            expr = s[3:].strip()
            nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
            if expr and nxt and not nxt.startswith(">>>") and not nxt.startswith('"""'):
                checks.append(f"assert ({expr}) == ({nxt}), {expr!r}")
        elif s.startswith("assert "):
            checks.append(s)
    return checks


def build_program(question: str, answer_text: str) -> tuple[str | None, int]:
    """(program or None if not applicable, number of checks)."""
    checks = visible_checks(question)
    code = extract_code(answer_text)
    q_defs = _DEF.findall(question)
    if not checks or not code.strip() or ("def " not in code and not q_defs):
        return None, len(checks)
    if q_defs and f"def {q_defs[0]}" not in code:
        code = question + "\n" + code  # completion-style answer: prepend the signature
    return code + "\n\n" + "\n".join(checks) + "\n", len(checks)


class VisibleTestsVerifier:
    def __init__(self, verifier_id: str, timeout_s: float = 10.0) -> None:
        self.id = verifier_id
        self.timeout_s = timeout_s

    def verify(self, task: ExecTask, result: ExecResult) -> VerifierResult:
        t0 = time.perf_counter()
        program, n = build_program(question_of(task), result.text)
        if program is None:
            return VerifierResult(verifier_id=self.id, passed=False, applicable=False,
                                  evidence={"checks": n, "reason": "no visible tests or code"})
        res = run_python(program, timeout_s=self.timeout_s)
        return VerifierResult(
            verifier_id=self.id, passed=res.ok, latency_ms=(time.perf_counter() - t0) * 1000,
            evidence={"checks": n, "timed_out": res.timed_out,
                      "stderr_tail": res.stderr[-300:] if not res.ok else ""})
