"""SYNTHETIC latent difficulty for mock executors (testing only, never used for routing).

Mock models answer correctly with P = skill - slope * difficulty. If difficulty were
constant, the estimator would have nothing to learn and P2 could not be tested offline.
This function makes difficulty depend on observable properties of the question (source
style, MATH level, length, how many numbers it contains) plus seeded noise, so it is
learnable but not perfectly predictable. Real difficulty comes from real labels once the
owner's API key is set; nothing measured on mocks is a research result.
"""

from __future__ import annotations

import math
import random

from certcascade.core.ids import sha
from certcascade.evalkit.datasets import Item

_BASE = {"gsm8k": 2.5, "mmlu_pro": 4.0, "humanevalplus": 5.0, "mbppplus": 4.0}
NOISE_SD = 0.8


def latent_difficulty(item: Item) -> float:
    if item.dataset == "math500":
        base = 1.2 + 1.6 * float(item.meta.get("level", 3))
    else:
        base = _BASE.get(item.dataset, 4.0)
    q = item.question
    length = 1.5 * math.tanh((len(q) - 400) / 400)
    digits = min(1.0, 0.05 * sum(ch.isdigit() for ch in q))
    noise = random.Random(int(sha("difficulty|" + item.id), 16)).gauss(0.0, NOISE_SD)
    return max(0.0, min(10.0, base + length + digits + noise))
