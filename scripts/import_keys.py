"""Import API keys from a dropped text file into the gitignored .env, then delete the file.

Lines must look like `CASCADE_AGGREGATOR_KEY_<n>=<value>`. Values are never printed or
logged: the script reports key NAMES only. Existing names in .env are replaced.
Usage: python scripts/import_keys.py <path-to-file>
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

NAME = re.compile(r"^\s*(CASCADE_AGGREGATOR_KEY_\d{1,3})\s*[=:]\s*(\S+)\s*$")


def main(src: str, env_path: str = ".env") -> int:
    f = Path(src)
    if not f.exists():
        print(f"no file at {src}")
        return 1
    new: dict[str, str] = {}
    bad = 0
    for line in f.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        if not line.strip():
            continue
        m = NAME.match(line)
        if m and len(m.group(2)) >= 16:
            new[m.group(1)] = m.group(2).strip().strip("'\"")
        else:
            bad += 1
    env = Path(env_path)
    lines = env.read_text(encoding="utf-8").splitlines() if env.exists() else []
    kept = [ln for ln in lines if ln.split("=", 1)[0].strip() not in new]
    by_number = sorted(new.items(), key=lambda kv: int(kv[0].rsplit("_", 1)[1]))
    kept += [f"{k}={v}" for k, v in by_number]
    env.write_text("\n".join(kept) + "\n", encoding="utf-8")
    f.unlink()  # the dropped file must not keep the keys around
    print(f"imported {len(new)} key(s): {', '.join(sorted(new)) or '-'}; "
          f"unreadable lines: {bad}; source file deleted")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
