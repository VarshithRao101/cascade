from certcascade.calibration.fit import CalPoint, calibrate_family, needs_tiebreak, simulate
from certcascade.core.types import Message
from certcascade.router.policy import TaskPolicy
from certcascade.verifiers.tiebreak import REASON, choose, reasoned

EX = ["t1a", "t1b", "t3a"]
PAIR = {"t1a": "agree-t1b", "t1b": "agree-t1a"}
RED = [["t1a", "t1b"], ["t1b", "t1a"]]


def _pol(tiebreak: bool) -> TaskPolicy:
    return TaskPolicy("math", EX, [10.0, 10.0], verify=True, pairing=PAIR, max_escalations=2,
                      redundant=RED, tiebreak=tiebreak)


def _pt(correct, tb=None, known=True, agree=0, item="q") -> CalPoint:
    return CalPoint(item, "math", 1.0, 0.0, dict(correct), {"t1a": 0.1, "t1b": 0.3, "t3a": 3.0},
                    vpass={"t1a": {"agree-t1b": agree}, "t1b": {"agree-t1a": agree}},
                    vcost={"t1a": {"agree-t1b": 0.3}, "t1b": {"agree-t1a": 0.1}},
                    tb=tb, tb_known=known, tb_cost=0.0)


def test_vote_for_entry_delivers_entry_without_strongest():
    o = simulate(_pt({"t1a": 1, "t1b": 0, "t3a": 1}, tb="t1a"), _pol(True))
    assert o.executor == "t1a" and o.verified_pass and round(o.cost, 6) == 0.4


def test_vote_for_partner_delivers_partner_answer():
    o = simulate(_pt({"t1a": 0, "t1b": 1, "t3a": 1}, tb="t1b"), _pol(True))
    assert o.executor == "t1b" and round(o.cost, 6) == 0.4  # partner already paid as the check


def test_no_majority_escalates_as_before():
    p = _pt({"t1a": 0, "t1b": 0, "t3a": 1}, tb=None)
    assert simulate(p, _pol(True)).executor == "t3a"
    assert simulate(p, _pol(False)).executor == "t3a"


def test_tiebreak_off_ignores_votes():
    assert simulate(_pt({"t1a": 1, "t1b": 0, "t3a": 1}, tb="t1a"), _pol(False)).executor == "t3a"


def test_agreeing_answers_never_reach_a_vote():
    p = _pt({"t1a": 1, "t1b": 1, "t3a": 1}, agree=1)
    assert not needs_tiebreak(p, _pol(True))
    assert needs_tiebreak(_pt({"t1a": 1, "t1b": 0, "t3a": 1}), _pol(True))


def test_tiebreak_mode_needs_votes_for_every_calibration_disagreement():
    from certcascade.calibration import fit

    fit.AGREE_PARTNERS.update({"agree-t1b": "t1b", "agree-t1a": "t1a"})
    # each cheap model is wrong on 30 items, so routing alone cannot certify; the votes pick
    # the right one of the two, so verify + tie-break certifies without paying the strongest
    agree = [_pt({"t1a": 1, "t1b": 1, "t3a": 1}, agree=1, item=f"a{i}") for i in range(300)]
    voted = ([_pt({"t1a": 1, "t1b": 0, "t3a": 1}, tb="t1a", item=f"v{i}") for i in range(30)]
             + [_pt({"t1a": 0, "t1b": 1, "t3a": 1}, tb="t1b", item=f"w{i}") for i in range(30)])
    unvoted = [_pt({"t1a": 1, "t1b": 0, "t3a": 1}, known=False, item="u")]
    full = calibrate_family(agree + voted, agree + voted, EX, 0.05, 0.05, pairing=PAIR,
                            tiebreak=True)
    partial = calibrate_family(agree + voted, agree + voted + unvoted, EX, 0.05, 0.05,
                               pairing=PAIR, tiebreak=True)
    assert full.tiebreak is True  # cheaper and certified with the votes
    assert partial.tiebreak is False  # one disagreement without a recorded vote: not offered


def test_choose_needs_exactly_one_match():
    q = "What is 2+3?"
    assert choose("math", q, "Answer: 5", "Answer: 5", "Answer: 6") == "a"
    assert choose("math", q, "Answer: 6", "Answer: 5", "Answer: 6") == "b"
    assert choose("math", q, "Answer: 7", "Answer: 5", "Answer: 6") is None


def test_voter_prompt_replaces_the_shortest_form_preprompt():
    from certcascade.concise.style import SHARED_PREPROMPT

    sys_msg = Message(role="system", content=SHARED_PREPROMPT + "\nFinish with 'Answer: X'.")
    msgs = reasoned([sys_msg, Message(role="user", content="q")])
    assert msgs[0].content.startswith(REASON) and SHARED_PREPROMPT not in msgs[0].content
    assert msgs[1].content == "q"


def test_multiple_choice_rule_d090():
    from certcascade.estimator.model import looks_multiple_choice

    assert looks_multiple_choice("Most moons? Options: A) Earth B) Mars C) Saturn D) Venus")
    assert looks_multiple_choice("Which is a noble gas?\nA. Neon\nB. Iron\nC. Sodium\nD. Carbon")
    # MATH-500 items in multiple-choice form keep the classifier's answer (math markup)
    math_mc = r"Find the curve \[r^2 = 4.\]" + "\n(A) Line\n(B) Circle\n(C) Parabola"
    assert not looks_multiple_choice(math_mc)
    assert not looks_multiple_choice("What is 3 + 4? Answer with a number.")
