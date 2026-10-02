"""Minimal loader for a gitignored `.env` file (docs/22 §1).

Reads KEY=VALUE lines and sets them in os.environ only if not already set (real
environment variables win). Values are never logged or returned to callers.
`.env.example` is NOT read: it is tracked by git and must only hold variable names.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")


def load_dotenv(path: str | Path = ".env") -> list[str]:
    """Load variables from `path`. Returns the NAMES that were newly set (no values)."""
    p = Path(path)
    if not p.is_file():
        return []
    loaded: list[str] = []
    for raw in p.read_text(encoding="utf-8").splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        m = _LINE.match(raw)
        if not m:
            continue
        name, value = m.group(1), m.group(2)
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if value and name not in os.environ:
            os.environ[name] = value
            loaded.append(name)
    return loaded
