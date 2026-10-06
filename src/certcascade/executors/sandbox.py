"""Isolated runner for model-written code (D-009, docs/22 §3).

What it does: separate process, `python -I` (isolated mode: ignores PYTHON* env vars and
user site), argument list (no shell), fresh temp working dir deleted afterwards, an
environment stripped to the minimum (no API keys can leak), hard wall-clock timeout with
kill, and on POSIX CPU/memory rlimits.
What it does NOT do (honest limitation, docs/22): block network access on native Windows,
or cap memory on Windows. Use only for curated benchmark tasks until Q17 is decided.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

_KEEP_ENV = ("SYSTEMROOT", "SystemRoot", "WINDIR", "TEMP", "TMP", "PATHEXT", "COMSPEC")
_MAX_OUT = 4000


@dataclass
class RunResult:
    ok: bool
    returncode: int | None
    timed_out: bool
    stdout: str
    stderr: str


def _clean_env(tmp: str) -> dict[str, str]:
    env = {k: os.environ[k] for k in _KEEP_ENV if k in os.environ}
    env.update(TEMP=tmp, TMP=tmp, HOME=tmp, PYTHONDONTWRITEBYTECODE="1", PYTHONHASHSEED="0")
    return env


def _posix_limits(cpu_s: int, mem_mb: int):  # pragma: no cover - POSIX only
    def apply() -> None:
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (cpu_s, cpu_s))
        resource.setrlimit(resource.RLIMIT_AS, (mem_mb * 2**20, mem_mb * 2**20))

    return apply


def run_python(code: str, timeout_s: float = 10.0, python: str | None = None,
               mem_mb: int = 1024) -> RunResult:
    with tempfile.TemporaryDirectory(prefix="cascade_sbx_") as tmp:
        script = Path(tmp) / "main.py"
        script.write_text(code, encoding="utf-8")
        kwargs: dict = dict(cwd=tmp, env=_clean_env(tmp), capture_output=True, text=True,
                            encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
        if os.name == "posix":
            kwargs["preexec_fn"] = _posix_limits(int(timeout_s) + 1, mem_mb)
        else:
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        try:
            p = subprocess.run([python or sys.executable, "-I", str(script)],
                               timeout=timeout_s, **kwargs)
        except subprocess.TimeoutExpired as e:
            out = e.stdout if isinstance(e.stdout, str) else ""
            return RunResult(False, None, True, (out or "")[:_MAX_OUT], "timeout")
        return RunResult(p.returncode == 0, p.returncode, False, p.stdout[:_MAX_OUT],
                         p.stderr[-_MAX_OUT:])


def run_python_patient(code: str, timeout_s: float = 10.0, **kw) -> RunResult:
    """run_python, but a timeout is retried once with twice the time (D-088): on a busy
    machine a correct program can miss the limit, and a timeout must not read as wrong."""
    res = run_python(code, timeout_s=timeout_s, **kw)
    return run_python(code, timeout_s=timeout_s * 2, **kw) if res.timed_out else res
