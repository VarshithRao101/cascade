"""Real-provider hardening (2026-10-03): retries with backoff on 429/5xx, per-key
concurrency gates, a pool of keys, and no retry on permanent errors."""

import threading
import time
from types import SimpleNamespace

import pytest

from certcascade.config.schema import ProviderConfig, SubModelConfig
from certcascade.core.errors import ExecutorError
from certcascade.core.types import ExecTask, Message
from certcascade.executors import api_llm
from certcascade.executors.api_llm import LiteLLMExecutor


class RateLimitError(Exception):
    pass


class BadRequestError(Exception):
    pass


def _resp(text="ok"):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text),
                                                    finish_reason="stop")],
                           usage=SimpleNamespace(prompt_tokens=3, completion_tokens=1),
                           model="m", system_fingerprint="")


def _ex(monkeypatch, fn, **prov):
    import litellm

    monkeypatch.setattr(litellm, "completion", fn)
    import tempfile

    monkeypatch.setattr(api_llm, "KEY_STATE_FILE",
                        __import__("pathlib").Path(tempfile.mkdtemp()) / "key_state.json")
    monkeypatch.setenv("K1", "key-one-xxxxxxxx")
    monkeypatch.setenv("K2", "key-two-xxxxxxxx")
    api_llm._SEMAPHORES.clear()
    p = ProviderConfig(kind="openai_compatible", base_url="http://x/v1", api_key_env="K1",
                       backoff_s=0.0, **prov)
    return LiteLLMExecutor(SubModelConfig(id="m1", provider="p", model="m"), p)


def _task():
    return ExecTask(query_id="q", messages=[Message(role="user", content="hi")])


def test_retries_transient_then_succeeds(monkeypatch):
    calls = []

    def fn(**kw):
        calls.append(kw["api_key"])
        if len(calls) < 3:
            raise RateLimitError("Too many requests at once")
        return _resp("fine")

    r = _ex(monkeypatch, fn, retries=5).run(_task())
    assert r.text == "fine" and len(calls) == 3


def test_permanent_error_is_not_retried_and_key_is_redacted(monkeypatch):
    calls = []

    def fn(**kw):
        calls.append(1)
        raise BadRequestError(f"bad request for key {kw['api_key']}")

    with pytest.raises(ExecutorError) as e:
        _ex(monkeypatch, fn, retries=5).run(_task())
    assert len(calls) == 1 and "key-one" not in str(e.value) and "***" in str(e.value)


def test_gives_up_after_retries(monkeypatch):
    def fn(**kw):
        raise RateLimitError("still busy")

    with pytest.raises(ExecutorError):
        _ex(monkeypatch, fn, retries=2).run(_task())


def test_concurrency_cap_and_key_pool(monkeypatch):
    lock = threading.Lock()
    active = {"K1": 0, "K2": 0}
    peak = {"K1": 0, "K2": 0}
    by_key = {"key-one-xxxxxxxx": "K1", "key-two-xxxxxxxx": "K2"}

    def fn(**kw):
        k = by_key[kw["api_key"]]
        with lock:
            active[k] += 1
            peak[k] = max(peak[k], active[k])
        time.sleep(0.05)
        with lock:
            active[k] -= 1
        return _resp()

    ex = _ex(monkeypatch, fn, max_concurrency=2, extra_key_envs=["K2"])
    threads = [threading.Thread(target=ex.run, args=(_task(),)) for _ in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert peak["K1"] <= 2 and peak["K2"] <= 2  # cap per key
    assert peak["K1"] >= 1 and peak["K2"] >= 1  # both keys used


@pytest.mark.parametrize("msg,quota", [
    ("You exceeded your current quota, please check your plan", True),
    ("insufficient balance for this request", True),
    ("daily limit reached for this key", True),
    ("Too many requests at once, slow down", False),
    # exact motapis text (2026-10-03): throttling near the daily limit, NOT exhaustion
    ("Too many requests at once while near the free tier daily limit. Wait a few seconds "
     "and retry. Nothing is wrong with your key.", False),
])
def test_quota_errors_are_not_retried(monkeypatch, msg, quota):
    from certcascade.core.errors import QuotaExhaustedError

    calls = []

    def fn(**kw):
        calls.append(1)
        if len(calls) < 3 or quota:
            e = RateLimitError(msg)
            e.status_code = 429
            raise e
        return _resp("fine")

    ex = _ex(monkeypatch, fn, retries=5)
    if quota:
        with pytest.raises(QuotaExhaustedError) as e:
            ex.run(_task())
        assert len(calls) == 1 and e.value.key_env == "K1"
    else:
        assert ex.run(_task()).text == "fine" and len(calls) == 3


def test_label_job_stops_on_quota(tmp_path):
    from certcascade.config.loader import templates_dir
    from certcascade.core.errors import QuotaExhaustedError
    from certcascade.evalkit.datasets import Item
    from certcascade.evalkit.labels import collect_labels
    from certcascade.runtime import build_runtime

    rt = build_runtime(templates_dir(), db_path=str(tmp_path / "q.db"),
                       runs_dir=str(tmp_path / "runs"))
    try:
        class Broke:
            id = "mock-small"

            def run(self, task):
                raise QuotaExhaustedError("quota gone", key_env="KEY_X")

            def fingerprint(self):
                return "x"

        rt.pipeline.executors["mock-small"] = Broke()
        items = [("train", Item(id=f"n{i}", dataset="toy", task_type="math", grading="numeric",
                                question=f"{i}+1?", answer=str(i + 1))) for i in range(50)]
        s = collect_labels(rt, items, ["mock-small"], workers=1)
        assert s.quota_exhausted == "KEY_X" and s.errors == 1 and s.not_started == 49
    finally:
        rt.close()


def test_adaptive_gate_halves_on_throttle_and_regrows():
    from certcascade.executors.api_llm import AdaptiveGate

    g = AdaptiveGate(8)
    g.throttled()
    assert g.limit == 4
    g.throttled()
    g.throttled()
    g.throttled()
    assert g.limit == 1  # never below 1
    for _ in range(AdaptiveGate.GROW_AFTER * 3):
        g.succeeded()
    assert g.limit == 4
    assert g.try_acquire() and g.active == 1
    g.release()
    assert g.active == 0


def test_throttle_shrinks_the_key_gate(monkeypatch):
    calls = []

    def fn(**kw):
        calls.append(1)
        if len(calls) < 3:
            e = RateLimitError("Too many requests at once while near the free tier daily "
                               "limit. Wait a few seconds and retry.")
            e.status_code = 429
            raise e
        return _resp("fine")

    ex = _ex(monkeypatch, fn, retries=5, max_concurrency=8)
    assert ex.run(_task()).text == "fine"
    gate = api_llm.provider_semaphore(ex.provider)
    assert gate.limit == 2  # 8 -> 4 -> 2 after two throttles


def test_key_chain_switches_on_quota_and_remembers(monkeypatch):
    used = []

    def fn(**kw):
        used.append(kw["api_key"])
        if kw["api_key"] == "key-one-xxxxxxxx":
            e = RateLimitError("You exceeded your current quota")
            e.status_code = 429
            raise e
        return _resp("from key two")

    ex = _ex(monkeypatch, fn, retries=3, fallback_key_envs=["K2"])
    assert ex.run(_task()).text == "from key two"
    assert used == ["key-one-xxxxxxxx", "key-two-xxxxxxxx"]
    assert "K1" in api_llm.retired_keys()
    ex.run(_task())  # retired key is not tried again
    assert used[-1] == "key-two-xxxxxxxx" and used.count("key-one-xxxxxxxx") == 1


def test_key_chain_switches_when_key_keeps_refusing(monkeypatch):
    def fn(**kw):
        if kw["api_key"] == "key-one-xxxxxxxx":
            e = RateLimitError("Too many requests at once. Wait a few seconds and retry.")
            e.status_code = 429
            raise e
        return _resp("k2")

    monkeypatch.setattr(api_llm, "STUCK_THROTTLES", 2)
    monkeypatch.setattr(api_llm.time, "sleep", lambda s: None)
    ex = _ex(monkeypatch, fn, retries=10, max_concurrency=1, fallback_key_envs=["K2"])
    assert ex.run(_task()).text == "k2" and "K1" in api_llm.retired_keys()


def test_all_keys_retired_raises_quota(monkeypatch):
    from certcascade.core.errors import QuotaExhaustedError

    def fn(**kw):
        e = RateLimitError("insufficient balance")
        e.status_code = 402
        raise e

    ex = _ex(monkeypatch, fn, retries=3, fallback_key_envs=["K2"])
    with pytest.raises(QuotaExhaustedError):
        ex.run(_task())
    with pytest.raises(QuotaExhaustedError, match="retired for today"):
        ex.run(_task())


def test_parallel_pool_skips_missing_and_survives_primary_retire(monkeypatch):
    """D-070: all present keys run in parallel; a missing key is skipped (not silently mapped
    to the primary); retiring the primary keeps the others going."""
    used = []

    def fn(**kw):
        used.append(kw["api_key"])
        if kw["api_key"] == "key-one-xxxxxxxx":
            e = RateLimitError("You exceeded your current quota")
            e.status_code = 429
            raise e
        return _resp("ok")

    api_llm._PRESENT.clear()
    ex = _ex(monkeypatch, fn, retries=3, max_concurrency=1, extra_key_envs=["K2", "K9_MISSING"])
    monkeypatch.delenv("K9_MISSING", raising=False)
    assert api_llm.usable_keys(ex.provider) == ["K1", "K2"]
    for _ in range(3):
        assert ex.run(_task()).text == "ok"
    assert "K1" in api_llm.retired_keys()
    assert api_llm.usable_keys(ex.provider) == ["K2"]
    assert set(used) == {"key-one-xxxxxxxx", "key-two-xxxxxxxx"}


def test_parallel_pool_uses_every_key_concurrently(monkeypatch):
    seen = set()
    lock = threading.Lock()

    def fn(**kw):
        with lock:
            seen.add(kw["api_key"])
        time.sleep(0.05)
        return _resp("ok")

    api_llm._PRESENT.clear()
    ex = _ex(monkeypatch, fn, max_concurrency=1, extra_key_envs=["K2"])
    ths = [threading.Thread(target=lambda: ex.run(_task())) for _ in range(6)]
    [th.start() for th in ths]
    [th.join() for th in ths]
    assert seen == {"key-one-xxxxxxxx", "key-two-xxxxxxxx"}


def test_empty_balance_is_quota_whatever_the_status():
    msg = "litellm.APIError: OpenAIException - Insufficient balance, remaining $0.000000"
    for status in (None, 400, 403, 500):
        assert api_llm.is_quota_error("APIError", msg, status)


def test_rate_style_limit_rests_key_then_it_returns(monkeypatch):
    """A 429 "daily limit reached" rests the key (cooldown) instead of ending its day."""
    def fn(**kw):
        if kw["api_key"] == "key-one-xxxxxxxx":
            e = RateLimitError("Free tier daily limit reached (0/2,000,000 tokens).")
            e.status_code = 429
            raise e
        return _resp("k2")

    api_llm._PRESENT.clear()
    ex = _ex(monkeypatch, fn, retries=3, extra_key_envs=["K2"])
    assert ex.run(_task()).text == "k2"
    st = api_llm.retired_keys()["K1"]
    assert st.get("until") and st["until"] > time.time()
    monkeypatch.setattr(api_llm.time, "time", lambda: st["until"] + 1)
    assert "K1" not in api_llm.retired_keys()  # back in use after the rest


def test_all_keys_resting_waits_instead_of_stopping(monkeypatch):
    clock = {"t": 1000.0}
    monkeypatch.setattr(api_llm.time, "time", lambda: clock["t"])
    monkeypatch.setattr(api_llm.time, "sleep", lambda s: clock.__setitem__("t", clock["t"] + s))
    api_llm._PRESENT.clear()
    ex = _ex(monkeypatch, lambda **kw: _resp("back"), retries=1)
    monkeypatch.setattr(api_llm, "MAX_WAIT_FOR_KEY_S", 3600)
    api_llm.retire_key("K1", "limit reached", 120)
    assert ex.run(_task()).text == "back" and clock["t"] >= 1120


def test_label_jobs_finish_started_items_then_round_robin():
    from certcascade.evalkit.datasets import Item
    from certcascade.evalkit.labels import order_jobs

    def it(i, ds):
        return Item(id=i, dataset=ds, task_type="math", grading="numeric", question="q", answer="1")

    items = [("train", it(f"g{k}", "gsm8k")) for k in range(3)] + \
            [("train", it(f"c{k}", "code")) for k in range(2)]
    jobs = [(s, x, ex) for s, x in items for ex in ("a", "b")]
    out = order_jobs(jobs, started_items={"g2"})
    ids = [j[1].id for j in out]
    assert ids[:2] == ["g2", "g2"]                 # half-done item first, jobs kept together
    assert ids[2:6] == ["g0", "g0", "c0", "c0"]    # then alternate datasets
    assert sorted(ids) == sorted(j[1].id for j in jobs)


def test_volatile_system_fingerprint_does_not_change_identity(monkeypatch):
    """D-075: a churning system_fingerprint must not look like a model swap to N5."""
    fps = iter(["fp_a", "fp_b", "fp_c"])

    def fn(**kw):
        r = _resp("ok")
        r.system_fingerprint = next(fps)
        return r

    ex = _ex(monkeypatch, fn)
    ex.run(_task())
    first = ex.fingerprint()
    ex.run(_task())
    ex.run(_task())
    assert ex.fingerprint() == first


def test_label_jobs_put_certification_splits_before_train():
    from certcascade.evalkit.datasets import Item
    from certcascade.evalkit.labels import order_jobs

    def it(i):
        return Item(id=i, dataset="gsm8k", task_type="math", grading="numeric", question="q",
                    answer="1")

    items = [("train", it("tr1")), ("train", it("tr2")), ("calibration", it("c1")),
             ("audit", it("a1"))]
    jobs = [(s, x, "a") for s, x in items]
    ids = [j[1].id for j in order_jobs(jobs, started_items=set())]
    assert set(ids[:2]) == {"c1", "a1"} and set(ids[2:]) == {"tr1", "tr2"}



def test_gate_recovers_with_time_and_ignores_server_errors(monkeypatch):
    """D-079: server errors do not shrink the gate; the limit also grows back with quiet time."""
    assert not api_llm.is_throttle("APIError", "Error code: 524 - timeout. Please retry.", 524)
    assert not api_llm.is_throttle("APIError", "The AI provider returned an unexpected error. "
                                   "Please retry.", 500)
    assert api_llm.is_throttle("RateLimitError", "Too many requests at once", 429)
    clock = {"t": 1000.0}
    monkeypatch.setattr(api_llm.time, "monotonic", lambda: clock["t"])
    g = api_llm.AdaptiveGate(8)
    for _ in range(3):
        g.throttled()
    assert g.limit == 1
    clock["t"] += 3 * g.RECOVER_S + 1
    assert g.try_acquire() and g.limit == 4


def test_monthly_free_quota_is_out_for_the_day():
    msg = ("RateLimitError: Free quota used up. Add $2 at https://motapis.com to unlock 2M "
           "tokens/day now, or wait for the 1st.")
    assert api_llm.is_quota_error("RateLimitError", msg, 429)
    assert api_llm._EMPTY_BALANCE.search(msg)


def test_banned_account_is_never_retried():
    msg = "OpenAIException - User has been banned (request id: x)"
    assert api_llm.is_quota_error("APIError", msg, 403)
