"""Cloud queue completion rule (D-125, D-127): a rerun that failed only on quota is not done."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("cloud_queue", ROOT / "scripts" / "cloud_queue.py")
cloud_queue = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cloud_queue)

QUOTA = ("[cascade] key CASCADE_XKIRO_KEY resting 30 min: quota/balance (RateLimitError 429): "
         "You've reached today's free-model token quota.")


@pytest.mark.parametrize("rc,out,complete", [
    (0, "run r1: done=50 skipped=10 errors=0", True),
    (0, "run r1: done=0 skipped=60 errors=0", True),                   # nothing left
    (0, "run r1: done=0 skipped=50 errors=3\n  error: ValueError: bad item", True),  # persistent
    (0, f"{QUOTA}\nrun r1: done=0 skipped=18916 errors=12644", False),  # the N4 case
    (0, f"{QUOTA}\nrun r1: done=6668 skipped=0 errors=12644", False),
    (0, "STOPPED: QUOTA EXHAUSTED on key k\nrun r1: done=0 skipped=0 errors=6", False),
    (124, "run r1: done=10 skipped=0 errors=0", False),                 # stopped at the limit
    (0, "no summary line", False),
])
def test_is_complete(rc, out, complete):
    assert cloud_queue.is_complete(rc, out)[0] is complete


def test_is_complete_reports_counts():
    assert cloud_queue.is_complete(0, "run r1: done=7 skipped=1 errors=2") == (False, 7, 2)
