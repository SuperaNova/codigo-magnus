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
- `--artifact` — `note | cards | quiz | mindmap | table`
- `--engine`   — `ollama | api` (overrides config.yaml)
- `--n`        — max items to request (default 12)
- `--full`     — scan the WHOLE document (chunked: one model call per chunk), not just the first budget

Output lands in `study/<subject>/_inbox/<slug>.<artifact>.md` with
`status: unvetted`.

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
