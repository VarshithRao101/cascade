"""Executor adapters and factory (docs/07 §2)."""

from __future__ import annotations

from certcascade.config.schema import CascadeConfig
from certcascade.core.errors import ConfigError
from certcascade.core.interfaces import Executor
from certcascade.executors.mock import MockExecutor


def build_executors(cfg: CascadeConfig) -> dict[str, Executor]:
    out: dict[str, Executor] = {}
    for _, sm in cfg.models.all_submodels():
        kind = cfg.models.providers[sm.provider].kind
        if kind == "mock":
            assert sm.mock is not None
            out[sm.id] = MockExecutor(sm.id, sm.model, sm.mock)
        elif kind in ("openai_compatible", "ollama"):
            from certcascade.executors.api_llm import LiteLLMExecutor

            out[sm.id] = LiteLLMExecutor(sm, cfg.models.providers[sm.provider])
        else:
            raise ConfigError(f"unsupported provider kind '{kind}' (submodel {sm.id})")
    return out
