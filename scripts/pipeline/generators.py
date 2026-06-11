"""Turn a source + backend into an UNVETTED study-note Document on disk.

Cards and quizzes go through the two-pass flow by default:
  cleanup -> structure-aware chunks -> PASS 1 (extract facts) ->
  PASS 2 (write varied questions from the facts) -> document-level quality gate.
Other artifacts (note/mindmap/table) and --single-pass runs use the legacy
one-call-per-chunk flow, still on cleaned, structure-aware chunks.
"""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

from . import chunking, parsers, prompts, quality, textclean
from .config import REPO_ROOT
from .frontmatter import Document, dumps, new_meta

STUDY_DIR = REPO_ROOT / "study"

PAGE_RE = re.compile(r"^\[page (\d+)\]", re.M)

ARTIFACT_TITLES = {
    "cards": "Flashcards",
    "quiz": "Practice quiz",
    "note": "Concept note",
    "mindmap": "Mind map",
    "table": "Comparison table",
}

TWO_PASS_ARTIFACTS = {"cards", "quiz"}


def slugify(text: str) -> str:
    text = re.sub(r"[^\w\s-]", "", text.lower()).strip()
    return re.sub(r"[\s_]+", "-", text)[:60] or "untitled"


def write_inbox(doc: Document, artifact: str, title: str, suffix: str = "") -> Path:
    subject = doc.meta["subject"]
    out_dir = STUDY_DIR / subject / "_inbox"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{slugify(title)}{suffix}.{artifact}.md"
    path.write_text(dumps(doc), encoding="utf-8")
    return path


def _strip_code_fence(text: str) -> str:
    """Some models wrap output in ``` fences despite instructions — strip them."""
    t = text.strip()
    if t.startswith("```"):
        lines = t.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        t = "\n".join(lines)
    return t.strip()


def _format_output(artifact: str, raw: str) -> str:
    """Run the deterministic parser/normaliser for the artifact (legacy single-pass).

    If parsing yields nothing (model ignored the format), fall back to the raw
    text so content is never silently lost.
    """
    text = _strip_code_fence(raw.strip())
    pipeline = {
        "cards": (parsers.parse_cards, parsers.cards_to_markdown),
        "quiz": (parsers.parse_quiz, parsers.quiz_to_markdown),
        "note": (parsers.parse_note, parsers.note_to_markdown),
        "mindmap": (parsers.parse_mindmap, parsers.mindmap_to_markdown),
        "table": (parsers.parse_table, parsers.table_to_markdown),
    }.get(artifact)
    if pipeline:
        parse, render = pipeline
        items = parse(text)
        if items:
            return render(items)
    return text


# --- two-pass machinery ---------------------------------------------------------
def _clamp(v: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, v))


def _two_pass(backend, artifact: str, subject: str, section: str, text: str, cap: int):
    """Facts -> items for one chunk. Budgets scale with content, capped by --n."""
    n_facts = _clamp(len(text) // 600, 4, 20)
    raw = backend.complete(prompts.SYSTEM, prompts.build_facts(subject, section, text, n_facts))
    facts = parsers.parse_facts(_strip_code_fence(raw))
    if not facts:
        return []
    block = prompts.render_facts(facts)
    n_items = _clamp(round(len(facts) * 1.5), 4, cap)
    if artifact == "cards":
        raw2 = backend.complete(
            prompts.SYSTEM, prompts.build_cards_from_facts(subject, section, block, n_items)
        )
        return parsers.parse_typed_cards(_strip_code_fence(raw2))
    raw2 = backend.complete(
        prompts.SYSTEM, prompts.build_quiz_from_facts(subject, section, block, n_items)
    )
    return parsers.parse_quiz(_strip_code_fence(raw2))


def _correct_option(options) -> str:
    return next((text for text, is_correct in options if is_correct), "")


def _gate_artifact(artifact: str, keyed_items, valid_pages):
    """Gate (key, item) pairs document-wide; return ({key: kept items}, report).

    Quiz items are gated through a pseudo qa-card (stem + correct option) so
    one gate covers both artifacts.
    """
    entries = []
    for key, item in keyed_items:
        if artifact == "cards":
            gate_card = item
        else:
            gate_card = parsers.Card(kind="qa", front=item[0], back=_correct_option(item[1]), page=item[2])
        entries.append((key, item, gate_card))
    kept, report = quality.gate([gc for _, _, gc in entries], valid_pages=valid_pages)
    kept_ids = {id(c) for c in kept}
    by_key = defaultdict(list)
    for key, item, gate_card in entries:
        if id(gate_card) in kept_ids:
            by_key[key].append(item)
    return by_key, report


def _render_items(artifact: str, items) -> str:
    if artifact == "cards":
        return parsers.typed_cards_to_markdown(items)
    return parsers.quiz_to_markdown(items)


def _log_cleanup(cleaned: textclean.CleanResult) -> None:
    if cleaned.dropped_pages:
        pages = ", ".join(str(p) for p in sorted(cleaned.dropped_pages))
        print(f"[generate] dropped boilerplate pages: {pages}")
    if cleaned.glued_repairs:
        print(f"[generate] repaired {cleaned.glued_repairs} glued words")


# --- entry points -----------------------------------------------------------------
def generate(
    backend,
    *,
    artifact: str,
    subject: str,
    source_text: str,
    source_file,
    title: str,
    n: int,
    model_name: str,
    two_pass: bool = True,
    repair_glued: bool = True,
) -> Document:
    if artifact not in prompts.TEMPLATES:
        raise ValueError(
            f"Unknown artifact {artifact!r}; choose from {sorted(prompts.TEMPLATES)}"
        )
    cleaned = textclean.clean_pages(source_text, repair_glued=repair_glued)
    _log_cleanup(cleaned)
    text = cleaned.text or source_text
    valid_pages = set(cleaned.kept_pages) or None

    output = ""
    if two_pass and artifact in TWO_PASS_ARTIFACTS:
        items = _two_pass(backend, artifact, subject, title, text, cap=n)
        if items:
            by_key, report = _gate_artifact(artifact, [(0, it) for it in items], valid_pages)
            print(f"[generate] {report.format()}")
            output = _render_items(artifact, by_key.get(0, []))
    if not output:  # two-pass produced nothing (or legacy path) -> single call
        user = prompts.build(artifact, subject, text, n)
        output = _format_output(artifact, backend.complete(prompts.SYSTEM, user))

    meta = new_meta(
        subject=subject,
        source=title,
        source_file=str(source_file) if source_file else "",
        generated_by=model_name,
        artifact=artifact,
    )
    # Invariant: unvetted material is tagged 'unvetted' and must NOT carry the
    # live 'flashcards' review tag (vet.py adds that on approval).
    meta["tags"] = [f"{subject}/{artifact}", "unvetted"]

    body = f"# {ARTIFACT_TITLES[artifact]}: {title}\n\n{output}\n"
    return Document(meta=meta, body=body)


def _section_heading(chunk: chunking.Chunk) -> str:
    if chunk.title:
        return f"{chunk.title} (pp. {chunk.pages})"
    return f"Pages {chunk.pages}"


def generate_full(
    backend,
    *,
    artifact: str,
    subject: str,
    full_text: str,
    source_file,
    title: str,
    n: int,
    model_name: str,
    chunk_min_chars: int = 800,
    chunk_max_chars: int = 8000,
    max_chunks: int | None = None,
    two_pass: bool = True,
    repair_glued: bool = True,
    extraction: str = "text",
    pdf_path: Path | None = None,
) -> Document:
    """Generate across the WHOLE document: cleanup -> topic chunks -> per-chunk calls."""
    if artifact not in prompts.TEMPLATES:
        raise ValueError(f"Unknown artifact {artifact!r}; choose from {sorted(prompts.TEMPLATES)}")

    cleaned = textclean.clean_pages(full_text, repair_glued=repair_glued)
    _log_cleanup(cleaned)
    chunks = chunking.chunk_document(
        cleaned.text or full_text,
        subject=subject,
        source_file=str(source_file or ""),
        extraction=extraction,
        pdf_path=pdf_path,
        doc_title=title,
        min_chars=chunk_min_chars,
        max_chars=chunk_max_chars,
    )
    if max_chunks:
        chunks = chunks[:max_chunks]
    valid_pages = set(cleaned.kept_pages) or None
    use_two_pass = two_pass and artifact in TWO_PASS_ARTIFACTS

    sections: list[str] = []
    report = None
    if use_two_pass:
        keyed_items = []
        for i, chunk in enumerate(chunks, 1):
            label = chunk.title or f"pages {chunk.pages}"
            print(f"[generate] chunk {i}/{len(chunks)} ({label})...", flush=True)
            for item in _two_pass(backend, artifact, subject, chunk.title, chunk.text, cap=n):
                keyed_items.append((i - 1, item))
        if keyed_items:
            by_chunk, report = _gate_artifact(artifact, keyed_items, valid_pages)
            print(f"[generate] {report.format()}")
            for idx, chunk in enumerate(chunks):
                items = by_chunk.get(idx)
                if items:
                    sections.append(f"## {_section_heading(chunk)}\n\n{_render_items(artifact, items)}")
        else:
            print("[generate] two-pass produced no items — falling back to single-pass")
            use_two_pass = False
    if not use_two_pass:
        for i, chunk in enumerate(chunks, 1):
            print(f"[generate] chunk {i}/{len(chunks)} (pages {chunk.pages})...", flush=True)
            user = prompts.build(artifact, subject, chunk.text, n)
            out = _format_output(artifact, backend.complete(prompts.SYSTEM, user))
            sections.append(f"## {_section_heading(chunk)}\n\n{out}")

    meta = new_meta(
        subject=subject,
        source=title,
        source_file=str(source_file) if source_file else "",
        generated_by=model_name,
        artifact=artifact,
    )
    meta["tags"] = [f"{subject}/{artifact}", "unvetted"]
    meta["coverage"] = f"full ({len(chunks)} chunks)"
    if report is not None:
        meta["quality"] = report.format().removeprefix("quality: ")
    body = f"# {ARTIFACT_TITLES[artifact]}: {title} (full document)\n\n" + "\n\n".join(sections) + "\n"
    return Document(meta=meta, body=body)


def chunk_text(text: str, chunk_chars: int) -> list[str]:
    """Legacy: split text into ~chunk_chars chunks at [page N] boundaries."""
    blocks = [b for b in re.split(r"(?=^\[page \d+\])", text, flags=re.M) if b.strip()]
    if not blocks:
        blocks = [text]
    chunks: list[str] = []
    cur: list[str] = []
    cur_len = 0
    for b in blocks:
        if cur and cur_len + len(b) > chunk_chars:
            chunks.append("".join(cur))
            cur, cur_len = [], 0
        cur.append(b)
        cur_len += len(b)
    if cur:
        chunks.append("".join(cur))
    return chunks
