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
import math
import re

from certcascade.evalkit.grading import extract_code
from certcascade.executors.sandbox import run_python

_DEF = re.compile(r"^\s*def\s+(\w+)\s*\(", re.MULTILINE)
MAX_CALLS = 48  # D-087 (was 24)
PAIR_MUTANTS = True  # D-087: also mutate two arguments at once
LENIENT_EXC = True  # D-087: ignore a mutant where only one program raises (chosen on train+audit)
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
        return [value + 1, value - 1, value * 2, 0, -value, value * 10 + 7, 1]
    if isinstance(value, float):
        return [value + 0.5, -value, 0.0, value * 3.0]
    if isinstance(value, str):
        out = ["", value[::-1], value.upper(), value + value[:1], value.lower(),
               value + " " + value, value[: max(1, len(value) // 2)]]
        return [v for v in out if v != value]
    if isinstance(value, list):
        out = [[], value[::-1]]
        if value:
            out += [value + value[:1], value + value, value[:1]]
            if all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in value):
                out += [sorted(value), [x + 1 for x in value], [-x for x in value]]
        return [v for v in out if v != value]
    if isinstance(value, tuple):
        return [value[::-1]]
    return []


def _mutants(call: ast.Call) -> list[str]:
    """Single-argument mutants, then (PAIR_MUTANTS) two arguments mutated together."""
    args = [ast.literal_eval(a) for a in call.args]

    def src(repl: dict[int, object]) -> str:
        new = copy.deepcopy(call)
        for i, v in repl.items():
            new.args[i] = ast.parse(repr(v), mode="eval").body
        return ast.unparse(new)

    out = [src({i: v}) for i, a in enumerate(args) for v in _variants(a)]
    if PAIR_MUTANTS:
        for i in range(len(args)):
            for j in range(i + 1, len(args)):
                for vi, vj in zip(_variants(args[i]), _variants(args[j]), strict=False):
                    out.append(src({i: vi, j: vj}))
    return out


def probe_calls(question: str, max_calls: int | None = None) -> list[str]:
    """Source of the calls both programs are run on: the prompt's example calls first,
    then their mutants taken round-robin across examples (so one example cannot use up
    the budget)."""
    cap = MAX_CALLS if max_calls is None else max_calls
    seen: list[str] = []
    base = _example_calls(question)
    for call in base:
        s = ast.unparse(call)
        if s not in seen:
            seen.append(s)
    queues = [_mutants(c) for c in base]
    k = 0
    while len(seen) < cap and any(k < len(q) for q in queues):
        for q in queues:
            if k < len(q) and q[k] not in seen:
                seen.append(q[k])
                if len(seen) >= cap:
                    return seen
        k += 1
    return seen[:cap]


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
    if MARK not in res.stdout:  # crashed or timed out: retry once with more time (D-088),
        res = run_python(program, timeout_s=timeout_s * 2)  # a busy machine is no evidence
    if MARK not in res.stdout:
        return None  # crashed before running the probes, or timed out
    import json

    try:
        return json.loads(res.stdout.split(MARK, 1)[1].strip().splitlines()[0])
    except (ValueError, IndexError):
        return None


def _value(r: str):
    """A probe result back as a Python value when it is a literal, else the raw repr."""
    if r.startswith("EXC:"):
        return r
    try:
        return ast.literal_eval(r)
    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
        return r


def _same(x, y) -> bool:
    """Equal the way a benchmark assert compares (`==`, D-088): dict order, 1 vs 1.0 and
    float rounding noise do not count as disagreement; list vs tuple still does."""
    numbers = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (x, y))
    if numbers and (isinstance(x, float) or isinstance(y, float)):
        return math.isclose(x, y, rel_tol=1e-9, abs_tol=1e-9) or x == y
    if isinstance(x, (list, tuple)) and type(x) is type(y):
        return len(x) == len(y) and all(_same(a, b) for a, b in zip(x, y, strict=True))
    try:
        return bool(x == y)
    except Exception:  # noqa: BLE001 - exotic objects: fall back to equal reprs
        return repr(x) == repr(y)


def same_result(x: str, y: str) -> bool:
    return x == y or _same(_value(x), _value(y))


def io_agree(question: str, a: str, b: str, timeout_s: float = 10.0) -> bool | None:
    """Contest problems (D-120): both programs run on the prompt's example inputs; they
    agree when every output matches token-wise. None when the prompt shows no examples."""
    from certcascade.evalkit import io_harness

    cases = io_harness.examples(question)
    if not cases:
        return None
    _, oa = io_harness.run_cases(extract_code(a), cases, timeout_s, run_python)
    _, ob = io_harness.run_cases(extract_code(b), cases, timeout_s, run_python)
    if oa is None and ob is None:
        return None
    if oa is None or ob is None:
        return False
    return all(io_harness.same_output(x, y) for x, y in zip(oa, ob, strict=True))


def code_agree(question: str, a: str, b: str, timeout_s: float = 10.0,
               lenient: bool | None = None) -> bool | None:
    from certcascade.evalkit.io_harness import EX_IN

    if EX_IN in question:
        return io_agree(question, a, b, timeout_s)
    calls = probe_calls(question)
    if not calls:
        return None
    lenient = LENIENT_EXC if lenient is None else lenient
    n_orig = len({ast.unparse(c) for c in _example_calls(question)})
    pa, pb = _program(question, a, calls), _program(question, b, calls)
    if pa is None or pb is None:
        return None
    ra, rb = _results(pa, timeout_s), _results(pb, timeout_s)
    if ra is None and rb is None:
        return None
    if ra is None or rb is None:
        return False  # one program does not even run: they disagree
    # Both raising the same exception on a mutant is agreement too (invalid input).
    if len(ra) != len(rb):
        return False
    if not lenient:
        return all(same_result(x, y) for x, y in zip(ra, rb, strict=True))
    # Lenient (D-087): the prompt's own examples must match exactly; on a mutant, a
    # difference counts only when both programs returned a value (a mutant may be an
    # invalid input that two correct programs reject in different ways).
    for k, (x, y) in enumerate(zip(ra, rb, strict=True)):
        if same_result(x, y):
            continue
        if k < n_orig or not (x.startswith("EXC:") or y.startswith("EXC:")):
            return False
    return True
