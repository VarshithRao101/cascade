"""Import API keys from a dropped text file into the gitignored .env.

Lines must look like `CASCADE_<NAME>_KEY[_<n>]=<value>` (e.g. CASCADE_AGGREGATOR_KEY_14,
CASCADE_XAI_KEY). Values are never printed or logged: the script reports key NAMES and
reasons only. Existing names in .env are replaced.
Empty placeholder lines (`NAME=`) are kept in the file for later keys. Imported lines are
removed from the file; the file is deleted only when nothing but placeholders is left, and is
never touched when a line could not be read (so a pasted key is never lost).
Usage: python scripts/import_keys.py <path-to-file>
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

NAME = re.compile(r"^\s*(CASCADE_[A-Z0-9]+(?:_[A-Z0-9]+)*_KEY(?:_\d{1,3})?)\s*[=:]\s*(.*?)\s*$")


def _why(value: str) -> str:
    if any(ch.isspace() for ch in value):
        return "value contains spaces"
    if len(value) < 16:
        return "value shorter than 16 characters"
    return "unrecognised"


def main(src: str, env_path: str = ".env") -> int:
    f = Path(src)
    if not f.exists():
        print(f"no file at {src}")
        return 1
    new: dict[str, str] = {}
    placeholders: list[str] = []
    problems: list[str] = []
    for i, line in enumerate(f.read_text(encoding="utf-8-sig", errors="replace").splitlines(), 1):
        if not line.strip():
            continue
        m = NAME.match(line)
        if not m:
            problems.append(f"line {i}: does not start with CASCADE_<NAME>_KEY=")
            continue
        value = m.group(2).strip().strip("'\"")
        if not value:
            placeholders.append(m.group(1))
        elif len(value) >= 16 and not any(ch.isspace() for ch in value):
            new[m.group(1)] = value
        else:
            problems.append(f"line {i} ({m.group(1)}): {_why(value)}")
    if problems:
        print("NOT imported (file left unchanged):")
        print("\n".join("  " + p for p in problems))
        return 1
    if new:
        env = Path(env_path)
        lines = env.read_text(encoding="utf-8").splitlines() if env.exists() else []
        kept = [ln for ln in lines if ln.split("=", 1)[0].strip() not in new]
        by_number = sorted(new.items(), key=lambda kv: (len(kv[0]), kv[0]))
        kept += [f"{k}={v}" for k, v in by_number]
        env.write_text("\n".join(kept) + "\n", encoding="utf-8")
    if placeholders:  # keep only the empty placeholders: no key value stays in the drop file
        f.write_text("".join(f"{p}=\n" for p in placeholders), encoding="utf-8")
    else:
        f.unlink()
    print(f"imported {len(new)} key(s): {', '.join(sorted(new)) or '-'}; "
          f"placeholders left: {', '.join(placeholders) or 'none (file deleted)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
