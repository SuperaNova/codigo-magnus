"""Deterministic quality gates for generated cards.

Runs AFTER parsing and ACROSS the whole document (the per-chunk parsers can
only deduplicate within one chunk). Every rejection carries a reason, and the
gate returns a report so generation runs print measurable kept/dropped stats —
that report is the iteration metric for output quality.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from .parsers import CLOZE_MARK, Card

# "The <concept> in topcit is ==X==." — the classic degenerate card shapes:
# a literal <placeholder> the model never filled in, or a vacuous noun where
# the card tests nothing ("the concept/thing/term ... is ..."). Concrete
# subjects ("The average search time for binary search is ...") must pass.
_PLACEHOLDER = re.compile(r"<\w[\w\s-]*>")
_VACUOUS = re.compile(
    r"^the\s+(concept|definition|term|thing|topic|idea|statement|description)\s+"
    r"(in|of|for)\s+[\w\s]{1,20}\s+is\b",
    re.I,
)

_INTERROGATIVES = {
    "what", "which", "when", "where", "who", "whose", "why", "how",
    "name", "define", "list", "state", "give", "identify", "explain", "describe",
    "compare", "contrast",
}
_STOPWORDS = {
    "a", "an", "the", "of", "in", "on", "to", "for", "and", "or", "is", "are",
    "was", "were", "be", "by", "as", "at", "it", "its", "that", "this", "with",
}

MAX_ANSWER_CHARS = 140
MAX_CLOZE_CHARS = 300
MIN_FRONT_CHARS = 15
NEAR_DUP_JACCARD = 0.85
ANSWER_IN_QUESTION_RATIO = 0.8
MIN_CLOZE_CONTEXT_WORDS = 4


@dataclass
class GateReport:
    kept: int = 0
    total: int = 0
    dropped: Counter = field(default_factory=Counter)

    def merge(self, other: "GateReport") -> None:
        self.kept += other.kept
        self.total += other.total
        self.dropped.update(other.dropped)

    def format(self) -> str:
        if not self.total:
            return "quality: no cards parsed"
        line = f"quality: kept {self.kept}/{self.total} cards"
        if self.dropped:
            reasons = ", ".join(f"{r} {n}" for r, n in self.dropped.most_common())
            line += f" — dropped: {reasons}"
        return line


def _tokens(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", s.lower()))


def _content_tokens(s: str) -> set[str]:
    toks = _tokens(s) - _STOPWORDS
    return toks or _tokens(s)


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _cited_pages(page: str) -> set[int]:
    nums = [int(n) for n in re.findall(r"\d+", page)]
    if len(nums) == 2 and nums[0] <= nums[1]:
        return set(range(nums[0], nums[1] + 1))
    return set(nums)


def _reject_reason(card: Card, valid_pages: set[int] | None) -> str | None:
    """Why this card should be dropped, or None to keep it."""
    front, back = card.front, card.back
    plain_front = CLOZE_MARK.sub(r"\1", front)
    if _PLACEHOLDER.search(plain_front) or _PLACEHOLDER.search(back) or _VACUOUS.match(plain_front):
        return "degenerate-pattern"
    if len(front) < MIN_FRONT_CHARS:
        return "front-too-short"

    if card.kind == "cloze":
        if len(front) > MAX_CLOZE_CHARS:
            return "cloze-too-long"
        highlights = CLOZE_MARK.findall(front)
        if not highlights or not any(h.strip() for h in highlights):
            return "malformed-cloze"
        context = CLOZE_MARK.sub(" ", front)
        if len(re.findall(r"[A-Za-z]+", context)) < MIN_CLOZE_CONTEXT_WORDS:
            return "cloze-lacks-context"
    else:
        if len(back) > MAX_ANSWER_CHARS:
            return "answer-too-long"
        first_word = re.match(r"[A-Za-z']+", front)
        if not front.rstrip().endswith("?") and not (
            first_word and first_word.group(0).lower() in _INTERROGATIVES
        ):
            return "not-a-question"
        back_toks = _content_tokens(back)
        contained = len(back_toks & _tokens(front)) / len(back_toks)
        if contained >= ANSWER_IN_QUESTION_RATIO:
            return "answer-in-question"

    if valid_pages is not None and card.page:
        cited = _cited_pages(card.page)
        if cited and not (cited & valid_pages):
            return "bad-citation"
    return None


def gate(
    cards: list[Card],
    *,
    valid_pages: set[int] | None = None,
) -> tuple[list[Card], GateReport]:
    """Filter cards through every reject rule + document-level near-dedup."""
    report = GateReport(total=len(cards))
    kept: list[Card] = []
    kept_tokens: list[set[str]] = []
    for card in cards:
        reason = _reject_reason(card, valid_pages)
        if reason is None:
            toks = _tokens(card.front) | _tokens(card.back)
            if any(_jaccard(toks, seen) >= NEAR_DUP_JACCARD for seen in kept_tokens):
                reason = "near-duplicate"
            else:
                kept.append(card)
                kept_tokens.append(toks)
        if reason:
            report.dropped[reason] += 1
    report.kept = len(kept)
    return kept, report
