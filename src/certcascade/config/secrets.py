"""API keys (docs/22 §1): environment first, then the OS keyring (Windows Credential
Manager / macOS Keychain / Secret Service), then nothing. Writing goes to the keyring when it
is available, else to the gitignored `.env` (never `.env.example`). Values are never logged,
printed or returned by any API; callers only learn WHERE a key is stored.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

SERVICE = "certcascade"
_NAME = re.compile(r"^[A-Z][A-Z0-9_]{2,63}$")


def _keyring():
    try:
        import keyring
        from keyring.backends.fail import Keyring as FailKeyring

        kr = keyring.get_keyring()
        return None if isinstance(kr, FailKeyring) else keyring
    except Exception:  # noqa: BLE001 - no usable backend
        return None


def get_key(name: str) -> str | None:
    if os.environ.get(name):
        return os.environ[name]
    kr = _keyring()
    if kr is not None:
        try:
            return kr.get_password(SERVICE, name)
        except Exception:  # noqa: BLE001
            return None
    return None


def key_source(name: str) -> str:
    if os.environ.get(name):
        return "env"
    kr = _keyring()
    try:
        if kr is not None and kr.get_password(SERVICE, name):
            return "keyring"
    except Exception:  # noqa: BLE001
        pass
    return "missing"


def set_key(name: str, value: str, env_file: str | Path = ".env") -> str:
    """Store a key; returns 'keyring' or 'env-file'. Also sets it for this process."""
    if not _NAME.match(name):
        raise ValueError("key names are upper-case env-var names, e.g. CASCADE_AGGREGATOR_KEY")
    if not value or any(c in value for c in "\r\n"):
        raise ValueError("empty or multi-line key value")
    kr = _keyring()
    where = "env-file"
    if kr is not None:
        kr.set_password(SERVICE, name, value)
        where = "keyring"
    else:
        p = Path(env_file)
        if p.name != ".env":
            raise ValueError("keys may only be written to a file named .env (gitignored)")
        lines = p.read_text(encoding="utf-8").splitlines() if p.exists() else []
        lines = [ln for ln in lines if not ln.split("=", 1)[0].strip() == name]
        lines.append(f"{name}={value}")
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.environ[name] = value
    return where


def delete_key(name: str) -> None:
    kr = _keyring()
    if kr is not None:
        try:
            kr.delete_password(SERVICE, name)
        except Exception:  # noqa: BLE001 - not stored there
            pass
    os.environ.pop(name, None)
