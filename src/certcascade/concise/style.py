"""Shared pre-prompt and style profiles (spec doc 1 §8; docs/23). N4 length policy lands in P3."""

from __future__ import annotations

SHARED_PREPROMPT = (
    "Answer in the shortest natural, human-sounding form that is fully correct and complete. "
    "No preamble, no repetition, no restating the question. Use more length only when the "
    "problem requires it, and then stay compact."
)

DETAILED_PREPROMPT = (
    "Answer fully correct and complete, with the detail the user asked for, but without "
    "filler or repetition."
)


def system_prompt(detailed: bool) -> str:
    return DETAILED_PREPROMPT if detailed else SHARED_PREPROMPT
