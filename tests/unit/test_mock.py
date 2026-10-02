from certcascade.config import load_config
from certcascade.config.loader import templates_dir
from certcascade.config.schema import MockParams
from certcascade.core.types import ExecTask, Message
from certcascade.executors import build_executors
from certcascade.executors.mock import MockExecutor
from certcascade.verifiers import build_verifiers
from certcascade.verifiers.mock import MockVerifier, mock_is_correct


def _task(i: int, difficulty: float = 5.0, **meta) -> ExecTask:
    return ExecTask(query_id=f"q{i}", messages=[Message(role="user", content="what is 2+2?")],
                    meta={"answer": "4", "difficulty": difficulty, **meta})


def test_factories_build_from_templates():
    cfg = load_config(templates_dir())
    assert set(build_executors(cfg)) == {"mock-small", "mock-mid", "mock-strong"}
    assert set(build_verifiers(cfg)) == {"mock-check", "mock-judge", "mock-agree"}


def test_deterministic():
    ex = MockExecutor("a", "m-v1", MockParams())
    assert ex.run(_task(1)).text == ex.run(_task(1)).text


def test_accuracy_tracks_skill_and_difficulty():
    ex = MockExecutor("a", "m-v1", MockParams(skill=0.9, difficulty_slope=0.05))
    n = 4000
    easy = sum(mock_is_correct(ex.run(_task(i, 0.0)).text, "4") for i in range(n)) / n
    hard = sum(mock_is_correct(ex.run(_task(i, 10.0)).text, "4") for i in range(n)) / n
    assert abs(easy - 0.9) < 0.03 and abs(hard - 0.4) < 0.03


def test_fingerprint_changes_with_model_version():
    a = MockExecutor("a", "m-v1", MockParams())
    b = MockExecutor("a", "m-v2", MockParams())
    assert a.fingerprint() != b.fingerprint()


def test_truncation_and_continuation():
    ex = MockExecutor("a", "m-v1", MockParams(skill=1.0, truncate_rate=1.0, out_tokens=40))
    first = ex.run(_task(7, 0.0, answer="forty-two"))
    assert first.finish_reason == "length" and len(first.text) < len("forty-two")
    rest = ex.run(_task(7, 0.0, answer="forty-two", continuation=True,
                        continuation_done=len(first.text)))
    assert rest.finish_reason == "stop" and first.text + rest.text == "forty-two"


def test_verifier_blind_spot_rates():
    ex = MockExecutor("a", "m-v1", MockParams(skill=0.5, difficulty_slope=0.0))
    v = MockVerifier("v", false_accept=0.2, false_reject=0.1)
    wrong_pass = wrong = right_fail = right = 0
    for i in range(6000):
        t = _task(i)
        r = ex.run(t)
        ok = mock_is_correct(r.text, "4")
        p = v.verify(t, r).passed
        if ok:
            right += 1
            right_fail += not p
        else:
            wrong += 1
            wrong_pass += p
    assert abs(wrong_pass / wrong - 0.2) < 0.03
    assert abs(right_fail / right - 0.1) < 0.03
