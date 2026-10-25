"""Real model executor via LiteLLM: OpenAI-compatible aggregators and Ollama (docs/10 §4).

Keys are read from the environment variable named in models.yaml (`api_key_env`) at call
time and are never logged or stored. Temperature defaults to 0 (spec: deterministic where
possible). The fingerprint here is metadata-based (provider, model, reported model and
system_fingerprint); behavioral canary probes for N5 arrive in P6.
"""

from __future__ import annotations

import datetime
import json
import os
import random
import re
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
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
    halves the limit (down to 1); every `GROW_AFTER` successes, and every `RECOVER_S` seconds
    without a throttle, add 1 back (up to the configured `max_concurrency`). Free-tier keys
    allow fewer parallel calls as they approach their daily limit (measured on motapis
    2026-10-03), so we slow down instead of failing. Recovery must not depend on successes
    alone: with 5-minute answers, 20 successes per step left keys at 1 call for hours
    (2026-10-04, D-079)."""

    GROW_AFTER = 4
    RECOVER_S = 60.0

    def __init__(self, max_limit: int) -> None:
        self.max_limit = max_limit
        self.limit = max_limit
        self.active = 0
        self.ok_streak = 0
        self.stuck = 0  # consecutive throttles while already at one parallel call
        self.last_change = time.monotonic()
        self.cond = threading.Condition()

    def _recover(self) -> None:
        """Time-based additive increase (caller holds the lock)."""
        if self.limit < self.max_limit:
            steps = int((time.monotonic() - self.last_change) // self.RECOVER_S)
            if steps > 0:
                self.limit = min(self.max_limit, self.limit + steps)
                self.last_change = time.monotonic()

    def try_acquire(self) -> bool:
        with self.cond:
            self._recover()
            if self.active < self.limit:
                self.active += 1
                return True
            return False

    def acquire(self) -> None:
        with self.cond:
            while self.active >= self.limit:
                self.cond.wait(timeout=5.0)
                self._recover()
            self.active += 1

    def release(self) -> None:
        with self.cond:
            self.active -= 1
            self.cond.notify_all()

    def throttled(self) -> None:
        with self.cond:
            self.stuck = self.stuck + 1 if self.limit == 1 else 0
            self.limit = max(1, self.limit // 2)
            self.ok_streak = 0
            self.last_change = time.monotonic()

    def succeeded(self) -> None:
        with self.cond:
            self.stuck = 0
            self.ok_streak += 1
            if self.ok_streak >= self.GROW_AFTER and self.limit < self.max_limit:
                self.limit += 1
                self.ok_streak = 0
                self.last_change = time.monotonic()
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
KEY_STATE_FILE = Path(os.environ.get("CASCADE_KEY_STATE", "runs/key_state.json"))
STUCK_THROTTLES = 12  # consecutive throttles at one parallel call -> key rests
# How long a call may wait for a resting key. 0 for interactive serving (fail over fast);
# long batch jobs (labels) raise it so they pause instead of stopping (set_key_wait).
MAX_WAIT_FOR_KEY_S = 0.0
# D-100: total time one executor call may take, retries and backoff included (a live request
# once waited 1,334 s on a stalled provider). Batch jobs lift it with set_request_deadline.
REQUEST_DEADLINE_S: float | None = 240.0


def set_request_deadline(seconds: float | None) -> None:
    global REQUEST_DEADLINE_S
    REQUEST_DEADLINE_S = seconds



def set_key_wait(seconds: float) -> None:
    global MAX_WAIT_FOR_KEY_S
    MAX_WAIT_FOR_KEY_S = seconds


def _key_may_return(provider: ProviderConfig) -> bool:
    back = next_key_return(provider)
    return back is not None and back - time.time() <= MAX_WAIT_FOR_KEY_S


def _today() -> str:
    return datetime.date.today().isoformat()


QUOTA_COOLDOWN_S = 1800  # a "limit reached" 429 rests the key, it does not end its day
STUCK_COOLDOWN_S = 900
_RETRY_AFTER = re.compile(r"retry after (\d+(?:\.\d+)?)\s*s", re.I)


def retired_keys() -> dict[str, dict]:
    """Keys out of use right now (names -> reason): retired for today, or resting until
    `until` (epoch s). Values are never stored, only names."""
    try:
        data = json.loads(KEY_STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    now = time.time()
    return {k: v for k, v in data.items()
            if v.get("date") == _today() and (v.get("until") is None or v["until"] > now)}


def next_key_return(provider: ProviderConfig) -> float | None:
    """Epoch time at which the first RESTING key of this provider comes back (None if every
    out-of-use key is retired for the whole day)."""
    names = {provider.api_key_env, *provider.extra_key_envs, *provider.fallback_key_envs}
    times = [v["until"] for k, v in retired_keys().items() if k in names and v.get("until")]
    return min(times) if times else None


def retire_key(env: str | None, reason: str, cooldown_s: float | None = None) -> None:
    """Take a key out of use: for `cooldown_s` seconds, or (None) for the rest of the day."""
    if not env:
        return
    with _SEM_LOCK:
        data = retired_keys()
        data[env] = {"date": _today(), "reason": reason[:300]}
        if cooldown_s:
            data[env]["until"] = time.time() + cooldown_s
        try:
            KEY_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
            KEY_STATE_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except OSError:
            pass
    span = f"resting {cooldown_s / 60:.0f} min" if cooldown_s else "retired for today"
    print(f"[cascade] key {env} {span}: {reason[:160]}", file=sys.stderr, flush=True)


_PRESENT: dict[str, tuple[float, bool]] = {}


def _has_key(env: str) -> bool:
    """Is a value stored for this key name (env or keyring)? Cached for 60 s; the value itself
    is never kept here."""
    now = time.monotonic()
    hit = _PRESENT.get(env)
    if hit and now - hit[0] < 60:
        return hit[1]
    from certcascade.config.secrets import get_key

    ok = bool(get_key(env))
    _PRESENT[env] = (now, ok)
    return ok


def usable_keys(provider: ProviderConfig) -> list[str]:
    """Keys to use right now (D-070): every non-retired, present key of [api_key_env,
    *extra_key_envs] IN PARALLEL; when all of those are retired, the first usable
    fallback key alone. Keys that are not set (e.g. not added to .env yet) are skipped."""
    gone = retired_keys()

    def ok(e: str | None) -> bool:
        return bool(e) and e not in gone and _has_key(e)

    par = [e for e in dict.fromkeys([provider.api_key_env, *provider.extra_key_envs]) if ok(e)]
    if par:
        return par
    return [e for e in provider.fallback_key_envs if ok(e)][:1]


def active_key_env(provider: ProviderConfig) -> str | None:
    """The first usable key (see usable_keys); None if every key is retired or missing."""
    keys = usable_keys(provider)
    return keys[0] if keys else None


class KeySlot:
    """Acquire a slot on any key of the provider's pool: first a key with a free slot,
    else wait on the next key in round-robin order. Use as a context manager."""

    def __init__(self, provider: ProviderConfig) -> None:
        self.provider = provider
        chain = [provider.api_key_env, *provider.extra_key_envs, *provider.fallback_key_envs]
        if any(chain):
            pool = usable_keys(provider)
            while not pool:  # every key resting? wait for the first one to come back
                back = next_key_return(provider)
                if back is None or back - time.time() > MAX_WAIT_FOR_KEY_S:
                    break
                time.sleep(max(1.0, min(60.0, back - time.time() + 1)))
                pool = usable_keys(provider)
            if not pool:
                raise QuotaExhaustedError(
                    f"all keys of provider {provider.base_url} are retired for today "
                    f"({', '.join(e for e in chain if e)}): add a new key", key_env=None)
        else:
            pool = [None]
        self.envs: list[str | None] = list(pool)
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


# An empty account is never transient, whatever status/exception the gateway wraps it in
# (motapis 2026-10-03: "APIError ... Insufficient balance, remaining $0.000000").
_EMPTY_BALANCE = re.compile(r"insufficient balance|remaining \$0(\.0+)?\b|quota used up|"
                            r"wait for the 1st|has been banned|account (is )?(suspended|disabled)",
                            re.IGNORECASE)  # spent quota, empty balance or banned account


def is_quota_error(name: str, msg: str, status: int | None) -> bool:
    """Quota/balance exhaustion (not transient throttling). 402 always; 401/403/429 when the
    message talks about quota, balance, credit or a daily/monthly limit AND does not tell
    us to wait and retry."""
    if status == 402 or _EMPTY_BALANCE.search(msg):
        return True
    if _RETRYABLE.search(msg):
        return False
    return bool(_QUOTA.search(msg)) and (status in (None, 401, 403, 429)
                                         or "RateLimit" in name or "Auth" in name
                                         or "Permission" in name)


_TOO_MANY = re.compile(r"too many requests|rate limit|slow down", re.IGNORECASE)


def is_throttle(name: str, msg: str, status: int | None) -> bool:
    """Only "you are sending too much" halves the parallel-call limit. Server errors that
    say "please retry" (5xx, Cloudflare 524 timeouts) are the provider's own trouble: they
    are retried with backoff but do not shrink the gate (2026-10-04, D-079)."""
    return status == 429 or "RateLimit" in name or bool(_TOO_MANY.search(msg))


def _retry_after(e: Exception) -> float | None:
    resp = getattr(e, "response", None)
    headers = getattr(resp, "headers", None) or {}
    try:
        v = headers.get("retry-after") or headers.get("Retry-After")
        return float(v) if v else None
    except (TypeError, ValueError):
        return None


class ResponsesAPIError(Exception):
    """HTTP error from a responses-style endpoint; carries status_code like LiteLLM errors."""

    def __init__(self, msg: str, status_code: int | None) -> None:
        super().__init__(msg)
        self.status_code = status_code


def responses_completion(**kw: Any) -> Any:
    """D-096: one non-streaming call to a responses-style endpoint (POST {api_base}/responses,
    e.g. kie.ai's grok), returned in the shape of a chat completion so the executor's retry,
    key and usage logic stays the same."""
    import httpx

    body: dict[str, Any] = {"model": kw["model"], "stream": False, "input": kw["messages"]}
    if kw.get("reasoning_effort"):
        body["reasoning"] = {"effort": kw["reasoning_effort"]}
    if kw.get("max_tokens"):
        body["max_output_tokens"] = kw["max_tokens"]
    headers = {"Authorization": f"Bearer {kw.get('api_key') or ''}"}
    try:
        r = httpx.post(kw["api_base"].rstrip("/") + "/responses", json=body, headers=headers,
                       timeout=kw.get("timeout") or 600)
    except httpx.HTTPError as e:  # timeouts, dropped connections, DNS: retried as transient
        raise ResponsesAPIError(f"{type(e).__name__}: {e}", None) from None
    data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    # some gateways answer HTTP 200 with an error code in the body
    code = data.get("code") if isinstance(data.get("code"), int) else None
    if r.status_code >= 400 or (code is not None and code != 200) or "output" not in data:
        status = r.status_code if r.status_code >= 400 else code
        raise ResponsesAPIError(f"HTTP {status}: {str(data or r.text)[:300]}", status)
    text = "".join(c.get("text", "") for o in data["output"] if o.get("type") == "message"
                   for c in o.get("content", []) if c.get("type") == "output_text")
    u = data.get("usage") or {}
    usage = SimpleNamespace(prompt_tokens=u.get("input_tokens", 0),
                            completion_tokens=u.get("output_tokens", 0),
                            prompt_tokens_details=None)
    done = data.get("status", "completed") == "completed"
    choice = SimpleNamespace(message=SimpleNamespace(content=text),
                             finish_reason="stop" if done else "length")
    return SimpleNamespace(choices=[choice], usage=usage, model=data.get("model", kw["model"]),
                           system_fingerprint="")


def litellm_model_name(provider: ProviderConfig, model: str) -> str:
    if provider.kind == "openai_responses":
        return model  # called directly (responses_completion), not through LiteLLM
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

        return get_key(env) or self._api_key()  # (pool only holds keys that are present)

    def fingerprint(self) -> str:
        # The reported model NAME is a stable identity; `system_fingerprint` is not: measured
        # 2026-10-03, one model name came back with 38 different values (some backends also
        # billed ~2,000 hidden input tokens). Folding it in would revoke N5 cells on every
        # request; it stays in each result's provenance (audit trail) and behavioral probes
        # catch real behavior changes (D-075).
        rep = "|".join(f"{k}={v}" for k, v in sorted(self._reported.items()) if k != "sysfp")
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
        if not (self.provider.extra_key_envs or self.provider.fallback_key_envs):
            self._api_key()  # fail early with a clear message if the only key is missing
        t0 = time.perf_counter()
        attempts = (1 + max(self.provider.retries, self.num_retries)
                    + 2 * (1 + len(self.provider.fallback_key_envs)
                           + len(self.provider.extra_key_envs)))
        key = None
        for attempt in range(attempts):
            try:
                with KeySlot(self.provider) as slot:
                    key = self._key_for(slot.env)
                    if key:
                        kwargs["api_key"] = key
                    resp = (responses_completion(**kwargs)
                            if self.provider.kind == "openai_responses"
                            else litellm.completion(**kwargs))
                    slot.sem.succeeded()
                break
            except QuotaExhaustedError:
                raise  # every key is retired: nothing left to try
            except Exception as e:  # provider errors -> retry if transient, else upstream
                name = type(e).__name__
                msg = str(e)
                if key:
                    msg = msg.replace(key, "***")
                status = getattr(e, "status_code", None)
                env = slot.env if "slot" in locals() else self.provider.api_key_env
                if is_quota_error(name, msg, status):
                    # an empty balance ends the key's day; a rate-style "limit reached" only
                    # rests it (measured 2026-10-03: keys refused with "daily limit reached"
                    # answered normally again minutes later)
                    rest = None if (status == 402 or _EMPTY_BALANCE.search(msg)) \
                        else QUOTA_COOLDOWN_S
                    retire_key(env, f"quota/balance ({name} {status}): {msg[:200]}", rest)
                    if active_key_env(self.provider) is not None or \
                            _key_may_return(self.provider):
                        continue  # next key (or wait for a resting one), no backoff needed
                    raise QuotaExhaustedError(
                        f"{self.id}: key {env} refused for quota/balance and no fallback key "
                        f"is left ({name} {status}): {msg[:200]}", key_env=env) from None
                if "slot" in locals() and slot.sem is not None and \
                        is_throttle(name, msg, status):
                    slot.sem.throttled()  # fewer parallel calls on this key from now on
                    if slot.sem.stuck >= STUCK_THROTTLES:
                        # a provider retry hint ("Retry after 14s", per-minute IP limits)
                        # rests the key ~1 min, not 15 (measured xKiro 2026-10-19)
                        hint = _RETRY_AFTER.search(msg)
                        rest = (min(STUCK_COOLDOWN_S, max(60.0, 2 * float(hint.group(1))))
                                if hint else STUCK_COOLDOWN_S)
                        retire_key(env, f"kept refusing at 1 parallel call: {msg[:160]}", rest)
                        if active_key_env(self.provider) is not None or \
                                _key_may_return(self.provider):
                            continue
                        raise QuotaExhaustedError(
                            f"{self.id}: key {env} stopped accepting requests and no "
                            f"fallback key is left: {msg[:200]}", key_env=env) from None
                if attempt + 1 < attempts and any(t in name for t in TRANSIENT):
                    wait = _retry_after(e) or self.provider.backoff_s * (2 ** attempt)
                    wait = min(120.0, wait) * (0.75 + 0.5 * random.random())
                    spent = time.perf_counter() - t0
                    if REQUEST_DEADLINE_S is not None and spent + wait > REQUEST_DEADLINE_S:
                        raise ExecutorError(f"{self.id}: deadline {REQUEST_DEADLINE_S:.0f}s "
                                            f"reached after {attempt + 1} attempt(s): "
                                            f"{name}: {msg[:200]}") from None
                    time.sleep(wait)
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
