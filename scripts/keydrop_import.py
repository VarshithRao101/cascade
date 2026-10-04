"""Import API keys sent through the Key Drop page (encrypted on the phone).

The page encrypts every pasted key with RSA-OAEP (SHA-256) under the public key whose
private half lives only on this laptop (runs/keydrop/private.pem, gitignored). This script
decrypts a JSON dump of the page's waiting drops, gives each key the next free
CASCADE_AGGREGATOR_KEY_<n> name in the gitignored .env, and prints NAMES only — values are
never printed or logged.
Usage: python scripts/keydrop_import.py <drops.json>
  drops.json: [{"id": "...", "ct": ["<base64>", ...]}, ...]
Prints one JSON line: {"<drop id>": ["CASCADE_AGGREGATOR_KEY_11", ...], ...}
"""

from __future__ import annotations

import base64
import json
import re
import sys
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

PRIVATE = Path("runs/keydrop/private.pem")
NAME = re.compile(r"^CASCADE_AGGREGATOR_KEY_(\d+)=")


def main(src: str, env_path: str = ".env") -> int:
    key = serialization.load_pem_private_key(PRIVATE.read_bytes(), password=None)
    oaep = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(),
                        label=None)
    env = Path(env_path)
    lines = env.read_text(encoding="utf-8").splitlines() if env.exists() else []
    have_values = set()
    used = [int(m.group(1)) for ln in lines if (m := NAME.match(ln))]
    for ln in lines:
        if "=" in ln:
            have_values.add(ln.split("=", 1)[1].strip())
    nxt = max(used + [10]) + 1
    out: dict[str, list[str]] = {}
    for drop in json.loads(Path(src).read_text(encoding="utf-8")):
        names = []
        for ct in drop.get("ct", []):
            try:
                value = key.decrypt(base64.b64decode(ct), oaep).decode("utf-8").strip()
            except Exception:  # noqa: BLE001 - wrong key / corrupted: report, never print
                names.append("UNREADABLE")
                continue
            if len(value) < 16 or any(c.isspace() for c in value):
                names.append("REJECTED (not a key)")
                continue
            if value in have_values:
                names.append("DUPLICATE (already in .env)")
                continue
            name = f"CASCADE_AGGREGATOR_KEY_{nxt}"
            nxt += 1
            lines.append(f"{name}={value}")
            have_values.add(value)
            names.append(name)
        out[drop["id"]] = names
    env.write_text("\n".join(lines) + "\n", encoding="utf-8")
    Path(src).unlink()  # the dump holds ciphertext only, but leave nothing behind
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
