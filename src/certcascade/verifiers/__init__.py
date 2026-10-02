"""Verifier adapters and factory."""

from __future__ import annotations

from certcascade.config.schema import CascadeConfig
from certcascade.core.errors import ConfigError
from certcascade.core.interfaces import Verifier
from certcascade.verifiers.mock import MockVerifier


def build_verifiers(cfg: CascadeConfig) -> dict[str, Verifier]:
    out: dict[str, Verifier] = {}
    for v in cfg.verifiers.verifiers:
        if v.kind == "mock":
            out[v.id] = MockVerifier(v.id, v.false_accept, v.false_reject)
        else:
            raise ConfigError(f"verifier kind '{v.kind}' arrives in P4 ({v.id})")
    return out
