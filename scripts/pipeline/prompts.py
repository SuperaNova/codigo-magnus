"""Prompt templates. Grounding lives here: every prompt forbids outside facts."""
from __future__ import annotations

SYSTEM = """You are a careful study-material generator for IT-certification exams.

HARD RULES — follow exactly:
1. Use ONLY the provided SOURCE text. Do not add facts, numbers, examples, or
   service names that are not present in the SOURCE.
2. If the SOURCE lacks enough to make a good item, make FEWER items. Never pad
   with outside knowledge.
3. Prefer wording close to the SOURCE. Favour extractive and cloze phrasing.
4. When the SOURCE shows a page marker like "[page 12]", cite it, e.g. "(p.12)".
5. Every item must be answerable and unambiguous. No "all of the above" filler.
6. Output ONLY the requested Markdown — no preamble, no commentary, no code fences.

Everything you produce is UNVETTED and will be checked by a human against the
SOURCE before use, so faithfulness matters more than volume."""

CARDS = """Create up to {n} spaced-repetition flashcards from the SOURCE.

One card per line, Obsidian Spaced Repetition syntax:
- Inline:  Question :: Answer
- Cloze:   The <concept> in {subject} is ==<exact term from SOURCE>==.

Output only the card lines. Keep answers short and exact. Append a page cite when
known, e.g. "... :: <answer> (p.12)".

SUBJECT: {subject}
SOURCE:
{source}"""

QUIZ = """Create {n} multiple-choice questions from the SOURCE.

Format per question (Markdown):
**Q{{i}}.** <question>
- [ ] option
- [ ] option
- [x] correct option
- [ ] option
> Why: <one-line justification grounded in the SOURCE, with page cite if known>

Exactly one correct option each. Distractors must be plausible and drawn from the
SOURCE's domain — never nonsense.

SUBJECT: {subject}
SOURCE:
{source}"""

NOTE = """Write a concise synthesis note on the main concept(s) in the SOURCE.

Structure (Markdown):
## <concept>
- 3-7 bullets capturing key facts, faithful to the SOURCE, page cites where useful.

Then a "## Cards" section with 3-6 cloze/inline cards (same syntax as flashcards)
covering the most testable facts.

SUBJECT: {subject}
SOURCE:
{source}"""

MINDMAP = """Produce a Markmap-compatible Markdown outline (a mind map) of the
SOURCE's structure.

Nested Markdown headings and bullets only: one root "# <topic>", then "## branch"
subtopics, then "- leaf" facts. Keep leaves short. Do not invent branches the
SOURCE does not support.

SUBJECT: {subject}
SOURCE:
{source}"""

TABLE = """Extract a comparison table from the SOURCE.

If the SOURCE maps a concept to products/services, produce a Markdown table with a
"Concept" column and one column per platform that appears in the SOURCE. Only fill
cells supported by the SOURCE; use "—" for unknown cells rather than guessing.

After the table, add cloze cards (one per filled non-Concept cell):
"On <platform>, <concept> is provided by ==<service>==. (p.X)"

SUBJECT: {subject}
SOURCE:
{source}"""

TEMPLATES = {
    "cards": CARDS,
    "quiz": QUIZ,
    "note": NOTE,
    "mindmap": MINDMAP,
    "table": TABLE,
}


def build(artifact: str, subject: str, source: str, n: int) -> str:
    return TEMPLATES[artifact].format(n=n, subject=subject, source=source)
