"""Benchmark prompt templates (answer-format instructions per grading type).

The shared concise pre-prompt (spec §8) comes first; the format line makes answers gradable.
TEMPLATE_HASH is recorded with every label so changed prompts never mix with old labels.
"""

from __future__ import annotations

import json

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
TEMPLATE_HASH = sha(json.dumps({"pre": SHARED_PREPROMPT, "fmt": FORMAT}, sort_keys=True))


def build_messages(item: Item) -> list[Message]:
    system = f"{SHARED_PREPROMPT}\n{FORMAT[item.grading]}"
    return [Message(role="system", content=system), Message(role="user", content=item.question)]
