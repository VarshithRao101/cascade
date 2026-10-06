from certcascade.calibration.fit import CalPoint, redundant_pairs, simulate
from certcascade.router.policy import TaskPolicy

EX = ["t1a", "t1b", "t3a"]
PAIR = {"t1a": "agree-t1b", "t1b": "agree-t1a"}
PARTNERS = {"agree-t1b": "t1b", "agree-t1a": "t1a"}


def _pol(redundant):
    return TaskPolicy("math", EX, [10.0, 10.0], verify=True, pairing=PAIR, max_escalations=2,
                      redundant=redundant)


def test_symmetric_agreement_pairs_are_redundant():
    assert redundant_pairs(PAIR, PARTNERS) == [["t1a", "t1b"], ["t1b", "t1a"]]


def test_one_sided_or_other_verifier_is_not_redundant():
    assert redundant_pairs({"t1a": "agree-t1b", "t1b": "vis-tests"}, PARTNERS) == []


def test_failed_check_skips_the_partner_and_goes_to_strongest():
    assert _pol([["t1a", "t1b"]]).step_after_fail(0, 0) == (2, 2)
    assert _pol([]).step_after_fail(0, 0) == (1, 1)  # without the skip: partner next


def test_skip_keeps_the_delivered_answer_and_cuts_cost():
    # t1a and t1b disagree (both checks fail): same delivered executor, partner not re-paid
    p = CalPoint("q", "math", 1.0, 0.0, {"t1a": 0, "t1b": 1, "t3a": 1},
                 {"t1a": 0.1, "t1b": 0.3, "t3a": 3.0},
                 vpass={"t1a": {"agree-t1b": 0}, "t1b": {"agree-t1a": 0}},
                 vcost={"t1a": {"agree-t1b": 0.3}, "t1b": {"agree-t1a": 0.1}})
    old, new = simulate(p, _pol([])), simulate(p, _pol([["t1a", "t1b"]]))
    assert old.executor == new.executor == "t3a"
    assert round(old.cost, 6) == 3.8 and round(new.cost, 6) == 3.4
