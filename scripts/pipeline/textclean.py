"""Deterministic text cleanup between extraction and chunking/generation.

Extraction (pypdf/OCR) leaves three kinds of noise that end up verbatim in
generated cards: repeated page headers/footers, words glued together
("thatcan", "rightsof"), and boilerplate pages (cover, TOC, copyright) that
produce garbage items. Everything here is pure Python and rule-based, so the
same input always cleans the same way.

Input/output is the `[page N]`-marked text produced by sources.extract_text.
Page numbers of kept pages are preserved so citations stay valid.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_PAGE_MARK = re.compile(r"^\[page (\d+)\]\s*$", re.M)

# --- boilerplate page signals -------------------------------------------------
_DOT_LEADER = re.compile(r"[.·]{4,}\s*\d+\s*$", re.M)  # "Chapter 1 ....... 12"
# Only the full phrase: bare "contents" appears as a table column header in
# OCR'd material and must not drop real pages.
_TOC_LINE = re.compile(r"^\s*table of\s+contents\s*$", re.I | re.M)
_COPYRIGHT = re.compile(r"©|copyright\s*(?:\(c\)|\d{4})|all rights reserved", re.I)

# A header/footer must repeat on at least this fraction of pages. Lines are
# matched ANYWHERE on the page: pypdf's extraction order scatters running
# headers into the middle of the text, not just the first/last lines.
_REPEAT_FRACTION = 0.4
_MAX_HEADER_LEN = 60

_HYPHEN_BREAK = re.compile(r"([A-Za-z])-\n([a-z])")
_LOWER_TOKEN = re.compile(r"\b[a-z]{6,}\b")
# Short function words allowed as fragments of a glued word ("rightsof" -> rights + of).
_GLUE_STOPWORDS = {"a", "an", "as", "at", "be", "by", "do", "if", "in", "is",
                   "it", "no", "of", "on", "or", "so", "to", "up", "we"}
# Never split before these: a real word wordninja doesn't know is more likely
# ("traceability" -> "trace ability") than glue ending in a suffix-like word.
_SUFFIX_WORDS = {"ability", "able", "ible", "ity", "ment", "ness", "ship", "sion", "tion"}


@dataclass
class CleanResult:
    text: str
    kept_pages: list[int] = field(default_factory=list)
    dropped_pages: dict[int, str] = field(default_factory=dict)  # page -> reason
    headers_removed: list[str] = field(default_factory=list)
    glued_repairs: int = 0


def split_pages(text: str) -> list[tuple[int | None, str]]:
    """Split `[page N]`-marked text into (page_number, page_text) pairs.

    Text without markers (e.g. .md/.txt sources) comes back as one (None, text)
    pseudo-page; page-level cleanup is skipped for it.
    """
    matches = list(_PAGE_MARK.finditer(text))
    if not matches:
        return [(None, text)]
    pages: list[tuple[int | None, str]] = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        pages.append((int(m.group(1)), text[m.end():end].strip("\n")))
    return pages


def join_pages(pages: list[tuple[int | None, str]]) -> str:
    parts = []
    for num, body in pages:
        body = body.strip("\n")
        parts.append(body if num is None else f"[page {num}]\n{body}")
    return "\n\n".join(p for p in parts if p.strip())


def _boilerplate_reason(body: str, position: int, total: int) -> str | None:
    """Classify a page as droppable boilerplate, or return None to keep it."""
    alpha = sum(c.isalpha() for c in body)
    if len(_DOT_LEADER.findall(body)) >= 3 or _TOC_LINE.search(body):
        return "toc"
    if alpha < 80:
        return "near-empty"
    edge = position < 5 or position >= total - 2
    if _COPYRIGHT.search(body) and (edge or alpha < 600):
        return "copyright/front-matter"
    if alpha < 300 and alpha / max(len(body), 1) < 0.35:
        return "low-text-density"
    return None


def _normalize_line(line: str) -> str:
    """Normalize a line for header/footer matching (digits vary per page)."""
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", line.strip().lower()))


def _find_repeating_lines(pages: list[tuple[int | None, str]]) -> set[str]:
    """Normalized short lines that recur on many pages (running headers/footers)."""
    if len(pages) < 4:
        return set()
    counts: dict[str, int] = {}
    for _, body in pages:
        normed = {_normalize_line(ln) for ln in body.splitlines() if ln.strip()}
        for ln in normed:  # counted once per page
            if 0 < len(ln) <= _MAX_HEADER_LEN:
                counts[ln] = counts.get(ln, 0) + 1
    threshold = max(3, int(len(pages) * _REPEAT_FRACTION))
    return {ln for ln, c in counts.items() if c >= threshold}


def _strip_repeating(body: str, repeating: set[str]) -> tuple[str, list[str]]:
    removed: list[str] = []
    kept = []
    for ln in body.splitlines():
        if ln.strip() and _normalize_line(ln) in repeating:
            removed.append(ln.strip())
            continue
        kept.append(ln)
    return "\n".join(kept), removed


def _load_wordninja():
    try:
        import wordninja
        return wordninja
    except ImportError:  # optional dep — degrade gracefully like ocr.py does
        return None


def _repair_glued(text: str, wordninja) -> tuple[str, int]:
    """Conservatively split glued lowercase words ("thatcan" -> "that can").

    Only pure-lowercase alpha tokens are touched (service names like DynamoDB
    have caps/digits and are never modified). A token is split only when
    wordninja does not know it as a single word AND every fragment is either a
    real-looking word (3+ chars) or a common function word.
    """
    repairs = 0

    def fix(m: re.Match) -> str:
        nonlocal repairs
        tok = m.group(0)
        parts = wordninja.split(tok)
        if (
            len(parts) >= 2
            and len(parts) <= 3
            and "".join(parts) == tok
            and parts[-1] not in _SUFFIX_WORDS
            and all(len(p) >= 3 or p in _GLUE_STOPWORDS for p in parts)
        ):
            repairs += 1
            return " ".join(parts)
        return tok

    return _LOWER_TOKEN.sub(fix, text), repairs


def clean_pages(text: str, *, repair_glued: bool = True) -> CleanResult:
    """Run the full cleanup: drop boilerplate pages, strip repeating
    headers/footers, de-hyphenate line breaks, repair glued words."""
    pages = split_pages(text)
    result = CleanResult(text="")

    total = len(pages)
    kept: list[tuple[int | None, str]] = []
    for pos, (num, body) in enumerate(pages):
        reason = _boilerplate_reason(body, pos, total) if num is not None else None
        if reason:
            result.dropped_pages[num] = reason
        else:
            kept.append((num, body))

    repeating = _find_repeating_lines(kept)
    wordninja = _load_wordninja() if repair_glued else None

    cleaned: list[tuple[int | None, str]] = []
    for num, body in kept:
        if repeating:
            body, removed = _strip_repeating(body, repeating)
            result.headers_removed.extend(removed)
        body = _HYPHEN_BREAK.sub(r"\1\2", body)
        if wordninja is not None:
            body, n = _repair_glued(body, wordninja)
            result.glued_repairs += n
        cleaned.append((num, body))

    result.kept_pages = [n for n, _ in cleaned if n is not None]
    result.text = join_pages(cleaned)
    return result
