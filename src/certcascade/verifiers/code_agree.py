"""Code agreement by differential testing (N1 agreement for code, D-082).

Two independently generated programs are run on the SAME inputs and must return the same
values. Inputs come only from the prompt: the calls in its visible examples, plus mutated
versions of them (numbers +-1, x2, 0, negated; strings emptied/reversed/upper-cased; lists
emptied/reversed/extended) so that wrong code that happens to pass the few visible examples
is still exposed. Benchmark hidden tests are never used. Everything runs in the isolated
runner (D-009). Free: no model calls.

Returns True (same results on every input), False (any difference) or None (not applicable:
no code in one answer, or no usable example call in the prompt).
"""

from __future__ import annotations

import ast
import copy
import re

from certcascade.evalkit.grading import extract_code
from certcascade.executors.sandbox import run_python

_DEF = re.compile(r"^\s*def\s+(\w+)\s*\(", re.MULTILINE)
MAX_CALLS = 24
MARK = "@@CASCADE_DIFF@@"


def _example_calls(question: str) -> list[ast.Call]:
    """Calls to functions the prompt defines, taken from its examples (doctests, arrow
    examples, asserts): `f(1, [2])` -> the Call node."""
    from certcascade.verifiers.code_tests import visible_checks

    names = set(_DEF.findall(question))
    calls: list[ast.Call] = []
    for stmt in visible_checks(question):
        try:
            tree = ast.parse(stmt)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and (not names or node.func.id in names)
                    and all(_literal(a) for a in node.args) and not node.keywords):
                calls.append(node)
    return calls


def _literal(node: ast.AST) -> bool:
    try:
        ast.literal_eval(node)
        return True
    except (ValueError, SyntaxError, TypeError):
        return False


def _variants(value) -> list:
    if isinstance(value, bool):
        return [not value]
    if isinstance(value, int):
        return [value + 1, value - 1, value * 2, 0, -value]
    if isinstance(value, float):
        return [value + 0.5, -value, 0.0]
    if isinstance(value, str):
        return ["", value[::-1], value.upper(), value + value[:1]]
    if isinstance(value, list):
        out = [[], value[::-1]]
        if value:
            out.append(value + value[:1])
        return out
    if isinstance(value, tuple):
        return [value[::-1]]
    return []


def probe_calls(question: str) -> list[str]:
    """Source of the calls both programs are run on (originals first, then mutants)."""
    seen: list[str] = []
    base = _example_calls(question)
    for call in base:
        src = ast.unparse(call)
        if src not in seen:
            seen.append(src)
    for call in base:
        args = [ast.literal_eval(a) for a in call.args]
        for i, a in enumerate(args):
            for v in _variants(a):
                new = copy.deepcopy(call)
                new.args[i] = ast.parse(repr(v), mode="eval").body
                src = ast.unparse(new)
                if src not in seen:
                    seen.append(src)
                if len(seen) >= MAX_CALLS:
                    return seen
    return seen


def _program(question: str, answer: str, calls: list[str]) -> str | None:
    code = extract_code(answer)
    if not code.strip():
        return None
    if _DEF.search(question) and "def " not in code:
        code = question + "\n" + code  # completion-style answer: body only
    elif _DEF.search(question):
        code = question + "\n" + code  # prompt helpers first; answer defs override
    lines = ["import math, json", code, "", "__r = []"]
    for c in calls:
        lines.append("try:\n    __v = " + c + "\n    __r.append(repr(__v))\n"
                     "except Exception as __e:\n    __r.append('EXC:' + type(__e).__name__)")
    lines.append(f"print({MARK!r} + json.dumps(__r))")
    return "\n".join(lines) + "\n"


def _results(program: str, timeout_s: float) -> list[str] | None:
    res = run_python(program, timeout_s=timeout_s)
    if MARK not in res.stdout:
        return None  # crashed before running the probes, or timed out
    import json

    try:
        return json.loads(res.stdout.split(MARK, 1)[1].strip().splitlines()[0])
    except (ValueError, IndexError):
        return None


def code_agree(question: str, a: str, b: str, timeout_s: float = 10.0) -> bool | None:
    calls = probe_calls(question)
    if not calls:
        return None
    pa, pb = _program(question, a, calls), _program(question, b, calls)
    if pa is None or pb is None:
        return None
    ra, rb = _results(pa, timeout_s), _results(pb, timeout_s)
    if ra is None and rb is None:
        return None
    if ra is None or rb is None:
        return False  # one program does not even run: they disagree
    # Both raising the same exception on a mutant is agreement too (invalid input).
    return ra == rb
