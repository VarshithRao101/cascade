"""Standard-input/standard-output programs (contest problems, D-120).

A contest answer is a script that reads stdin and prints to stdout. To run it on many cases
inside ONE sandboxed process (the isolated runner, D-009), the harness executes the solution
source with `exec` once per case, with stdin and stdout replaced by in-memory streams, and
prints the outputs as JSON after a marker. Comparison is token-wise (whitespace-insensitive),
the usual rule of contest judges for non-special-judge problems.

Visible examples are written into the question between EX_IN / EX_OUT markers by the dataset
normalizer, so verifiers can use them without ever seeing the hidden tests.
"""

from __future__ import annotations

import json
import re

MARK = "__CASCADE_IO__"
EX_IN, EX_OUT, EX_END = "-----Example Input-----", "-----Example Output-----", "-----End-----"
_EX = re.compile(re.escape(EX_IN) + r"\n(.*?)\n" + re.escape(EX_OUT) + r"\n(.*?)\n"
                 + re.escape(EX_END), re.DOTALL)

_HARNESS = r'''
import builtins, io, json, sys
def __open(f, *a, **k):  # `open(0)` is the usual fast-stdin idiom in contest Python
    if f == 0:
        return sys.stdin.buffer if "b" in (a[0] if a else k.get("mode", "")) else sys.stdin
    return builtins.open(f, *a, **k)
__SRC = %s
__CASES = %s
__outs = []
for __inp in __CASES:
    __ob = io.BytesIO()
    sys.stdin = io.TextIOWrapper(io.BytesIO(__inp.encode()), encoding="utf-8")
    sys.stdout = io.TextIOWrapper(__ob, encoding="utf-8", write_through=True, newline="\n")
    __err = ""
    try:
        exec(compile(__SRC, "solution", "exec"), {"__name__": "__main__", "open": __open})
    except SystemExit:
        pass
    except BaseException as __e:  # noqa: BLE001 - a crash is a wrong answer, not a harness error
        __err = "EXC:" + type(__e).__name__
    try:
        sys.stdout.flush()
    except Exception:
        pass
    __val = __ob.getvalue().decode("utf-8", "replace")  # read before the wrapper is dropped
    sys.stdin, sys.stdout = sys.__stdin__, sys.__stdout__
    __outs.append(__err or __val)
print(%r + json.dumps(__outs))
'''


def examples(question: str) -> list[tuple[str, str]]:
    """Visible (input, output) pairs written into the question by the normalizer."""
    return [(a + "\n", b + "\n") for a, b in _EX.findall(question)]


def format_examples(cases: list[tuple[str, str]]) -> str:
    return "\n".join(f"{EX_IN}\n{i.rstrip(chr(10))}\n{EX_OUT}\n{o.rstrip(chr(10))}\n{EX_END}"
                     for i, o in cases)


def program(code: str, inputs: list[str]) -> str:
    return _HARNESS % (repr(code), repr(list(inputs)), MARK)


def parse_outputs(stdout: str, n: int) -> list[str] | None:
    if MARK not in stdout:
        return None
    try:
        outs = json.loads(stdout.split(MARK, 1)[1].strip().splitlines()[0])
    except (ValueError, IndexError):
        return None
    return outs if isinstance(outs, list) and len(outs) == n else None


def same_output(got: str, want: str) -> bool:
    if got.startswith("EXC:"):
        return False
    a, b = got.split(), want.split()
    if a == b:
        return True
    if len(a) != len(b):
        return False
    for x, y in zip(a, b, strict=True):  # floats: contest checkers usually allow 1e-6
        if x == y or (x.lower() == y.lower() and y.lower() in ("yes", "no")):
            continue  # Codeforces judges accept YES/NO in any case
        try:
            fx, fy = float(x), float(y)
        except ValueError:
            return False
        if abs(fx - fy) > 1e-6 * max(1.0, abs(fy)):
            return False
    return True


def run_cases(code: str, cases: list[tuple[str, str]], timeout_s: float,
              run) -> tuple[bool, list[str] | None]:
    """(all cases pass, raw outputs or None if the program did not finish). `run` is the
    sandbox runner (injected so tests can use the plain one)."""
    res = run(program(code, [i for i, _ in cases]), timeout_s=timeout_s)
    outs = parse_outputs(res.stdout, len(cases))
    if outs is None:
        return False, None
    return all(same_output(g, w) for g, (_, w) in zip(outs, cases, strict=True)), outs


def load_cases(tests: str | None) -> list[tuple[str, str]]:
    return [(c[0], c[1]) for c in json.loads(tests or "[]")]
