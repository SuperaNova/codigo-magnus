"""Optional OCR fallback for scanned PDFs — pip-only, no system binaries.

Renders pages with PyMuPDF and recognizes text with RapidOCR (ONNX). Both install
via `pip install -r requirements-ocr.txt` on Windows / macOS / Linux / Colab alike —
nothing to put on PATH. First use downloads ~15 MB of OCR models; OCR'd text is then
cached under .cache/ so re-runs are instant.
"""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path

CACHE_DIR = Path(__file__).resolve().parents[2] / ".cache" / "ocr"

# Quiet RapidOCR's per-call INFO chatter.
logging.getLogger("RapidOCR").setLevel(logging.WARNING)


def _load():
    try:
        import fitz  # PyMuPDF
    except ImportError as e:  # pragma: no cover - dependency hint
        raise RuntimeError(
            "OCR needs PyMuPDF + RapidOCR. Install them with:\n"
            "    pip install -r requirements-ocr.txt"
        ) from e
    try:
        from rapidocr import RapidOCR
    except ImportError as e:  # pragma: no cover - dependency hint
        raise RuntimeError(
            "OCR needs RapidOCR. Install it with:\n"
            "    pip install -r requirements-ocr.txt"
        ) from e
    return fitz, RapidOCR


def _cache_path(pdf: Path, dpi: int) -> Path:
    key = f"{pdf.resolve()}|{pdf.stat().st_mtime_ns}|{dpi}".encode()
    return CACHE_DIR / f"{pdf.stem}.{hashlib.sha1(key).hexdigest()[:16]}.txt"


def ocr_pdf(
    path: Path,
    dpi: int = 200,
    max_pages: int | None = None,
    use_cache: bool = True,
) -> str:
    """Return OCR'd text with `[page N]` markers (so generated items can cite pages)."""
    path = Path(path)
    cache = _cache_path(path, dpi)
    if use_cache and max_pages is None and cache.exists():
        return cache.read_text(encoding="utf-8")

    fitz, RapidOCR = _load()
    import numpy as np

    engine = RapidOCR()
    doc = fitz.open(str(path))
    matrix = fitz.Matrix(dpi / 72.0, dpi / 72.0)
    last = len(doc) if max_pages is None else min(len(doc), max_pages)

    parts: list[str] = []
    for i in range(last):
        pix = doc[i].get_pixmap(matrix=matrix, colorspace=fitz.csRGB, alpha=False)
        img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
        result = engine(img)
        txts = getattr(result, "txts", None)
        text = "\n".join(txts) if txts else ""
        if text.strip():
            parts.append(f"[page {i + 1}]\n{text}")
    doc.close()

    out = "\n\n".join(parts)
    if use_cache and max_pages is None and out.strip():
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache.write_text(out, encoding="utf-8")
    return out
