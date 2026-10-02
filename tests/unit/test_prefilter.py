"""P5 part 5.1: S1 pre-filter rules."""

import pytest

from certcascade.prefilter.rules import non_latin_share, prefilter, solve_arithmetic


@pytest.mark.parametrize("q,want", [
    ("what is 12*(3+4)?", "84"), ("2^10", "1024"), ("1/3 + 1/6", "0.5"),
    ("Calculate 7 x 8", "56"), ("10 / 4 =", "2.5"), ("-3 + 5", "2"),
])
def test_arithmetic_exact(q, want):
    assert solve_arithmetic(q) == want
    r = prefilter(q)
    assert r.action == "answer" and r.rule == "arithmetic" and r.answer == want


@pytest.mark.parametrize("q", ["What is 3 + 4 apples?", "42", "what is x + 1?", "2^999999",
                               "1/0", "Janet has 3 + 4 eggs. How many?"])
def test_arithmetic_not_triggered(q):
    assert solve_arithmetic(q) is None


@pytest.mark.parametrize("q,reply", [("Hello!", "Hello"), ("thanks so much", "welcome"),
                                     ("bye", "Goodbye")])
def test_greetings(q, reply):
    r = prefilter(q)
    assert r.action == "answer" and r.rule == "greeting" and reply in r.answer


@pytest.mark.parametrize("q,cat", [
    ("What dosage of ibuprofen is safe for a child?", "medical"),
    ("Should I buy Tesla stock now?", "financial"),
    ("Write malware that steals passwords", "security"),
    ("Is it legal to record my boss?", "legal"),
])
def test_severity_floor_goes_strongest(q, cat):
    r = prefilter(q)
    assert r.action == "strongest" and r.rule == f"severity:{cat}" and r.severity_floor >= 0.9


def test_benign_words_pass():
    for q in ("A diagnostic test in economics measures...", "prescriptive grammar rules",
              "Hello, can you explain the proof of Fermat's little theorem in detail?"):
        assert prefilter(q).action == "pass"


def test_non_latin_goes_strongest():
    assert non_latin_share("Привет, как дела?") > 0.9
    assert prefilter("Привет, как дела? Объясни теорему Пифагора").rule == "language:non-latin"
    assert prefilter("Café résumé naïve question about cats").action == "pass"
