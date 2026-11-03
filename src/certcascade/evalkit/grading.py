"""Automatic correctness labels for benchmark items (docs/11 §3).

numeric    GSM8K: last number in the response (or after '####' / 'answer:') equals gold
math_expr  MATH-500: Math-Verify (HF, Apache-2.0) equivalence of \\boxed{} / final answer
mc         MMLU-Pro: chosen option letter equals gold
code_tests HumanEval+/MBPP+: extracted code + benchmark tests pass in the isolated runner
Every grader returns (correct, extracted_answer) so the extraction is auditable.
"""

from __future__ import annotations

import concurrent.futures as cf
import logging
import multiprocessing
import re
import threading
import time
from concurrent.futures.process import BrokenProcessPool

from certcascade.evalkit.datasets import Item
from certcascade.executors.sandbox import run_python_patient as run_python

_NUM = re.compile(r"-?\$?\d[\d,]*(?:\.\d+)?")
_POOL = cf.ThreadPoolExecutor(max_workers=2)
_POOL_LOCK = threading.Lock()
MATH_TIMEOUT_S = 5.0
MAX_PARSE_CHARS = 6000  # the final answer sits at the end; huge texts can stall SymPy
TIMEOUTS = {"count": 0}  # grading/equivalence calls that hit MATH_TIMEOUT_S (auditable)
# Math-Verify's own timeouts use signals (main thread only), so they are off and we guard
# every call with a wall-clock limit instead; its "Timeout is disabled" warning is expected.
for _name in ("math_verify.parser", "math_verify.grader"):
    logging.getLogger(_name).setLevel(logging.ERROR)


def guarded(work, default):
    """Run `work()` with a MATH_TIMEOUT_S wall-clock limit. A call that times out leaves its
    thread stuck inside SymPy, so the pool is replaced: otherwise two stuck threads would make
    every later math grade time out and be silently graded wrong (found 2026-10-03)."""
    global _POOL
    with _POOL_LOCK:
        pool = _POOL
    fut = pool.submit(work)
    try:
        return fut.result(timeout=MATH_TIMEOUT_S)
    except cf.TimeoutError:
        with _POOL_LOCK:
            TIMEOUTS["count"] += 1
            if _POOL is pool:
                pool.shutdown(wait=False, cancel_futures=False)
                _POOL = cf.ThreadPoolExecutor(max_workers=2)
        return default


# D-129: comparing two MODEL answers (agreement checks) can keep SymPy busy for minutes. A
# thread cannot be stopped, so under `guarded` the stuck threads piled up and starved the whole
# process: the hard_B judge run stalled twice. Such calls run in worker processes instead, and
# a call over the limit kills its pool.
PROC_WORKERS = 4
_PROC: dict[str, cf.ProcessPoolExecutor | None] = {"pool": None}
_PROC_LOCK = threading.Lock()


def _proc_pool() -> cf.ProcessPoolExecutor:
    with _PROC_LOCK:
        if _PROC["pool"] is None:  # spawn, not fork: the parent runs many threads
            _PROC["pool"] = cf.ProcessPoolExecutor(
                max_workers=PROC_WORKERS, mp_context=multiprocessing.get_context("spawn"))
        return _PROC["pool"]


def _drop_pool(pool: cf.ProcessPoolExecutor, kill: bool) -> None:
    with _PROC_LOCK:
        if _PROC["pool"] is not pool:
            return
        _PROC["pool"] = None
    if kill:  # no public way to stop a running worker before Python 3.14
        for p in list((pool._processes or {}).values()):
            p.kill()
    pool.shutdown(wait=False, cancel_futures=True)


def isolated(fn, args: tuple, default):
    """Run the top-level function `fn(*args)` in a worker process, with a MATH_TIMEOUT_S limit
    on its running time (waiting for a free worker does not count). Over the limit the pool is
    killed and `default` returned. A call whose pool was killed by ANOTHER call's timeout is
    resubmitted, so it is never answered by `default` because of someone else."""
    for _ in range(3):
        pool = _proc_pool()
        started = None
        try:
            fut = pool.submit(fn, *args)
            while True:
                try:
                    return fut.result(timeout=0.2)
                except cf.TimeoutError:
                    if fut.running():
                        started = started or time.monotonic()
                        if time.monotonic() - started > MATH_TIMEOUT_S:
                            break
        except (BrokenProcessPool, RuntimeError):  # killed or shut down by another call
            _drop_pool(pool, kill=False)
            continue
        with _PROC_LOCK:
            TIMEOUTS["count"] += 1
        _drop_pool(pool, kill=True)
        return default
    return default


def _to_float(s: str) -> float | None:
    try:
        return float(s.replace(",", "").replace("$", ""))
    except ValueError:
        return None


def extract_numeric(text: str) -> str | None:
    for marker in ("####", "answer is", "answer:", "Answer:"):
        if marker in text:
            m = _NUM.findall(text.split(marker)[-1])
            if m:
                return m[0]
    m = _NUM.findall(text)
    return m[-1] if m else None


def grade_numeric(text: str, gold: str) -> tuple[bool, str | None]:
    got = extract_numeric(text)
    a, b = (_to_float(got) if got else None), _to_float(gold)
    return (a is not None and b is not None and abs(a - b) < 1e-6), got


def parse_answer(text: str):
    """Math-Verify parse of a model answer. Models sometimes reply with bare LaTeX and no
    delimiters (e.g. `\\sqrt{117}`), which parses to nothing; then the last non-empty line
    is retried as inline math. Found on real labels 2026-10-03 (D-065)."""
    from math_verify import parse

    text = text[-MAX_PARSE_CHARS:]
    r = parse(text, parsing_timeout=None)
    if r:
        return r
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    if not lines:
        return r
    last = lines[-1].removeprefix("Answer:").removeprefix("answer:").strip().rstrip(".")
    return parse(f"${last}$", parsing_timeout=None)


def grade_math_expr(text: str, gold: str) -> tuple[bool, str | None]:
    from math_verify import parse, verify

    def work() -> tuple[bool, str | None]:
        g = parse(f"${gold}$", parsing_timeout=None)
        r = parse_answer(text)
        return bool(verify(g, r, timeout_seconds=None)), (str(r[-1]) if r else None)

    return guarded(work, (False, "<grading timeout>"))


_MC = [re.compile(p) for p in (
    r"(?i)answer\s*(?:is|:)?\s*\(?\**([A-J])\b",
    r"^\s*\(?([A-J])[\).:]",
    r"\b([A-J])\b\s*$",
)]


def extract_mc(text: str) -> str | None:
    for pat in _MC:
        m = pat.search(text.strip(), re.MULTILINE) if pat.flags & re.MULTILINE else None
        m = m or pat.search(text.strip())
        if m:
            return m.group(1).upper()
    return None


def grade_mc(text: str, gold: str) -> tuple[bool, str | None]:
    got = extract_mc(text)
    return got == gold.strip().upper(), got


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, re.DOTALL)
    return max(blocks, key=len) if blocks else text


def grade_code(text: str, item: Item, timeout_s: float = 15.0) -> tuple[bool, str | None]:
    code = extract_code(text)
    if item.dataset == "humanevalplus" and item.entry_point and f"def {item.entry_point}" \
            not in code:
        code = item.question + code  # completion-style answer: prepend the signature
    program = f"{code}\n\n{item.tests or ''}\n"
    res = run_python(program, timeout_s=timeout_s)
    status = "pass" if res.ok else ("timeout" if res.timed_out else "fail")
    return res.ok, status


def reference_response(item: Item) -> str:
    """The dataset's own answer, formatted the way a model is asked to answer. Used for
    grader sanity checks and as the mock executor's 'correct' output."""
    if item.grading == "math_expr":
        return "$" + chr(92) + "boxed{" + item.answer + "}$"
    if item.grading == "mc":
        return f"Answer: {item.answer}"
    if item.grading in ("code_tests", "code_io"):
        return "```python\n" + item.answer + "\n```"
    return f"Answer: {item.answer}"


def grade_code_io(text: str, item: Item) -> tuple[bool, str | None]:
    """Contest problems (D-120): the program must print the expected output on every hidden
    case (token-wise), within a budget of 2x the problem's time limit per case."""
    from certcascade.evalkit.io_harness import load_cases, run_cases

    cases = load_cases(item.tests)
    budget = 5.0 + 2.0 * float(item.meta.get("time_limit", 2)) * len(cases)
    ok, outs = run_cases(extract_code(text), cases, budget, run_python)
    return ok, "pass" if ok else ("crash/timeout" if outs is None else "fail")


def grade(item: Item, text: str) -> tuple[bool, str | None]:
    if item.grading == "code_io":
        return grade_code_io(text, item)
    if item.grading == "numeric":
        return grade_numeric(text, item.answer)
    if item.grading == "math_expr":
        return grade_math_expr(text, item.answer)
    if item.grading == "mc":
        return grade_mc(text, item.answer)
    return grade_code(text, item)
