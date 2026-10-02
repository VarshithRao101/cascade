"""SymPy arithmetic verifier (N1, kind `sympy`).

Re-computes every stated arithmetic step `<expression> = <number>` in the answer (e.g.
"12 * 4 = 48", GSM8K-style "<<48/2=24>>") with SymPy and fails on any wrong step.
Integers must match exactly; a decimal result may be rounded to its stated precision.
No checkable step -> not applicable. Known blind spot (high β): it checks the arithmetic,
not whether the right quantities were combined, so a correctly computed wrong plan passes.
"""

from __future__ import annotations

import re
import time

from certcascade.core.types import ExecResult, ExecTask, VerifierResult

_ALLOWED = set("0123456789.,$+-*/×÷^() x")
_RHS = re.compile(r"\s*\$?\s*(-?\d[\d,]*(?:\.\d+)?)")
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_SAFE = re.compile(r"^[\d.+\-*/() ]+$")
MAX_STEPS = 50


def _normalize(expr: str) -> str | None:
    e = expr.replace("$", "").replace("×", "*").replace("÷", "/").replace("^", "**")
    e = re.sub(r"(?<=\d),(?=\d{3})", "", e)
    e = re.sub(r"(?<=[\d)])\s*x\s*(?=[\d(])", "*", e)
    e = e.strip()
    return e if _SAFE.match(e.replace("**", "*")) else None


def steps(text: str) -> list[tuple[str, str]]:
    """(left expression, stated result) for every checkable `expr = number`."""
    out: list[tuple[str, str]] = []
    for m in re.finditer("=", text):
        i = m.start()
        j = i
        while j > 0 and text[j - 1] in _ALLOWED:
            j -= 1
        left = text[j:i]
        k = 0
        while k < len(left) and not (left[k].isdigit() or left[k] in "($"):
            k += 1
        left = left[k:].strip()
        rhs = _RHS.match(text, i + 1)
        if not left or not rhs or len(_NUMBER.findall(left)) < 2:
            continue
        if not re.search(r"\d\s*[+\-*/×÷^x]\s*[\d($]|\)\s*[+\-*/×÷^x]", left):
            continue
        out.append((left, rhs.group(1)))
        if len(out) >= MAX_STEPS:
            break
    return out


def check_step(left: str, right: str) -> bool | None:
    import sympy

    expr = _normalize(left)
    if expr is None:
        return None
    try:
        val = float(sympy.sympify(expr, rational=True).evalf())
    except (sympy.SympifyError, TypeError, ValueError, ZeroDivisionError, SyntaxError):
        return None
    stated = float(right.replace(",", ""))
    decimals = len(right.split(".")[1]) if "." in right else 0
    tol = 0.5 * 10 ** (-decimals) + 1e-9 if decimals else 1e-6
    return abs(val - stated) <= tol


class ArithmeticVerifier:
    def __init__(self, verifier_id: str) -> None:
        self.id = verifier_id

    def verify(self, task: ExecTask, result: ExecResult) -> VerifierResult:
        t0 = time.perf_counter()
        checked, wrong = 0, []
        for left, right in steps(result.text):
            ok = check_step(left, right)
            if ok is None:
                continue
            checked += 1
            if not ok:
                wrong.append(f"{left.strip()} = {right}")
        ms = (time.perf_counter() - t0) * 1000
        if checked == 0:
            return VerifierResult(verifier_id=self.id, passed=False, applicable=False,
                                  latency_ms=ms, evidence={"reason": "no arithmetic steps"})
        return VerifierResult(verifier_id=self.id, passed=not wrong, latency_ms=ms,
                              evidence={"checked": checked, "wrong_steps": wrong[:5]})
