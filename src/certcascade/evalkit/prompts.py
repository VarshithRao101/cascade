"""Benchmark prompt templates (answer-format instructions per grading type).

The shared concise pre-prompt (spec §8) comes first; the format line makes answers gradable.
TEMPLATE_HASH is recorded with every label so changed prompts never mix with old labels.
"""

from __future__ import annotations

import json

from certcascade.concise.length_policy import INSTRUCTION
from certcascade.concise.style import SHARED_PREPROMPT
from certcascade.core.ids import sha
from certcascade.core.types import Message
from certcascade.evalkit.datasets import Item

FORMAT = {
    "numeric": "Finish with a final line of the form 'Answer: <number>'.",
    "math_expr": "Put the final answer in \\boxed{}.",
    "mc": "Finish with a final line of the form 'Answer: <letter>'.",
    "code_tests": "Return one complete, self-contained Python solution in a single "
                  "```python code block, including the required function signature.",
}
_FORMAT_V1 = dict(FORMAT)  # the hashed template; frozen so existing label hashes never move
TEMPLATE_HASH = sha(json.dumps({"pre": SHARED_PREPROMPT, "fmt": _FORMAT_V1}, sort_keys=True))
# D-120: format lines for grading types added later. Kept OUT of the hash so the existing
# labels stay valid; only the hard-suite datasets use them, so no prompts mix.
FORMAT["code_io"] = ("Return one complete Python 3 program in a single ```python code block "
                     "that reads standard input and writes standard output.")


def template_hash(length_class: str | None = None) -> str:
    """Hash of the exact prompt template; labels made with different templates never mix."""
    if length_class is None:
        return TEMPLATE_HASH
    return sha(json.dumps({"pre": SHARED_PREPROMPT, "fmt": _FORMAT_V1, "len": length_class,
                           "instr": INSTRUCTION[length_class]}, sort_keys=True))


def build_messages(item: Item, length_class: str | None = None) -> list[Message]:
    system = f"{SHARED_PREPROMPT}\n{FORMAT[item.grading]}"
    if length_class:
        system += f"\n{INSTRUCTION[length_class]}"
    return [Message(role="system", content=system), Message(role="user", content=item.question)]
