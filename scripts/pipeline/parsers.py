"""Deterministic parsers: turn loose LLM output into clean study Markdown.

Small models format inconsistently, so we ask them for a simple delimited format
(`question ||| answer ||| page`) and normalise it HERE — stripping leaked labels,
dropping duplicate/empty/Q==A cards, and emitting valid Obsidian Spaced Repetition
inline cards. The parser makes the output reliable regardless of model sloppiness.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

DELIM = "|||"

# leading junk to strip: bullets, numbering, or leaked "Inline:/Cloze:/Card:" labels
_PREFIX = re.compile(r"^\s*(?:[-*]\s*)?(?:\d+[.)]\s*)?(?:(?:inline|cloze|card)\s*[:.]\s*)?", re.I)
_PLACEHOLDER = re.compile(r"^<(.+)>$")
_TRAILING_PAGE = re.compile(r"\(?\s*p\.?\s*(\d+(?:\s*[-–]\s*\d+)?)\s*\)?\s*$", re.I)
_PAGENUM = re.compile(r"\d+(?:\s*[-–]\s*\d+)?")


def _clean(s: str) -> str:
    s = s.strip().strip('"').strip("`").strip()
    m = _PLACEHOLDER.match(s)  # strip stray "<concept>" placeholder brackets
    if m:
        s = m.group(1).strip()
    return re.sub(r"\s+", " ", s).strip()


def _fields(line: str) -> list[str]:
    """Split on the delimiter, dropping leading empty fields (handles `||| a ||| b`)."""
    parts = [p.strip() for p in line.split(DELIM)]
    while len(parts) > 1 and not parts[0]:
        parts.pop(0)
    return parts


def parse_cards(raw: str) -> list[tuple[str, str, str]]:
    """Return (question, answer, page) cards from delimited (or legacy `::`) output."""
    cards: list[tuple[str, str, str]] = []
    seen: set[tuple[str, str]] = set()
    for line in raw.splitlines():
        line = _PREFIX.sub("", line.strip())
        if DELIM in line:
            parts = _fields(line)
            if len(parts) < 2:
                continue
            q, a = parts[0], parts[1]
            page_src = parts[2] if len(parts) > 2 else ""
        elif "::" in line:  # tolerate the model reverting to "Q :: A (p.N)"
            q, _, a = line.partition("::")
            page_src = ""
        else:
            continue

        q, a = _clean(q), _clean(a)
        m = _TRAILING_PAGE.search(a)  # pull a trailing "(p.N)" off the answer
        if m:
            a = a[: m.start()].strip()
            page = m.group(1)
        else:
            pm = _PAGENUM.search(page_src)
            page = pm.group(0) if pm else ""
        page = re.sub(r"\s*[-–]\s*", "-", page)

        if not q or not a or q.lower() == a.lower():  # drop empty + duplicate-as-answer
            continue
        key = (q.lower(), a.lower())
        if key in seen:  # drop repeated cards
            continue
        seen.add(key)
        cards.append((q, a, page))
    return cards


def cards_to_markdown(cards: list[tuple[str, str, str]]) -> str:
    """Render cards as Obsidian Spaced Repetition inline cards: `Q :: A (p.N)`."""
    out = []
    for q, a, page in cards:
        cite = f" (p.{page})" if page else ""
        out.append(f"{q} :: {a}{cite}")
    return "\n".join(out)


# --- quiz (multiple choice) -------------------------------------------------
def parse_quiz(raw: str) -> list[tuple[str, list[tuple[str, bool]], str]]:
    """Parse `question ||| opt ;; *correct ;; opt ||| page` lines into MCQs."""
    items = []
    for line in raw.splitlines():
        line = _PREFIX.sub("", line.strip())
        if DELIM not in line:
            continue
        parts = _fields(line)
        if len(parts) < 2:
            continue
        q = _clean(parts[0])
        page_src = parts[2] if len(parts) > 2 else ""
        options: list[tuple[str, bool]] = []
        correct_found = False
        for opt in parts[1].split(";;"):
            opt = opt.strip()
            marked = opt.startswith("*")
            if marked:
                opt = opt[1:].strip()
            opt = _clean(opt)
            if not opt:
                continue
            is_correct = marked and not correct_found
            correct_found = correct_found or is_correct
            options.append((opt, is_correct))
        if not q or len(options) < 2 or not correct_found:
            continue
        pm = _PAGENUM.search(page_src)
        items.append((q, options, pm.group(0) if pm else ""))
    return items


def quiz_to_markdown(items) -> str:
    out = []
    for i, (q, options, page) in enumerate(items, 1):
        cite = f"  (p.{page})" if page else ""
        out.append(f"**Q{i}.** {q}{cite}")
        for text, is_correct in options:
            out.append(f"- [{'x' if is_correct else ' '}] {text}")
        out.append("")
    return "\n".join(out).strip()


# --- note (key facts) -------------------------------------------------------
def parse_note(raw: str) -> list[tuple[str, str]]:
    """Parse `fact ||| page` lines into deduped (fact, page) bullets."""
    facts, seen = [], set()
    for line in raw.splitlines():
        line = _PREFIX.sub("", line.strip())
        if DELIM not in line:
            continue
        parts = _fields(line)
        fact = _clean(parts[0])
        page_src = parts[1] if len(parts) > 1 else ""
        m = _TRAILING_PAGE.search(fact)
        if m:
            fact, page = fact[: m.start()].strip(), m.group(1)
        else:
            pm = _PAGENUM.search(page_src)
            page = pm.group(0) if pm else ""
        if not fact or fact.lower() in seen:
            continue
        seen.add(fact.lower())
        facts.append((fact, page))
    return facts


def note_to_markdown(facts) -> str:
    return "\n".join(f"- {fact}" + (f" (p.{page})" if page else "") for fact, page in facts)


# --- mindmap (markmap outline) ----------------------------------------------
def parse_mindmap(raw: str) -> list[tuple[int, str]]:
    """Parse `depth ||| text` lines into (depth, text) nodes."""
    nodes = []
    for line in raw.splitlines():
        line = _PREFIX.sub("", line.strip())
        if DELIM not in line:
            continue
        parts = _fields(line)
        if len(parts) < 2:
            continue
        dm = re.match(r"\d+", parts[0])
        text = _clean(parts[1])
        if not dm or not text:
            continue
        nodes.append((int(dm.group(0)), text))
    return nodes


def mindmap_to_markdown(nodes) -> str:
    out = []
    for depth, text in nodes:
        if depth <= 0:
            out.append(f"# {text}")
        elif depth == 1:
            out.append(f"## {text}")
        else:
            out.append("  " * (depth - 2) + f"- {text}")
    return "\n".join(out)


# --- table (comparison) -----------------------------------------------------
def parse_table(raw: str):
    """Parse HEADER/ROW lines into (header, rows). Returns None if unusable."""
    header, rows = None, []
    for line in raw.splitlines():
        line = _PREFIX.sub("", line.strip())
        if DELIM not in line:
            continue
        parts = _fields(line)
        tag = parts[0].strip().lower()
        if tag.startswith("header"):
            header = [_clean(c) for c in parts[1:]]
        elif tag.startswith("row"):
            rows.append([_clean(c) for c in parts[1:]])
        else:  # untagged: first qualifying line is the header, the rest are rows
            cells = [_clean(c) for c in parts]
            if header is None:
                header = cells
            else:
                rows.append(cells)
    if not header or not rows:
        return None
    return (header, rows)


def table_to_markdown(table) -> str:
    header, rows = table
    width = len(header)

    def render(cells):
        cells = [c if c else "-" for c in (cells + ["-"] * width)[:width]]
        return "| " + " | ".join(cells) + " |"

    lines = [render(header), "| " + " | ".join(["---"] * width) + " |"]
    lines += [render(r) for r in rows]
    return "\n".join(lines)


# --- facts (two-pass, pass 1) -------------------------------------------------
def _page_of(text: str, page_src: str) -> tuple[str, str]:
    """Pull a trailing "(p.N)" off `text`, else read a page number from `page_src`."""
    m = _TRAILING_PAGE.search(text)
    if m:
        return text[: m.start()].strip(), re.sub(r"\s*[-–]\s*", "-", m.group(1))
    pm = _PAGENUM.search(page_src)
    page = re.sub(r"\s*[-–]\s*", "-", pm.group(0)) if pm else ""
    return text, page


def parse_facts(raw: str) -> list[tuple[str, str, str]]:
    """Parse `fact ||| exact_term ||| page` lines into (fact, term, page)."""
    facts: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    for line in raw.splitlines():
        line = _PREFIX.sub("", line.strip())
        if DELIM not in line:
            continue
        parts = _fields(line)
        fact = _clean(parts[0])
        term = _clean(parts[1]) if len(parts) > 1 else ""
        page_src = parts[2] if len(parts) > 2 else ""
        if term and _PAGENUM.fullmatch(term):  # 2-field variant: `fact ||| 25`
            page_src, term = term, ""
        fact, page = _page_of(fact, page_src)
        if not fact or fact.lower() in seen:
            continue
        seen.add(fact.lower())
        facts.append((fact, term, page))
    return facts


# --- typed cards (two-pass, pass 2): qa + cloze ---------------------------------
CLOZE_MARK = re.compile(r"==([^=]+?)==")

_QA_KINDS = {"qa", "q", "card", "inline", "basic"}
_CLOZE_KINDS = {"cloze", "c", "gap"}


@dataclass
class Card:
    kind: str   # "qa" | "cloze"
    front: str  # question (qa) or the full sentence with ==term== (cloze)
    back: str   # answer (qa) or the hidden term (cloze)
    page: str = ""


def parse_typed_cards(raw: str) -> list[Card]:
    """Parse `type ||| front ||| back ||| page` lines; the type is optional.

    Lines containing an ==highlight== are treated as cloze even when untyped.
    A cloze whose sentence lacks the highlight but whose term appears verbatim
    gets the highlight inserted deterministically.
    """
    cards: list[Card] = []
    for line in raw.splitlines():
        line = _PREFIX.sub("", line.strip())
        if DELIM not in line:
            continue
        parts = _fields(line)
        kind = parts[0].strip().lower()
        if kind in _QA_KINDS:
            kind, parts = "qa", parts[1:]
        elif kind in _CLOZE_KINDS:
            kind, parts = "cloze", parts[1:]
        else:
            kind = "cloze" if CLOZE_MARK.search(parts[0]) else "qa"
        if not parts:
            continue

        front = _clean(parts[0])
        back = _clean(parts[1]) if len(parts) > 1 else ""
        page_src = parts[2] if len(parts) > 2 else ""
        front, fpage = _page_of(front, "")
        back, page = _page_of(back, page_src)
        page = page or fpage

        if kind == "cloze":
            if not CLOZE_MARK.search(front):
                if back and back.lower() in front.lower():
                    i = front.lower().index(back.lower())
                    front = f"{front[:i]}=={front[i:i + len(back)]}=={front[i + len(back):]}"
                else:
                    continue  # unfixable cloze — no highlight and no locatable term
            if not back:
                back = CLOZE_MARK.search(front).group(1).strip()
        elif not front or not back or front.lower() == back.lower():
            continue
        cards.append(Card(kind=kind, front=front, back=back, page=page))
    return cards


def typed_cards_to_markdown(cards: list[Card]) -> str:
    """Render qa cards as `Q :: A` and cloze cards as their ==highlighted== line."""
    out = []
    for c in cards:
        cite = f" (p.{c.page})" if c.page else ""
        if c.kind == "cloze":
            out.append(f"{c.front}{cite}")
        else:
            out.append(f"{c.front} :: {c.back}{cite}")
    return "\n".join(out)
