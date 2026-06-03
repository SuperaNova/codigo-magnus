"""Minimal YAML front-matter read/write for study notes.

A note is `---\\n<yaml>\\n---\\n<body>`. We keep this dependency-light (PyYAML only)
so the vetting tools run without the generation dependencies installed.
"""
from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

FM_DELIM = "---"


@dataclass
class Document:
    meta: dict[str, Any]
    body: str
    path: Path | None = None

    @property
    def status(self) -> str:
        return str(self.meta.get("status", "unvetted"))

    @property
    def is_vetted(self) -> bool:
        return self.status == "vetted"


def parse(text: str, path: Path | None = None) -> Document:
    """Parse front-matter + body. Files without front-matter parse as all-body."""
    if text.startswith(FM_DELIM):
        parts = text.split(FM_DELIM, 2)
        if len(parts) >= 3:
            meta = yaml.safe_load(parts[1]) or {}
            if not isinstance(meta, dict):
                meta = {}
            body = parts[2].lstrip("\n")
            return Document(meta=meta, body=body, path=path)
    return Document(meta={}, body=text, path=path)


def load(path: Path) -> Document:
    return parse(path.read_text(encoding="utf-8"), path=path)


def dumps(doc: Document) -> str:
    fm = yaml.safe_dump(doc.meta, sort_keys=False, allow_unicode=True).strip()
    return f"{FM_DELIM}\n{fm}\n{FM_DELIM}\n\n{doc.body.rstrip()}\n"


def new_meta(
    *,
    subject: str,
    source: str,
    source_file: str,
    generated_by: str,
    artifact: str,
) -> dict[str, Any]:
    """Default front-matter for freshly generated (UNVETTED) material."""
    today = _dt.date.today().isoformat()
    return {
        "subject": subject,
        "artifact": artifact,
        "source": source or "",
        "source_file": source_file or "",
        "generated_by": generated_by,
        "generated_on": today,
        "status": "unvetted",
        "vetted_by": "",
        "vetted_on": "",
        "tags": [subject],
    }
