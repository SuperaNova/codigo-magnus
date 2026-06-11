"""Read source material (PDF / Markdown / text) into clean text for the model.

PDFs with no embedded text (scanned docs) fall back to OCR automatically — see
ocr.py. OCR is optional: `pip install -r requirements-ocr.txt`.
"""
from __future__ import annotations

from pathlib import Path

# Below this many characters, a PDF is treated as scanned and sent to OCR.
_MIN_TEXT = 200


def extract_text(
    path: Path,
    max_chars: int | None = None,
    ocr: str = "auto",
    ocr_dpi: int = 200,
    ocr_device: str = "auto",
) -> str:
    return extract_source(path, max_chars=max_chars, ocr=ocr, ocr_dpi=ocr_dpi, ocr_device=ocr_device)[0]


def extract_source(
    path: Path,
    max_chars: int | None = None,
    ocr: str = "auto",
    ocr_dpi: int = 200,
    ocr_device: str = "auto",
) -> tuple[str, str]:
    """Like extract_text, but also reports HOW the text was obtained.

    The second element is "text" (embedded PDF text), "ocr", or "md" — chunk
    records carry it so downstream consumers (vetting, a future vector index)
    know the extraction provenance.
    """
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        text, method = _extract_pdf(
            path, ocr=ocr, ocr_dpi=ocr_dpi, ocr_device=ocr_device, max_chars=max_chars
        )
    elif suffix in {".md", ".txt"}:
        text, method = path.read_text(encoding="utf-8", errors="ignore"), "md"
    else:
        raise ValueError(f"Unsupported source type: {suffix} ({path})")
    text = _normalize(text)
    if max_chars and len(text) > max_chars:
        text = text[:max_chars]
    return text, method


def _pypdf_text(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as e:  # pragma: no cover - dependency hint
        raise RuntimeError("pypdf is required to read PDFs: pip install pypdf") from e
    reader = PdfReader(str(path))
    parts: list[str] = []
    for i, page in enumerate(reader.pages, start=1):
        t = page.extract_text() or ""
        if t.strip():
            parts.append(f"[page {i}]\n{t}")  # page markers enable citations
    return "\n\n".join(parts)


def _extract_pdf(
    path: Path,
    ocr: str = "auto",
    ocr_dpi: int = 200,
    ocr_device: str = "auto",
    max_chars: int | None = None,
) -> tuple[str, str]:
    text = "" if ocr == "always" else _pypdf_text(path)

    if ocr == "never":
        if not text.strip():
            raise RuntimeError(
                f"No embedded text in {path.name} and OCR is disabled (ocr=never). "
                "Install OCR (pip install -r requirements-ocr.txt) and use ocr=auto."
            )
        return text, "text"

    if ocr == "always" or len(text.strip()) < _MIN_TEXT:
        from . import ocr as ocr_mod

        print(f"[sources] {path.name}: little/no embedded text -> OCR (stops at the {max_chars or 'full'}-char budget)...")
        ocr_text = ocr_mod.ocr_pdf(path, dpi=ocr_dpi, max_chars=max_chars, device=ocr_device)
        if ocr_text.strip():
            return ocr_text, "ocr"
        if text.strip():
            return text, "text"
        raise RuntimeError(f"OCR produced no text for {path.name} — is it blank or corrupt?")

    return text, "text"


def _normalize(text: str) -> str:
    """Collapse trailing whitespace and runs of blank lines."""
    lines = [ln.rstrip() for ln in text.replace("\r\n", "\n").split("\n")]
    out: list[str] = []
    blanks = 0
    for ln in lines:
        if ln.strip() == "":
            blanks += 1
            if blanks <= 2:
                out.append("")
        else:
            blanks = 0
            out.append(ln)
    return "\n".join(out).strip()
