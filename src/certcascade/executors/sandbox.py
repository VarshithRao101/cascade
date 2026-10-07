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
GUARD = True  # D-098 ablation flag: audit-hook guard in front of every sandboxed program
PRELOAD = ("numpy",)  # imported before the guard when the program mentions them (EvalPlus)

# D-098 (hardcore test 2026-10-07): live setup D runs model-written code (code agreement,
# visible tests). Without this guard a program could read .env by absolute path and open
# network connections on Windows. An audit hook is installed BEFORE the program runs; Python
# offers no way to remove it. It blocks network, process creation, ctypes / winreg / _winapi,
# file writes outside the sandbox dir and file reads outside the sandbox dir and the Python
# installation. Defence in depth, not an OS sandbox (docs/22).
_GUARD = r'''
def _cascade_guard(preload):
    import os as _o
    import sys as _s
    for m in preload:  # trusted modules the hidden tests need (numpy loads ctypes itself);
        try:           # imported BEFORE the hook, ctypes CALLS stay blocked afterwards
            __import__(m)
        except ImportError:
            pass
    tmp = _o.path.realpath(_o.getcwd())
    roots = [tmp] + sorted({_o.path.realpath(p) for p in
                            (_s.prefix, _s.base_prefix, _s.exec_prefix, _s.base_exec_prefix)})
    def inside(p, rs):
        for r in rs:
            try:
                if _o.path.commonpath([p, r]) == r:
                    return True
            except ValueError:
                pass
        return False
    banned_mods = {"ctypes", "_ctypes", "winreg", "_winapi", "multiprocessing", "_socket",
                   "socket", "ssl", "_ssl", "subprocess", "_posixsubprocess", "pty"}
    prefixes = ("socket.", "subprocess.", "winreg.", "ctypes.", "_winapi.", "os.exec",
                "os.spawn", "os.posix_spawn", "webbrowser.", "urllib.Request", "http.client.")
    events = {"os.system", "os.startfile", "os.kill", "os.fork", "os.forkpty", "pty.spawn",
              "shutil.rmtree", "os.remove", "os.rmdir", "os.rename", "os.chmod", "os.link",
              "os.symlink", "os.truncate", "sys.remote_exec"}
    def hook(ev, args):
        if ev in events or ev.startswith(prefixes):
            raise PermissionError("sandbox: " + ev + " is blocked")
        if ev == "import" and args and str(args[0]).split(".")[0] in banned_mods:
            raise PermissionError("sandbox: import of " + str(args[0]) + " is blocked")
        if ev == "open" and args and isinstance(args[0], (str, bytes)):
            p = _o.path.realpath(_o.fsdecode(args[0]))
            mode = args[1] if len(args) > 1 and isinstance(args[1], str) else ""
            flags = args[2] if len(args) > 2 and isinstance(args[2], int) else 0
            write = any(c in mode for c in "wax+") or bool(
                flags & (_o.O_WRONLY | _o.O_RDWR | _o.O_APPEND | _o.O_CREAT | _o.O_TRUNC))
            if not inside(p, [tmp] if write else roots):
                raise PermissionError("sandbox: access to " + p + " is blocked")
    _s.addaudithook(hook)
_cascade_guard(%r)
del _cascade_guard
'''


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
        preload = tuple(m for m in PRELOAD if m in code)
        script.write_text((_GUARD % (preload,) if GUARD else "") + code, encoding="utf-8")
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
