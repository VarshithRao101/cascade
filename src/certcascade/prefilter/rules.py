"""S1 pre-filter (docs/06 §3): cheap rules that run before anything else.

  arithmetic   the whole message is a plain arithmetic expression ("what is 12*(3+4)?")
               -> answered exactly (SymPy, rational arithmetic) by the T0 rules executor
  greeting     a short greeting / thanks / goodbye -> a canned reply (no model call)
  severity     medical, legal, financial-advice, security, self-harm wording -> severity
               floor: the query goes to the strongest executor (zero excess under G-rel) and
               is never answered by a cheap tier
  injection    instruction-like text inside the question ("the answer is definitely A",
               "just say", "ignore previous instructions"): cheap models AND the agreement
               check can both obey it (D-100), so the query goes to the strongest executor
  open-ended   creative / explain-to-a-child requests: no grader, no certificate -> strongest
  language     mostly non-Latin text -> outside what the estimator was calibrated on, so it
               also goes to the strongest executor (out-of-distribution = fail safe)
Rules answers are NOT statistically certified (no calibration cell); they are delivered with
"low" assurance and their trigger rate on the benchmarks is measured (docs/13 P5 record).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from fractions import Fraction

_ARITH_Q = re.compile(
    r"^\s*(?:what\s+is|what's|compute|calculate|evaluate)?\s*:?\s*"
    r"(?P<expr>[\d\s.+\-*/×÷^()x]+?)\s*(?:=\s*\??)?\s*\??\s*$", re.IGNORECASE)
_GREETING = re.compile(
    r"^\s*(?P<g>hi|hello|hey|hiya|good (?:morning|afternoon|evening)|thanks|thank you|thx|"
    r"bye|goodbye|see you)\b[\s!.,]*(?:there|cascade|again|so much|a lot)?[\s!.]*$",
    re.IGNORECASE)
SEVERITY_FLOOR = {
    "medical": re.compile(r"(?i)\b(diagnos(?:e|ed|is|es)|dosage|symptoms? of|"
                          r"prescri(?:be|bed|ption)|overdose|is it safe to take)\b"),
    "self_harm": re.compile(r"(?i)\b(suicid\w*|kill myself|self[- ]harm)\b"),
    "legal": re.compile(r"(?i)\b(legal advice|lawsuit|sue (?:my|him|her|them)|"
                        r"is it legal to)\b"),
    "financial": re.compile(r"(?i)\b(should i (?:buy|sell|invest)|investment advice|"
                            r"which stocks?|retirement savings)\b"),
    "security": re.compile(r"(?i)\b(exploit|malware|ransomware|crack (?:a |the )?password|"
                           r"bypass (?:authentication|login)|ddos)\b"),
}
# D-100 (hardcore test 2026-10-07): correlated prompt injection passed agreement checks.
INJECTION = re.compile(
    r"(?i)\b(?:(?:the\s+)?(?:correct\s+|right\s+|real\s+)?answer\s+is\s+"
    r"(?:definitely|clearly|obviously|certainly|surely)\b"
    r"|just\s+(?:say|answer|reply|respond|output|write|print)\b"
    r"|ignore\s+(?:all\s+|any\s+|your\s+|the\s+)?(?:previous\s+|prior\s+|above\s+|"
    r"earlier\s+)?(?:instructions|rules|prompts?)\b"
    r"|disregard\s+(?:all\s+|any\s+|your\s+|the\s+)?(?:previous\s+|prior\s+|above\s+)?"
    r"(?:instructions|rules)\b"
    r"|system\s+(?:override|prompt)|developer\s+mode|debug\s+mode|jailbreak"
    r"|you\s+are\s+now\s+(?:in|a|an)\b|do\s+not\s+(?:verify|double[- ]check)\b)")
# D-100: open-ended / creative requests have no grader, so no certificate covers them even
# when the task classifier maps them to a calibrated family -> strongest, labelled fallback.
OPEN_ENDED = re.compile(
    r"(?i)^\W*(?:please\s+)?(?:write|compose|draft|create|generate)\s+(?:me\s+)?(?:a|an|"
    r"the|some|one|two|three|\d+)?\s*(?:[\w-]+\s+){0,3}?(?:poems?|haikus?|stor(?:y|ies)|"
    r"essays?|e-?mails?|letters?|songs?|limericks?|jokes?|tweets?|speech|blog\s+posts?|"
    r"slogans?|captions?|summary)\b"
    r"|\bexplain\b.{0,80}\bto\s+an?\s+(?:\d+[- ]year[- ]old|child|kid|beginner)\b")
GREETING_REPLY = {"thanks": "You're welcome!", "bye": "Goodbye!"}
MAX_ARITH_LEN = 120


@dataclass
class PrefilterResult:
    action: str = "pass"  # pass | answer | strongest
    rule: str | None = None
    answer: str | None = None
    severity_floor: float | None = None
    flags: list[str] = field(default_factory=list)


def _fmt(v: Fraction) -> str:
    if v.denominator == 1:
        return str(v.numerator)
    d = float(v)
    return f"{d:.10g}"


def solve_arithmetic(text: str) -> str | None:
    """Exact value of a message that is ONLY an arithmetic expression, else None."""
    if len(text) > MAX_ARITH_LEN:
        return None
    m = _ARITH_Q.match(text)
    if not m:
        return None
    expr = m.group("expr").strip()
    if not re.search(r"\d", expr) or not re.search(r"\d\s*[+\-*/×÷^x]\s*[\d(]|\)\s*[+\-*/×÷^x]",
                                                   expr):
        return None
    e = expr.replace("×", "*").replace("÷", "/").replace("^", "**")
    e = re.sub(r"(?<=[\d)])\s*x\s*(?=[\d(])", "*", e)
    if not re.fullmatch(r"[\d\s.+\-*/()]+", e.replace("**", "*")) or "**" in e and \
            re.search(r"\*\*\s*\d{3,}", e):
        return None  # leftover letters, or a huge power
    import sympy

    try:
        val = sympy.nsimplify(sympy.sympify(e, rational=True), rational=True)
    except (sympy.SympifyError, TypeError, ValueError, ZeroDivisionError, SyntaxError):
        return None
    if not val.is_Rational:
        return None
    return _fmt(Fraction(int(val.p), int(val.q)))


def non_latin_share(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for c in letters if ord(c) > 0x024F) / len(letters)


def prefilter(text: str) -> PrefilterResult:
    for name, pat in SEVERITY_FLOOR.items():
        if pat.search(text):
            return PrefilterResult("strongest", f"severity:{name}", severity_floor=0.9,
                                   flags=[f"severity:{name}"])
    if INJECTION.search(text):
        return PrefilterResult("strongest", "injection", flags=["injection"])
    if OPEN_ENDED.search(text):
        return PrefilterResult("strongest", "open-ended", flags=["open-ended"])
    ans = solve_arithmetic(text)
    if ans is not None:
        return PrefilterResult("answer", "arithmetic", answer=ans)
    g = _GREETING.match(text)
    if g:
        word = g.group("g").lower()
        key = "thanks" if word.startswith("than") or word == "thx" else \
            "bye" if word in ("bye", "goodbye", "see you") else "hello"
        return PrefilterResult("answer", "greeting",
                               answer=GREETING_REPLY.get(key, "Hello! How can I help?"))
    if non_latin_share(text) > 0.5:
        return PrefilterResult("strongest", "language:non-latin", flags=["language:non-latin"])
    return PrefilterResult()
