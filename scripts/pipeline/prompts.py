"""Prompt templates. Grounding lives here: every prompt forbids outside facts."""
from __future__ import annotations

SYSTEM = """You are a careful study-material generator for IT-certification exams.

HARD RULES — follow exactly:
1. Use ONLY the provided SOURCE text. Do not add facts, numbers, examples, or
   service names that are not present in the SOURCE.
2. If the SOURCE lacks enough to make a good item, make FEWER items. Never pad
   with outside knowledge.
3. Copy technical terms, product/service names, and figures EXACTLY as the
   SOURCE spells them. Never substitute synonyms for technical terms.
4. When the SOURCE shows a page marker like "[page 12]", cite it, e.g. "(p.12)".
5. Every item must be answerable and unambiguous. No "all of the above" filler.
6. Ignore page headers/footers, tables of contents, and publication/copyright
   boilerplate. Never make items ABOUT the document itself.
7. Output ONLY the requested Markdown — no preamble, no commentary, no code fences.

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


# --- two-pass prompts ---------------------------------------------------------
# Pass 1 extracts atomic facts (easy, extractive — small models do this well);
# pass 2 writes varied questions from the FACT LIST, never seeing the raw text,
# so question style and source terminology are controlled independently.

FACTS = """Extract up to {n} atomic, testable facts from the SOURCE.

Output ONE fact per line in this exact pipe format, and nothing else:
fact ||| key term ||| page

Rules:
- Each fact is ONE short, self-contained statement that the SOURCE supports.
- key term = the most important term or name in the fact, copied VERBATIM from the SOURCE.
- page = the number from the nearest "[page N]" marker, or ? if unknown.
- Only subject-matter content: skip headings, examples' filler, and anything
  about the document/publisher itself.
- Thin source -> fewer facts. Never pad.

Example (copy this STYLE, not these facts):
The incremental model develops core parts first to reduce development time ||| incremental model ||| 25

SUBJECT: {subject}
SECTION: {section}
SOURCE:
{source}"""

CARDS_FROM_FACTS = """Below are FACTS extracted from study material. Turn them into up to {n} exam flashcards.

Output ONE card per line in one of these two pipe formats, and nothing else:
qa ||| question ||| answer ||| page
cloze ||| complete sentence with the key term wrapped like ==this== ||| key term ||| page

Rules:
- VARY the question style across cards: definition->term ("Which model ...?"),
  term->definition ("What does X require?"), purpose/why ("Why is X performed?"),
  scenario ("When would you use X?"), contrast ("How does X differ from Y?").
- The question must NOT contain its own answer.
- Answers are short and atomic: a term, a name, or one short sentence.
- Copy technical terms EXACTLY as the FACTS spell them.
- A cloze must be a complete sentence with enough context to recall the hidden
  term. NEVER write empty shells like "The concept is ==X==".
- page = the fact's page number.
- At most one card per fact; skip facts that don't make a good card.

Examples (copy this STYLE, not these facts):
qa ||| Which SDLC model develops core parts first to cut development time? ||| The incremental model ||| 25
cloze ||| The ==incremental model== builds core functions first and adds the rest in later versions. ||| incremental model ||| 25

SUBJECT: {subject}
SECTION: {section}
FACTS:
{facts}"""

QUIZ_FROM_FACTS = """Below are FACTS extracted from study material. Write up to {n} multiple-choice questions from them.

Output ONE question per line in this exact format, and nothing else:
question ||| option ;; option ;; *correct option ;; option ||| page

Rules:
- Mark exactly ONE correct option with a leading asterisk (*).
- Build 3-4 plausible distractors from terms in the OTHER facts below; never
  invent nonsense options.
- The question must NOT contain its own answer.
- Copy technical terms EXACTLY as the FACTS spell them.
- page = the fact's page number.

Example (copy this STYLE, not these facts):
Which SDLC model develops core parts first? ||| Waterfall ;; *Incremental model ;; V-model ;; Spiral ||| 25

SUBJECT: {subject}
SECTION: {section}
FACTS:
{facts}"""


def build(artifact: str, subject: str, source: str, n: int) -> str:
    return TEMPLATES[artifact].format(n=n, subject=subject, source=source)


def render_facts(facts: list[tuple[str, str, str]]) -> str:
    """Render parsed (fact, term, page) tuples as the FACTS block for pass 2."""
    lines = []
    for i, (fact, term, page) in enumerate(facts, 1):
        suffix = f" [term: {term}]" if term else ""
        cite = f" (p.{page})" if page else ""
        lines.append(f"{i}. {fact}{suffix}{cite}")
    return "\n".join(lines)


def build_facts(subject: str, section: str, source: str, n: int) -> str:
    return FACTS.format(n=n, subject=subject, section=section or "(whole document)", source=source)


def build_cards_from_facts(subject: str, section: str, facts_block: str, n: int) -> str:
    return CARDS_FROM_FACTS.format(
        n=n, subject=subject, section=section or "(whole document)", facts=facts_block
    )


def build_quiz_from_facts(subject: str, section: str, facts_block: str, n: int) -> str:
    return QUIZ_FROM_FACTS.format(
        n=n, subject=subject, section=section or "(whole document)", facts=facts_block
    )
