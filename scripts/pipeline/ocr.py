"""Optional OCR fallback for scanned PDFs — pip-only, no system binaries.

Renders pages with PyMuPDF and recognizes text with RapidOCR (ONNX). Both install
via `pip install -r requirements-ocr.txt` on Windows / macOS / Linux / Colab alike —
nothing to put on PATH. First use downloads ~15 MB of OCR models.

Speed:
  - device="auto" uses the GPU when `onnxruntime-gpu` + a CUDA GPU are present
    (e.g. the Colab T4), else CPU. CPU OCR is ~seconds per dense page.
  - it stops early once it has `max_chars` of text (the generation budget);
  - every result is cached under .cache/ (keyed by file + dpi + limits), so a second
    artifact from the same PDF is instant.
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


def _resolve_use_cuda(device: str) -> bool:
    device = (device or "auto").lower()
    if device == "cpu":
        return False
    if device == "gpu":
        return True
    # auto: only request CUDA if onnxruntime-gpu + a GPU are actually available, so
    # CPU-only machines don't trigger RapidOCR's GPU-setup warnings.
    try:
        import onnxruntime as ort

        return ort.get_device() == "GPU" and "CUDAExecutionProvider" in ort.get_available_providers()
    except Exception:
        return False


def _cache_path(pdf: Path, dpi: int, max_pages: int | None, max_chars: int | None) -> Path:
    key = f"{pdf.resolve()}|{pdf.stat().st_mtime_ns}|{dpi}|{max_pages}|{max_chars}".encode()
    return CACHE_DIR / f"{pdf.stem}.{hashlib.sha1(key).hexdigest()[:16]}.txt"


def ocr_pdf(
    path: Path,
    dpi: int = 200,
    max_pages: int | None = None,
    max_chars: int | None = None,
    device: str = "auto",
    use_cache: bool = True,
) -> str:
    """Return OCR'd text with `[page N]` markers (so generated items can cite pages).

    Stops after `max_chars` of recognized text (if given) or `max_pages` pages.
    `device` is auto | gpu | cpu. Output is identical regardless of device, so the
    cache is shared across devices.
    """
    path = Path(path)
    cache = _cache_path(path, dpi, max_pages, max_chars)
    if use_cache and cache.exists():
        return cache.read_text(encoding="utf-8")

    fitz, RapidOCR = _load()
    import numpy as np

    use_cuda = _resolve_use_cuda(device)
    engine = RapidOCR(params={"EngineConfig.onnxruntime.use_cuda": use_cuda})
    print(f"[ocr] {path.name}: device={'GPU' if use_cuda else 'CPU'}")

    doc = fitz.open(str(path))
    matrix = fitz.Matrix(dpi / 72.0, dpi / 72.0)
    last = len(doc) if max_pages is None else min(len(doc), max_pages)

    parts: list[str] = []
    total = 0
    for i in range(last):
        pix = doc[i].get_pixmap(matrix=matrix, colorspace=fitz.csRGB, alpha=False)
        img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
        result = engine(img)
        txts = getattr(result, "txts", None)
        text = "\n".join(txts) if txts else ""
        if text.strip():
            parts.append(f"[page {i + 1}]\n{text}")
            total += len(text)
            if max_chars is not None and total >= max_chars:
                break
    doc.close()

    out = "\n\n".join(parts)
    if use_cache and out.strip():
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache.write_text(out, encoding="utf-8")
    return out
