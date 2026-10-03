"""Real model executor via LiteLLM: OpenAI-compatible aggregators and Ollama (docs/10 §4).

Keys are read from the environment variable named in models.yaml (`api_key_env`) at call
time and are never logged or stored. Temperature defaults to 0 (spec: deterministic where
possible). The fingerprint here is metadata-based (provider, model, reported model and
system_fingerprint); behavioral canary probes for N5 arrive in P6.
"""

from __future__ import annotations

import random
import re
import threading
import time
from typing import Any

from certcascade.config.schema import ProviderConfig, SubModelConfig
from certcascade.core.errors import ExecutorError, QuotaExhaustedError
from certcascade.core.ids import sha
from certcascade.core.types import ExecResult, ExecTask

DEFAULT_TIMEOUT_S = 120.0
TRANSIENT = ("RateLimitError", "ServiceUnavailableError", "APIConnectionError",
             "InternalServerError", "Timeout", "APIError")
class AdaptiveGate:
    """Concurrency gate whose limit adapts to the provider (AIMD): a throttling response
    halves the limit (down to 1); every `GROW_AFTER` successes add 1 back (up to the
    configured `max_concurrency`). Free-tier keys allow fewer parallel calls as they approach
    their daily limit (measured on motapis 2026-10-03), so we slow down instead of failing."""

    GROW_AFTER = 20

    def __init__(self, max_limit: int) -> None:
        self.max_limit = max_limit
        self.limit = max_limit
        self.active = 0
        self.ok_streak = 0
        self.cond = threading.Condition()

    def try_acquire(self) -> bool:
        with self.cond:
            if self.active < self.limit:
                self.active += 1
                return True
            return False

    def acquire(self) -> None:
        with self.cond:
            while self.active >= self.limit:
                self.cond.wait(timeout=5.0)
            self.active += 1

    def release(self) -> None:
        with self.cond:
            self.active -= 1
            self.cond.notify_all()

    def throttled(self) -> None:
        with self.cond:
            self.limit = max(1, self.limit // 2)
            self.ok_streak = 0

    def succeeded(self) -> None:
        with self.cond:
            self.ok_streak += 1
            if self.ok_streak >= self.GROW_AFTER and self.limit < self.max_limit:
                self.limit += 1
                self.ok_streak = 0
                self.cond.notify_all()


_SEMAPHORES: dict[str, AdaptiveGate] = {}
_SEM_LOCK = threading.Lock()


def provider_semaphore(provider: ProviderConfig, key_env: str | None = None) -> AdaptiveGate:
    """One adaptive gate per provider endpoint + key name, shared by every executor of
    this process (labeling, serving, verifiers)."""
    key = f"{provider.base_url}|{key_env or provider.api_key_env}"
    with _SEM_LOCK:
        if key not in _SEMAPHORES:
            _SEMAPHORES[key] = AdaptiveGate(provider.max_concurrency)
        return _SEMAPHORES[key]


_RR = {"i": 0}


class KeySlot:
    """Acquire a slot on any key of the provider's pool: first a key with a free slot,
    else wait on the next key in round-robin order. Use as a context manager."""

    def __init__(self, provider: ProviderConfig) -> None:
        self.provider = provider
        self.envs = [e for e in [provider.api_key_env, *provider.extra_key_envs] if e] or [None]
        self.env: str | None = None
        self.sem: AdaptiveGate | None = None

    def __enter__(self) -> KeySlot:
        sems = [(e, provider_semaphore(self.provider, e)) for e in self.envs]
        for e, sem in sems:
            if sem.try_acquire():
                self.env, self.sem = e, sem
                return self
        with _SEM_LOCK:
            _RR["i"] = (_RR["i"] + 1) % len(sems)
            e, sem = sems[_RR["i"]]
        sem.acquire()
        self.env, self.sem = e, sem
        return self

    def __exit__(self, *exc) -> None:
        if self.sem is not None:
            self.sem.release()


# Exhaustion vocabulary. Throttling that merely MENTIONS a limit ("Too many requests at
# once while near the free tier daily limit. Wait a few seconds and retry. Nothing is wrong
# with your key.") is NOT exhaustion: see _RETRYABLE (false stop on 2026-10-03, D-068).
_QUOTA = re.compile(
    r"quota|insufficient|balance|credit|billing|exceeded your|daily limit|monthly limit|"
    r"usage limit|limit reached|out of tokens|余额|额度|用量|欠费", re.IGNORECASE)
_RETRYABLE = re.compile(
    r"retry|try again|wait a|too many requests at once|nothing is wrong|slow down|"
    r"temporar", re.IGNORECASE)


def is_quota_error(name: str, msg: str, status: int | None) -> bool:
    """Quota/balance exhaustion (not transient throttling). 402 always; 401/403/429 when the
    message talks about quota, balance, credit or a daily/monthly limit AND does not tell
    us to wait and retry."""
    if status == 402:
        return True
    if _RETRYABLE.search(msg):
        return False
    return bool(_QUOTA.search(msg)) and (status in (None, 401, 403, 429)
                                         or "RateLimit" in name or "Auth" in name
                                         or "Permission" in name)


def is_throttle(name: str, msg: str, status: int | None) -> bool:
    return status == 429 or "RateLimit" in name or bool(_RETRYABLE.search(msg))


def _retry_after(e: Exception) -> float | None:
    resp = getattr(e, "response", None)
    headers = getattr(resp, "headers", None) or {}
    try:
        v = headers.get("retry-after") or headers.get("Retry-After")
        return float(v) if v else None
    except (TypeError, ValueError):
        return None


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

    def _key_for(self, env: str | None) -> str | None:
        if not env:
            return None
        from certcascade.config.secrets import get_key

        return get_key(env) or self._api_key()  # missing extra key -> primary key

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
            num_retries=0,  # retries are ours: backoff + provider concurrency gate
        )
        if self.temperature is not None:
            kwargs["temperature"] = self.temperature
        if self.sm.reasoning_effort is not None:
            kwargs["reasoning_effort"] = self.sm.reasoning_effort
        self._api_key()  # fail early with a clear message if the primary key is missing
        t0 = time.perf_counter()
        attempts = 1 + max(self.provider.retries, self.num_retries)
        key = None
        for attempt in range(attempts):
            try:
                with KeySlot(self.provider) as slot:
                    key = self._key_for(slot.env)
                    if key:
                        kwargs["api_key"] = key
                    resp = litellm.completion(**kwargs)
                    slot.sem.succeeded()
                break
            except Exception as e:  # provider errors -> retry if transient, else upstream
                name = type(e).__name__
                msg = str(e)
                if key:
                    msg = msg.replace(key, "***")
                status = getattr(e, "status_code", None)
                if is_quota_error(name, msg, status):
                    env = slot.env if "slot" in locals() else self.provider.api_key_env
                    raise QuotaExhaustedError(
                        f"{self.id}: key {env} refused for quota/balance ({name} "
                        f"{status}): {msg[:240]}", key_env=env) from None
                if "slot" in locals() and slot.sem is not None and \
                        is_throttle(name, msg, status):
                    slot.sem.throttled()  # fewer parallel calls on this key from now on
                if attempt + 1 < attempts and any(t in name for t in TRANSIENT):
                    wait = _retry_after(e) or self.provider.backoff_s * (2 ** attempt)
                    time.sleep(min(120.0, wait) * (0.75 + 0.5 * random.random()))
                    continue
                raise ExecutorError(f"{self.id}: {name}: {msg[:300]}") from None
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
