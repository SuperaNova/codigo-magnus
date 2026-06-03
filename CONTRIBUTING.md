# Contributing to codigo-magnus

This repo is a **version-controlled IT-certification study system**. Read this before
generating, editing, or vetting content.

## What this is
- `study/` — an **Obsidian vault** of Markdown (notes, flashcards, quizzes, mind maps,
  cross-cloud tables). The studied product; committed to git.
- `scripts/` — a **generation pipeline** (PDF/text → Markdown) with three
  interchangeable engines: Colab T4, local Ollama, hosted API.
- `sources/` — raw PDFs; **gitignored** (size + copyright). Never commit source PDFs.

Subjects: `aws`, `azure`, `gcp`, `huawei`, `philnits`, `topcit` (the cloud exams are
theory exams). Cross-platform comparisons live in `study/_cross-cloud/`.

## The hard rules (do not violate)
1. **Grounding.** Generated content must come *only* from the provided source. Never
   add facts, numbers, or service names not present in the source. Prefer
   extractive/cloze phrasing.
2. **Vetting gate.** New content is `status: unvetted` and lands in
   `study/<subject>/_inbox/`. It must **not** carry the `flashcards` tag. Only a
   human-approved item gets `status: vetted` + the `flashcards` tag (via
   `scripts/vet.py approve`). An unvetted card must never reach the review queue.
3. **Cite the source.** Every note/card needs `source:` (and `source_file:` when
   applicable) in front-matter — `vet.py lint` fails otherwise.
4. **Huawei + volatile names.** Treat Huawei Cloud service names (and vendor naming
   generally) as low-confidence: flag them for re-verification, don't assert them
   confidently. This is the most common "plausible but wrong" failure.
5. **Never mark something vetted you haven't checked against its source.** "Vetted"
   means a human verified it. Anything a model/AI drafts stays `unvetted` until then.

## Setup
```bash
python -m venv .venv
.venv\Scripts\Activate.ps1          # Windows PowerShell  (bash: source .venv/bin/activate)
pip install -r requirements.txt     # core pipeline
pip install -r requirements-ocr.txt # only if you have scanned PDFs
cp config.example.yaml config.yaml  # set engine + model (keys go in env vars, not here)
```

## Workflow
```bash
# 1. Generate UNVETTED material from a source into study/<subject>/_inbox/
python scripts/generate.py --subject aws --source sources/aws/foo.pdf --artifact cards \
    [--engine ollama|api] [--n 12]

# 2. Vet
python scripts/vet.py status        # vetted/unvetted counts per subject
python scripts/vet.py list          # list unvetted files
python scripts/vet.py lint          # enforce invariants (run in CI)
python scripts/vet.py approve <file> --by <name>   # human-verified -> vetted
```
Artifacts: `note | cards | quiz | mindmap | table`. Scanned PDFs are OCR'd
automatically (requires `requirements-ocr.txt`; first run downloads ~15 MB of models).

## Front-matter schema
```yaml
subject: aws
artifact: note            # note | cards | quiz | mindmap | table
source: "Book / page reference"
source_file: "sources/aws/foo.pdf"   # or ""
generated_by: "ollama:qwen2.5:14b"   # engine:model, or "manual"/"seed"
generated_on: 2026-06-04
status: unvetted          # unvetted | vetted
vetted_by: ""
vetted_on: ""
tags: [aws/cards, unvetted]   # 'unvetted' while pending; 'flashcards' once vetted
```

## Card syntax (Obsidian Spaced Repetition)
- Inline: `Question :: Answer`
- Cloze:  `The object storage service in AWS is ==Amazon S3==.`

Keep answers short and exact; add page cites like `(p.12)` when known.

## Adding a subject
Create `study/<subject>/_inbox/` and `sources/<subject>/` (each with `.gitkeep`), then
update the subject list in `README.md`.

## Conventions
- Don't commit `config.yaml`, `.env`, `.venv/`, `.cache/`, or anything under `sources/`.
- One vetting pass per commit keeps the audit trail useful, e.g. `vet: aws storage cards`.
- Review schedules are per-user; the Obsidian `plugins/` dir and workspace state are
  gitignored.
