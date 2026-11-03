"""SymPy arithmetic verifier (N1, kind `sympy`).

Re-computes every stated arithmetic step `<expression> = <number>` in the answer (e.g.
"12 * 4 = 48", GSM8K-style "<<48/2=24>>") with SymPy and fails on any wrong step.
Integers must match exactly; a decimal result may be rounded to its stated precision.
No checkable step -> not applicable. Known blind spot (high β): it checks the arithmetic,
not whether the right quantities were combined, so a correctly computed wrong plan passes.
"""

from __future__ import annotations

import math
import re
import time

from certcascade.core.types import ExecResult, ExecTask, VerifierResult

_ALLOWED = set("0123456789.,$+-*/×÷^() x·%")
_OPS = set("+-*/×÷^x·")
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_FIRST_NUMBER = re.compile(r"\s*\$?\s*(-?\d[\d,]*(?:\.\d+)?)")
_SAFE = re.compile(r"^[\d.+\-*/() ]+$")
# "54 ÷ 8 = 6 full packs, 6 left over": integer division stated with a remainder
_REMAINDER = re.compile(r"^\W{0,3}[^\n]{0,25}?\b(remainder|rem\b|r\s?\d|left ?over|full|"
                        r"whole|complete)", re.IGNORECASE)
MAX_STEPS = 50
# LaTeX and typography that models use for plain arithmetic (2026-10-03 audit: \times,
# \(...\), the Unicode minus and middle dot made the verifier misread correct steps).
_TEX = [("{,}", ""), (r"\times", "×"), (r"\cdot", "·"), (r"\div", "÷"),
        (r"\left", ""), (r"\right", ""),
        (r"\(", " "), (r"\)", " "), (r"\[", " "), (r"\]", " "), ("{", "("), ("}", ")"),
        ("\u2212", "-"), ("\u2009", " "), ("\u00a0", " ")]


def _clean(text: str) -> str:
    for a, b in _TEX:
        text = text.replace(a, b)
    return re.sub(r"\\frac\(([^()]*)\)\(([^()]*)\)", r"((\1)/(\2))", text)


def _normalize(expr: str) -> str | None:
    e = expr.replace("$", "").replace("×", "*").replace("÷", "/").replace("^", "**")
    e = e.replace("·", "*")
    e = re.sub(r"(?<=\d),(?=\d{3})", "", e)
    e = re.sub(r"(?<=[\d)])\s*x\s*(?=[\d(])", "*", e)
    e = e.strip()
    return e if _SAFE.match(e.replace("**", "*")) else None


def _float_tree(node) -> float:
    """Float value of an UNEVALUATED SymPy tree of numbers, +, * and **. Python floats overflow
    at once (OverflowError) where SymPy would build an exact huge integer or, in evalf, work
    out the exponent of a tower such as 2012**(2012**2013) first."""
    if node.is_Number:
        return float(node)
    vals = [_float_tree(a) for a in node.args]
    if node.is_Add:
        return math.fsum(vals)
    if node.is_Mul:
        return math.prod(vals)
    if node.is_Pow:
        v = vals[0] ** vals[1]
        if isinstance(v, complex):  # e.g. a negative base with a fractional exponent
            raise ValueError("not a real number")
        return v
    raise ValueError(f"unsupported node {type(node).__name__}")


def _value(expr: str) -> float | None:
    import sympy

    e = _normalize(expr)
    if e is None or not any(ch.isdigit() for ch in e):
        return None
    try:
        if "**" in e:  # D-129: exact powers like 2**(10**9) held the GIL and froze a hard_B
            # verifier run (towers froze evalf too); powers are evaluated in floats instead
            v = _float_tree(sympy.sympify(e, rational=True, evaluate=False))
            return v if math.isfinite(v) else None  # too large to check, not wrong
        return float(sympy.sympify(e, rational=True).evalf())
    except (sympy.SympifyError, TypeError, ValueError, ZeroDivisionError, SyntaxError,
            OverflowError, AttributeError):  # evaluate=False: '8(3+1)' raises AttributeError
        return None


def steps(text: str) -> list[tuple[str, str]]:
    """(left expression, stated right side) for every checkable `expr = value`. The right
    side may itself be an expression (chained working such as `8×5 + 8×3 = 40 + 24`) and may
    end in `%`. A left side that is the tail of a longer expression we cannot read (letters
    or an operator just before it, e.g. `3r·6 + 20 = 160`) is skipped, never truncated."""
    text = _clean(text)
    out: list[tuple[str, str]] = []
    for m in re.finditer("=", text):
        i = m.start()
        if i > 0 and text[i - 1] in "<>!=" or text[i + 1:i + 2] == "=":
            continue
        j = i
        while j > 0 and text[j - 1] in _ALLOWED:
            j -= 1
        left = text[j:i]
        k = 0
        while k < len(left) and not (left[k].isdigit() or left[k] in "($"):
            k += 1
        if any(ch in _OPS for ch in left[:k].replace(" x ", " ")) or \
                (j > 0 and k == 0 and (text[j - 1].isalnum() or text[j - 1] in "_\\")):
            continue  # tail of an expression we cannot read: skip, do not guess
        left = left[k:].strip()
        if not left or len(_NUMBER.findall(left)) < 2:
            continue
        if not re.search(r"\d\s*[+\-*/×÷^x·]\s*[\d($]|\)\s*[+\-*/×÷^x·]", left):
            continue
        r = i + 1
        while r < len(text) and text[r] in _ALLOWED and text[r] not in "\n":
            if text[r] == "." and not text[r + 1:r + 2].isdigit():
                break  # end of sentence, not a decimal point
            r += 1
        right = text[i + 1:r].strip().rstrip(".,+-*/×÷^x· ").strip()
        if re.fullmatch(r"\$\s*-?\d[\d,]*(?:\.\d+)?%?", right):
            right = right.lstrip("$ ")  # a plain amount: keep just the number
        if not right or not _NUMBER.search(right):
            continue
        if _REMAINDER.match(text[r:r + 40]) and "/" not in right:
            right += " //"  # integer quotient: compare against floor(left)
        out.append((left, right))
        if len(out) >= MAX_STEPS:
            break
    return out


def check_step(left: str, right: str) -> bool | None:
    val = _value(left)
    if val is None:
        return None
    if right.endswith(" //"):
        right = right[:-3]
        val = float(math.floor(val + 1e-9))
    pct = right.endswith("%")
    rhs = right[:-1].strip() if pct else right
    stated = _value(rhs)
    if stated is None:  # right side not an expression we can read: use its first number
        mnum = _FIRST_NUMBER.match(rhs)
        if not mnum:
            return None
        rhs = mnum.group(1)
        stated = float(rhs.replace(",", ""))
    plain = re.fullmatch(r"-?\$?\d[\d,]*(\.\d+)?", rhs.replace(" ", "")) is not None
    decimals = len(rhs.split(".")[1]) if plain and "." in rhs else 0
    tol = 0.5 * 10 ** (-decimals) + 1e-9 if decimals else max(1e-6, 1e-9 * abs(stated))
    if pct:  # "4/20 = 20%": either the fraction or the percentage form is fine
        return (abs(val * 100 - stated) <= tol or abs(val - stated / 100) <= tol / 100
                or abs(val - stated) <= tol)  # "4 ÷ 8 × 100 = 50%" is already scaled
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
