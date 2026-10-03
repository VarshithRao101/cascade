"""P6 part 6.6: stream harness on a toy mock world (mechanism check, small and fast)."""

from certcascade.calibration.fit import calibrate
from certcascade.config.loader import load_config, templates_dir
from certcascade.evalkit.datasets import Item
from certcascade.evalkit.n5_stream import mock_world, run_stream


def _items(prefix, n):
    return [Item(id=f"{prefix}{i}", dataset="toy", task_type="math", grading="numeric",
                 question="x" * (50 + 37 * (i % 40)), answer=str(i)) for i in range(n)]


def test_announced_change_detected_failsafe_and_carry_over_cheaper():
    cfg = load_config(templates_dir())
    world = mock_world(cfg)
    ex = list(world.executors)

    def scored(items):
        return [(it, "math", min(10.0, len(it.question) / 150), 0.3) for it in items]

    train = [world.point(*s) for s in scored(_items("tr", 400))]
    cal_s = scored(_items("ca", 400))
    cal = [world.point(*s) for s in cal_s]
    pol = calibrate(train, cal, ex, 0.05, 0.1, margin=True, min_family_n=10)
    stream = scored(_items("st", 300))
    common = dict(t_change=300, steps=900, recert_delay=100)
    static = run_stream(pol, world, stream, cal_s, train, "E1", "static", **common)
    n5 = run_stream(pol, world, stream, cal_s, train, "E1", "N5", **common)
    full = run_stream(pol, world, stream, cal_s, train, "E1", "N5-full", **common)
    assert static.detect_delay is None and n5.detect_delay == 0
    assert n5.excess_after <= static.excess_after
    assert full.labels == len(cal_s) and 0 < n5.labels < full.labels
    small = run_stream(pol, world, stream, cal_s, train, "E2", "N5", **common)
    assert small.labels < n5.labels  # small update -> small flip set
