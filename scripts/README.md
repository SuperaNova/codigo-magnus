# scripts/ — the generation + vetting pipeline

Turns a source file (PDF / Markdown / text) into **UNVETTED** study Markdown using a
swappable engine, then helps you vet it. Run everything from the **repo root**.

## Install
```bash
pip install -r requirements.txt
cp config.example.yaml config.yaml      # then edit engine + model
```

## Generate
```bash
python scripts/generate.py --subject aws --source sources/aws/clf.pdf --artifact cards
```
- `--artifact`    — `note | cards | quiz | mindmap | table`
- `--engine`      — `ollama | api` (overrides config.yaml)
- `--n`           — max items per generation call (default 12)
- `--full`        — scan the WHOLE document (chunked: one topic section per model call)
- `--single-pass` — skip the facts→cards two-pass flow (faster, lower quality)

Output lands in `study/<subject>/_inbox/<slug>.<artifact>.md` with
`status: unvetted`.

### How a `--full` run works (quality pipeline)
1. **Cleanup** (`pipeline/textclean.py`, deterministic): drops boilerplate pages
   (cover/TOC/copyright), strips repeating page headers/footers, joins
   hyphenated line breaks, and conservatively repairs glued words ("thatcan").
2. **Structure-aware chunking** (`pipeline/chunking.py`): splits at real section
   headings (PDF font sizes when there's a text layer, line heuristics for
   OCR/markdown) so each model call sees one coherent topic, with its section
   title and page range. Inspect what it does to a source with:
   `cd scripts && python -m pipeline.chunking ../sources/<subject>/<file>.pdf`
3. **Two-pass generation** (cards/quiz): pass 1 extracts atomic facts with
   source-exact terminology; pass 2 turns the fact list into varied question
   styles (definition→term, scenario, contrast, cloze...). Budgets scale with
   how much content a chunk actually has — thin chunks aren't padded.
4. **Quality gate** (`pipeline/quality.py`, deterministic): drops
   answer-in-question cards, document-level near-duplicates, degenerate
   patterns, malformed cloze, and bad page citations — and prints a
   kept/dropped report so you can measure regeneration quality.

## The three engines

### Local Ollama (free, offline, private)
```bash
# install Ollama from https://ollama.com, then:
ollama serve
ollama pull qwen2.5:14b      # 16 GB+ VRAM; use qwen2.5:7b on ~6 GB (GTX 1660 Super)
```
`config.yaml`: `engine: ollama` (set `ollama.model` to what you pulled).

### Hosted API (free tier or paid)
`config.yaml`: `engine: api`, set `base_url`, `model`, `api_key_env`. Then export the
key (it is read from the env var, never the file):
```bash
export OPENAI_API_KEY=...        # or GEMINI_API_KEY for the Gemini example
```

### Colab T4 (free, no local GPU)
Open [`scripts/colab/codigo-magnus.ipynb`](colab/codigo-magnus.ipynb) in Colab, set
the runtime to **T4 GPU**, fill in the `REPO_URL` / `SUBJECT` / `SOURCE` / `GH_TOKEN`
cells, and run top-to-bottom. It installs Ollama in the VM, generates, and pushes the
UNVETTED Markdown back to the repo. (Free Colab GPUs aren't guaranteed and sessions
are time-limited — treat it as a batch job.)

## Vet
```bash
python scripts/vet.py status                                   # counts per subject
python scripts/vet.py list                                     # unvetted files
python scripts/vet.py lint                                      # enforce invariants (CI)
python scripts/vet.py approve study/aws/_inbox/foo.cards.md --by jared
```
`approve` sets `status: vetted`, stamps who/when, and swaps the `unvetted` tag for
`flashcards`. **Only then** does a card enter Obsidian's review queue.

`lint` enforces: unvetted files never carry `#flashcards`; every file cites a source;
status is valid; vetted files record who vetted them.

## Scanned PDFs (built-in OCR)
`pypdf` reads embedded text only. When a PDF has none (a scan), the pipeline
**automatically falls back to OCR** — pip-only, no system binaries:
```bash
pip install -r requirements-ocr.txt    # PyMuPDF + RapidOCR (Windows/macOS/Linux/Colab)
pip install onnxruntime                 # the OCR backend — CPU (use onnxruntime-gpu for CUDA/Colab)
```
Install only **one** onnxruntime build; having both `onnxruntime` and `onnxruntime-gpu` breaks the import.
Then generate as usual — scanned PDFs just work. First run is slow; results are cached
under `.cache/`. Control it with `--ocr auto|always|never` or the `ocr:` block in
`config.yaml`. (The Colab notebook installs these extras automatically.)

## Extending
- **New artifact type:** add a template to `pipeline/prompts.py` and a title to
  `generators.ARTIFACT_TITLES`.
- **New engine:** implement `complete(system, user) -> str` in `pipeline/backends.py`
  and wire it into `build_backend`.
