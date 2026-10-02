"""Shared pre-prompt and style profiles (spec doc 1 §8; docs/23)."""

from __future__ import annotations

from certcascade.concise.length_policy import INSTRUCTION

SHARED_PREPROMPT = (
    "Answer in the shortest natural, human-sounding form that is fully correct and complete. "
    "No preamble, no repetition, no restating the question. Use more length only when the "
    "problem requires it, and then stay compact."
)

DETAILED_PREPROMPT = (
    "Answer fully correct and complete, with the detail the user asked for, but without "
    "filler or repetition."
)


def system_prompt(detailed: bool, length_class: str | None = None) -> str:
    """`detailed` (user override) wins; otherwise the shared pre-prompt plus the chosen
    length class instruction (if any)."""
    if detailed:
        return f"{DETAILED_PREPROMPT}\n{INSTRUCTION['L3']}"
    if length_class:
        return f"{SHARED_PREPROMPT}\n{INSTRUCTION[length_class]}"
    return SHARED_PREPROMPT
