"""Executor adapters and factory (docs/07 §2)."""

from __future__ import annotations

from certcascade.config.schema import CascadeConfig, ProviderConfig, SubModelConfig
from certcascade.core.errors import ConfigError
from certcascade.core.interfaces import Executor
from certcascade.executors.mock import MockExecutor


def build_executor(sm: SubModelConfig, provider: ProviderConfig) -> Executor:
    if provider.kind == "mock":
        from certcascade.config.schema import MockParams

        return MockExecutor(sm.id, sm.model, sm.mock or MockParams())
    if provider.kind in ("openai_compatible", "openai_responses", "ollama"):
        from certcascade.executors.api_llm import LiteLLMExecutor

        return LiteLLMExecutor(sm, provider)
    raise ConfigError(f"unsupported provider kind '{provider.kind}' (submodel {sm.id})")


def build_executors(cfg: CascadeConfig) -> dict[str, Executor]:
    return {sm.id: build_executor(sm, cfg.models.providers[sm.provider])
            for _, sm in cfg.models.all_submodels()}
