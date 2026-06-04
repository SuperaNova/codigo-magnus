"""Turn a source + backend into an UNVETTED study-note Document on disk."""
from __future__ import annotations

import re
from pathlib import Path

from . import prompts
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


def slugify(text: str) -> str:
    text = re.sub(r"[^\w\s-]", "", text.lower()).strip()
    return re.sub(r"[\s_]+", "-", text)[:60] or "untitled"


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
) -> Document:
    if artifact not in prompts.TEMPLATES:
        raise ValueError(
            f"Unknown artifact {artifact!r}; choose from {sorted(prompts.TEMPLATES)}"
        )
    user = prompts.build(artifact, subject, source_text, n)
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
    """Run the deterministic parser/normaliser for the artifact.

    EVERY artifact goes through a parser, so output never depends on the model
    formatting correctly. If parsing yields nothing (model ignored the format), fall
    back to the raw text so content is never silently lost.
    """
    from . import parsers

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


def chunk_text(text: str, chunk_chars: int) -> list[str]:
    """Split text into ~chunk_chars chunks at [page N] boundaries (pages stay whole)."""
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


def _page_range(chunk: str) -> str:
    pages = PAGE_RE.findall(chunk)
    if not pages:
        return "?"
    return pages[0] if pages[0] == pages[-1] else f"{pages[0]}-{pages[-1]}"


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
    chunk_chars: int = 12000,
    max_chunks: int | None = None,
) -> Document:
    """Generate across the WHOLE document by chunking it — one model call per chunk."""
    if artifact not in prompts.TEMPLATES:
        raise ValueError(f"Unknown artifact {artifact!r}; choose from {sorted(prompts.TEMPLATES)}")
    chunks = chunk_text(full_text, chunk_chars)
    if max_chunks:
        chunks = chunks[:max_chunks]
    sections: list[str] = []
    for i, chunk in enumerate(chunks, 1):
        rng = _page_range(chunk)
        print(f"[generate] chunk {i}/{len(chunks)} (pages {rng})...", flush=True)
        user = prompts.build(artifact, subject, chunk, n)
        out = _format_output(artifact, backend.complete(prompts.SYSTEM, user))
        sections.append(f"## Pages {rng}\n\n{out}")

    meta = new_meta(
        subject=subject,
        source=title,
        source_file=str(source_file) if source_file else "",
        generated_by=model_name,
        artifact=artifact,
    )
    meta["tags"] = [f"{subject}/{artifact}", "unvetted"]
    meta["coverage"] = f"full ({len(chunks)} chunks)"
    body = f"# {ARTIFACT_TITLES[artifact]}: {title} (full document)\n\n" + "\n\n".join(sections) + "\n"
    return Document(meta=meta, body=body)
