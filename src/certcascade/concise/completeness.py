"""Completeness / omission checks for N4 (spec doc 1 §8: brevity must not hide omissions).

Verifiable items: an answer at length L is complete iff it still grades correct (the final
answer survives compression). Open-ended answers: every key fact from a reference must be
present. The default fact matcher is lexical (content-word containment), cheap and offline;
an LLM fact judge can implement the same `FactMatcher` protocol once a model key exists.
Lexical matching under-counts paraphrases, so it errs toward flagging omissions
(conservative for a brevity guarantee).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

_STOP = frozenset([
    "a", "an", "the", "of", "to", "in", "on", "at", "for", "and", "or", "but", "is", "are",
    "was", "were", "be", "been", "being", "it", "its", "this", "that", "these", "those", "with",
    "as", "by", "from", "into", "than", "then", "so", "such", "can", "could", "should",
    "would", "will", "may", "might", "do", "does", "did", "not", "no", "yes", "i", "you", "he",
    "she", "we", "they", "them", "his", "her", "their", "our", "your", "what", "which", "who",
    "how", "why", "when", "where",
])
_WORD = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")


def content_words(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in _STOP}


class FactMatcher(Protocol):
    def present(self, fact: str, answer: str, question: str = "") -> bool: ...


class LexicalFactMatcher:
    def __init__(self, min_overlap: float = 0.7) -> None:
        self.min_overlap = min_overlap

    def present(self, fact: str, answer: str, question: str = "") -> bool:
        # Words the question already supplies are context, not facts the answer must repeat.
        need = content_words(fact) - content_words(question)
        if not need:
            return True
        return len(need & content_words(answer)) / len(need) >= self.min_overlap


@dataclass
class Completeness:
    coverage: float
    missing: list[str]

    @property
    def omission(self) -> bool:
        return bool(self.missing)


def check_facts(answer: str, key_facts: list[str], question: str = "",
                matcher: FactMatcher | None = None) -> Completeness:
    m = matcher or LexicalFactMatcher()
    missing = [f for f in key_facts if not m.present(f, answer, question)]
    cov = 1.0 - len(missing) / len(key_facts) if key_facts else 1.0
    return Completeness(cov, missing)
