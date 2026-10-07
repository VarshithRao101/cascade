"""Free-form secret drop: the owner pastes keys, endpoints and notes as plain text into
secrets/paste.txt (gitignored). Claude never reads that file directly.

  python scripts/secret_drop.py show
      prints the text with every secret-looking token replaced by [SECRET_<n> len=<k>],
      so endpoints, model names and notes are readable but key values never appear.
  python scripts/secret_drop.py save SECRET_1=CASCADE_KIE_KEY [SECRET_2=NAME ...]
      writes the chosen secrets into .env under those names (replacing old values),
      prints names only, then deletes the paste file.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

PASTE = Path("secrets/paste.txt")
ENV = Path(".env")
# a token of >= 20 key characters that mixes letters and digits, or has a common key prefix
TOKEN = re.compile(r"[A-Za-z0-9_\-\.]{20,}")
PREFIX = re.compile(r"^(sk|pk|key|api|xai|gsk|bearer)[-_]", re.I)
NAME = re.compile(r"^CASCADE_[A-Z0-9_]+$")


def _is_secret(tok: str) -> bool:
    if "/" in tok or tok.count(".") >= 2 and not any(c.isdigit() for c in tok):
        return False  # paths / domains
    letters = any(c.isalpha() for c in tok)
    digits = any(c.isdigit() for c in tok)
    return bool(PREFIX.match(tok)) or (letters and digits)


def _scan(text: str) -> tuple[str, list[str]]:
    secrets: list[str] = []

    def sub(m: re.Match) -> str:
        tok = m.group(0)
        # never mask parts of URLs: a URL is shown as-is unless it embeds a key-like token
        if not _is_secret(tok):
            return tok
        if tok not in secrets:
            secrets.append(tok)
        return f"[SECRET_{secrets.index(tok) + 1} len={len(tok)}]"

    return TOKEN.sub(sub, text), secrets


def main(argv: list[str]) -> int:
    if not PASTE.exists():
        print(f"no file at {PASTE}")
        return 1
    masked, secrets = _scan(PASTE.read_text(encoding="utf-8-sig", errors="replace"))
    if argv[:1] == ["show"]:
        print(masked)
        print(f"--- {len(secrets)} secret-looking token(s) masked")
        return 0
    if argv[:1] == ["save"] and len(argv) > 1:
        chosen: dict[str, str] = {}
        for pair in argv[1:]:
            ref, _, name = pair.partition("=")
            idx = int(ref.removeprefix("SECRET_")) - 1
            if not NAME.match(name) or not 0 <= idx < len(secrets):
                print(f"bad mapping: {pair}")
                return 1
            chosen[name] = secrets[idx]
        lines = ENV.read_text(encoding="utf-8").splitlines() if ENV.exists() else []
        kept = [ln for ln in lines if ln.split("=", 1)[0].strip() not in chosen]
        kept += [f"{k}={v}" for k, v in chosen.items()]
        ENV.write_text("\n".join(kept) + "\n", encoding="utf-8")
        PASTE.unlink()
        print(f"saved to .env: {', '.join(chosen)}; paste file deleted")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
