"""Copy API keys (default: the xKiro keys) from the local .env / keyring into the repo's GitHub
Actions secrets (D-122, D-125). Run it yourself; values are never printed, logged or written
anywhere else.

How: the GitHub token comes from Git Credential Manager (`git credential fill`, the same login
git push uses); each value is sealed with the repo's Actions public key (libsodium sealed box,
as GitHub requires) and sent only to api.github.com over HTTPS. Only names and OK/FAIL are shown.
Needs: pip install pynacl
Usage (from the main checkout):
  .venv/Scripts/python scripts/push_github_secrets.py           # set the secrets
  .venv/Scripts/python scripts/push_github_secrets.py --check   # only show what would be set
  .venv/Scripts/python scripts/push_github_secrets.py --names CASCADE_AGGREGATOR_KEY_14  # others
"""

from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))
OWNER_REPO = "VarshithRao101/cascade"
NAMES = ("CASCADE_XKIRO_KEY", "CASCADE_XKIRO_KEY_2")
API = f"https://api.github.com/repos/{OWNER_REPO}"


def github_token() -> str:
    out = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("no GitHub login in Git Credential Manager (run any git push once)")


def call(method: str, url: str, token: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, method=method, data=data,
                                 headers={"Authorization": f"Bearer {token}",
                                          "Accept": "application/vnd.github+json",
                                          "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
    return json.loads(raw) if raw else {}


def is_private(token: str) -> bool:
    # authenticated read of the repo's own flag (the anonymous check hits rate limits: 403)
    return call("GET", API, token).get("private") is True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="show what would be set; send nothing")
    ap.add_argument("--names", nargs="+", default=list(NAMES),
                    help="key names to copy (upper-case env-var names)")
    a = ap.parse_args()
    names = [n for n in a.names if n.isupper() and n.startswith("CASCADE_")]

    from certcascade.config.dotenv import load_dotenv
    from certcascade.config.secrets import get_key

    load_dotenv(REPO_ROOT / ".env")
    found = {n: v for n in names if (v := get_key(n))}
    for n in names:
        print(f"{n}: {'found' if n in found else 'not found (skipped)'}")
    if not found:
        raise SystemExit("none of these keys exist locally; nothing sent")
    token = github_token()
    if not is_private(token):
        raise SystemExit("repo is not private; refusing to send secrets (docs/17)")
    print("repo is private: OK")
    if a.check:
        print("check only: nothing sent")
        return

    from nacl import encoding, public

    pk = call("GET", f"{API}/actions/secrets/public-key", token)
    box = public.SealedBox(public.PublicKey(pk["key"].encode(), encoding.Base64Encoder()))
    for n, v in found.items():
        sealed = base64.b64encode(box.encrypt(v.encode())).decode()
        try:
            call("PUT", f"{API}/actions/secrets/{n}", token,
                 {"encrypted_value": sealed, "key_id": pk["key_id"]})
            print(f"{n}: set on GitHub OK")
        except urllib.error.HTTPError as e:
            print(f"{n}: FAILED (HTTP {e.code})")
    print("Done. The hard-labels workflow starts at its next hourly slot.")


if __name__ == "__main__":
    main()
