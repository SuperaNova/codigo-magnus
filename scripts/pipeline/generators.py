"""Turn a source + backend into an UNVETTED study-note Document on disk."""
from __future__ import annotations

import re
from pathlib import Path

from . import prompts
from .config import REPO_ROOT
from .frontmatter import Document, dumps, new_meta

STUDY_DIR = REPO_ROOT / "study"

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
    output = _strip_code_fence(backend.complete(prompts.SYSTEM, user).strip())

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


def write_inbox(doc: Document, artifact: str, title: str) -> Path:
    subject = doc.meta["subject"]
    out_dir = STUDY_DIR / subject / "_inbox"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{slugify(title)}.{artifact}.md"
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
