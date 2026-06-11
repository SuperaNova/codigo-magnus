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
   add facts, numbers, or service names not present in the source. Question phrasing
   may vary (that's a feature), but technical terms are copied **verbatim** from the
   source — never paraphrased.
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

### 1. Generate (lands UNVETTED in `study/<subject>/_inbox/`)
```bash
# whole document, topic-aware chunks (recommended for cards/quiz)
python scripts/generate.py --subject aws --source sources/aws/foo.pdf --artifact cards --full

# cheap test first: only the first few chunks
python scripts/generate.py --subject aws --source sources/aws/foo.pdf --artifact cards --full --max-chunks 3
```
Artifacts: `note | cards | quiz | mindmap | table`. Useful flags: `--engine ollama|api`,
`--n` (max items per chunk), `--single-pass` (faster, lower quality). Scanned PDFs are
OCR'd automatically (requires `requirements-ocr.txt`; results cached under `.cache/`).

For cards/quiz the pipeline runs **two passes per chunk** (extract facts → write varied
questions from them) and ends with a deterministic **quality gate** (drops near-dupes,
answer-in-question cards, degenerate cloze, bad page cites). The run prints — and the
file's front-matter records — a report like `kept 41/55 — dropped: near-duplicate 9, ...`.
Full pipeline description: [scripts/README.md](scripts/README.md). To preview how a PDF
will be cleaned and chunked **without** any model calls:
```bash
cd scripts && python -m pipeline.chunking ../sources/aws/foo.pdf
```

### 2. Vet (the human step — this is what makes the vault trustworthy)
```bash
python scripts/vet.py status        # vetted/unvetted counts per subject
python scripts/vet.py list          # list unvetted files
python scripts/vet.py lint          # enforce invariants (run in CI)
python scripts/vet.py approve <file> --by <name>   # human-verified -> vetted
```

How to actually vet a file:
1. Open the `_inbox/` file side-by-side with its source PDF (`source_file:` in the
   front-matter; section headings carry page ranges, cards carry `(p.N)` cites).
2. For **every** card: find the cited page and confirm the answer is what the source
   says. Check terminology character-by-character for vendor names (Huawei especially)
   and OCR-mangled terms ("Sl" vs "SI", glued words the repair pass missed).
3. **Edit freely** — fix wording, delete weak/wrong cards, add your own. The file is
   yours; generation is just a draft.
4. Only when everything left is verified: `vet.py approve`. That flips
   `status: vetted` and swaps the `unvetted` tag for `flashcards` — the card now
   enters everyone's review queue on their next pull.
5. Commit with a `vet:` message, e.g. `vet: topcit software-development cards`.

If a generated file is mostly junk, don't vet it — delete it and regenerate with a
stronger engine (Colab 14B / hosted API). Vetting effort should go into checking
facts, not rewriting bad questions.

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
coverage: full (12 chunks)    # --full runs only
quality: "kept 41/55 — ..."   # the generation quality-gate report (cards/quiz)
```

## Card syntax (Obsidian Spaced Repetition)
- Inline: `Question :: Answer`
- Cloze:  `The object storage service in AWS is ==Amazon S3==.`

Keep answers short and exact; add page cites like `(p.12)` when known. Good cards:
- The question must not contain its own answer.
- A cloze is a complete sentence with real context around the ==hidden term== —
  never a shell like "The concept is ==X==".
- Vary the angle: definition→term, term→definition, why/purpose, scenario, contrast.

## Adding a subject
Create `study/<subject>/_inbox/` and `sources/<subject>/` (each with `.gitkeep`), then
update the subject list in `README.md`.

## Conventions
- Don't commit `config.yaml`, `.env`, `.venv/`, `.cache/`, or anything under `sources/`.
- One vetting pass per commit keeps the audit trail useful, e.g. `vet: aws storage cards`.
- Review schedules are per-user; the Obsidian `plugins/` dir and workspace state are
  gitignored.
