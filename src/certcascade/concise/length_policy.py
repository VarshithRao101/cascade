"""Answer length classes and style profiles (spec doc 1 §8; N4 in docs/03, docs/08 §8).

L0 minimal (one line), L1 short passage, L2 compact structured, L3 detailed but optimized.
The class is chosen BEFORE generation (it shapes the prompt and the max_tokens safety cap);
the truncation guard continues any answer that hits the cap, so a cap never cuts an answer.
Hard problems may still reason; only the delivered reply is compressed. Whether a short
class is safe for a query is not assumed: N4 certifies it (calibration/length_fit.py).
"""

from __future__ import annotations

from typing import Literal

LengthClass = Literal["L0", "L1", "L2", "L3"]
CLASSES: tuple[LengthClass, ...] = ("L0", "L1", "L2", "L3")

INSTRUCTION: dict[str, str] = {
    "L0": "Reply in a single line containing just the answer.",
    "L1": "Reply in a short passage of at most three sentences.",
    "L2": "Reply with compact numbered steps or bullets, at most about 250 words.",
    "L3": "Give a complete, detailed answer with all necessary steps, but no filler.",
}

# Safety caps on generated tokens per class. Hitting a cap triggers continuation (S6 guard),
# never a cut-off answer. Generous on purpose: the instruction, not the cap, sets the length.
MAX_TOKENS: dict[str, int] = {"L0": 256, "L1": 512, "L2": 1536, "L3": 4096}


def index(lc: str) -> int:
    return CLASSES.index(lc)  # type: ignore[arg-type]


def shift(lc: str, offset: int) -> LengthClass:
    """Move a class by `offset` steps, clamped to L0..L3."""
    return CLASSES[min(len(CLASSES) - 1, max(0, index(lc) + offset))]


def longer(a: str, b: str) -> LengthClass:
    return CLASSES[max(index(a), index(b))]
