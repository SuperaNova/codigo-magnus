#!/usr/bin/env python3
"""Generate UNVETTED study material from a source file.

Examples:
  python scripts/generate.py --subject aws --source sources/aws/clf.pdf --artifact cards
  python scripts/generate.py --subject huawei --source notes.md --artifact table --engine api
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pipeline import generators  # noqa: E402
from pipeline.backends import build_backend  # noqa: E402
from pipeline.config import load_config  # noqa: E402
from pipeline.sources import extract_source  # noqa: E402


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Generate unvetted study material from a source.")
    p.add_argument("--subject", required=True)
    p.add_argument("--source", required=True, type=Path, help="PDF / MD / TXT source file")
    p.add_argument(
        "--artifact",
        default="cards",
        choices=["cards", "quiz", "note", "mindmap", "table"],
    )
    p.add_argument("--title", default=None, help="Defaults to the source file stem")
    p.add_argument("--n", type=int, default=12, help="Max items per generation call (chunk)")
    p.add_argument("--engine", default=None, choices=["ollama", "api"], help="Override config engine")
    p.add_argument(
        "--single-pass",
        action="store_true",
        help="Skip the facts->cards two-pass flow (faster, lower quality)",
    )
    p.add_argument(
        "--ocr",
        default=None,
        choices=["auto", "always", "never"],
        help="OCR mode for scanned PDFs (default: config, else auto)",
    )
    p.add_argument(
        "--full",
        action="store_true",
        help="Scan the WHOLE document (chunked), not just the first budget of text",
    )
    p.add_argument("--max-chunks", type=int, default=None, help="Cap chunks in --full mode (for testing)")
    args = p.parse_args(argv)

    if not args.source.exists():
        p.error(f"source not found: {args.source}")

    cfg = load_config()
    if args.engine:
        cfg.raw["engine"] = args.engine
    backend = build_backend(cfg)

    # Preflight: fail fast (before the expensive OCR) if Ollama isn't reachable.
    if cfg.engine == "ollama" and hasattr(backend, "ping") and not backend.ping():
        host = cfg.section("ollama").get("host", "http://localhost:11434")
        print(f"[generate] ERROR: Ollama isn't reachable at {host}. Start it first (`ollama serve`), then retry.")
        return 1

    title = args.title or args.source.stem.replace("_", " ")
    gen_cfg = cfg.generation
    max_chars = int(gen_cfg.get("max_source_chars", 12000))
    two_pass = bool(gen_cfg.get("two_pass", True)) and not args.single_pass
    repair_glued = bool(gen_cfg.get("glued_word_repair", True))
    ocr_cfg = cfg.section("ocr")
    ocr_mode = args.ocr or ocr_cfg.get("mode", "auto")
    ocr_dpi = int(ocr_cfg.get("dpi", 200))
    ocr_device = ocr_cfg.get("device", "auto")
    model_name = f"{cfg.engine}:{cfg.section(cfg.engine).get('model', '?')}"
    print(
        f"[generate] engine={cfg.engine} artifact={args.artifact} subject={args.subject} "
        f"full={args.full} two_pass={two_pass}"
    )

    if args.full:
        full_text, extraction = extract_source(
            args.source, max_chars=None, ocr=ocr_mode, ocr_dpi=ocr_dpi, ocr_device=ocr_device
        )
        doc = generators.generate_full(
            backend,
            artifact=args.artifact,
            subject=args.subject,
            full_text=full_text,
            source_file=args.source,
            title=title,
            n=args.n,
            model_name=model_name,
            chunk_min_chars=int(gen_cfg.get("chunk_min_chars", 800)),
            chunk_max_chars=int(gen_cfg.get("chunk_max_chars", 8000)),
            max_chunks=args.max_chunks,
            two_pass=two_pass,
            repair_glued=repair_glued,
            extraction=extraction,
            pdf_path=args.source if args.source.suffix.lower() == ".pdf" else None,
        )
        out = generators.write_inbox(doc, args.artifact, title, suffix=".full")
    else:
        source_text, _extraction = extract_source(
            args.source, max_chars=max_chars, ocr=ocr_mode, ocr_dpi=ocr_dpi, ocr_device=ocr_device
        )
        doc = generators.generate(
            backend,
            artifact=args.artifact,
            subject=args.subject,
            source_text=source_text,
            source_file=args.source,
            title=title,
            n=args.n,
            model_name=model_name,
            two_pass=two_pass,
            repair_glued=repair_glued,
        )
        out = generators.write_inbox(doc, args.artifact, title)
    print(f"[generate] wrote UNVETTED -> {out}")
    print("[generate] Next: verify against the source, then `python scripts/vet.py approve <file>`.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
