"""Visible-tests code verifier (N1, kind `code_tests`).

Uses ONLY what the user's prompt shows: doctest examples (`>>> f(x)` followed by the
expected output line) and `assert ...` lines. Hidden benchmark tests are never used here
(they are the grader). The answer's code plus the extracted checks runs in the isolated
runner (D-009). No visible tests or no code -> not applicable.
Known blind spot: visible examples are few, so wrong-but-plausible code often passes (β>0).
"""

from __future__ import annotations

import ast
import builtins
import re
import time

from certcascade.core.types import ExecResult, ExecTask, VerifierResult
from certcascade.evalkit.grading import extract_code
from certcascade.executors.sandbox import run_python_patient as run_python
from certcascade.verifiers.answers import question_of

_DEF = re.compile(r"^\s*def\s+(\w+)\s*\(", re.MULTILINE)


_ARROW = re.compile(r"^(?P<call>\w+\(.*\))\s*(?:=>|->|➞|==|→|should return|returns?)\s*"
                    r"(?P<want>.+?)\s*$")


_BUILTINS = set(dir(builtins)) | {"math"}


def _valid(stmt: str, names: set[str]) -> bool:
    """Parses, and uses no free names except builtins and called functions (examples
    like `fib4(n) == fib4(n-1) + ...` or JSON-style `true` are informal, not tests)."""
    try:
        tree = ast.parse(stmt)
    except SyntaxError:
        return False
    loads = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)
             and isinstance(n.ctx, ast.Load)}
    stores = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)
              and isinstance(n.ctx, ast.Store)}
    called = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call)
              and isinstance(n.func, ast.Name)}
    return not (loads - stores - names - called - _BUILTINS)


def visible_checks(question: str) -> list[str]:
    """Assert statements built from the prompt's examples: doctests (`>>> f(x)` + output
    line), arrow examples (`f(x) => y`, `f(x) -> y`, `f(x) ➞ y`; for `-> 19 - 5 - 6 = 8`
    the value after the last '=' is used) and literal `assert` lines. Examples that do not
    parse as Python are dropped (prompts contain informal notation)."""
    checks: list[str] = []
    names = set(_DEF.findall(question))
    lines = question.splitlines()
    for i, line in enumerate(lines):
        s = line.strip()
        stmt = None
        if s.startswith(">>>"):
            expr = s[3:].strip()
            nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
            if expr and nxt and not nxt.startswith(">>>") and not nxt.startswith('"""'):
                stmt = f"assert ({expr}) == ({nxt}), {expr!r}"
        elif s.startswith("assert "):
            stmt = s
        elif (m := _ARROW.match(s)) and m.group("call").split("(")[0] in names:
            want = m.group("want").rstrip(".,;").split("=")[-1].strip()
            stmt = f"assert ({m.group('call')}) == ({want}), {m.group('call')!r}"
        if stmt and _valid(stmt, names):
            checks.append(stmt)
    return checks


def build_program(question: str, answer_text: str) -> tuple[str | None, int]:
    """(program or None if not applicable, number of checks)."""
    checks = visible_checks(question)
    code = extract_code(answer_text)
    q_defs = _DEF.findall(question)
    if not checks or not code.strip() or ("def " not in code and not q_defs):
        return None, len(checks)
    if q_defs:
        # The prompt's own defs come first (helpers such as encode_cyclic, and the signature
        # for completion-style answers); the answer's definitions then override them.
        code = question + "\n" + code
    return "import math\n" + code + "\n\n" + "\n".join(checks) + "\n", len(checks)


class VisibleTestsVerifier:
    def __init__(self, verifier_id: str, timeout_s: float = 10.0) -> None:
        self.id = verifier_id
        self.timeout_s = timeout_s

    def verify(self, task: ExecTask, result: ExecResult) -> VerifierResult:
        t0 = time.perf_counter()
        from certcascade.evalkit import io_harness

        cases = io_harness.examples(question_of(task))
        if cases:  # contest problem (D-120): run the program on the visible examples
            ok, outs = io_harness.run_cases(extract_code(result.text), cases, self.timeout_s,
                                            run_python)
            return VerifierResult(verifier_id=self.id, passed=ok,
                                  latency_ms=(time.perf_counter() - t0) * 1000,
                                  evidence={"checks": len(cases), "io": True,
                                            "finished": outs is not None})
        program, n = build_program(question_of(task), result.text)
        if program is None:
            return VerifierResult(verifier_id=self.id, passed=False, applicable=False,
                                  evidence={"checks": n, "reason": "no visible tests or code"})
        res = run_python(program, timeout_s=self.timeout_s)
        return VerifierResult(
            verifier_id=self.id, passed=res.ok, latency_ms=(time.perf_counter() - t0) * 1000,
            evidence={"checks": n, "timed_out": res.timed_out,
                      "stderr_tail": res.stderr[-300:] if not res.ok else ""})
