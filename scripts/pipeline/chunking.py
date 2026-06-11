"""Structure-aware chunking: split source text into topic sections, not byte windows.

A Chunk is one topic-coherent slice of the source with its section title path
and page range attached. Chunks are the unit fed to generation, and the same
records are what a future vector index will embed — keep the schema stable.

Heading detection is two-tier:
  1. PDFs with a text layer: PyMuPDF font sizes (headings are bigger/bolder).
     PyMuPDF is optional (it ships with the OCR extras) — missing import or a
     scanned PDF falls through to tier 2.
  2. Anything else (OCR text, .md, .txt): line heuristics — markdown #'s,
     numbered headings ("3.2 Coupling"), short ALL-CAPS lines.
If neither tier finds enough headings, we fall back to page-window packing so
behaviour degrades to the old chunker rather than failing.

Debug entry (prints the section map for a source):
    cd scripts && python -m pipeline.chunking ../sources/topcit/01*.pdf
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from . import textclean

# --- regex-tier heading patterns ---------------------------------------------
_MD_HEADING = re.compile(r"^(#{1,6})\s+(\S.*)$")
_NUMBERED = re.compile(r"^(\d+(?:\.\d+)*)[.)]?\s+([A-Z0-9]\S*.*)$")
_LETTERED = re.compile(r"^[A-Z]\)\s*(\S.*)$")  # "A) Overview of software reuse"
_ALL_CAPS = re.compile(r"^[A-Z][A-Z0-9 &/\-:()]{4,70}$")
_MAX_HEADING_LEN = 80

# Tier-1 headings must be this much larger than body text (or bold at body size).
_SIZE_RATIO = 1.15


@dataclass
class Chunk:
    """One topic-coherent slice of a source document (future embedding record)."""

    chunk_id: str
    text: str                       # includes [page N] markers
    title_path: tuple[str, ...]
    pages: str                      # "25-29" (or "?" when the source has no pages)
    subject: str
    source_file: str
    extraction: str                 # "text" | "ocr" | "md"

    @property
    def title(self) -> str:
        # ASCII separator: titles get print()ed on Windows consoles (cp1252).
        return " > ".join(self.title_path) if self.title_path else ""

    def to_record(self) -> dict:
        """Flat dict for a future vector index (LanceDB) — one row per chunk."""
        return {
            "chunk_id": self.chunk_id,
            "text": self.text,
            "title": self.title,
            "pages": self.pages,
            "subject": self.subject,
            "source_file": self.source_file,
            "extraction": self.extraction,
        }


# --- tier 1: font-based headings from the PDF itself ---------------------------
def _norm_heading(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def pdf_headings(pdf_path: Path) -> dict[int, dict[str, int]]:
    """Map page number -> {normalized heading text: level} using font sizes.

    Returns {} when PyMuPDF is unavailable or the PDF has no usable text layer.
    """
    try:
        import fitz
    except ImportError:
        return {}
    try:
        doc = fitz.open(str(pdf_path))
    except Exception:
        return {}

    # First pass: find the body text size (mode of span sizes weighted by length).
    size_weight: Counter[float] = Counter()
    lines: list[tuple[int, str, float, bool]] = []  # (page, text, max_size, bold)
    for pno, page in enumerate(doc, start=1):
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                spans = line.get("spans", [])
                text = "".join(s.get("text", "") for s in spans).strip()
                if not text:
                    continue
                max_size = max(round(s.get("size", 0), 1) for s in spans)
                bold = all(s.get("flags", 0) & 16 for s in spans)
                for s in spans:
                    size_weight[round(s.get("size", 0), 1)] += len(s.get("text", ""))
                lines.append((pno, text, max_size, bold))
    doc.close()
    if not size_weight:
        return {}
    body_size = size_weight.most_common(1)[0][0]

    # Second pass: short, big/bold lines are headings; rank sizes into levels.
    candidates = [
        (pno, text, size)
        for pno, text, size, bold in lines
        if len(text) <= _MAX_HEADING_LEN
        and not text.rstrip().endswith((".", ",", ";", ":"))
        and re.search(r"[A-Za-z]{3}", text)
        and not re.fullmatch(r"[\d\s.\-–]+", text)
        and (size >= body_size * _SIZE_RATIO or (bold and size >= body_size))
    ]

    # A "heading" that recurs on 3+ pages is a running header (e.g. the book
    # title printed big on every page), not document structure — drop it.
    pages_of: dict[str, set[int]] = {}
    for pno, text, _ in candidates:
        pages_of.setdefault(_norm_heading(text), set()).add(pno)
    candidates = [
        (pno, text, size)
        for pno, text, size in candidates
        if len(pages_of[_norm_heading(text)]) < 3
    ]

    sizes = sorted({size for _, _, size in candidates}, reverse=True)
    level_of = {s: min(i + 1, 2) for i, s in enumerate(sizes)}  # cap at 2 levels

    result: dict[int, dict[str, int]] = {}
    for pno, text, size in candidates:
        result.setdefault(pno, {})[_norm_heading(text)] = level_of[size]
    return result


# --- tier 2: line heuristics ----------------------------------------------------
def _heuristic_heading(line: str) -> tuple[str, int] | None:
    """Return (title, level) if the line looks like a heading, else None."""
    line = line.strip()
    if not line or len(line) > _MAX_HEADING_LEN:
        return None
    m = _MD_HEADING.match(line)
    if m:
        return m.group(2).strip(), min(len(m.group(1)), 2)
    m = _NUMBERED.match(line)
    if m and not line.rstrip().endswith((".", ",", ";")) and re.search(r"[A-Za-z]{3}", m.group(2)):
        return line, min(m.group(1).count(".") + 1, 2)
    m = _LETTERED.match(line)
    if m and not line.rstrip().endswith((".", ",", ";")) and re.search(r"[A-Za-z]{3}", m.group(1)):
        return line, 2
    if _ALL_CAPS.match(line) and sum(c.isalpha() for c in line) >= 5:
        return line.title(), 1
    return None


def _repeat_key(title: str) -> str:
    """Key for spotting the same 'heading' recurring across pages (running headers)."""
    return re.sub(r"\d+", "", _norm_heading(title))


def _banned_heuristic_headings(pages: list[tuple[int | None, str]]) -> set[str]:
    """Heuristic headings whose normalized text recurs on 3+ pages are running
    headers (OCR spells them slightly differently each page, so the textclean
    line-stripper can miss them)."""
    seen_pages: dict[str, set[int | None]] = {}
    for num, body in pages:
        for line in body.splitlines():
            h = _heuristic_heading(line.strip())
            if h:
                seen_pages.setdefault(_repeat_key(h[0]), set()).add(num)
    return {k for k, p in seen_pages.items() if len(p) >= 3}


# --- section building -----------------------------------------------------------
@dataclass
class _Section:
    title_path: tuple[str, ...]
    parts: list[tuple[int | None, list[str]]] = field(default_factory=list)  # (page, lines)

    def add(self, page: int | None, line: str) -> None:
        if not self.parts or self.parts[-1][0] != page:
            self.parts.append((page, []))
        self.parts[-1][1].append(line)

    @property
    def text(self) -> str:
        out = []
        for page, lines in self.parts:
            body = "\n".join(lines).strip("\n")
            if not body.strip():
                continue
            out.append(body if page is None else f"[page {page}]\n{body}")
        return "\n\n".join(out)

    @property
    def pages(self) -> list[int]:
        return [p for p, _ in self.parts if p is not None]


def _page_range(pages: list[int]) -> str:
    if not pages:
        return "?"
    return str(pages[0]) if pages[0] == pages[-1] else f"{pages[0]}-{pages[-1]}"


def _build_sections(
    pages: list[tuple[int | None, str]],
    fitz_headings: dict[int, dict[str, int]],
    doc_title: str,
) -> list[_Section]:
    use_fitz = sum(len(v) for v in fitz_headings.values()) >= 3
    banned = set() if use_fitz else _banned_heuristic_headings(pages)
    title_stack: list[str] = []
    sections: list[_Section] = [_Section(title_path=(doc_title,) if doc_title else ())]

    for page_num, body in pages:
        page_heads = fitz_headings.get(page_num or -1, {})
        for line in body.splitlines():
            heading: tuple[str, int] | None = None
            stripped = line.strip()
            if use_fitz:
                norm = _norm_heading(stripped)
                if norm and len(stripped) <= _MAX_HEADING_LEN and norm in page_heads:
                    heading = (stripped, page_heads[norm])
            else:
                heading = _heuristic_heading(stripped)
                if heading and _repeat_key(heading[0]) in banned:
                    heading = None

            if heading:
                title, level = heading
                title_stack = title_stack[: level - 1] + [title]
                sections.append(_Section(title_path=tuple(title_stack)))
            else:
                sections[-1].add(page_num, line)
    return [s for s in sections if s.text.strip()]


def _merge_small(sections: list[_Section], min_chars: int) -> list[_Section]:
    """Fold sections below min_chars into the next one (or previous, at the end)."""
    merged: list[_Section] = []
    pending: list[_Section] = []
    for sec in sections:
        if len(sec.text) < min_chars:
            pending.append(sec)
            continue
        if pending:  # small sections join the next big one (in order); its title wins
            sec.parts = [part for p in pending for part in p.parts] + sec.parts
            pending = []
        merged.append(sec)
    if pending:  # trailing smalls: append to the last big section
        if merged:
            for p in pending:
                merged[-1].parts.extend(p.parts)
        else:
            merged = pending
    return merged


def _split_large(text: str, max_chars: int, overlap: int = 200) -> list[str]:
    """Split an oversized section at paragraph boundaries with a little overlap."""
    paras = []
    for p in re.split(r"\n\s*\n", text):
        if not p.strip():
            continue
        if len(p) > max_chars:  # giant unbroken paragraph: fall back to sentences
            paras.extend(_pack_sentences(p, max_chars))
        else:
            paras.append(p)
    out: list[str] = []
    cur = ""
    for p in paras:
        if cur and len(cur) + len(p) + 2 > max_chars:
            out.append(cur)
            cur = cur[-overlap:].split("\n")[-1] + "\n\n" if overlap else ""
        cur = f"{cur}{p}\n\n"
    if cur.strip():
        out.append(cur)
    return [c.strip() for c in out] or [text]


def _pack_sentences(text: str, max_chars: int) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text)
    out: list[str] = []
    cur = ""
    for s in parts:
        if cur and len(cur) + len(s) + 1 > max_chars:
            out.append(cur)
            cur = ""
        cur = f"{cur}{s} "
    if cur.strip():
        out.append(cur.strip())
    return out or [text]


def chunk_document(
    text: str,
    *,
    subject: str,
    source_file: str = "",
    extraction: str = "text",
    pdf_path: Path | None = None,
    doc_title: str = "",
    min_chars: int = 800,
    max_chars: int = 8000,
) -> list[Chunk]:
    """Turn cleaned `[page N]`-marked text into topic-coherent Chunk records."""
    pages = textclean.split_pages(text)
    fitz_headings = pdf_headings(pdf_path) if pdf_path else {}
    sections = _build_sections(pages, fitz_headings, doc_title)

    # No structure found at all -> degrade to page-window packing (old behaviour).
    intro_paths = ((), (doc_title,) if doc_title else ())
    found_headings = any(s.title_path not in intro_paths for s in sections)
    if not found_headings and sum(len(s.text) for s in sections) > max_chars:
        sections = _pack_pages(pages, max_chars, doc_title)
    sections = _merge_small(sections, min_chars)

    chunks: list[Chunk] = []
    for sec in sections:
        pieces = _split_large(sec.text, max_chars)
        for i, piece in enumerate(pieces):
            title_path = sec.title_path
            if len(pieces) > 1 and title_path:
                title_path = title_path[:-1] + (f"{title_path[-1]} (part {i + 1})",)
            page_nums = [int(p) for p in re.findall(r"\[page (\d+)\]", piece)] or sec.pages
            cid = hashlib.sha1(
                f"{source_file}|{_page_range(page_nums)}|{piece[:120]}".encode()
            ).hexdigest()[:16]
            chunks.append(
                Chunk(
                    chunk_id=cid,
                    text=piece,
                    title_path=title_path,
                    pages=_page_range(page_nums),
                    subject=subject,
                    source_file=str(source_file),
                    extraction=extraction,
                )
            )
    return chunks


def _pack_pages(
    pages: list[tuple[int | None, str]], max_chars: int, doc_title: str
) -> list[_Section]:
    sections = [_Section(title_path=(doc_title,) if doc_title else ())]
    size = 0
    for num, body in pages:
        if size and size + len(body) > max_chars:
            sections.append(_Section(title_path=sections[0].title_path))
            size = 0
        for line in body.splitlines():
            sections[-1].add(num, line)
        size += len(body)
    return sections


# --- debug entry: print the section map for a source ----------------------------
if __name__ == "__main__":  # pragma: no cover
    import argparse

    from . import sources

    ap = argparse.ArgumentParser(description="Inspect cleanup + chunking for a source file.")
    ap.add_argument("source", type=Path)
    ap.add_argument("--no-repair", action="store_true", help="skip glued-word repair")
    args = ap.parse_args()

    raw = sources.extract_text(args.source, max_chars=None)
    cleaned = textclean.clean_pages(raw, repair_glued=not args.no_repair)
    chunks = chunk_document(
        cleaned.text,
        subject="debug",
        source_file=str(args.source),
        pdf_path=args.source if args.source.suffix.lower() == ".pdf" else None,
        doc_title=args.source.stem,
    )

    if cleaned.dropped_pages:
        print("Dropped pages:")
        for num, reason in sorted(cleaned.dropped_pages.items()):
            print(f"  p.{num:<4} {reason}")
    uniq_headers = sorted({h for h in cleaned.headers_removed})
    if uniq_headers:
        print(f"Stripped headers/footers ({len(uniq_headers)} unique):")
        for h in uniq_headers[:10]:
            print(f"  {h!r}")
    print(f"Glued-word repairs: {cleaned.glued_repairs}")
    print(f"\n{len(chunks)} chunks:")
    for c in chunks:
        print(f"  pp.{c.pages:<9} {len(c.text):>6} ch  {c.title or '(untitled)'}")
