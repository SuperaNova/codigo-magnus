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

CARDS = """Create up to {n} exam flashcards from the SOURCE.

Output ONE card per line in this exact pipe format, and nothing else:
question ||| answer ||| page

Rules:
- The question and answer MUST be different. NEVER repeat the question as the answer.
- The answer is the short testable fact (a term, name, or one short sentence).
- page = the number from the nearest "[page N]" marker, or ? if unknown.
- No headings, numbering, bullets, labels, or commentary — only "a ||| b ||| c" lines.

Examples (copy this STYLE, not these facts):
When was software engineering first introduced as a concept? ||| The 1950s ||| 21
Which SDLC model develops core parts first to cut development time? ||| The incremental model ||| 25
What does the Single Responsibility Principle (SRP) require? ||| A class should have only one reason to change ||| 70

SUBJECT: {subject}
SOURCE:
{source}"""

QUIZ = """Create {n} multiple-choice questions from the SOURCE.

Output ONE question per line in this exact format, and nothing else:
question ||| option ;; option ;; *correct option ;; option ||| page

Rules:
- Mark exactly ONE correct option with a leading asterisk (*).
- Give 3-4 plausible options drawn from the SOURCE's domain; never nonsense.
- page = the number from the nearest "[page N]" marker, or ? if unknown.
- No headings, numbering, or commentary — only the pipe lines.

Example (copy this STYLE, not these facts):
Which SDLC model develops core parts first? ||| Waterfall ;; *Incremental model ;; V-model ;; Spiral ||| 25

SUBJECT: {subject}
SOURCE:
{source}"""

NOTE = """Extract the key testable facts from the SOURCE as a study note.

Output ONE fact per line in this exact format, and nothing else:
fact ||| page

Rules:
- Each fact is one short, self-contained statement, faithful to the SOURCE.
- page = the number from the nearest "[page N]" marker, or ? if unknown.
- No headings, numbering, bullets, or commentary — only "fact ||| page" lines.

Example (copy this STYLE, not these facts):
The incremental model develops core parts first to reduce development time ||| 25

SUBJECT: {subject}
SOURCE:
{source}"""

MINDMAP = """Outline the SOURCE's structure as a mind map.

Output ONE node per line in this exact format, and nothing else:
depth ||| text

Rules:
- depth is an integer: 0 = the root topic, 1 = a main branch, 2 = a sub-point, etc.
- Exactly one depth-0 root line. Keep text short. Only branches the SOURCE supports.
- No commentary — only "depth ||| text" lines.

Example (copy this STYLE, not these facts):
0 ||| Software Development
1 ||| SDLC models
2 ||| Waterfall
2 ||| Incremental
1 ||| Testing

SUBJECT: {subject}
SOURCE:
{source}"""

TABLE = """Extract a comparison table from the SOURCE.

Output these lines and nothing else — a HEADER line, then one ROW line per concept:
HEADER ||| Concept ||| (one column name per platform found in the SOURCE)
ROW ||| concept ||| value ||| value ||| ...

Rules:
- Columns = only the platforms that appear in the SOURCE. Use - for an unknown cell.
- No commentary — only HEADER and ROW lines.

Example (copy this STYLE, not these facts):
HEADER ||| Concept ||| AWS ||| Azure ||| GCP
ROW ||| Object storage ||| Amazon S3 ||| Blob Storage ||| Cloud Storage
ROW ||| Block storage ||| EBS ||| Managed Disks ||| Persistent Disk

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
