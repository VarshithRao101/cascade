"""Real model executor via LiteLLM: OpenAI-compatible aggregators and Ollama (docs/10 §4).

Keys are read from the environment variable named in models.yaml (`api_key_env`) at call
time and are never logged or stored. Temperature defaults to 0 (spec: deterministic where
possible). The fingerprint here is metadata-based (provider, model, reported model and
system_fingerprint); behavioral canary probes for N5 arrive in P6.
"""

from __future__ import annotations

import time
from typing import Any

from certcascade.config.schema import ProviderConfig, SubModelConfig
from certcascade.core.errors import ExecutorError
from certcascade.core.ids import sha
from certcascade.core.types import ExecResult, ExecTask

DEFAULT_TIMEOUT_S = 120.0


def litellm_model_name(provider: ProviderConfig, model: str) -> str:
    if provider.kind == "openai_compatible":
        return f"openai/{model}"
    if provider.kind == "ollama":
        return f"ollama_chat/{model}"
    raise ExecutorError(f"provider kind '{provider.kind}' is not served by LiteLLMExecutor")


class LiteLLMExecutor:
    def __init__(self, sm: SubModelConfig, provider: ProviderConfig,
                 temperature: float | None = None, timeout_s: float | None = None,
                 num_retries: int = 2) -> None:
        self.id = sm.id
        self.sm = sm
        self.provider = provider
        self.model_name = litellm_model_name(provider, sm.model)
        self.temperature = sm.temperature if temperature is None else temperature
        self.timeout_s = timeout_s if timeout_s is not None else sm.timeout_s
        self.num_retries = num_retries
        self._reported: dict[str, str] = {}

    def _api_key(self) -> str | None:
        if not self.provider.api_key_env:
            return None
        from certcascade.config.secrets import get_key

        key = get_key(self.provider.api_key_env)  # env var, else OS keyring
        if not key:
            raise ExecutorError(
                f"key {self.provider.api_key_env} is not set (env var or keyring; "
                f"needed by submodel {self.id})")
        return key

    def fingerprint(self) -> str:
        rep = "|".join(f"{k}={v}" for k, v in sorted(self._reported.items()))
        return sha(f"{self.provider.kind}|{self.provider.base_url}|{self.sm.model}|{rep}")

    def run(self, task: ExecTask) -> ExecResult:
        import litellm  # lazy: keeps CLI start-up fast

        kwargs: dict[str, Any] = dict(
            model=self.model_name,
            messages=[m.model_dump() for m in task.messages],
            max_tokens=task.max_tokens,
            api_base=self.provider.base_url,
            timeout=self.timeout_s,
            num_retries=self.num_retries,
        )
        if self.temperature is not None:
            kwargs["temperature"] = self.temperature
        if self.sm.reasoning_effort is not None:
            kwargs["reasoning_effort"] = self.sm.reasoning_effort
        key = self._api_key()
        if key:
            kwargs["api_key"] = key
        t0 = time.perf_counter()
        try:
            resp = litellm.completion(**kwargs)
        except Exception as e:  # provider errors -> escalate/fallback upstream
            msg = str(e)
            if key:
                msg = msg.replace(key, "***")
            raise ExecutorError(f"{self.id}: {type(e).__name__}: {msg[:300]}") from None
        latency = (time.perf_counter() - t0) * 1000
        choice = resp.choices[0]
        usage = getattr(resp, "usage", None)
        tokens_in = int(getattr(usage, "prompt_tokens", 0) or 0)
        tokens_out = int(getattr(usage, "completion_tokens", 0) or 0)
        details = getattr(usage, "prompt_tokens_details", None)
        cached = int(getattr(details, "cached_tokens", 0) or 0) if details else 0
        reported_model = str(getattr(resp, "model", "") or "")
        sys_fp = str(getattr(resp, "system_fingerprint", "") or "")
        if reported_model:
            self._reported["model"] = reported_model
        if sys_fp:
            self._reported["sysfp"] = sys_fp
        return ExecResult(
            executor_id=self.id,
            text=choice.message.content or "",
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cached_tokens=cached,
            latency_ms=latency,
            finish_reason=str(choice.finish_reason or "stop"),
            model_fingerprint=self.fingerprint(),
            provenance={"reported_model": reported_model, "system_fingerprint": sys_fp,
                        "provider": self.provider.kind},
        )
