# codigo-magnus — IT certification study vault + generation pipeline

A version-controlled study system for IT-certification exams: the four cloud
**theory** exams (AWS / Azure / Google Cloud / Huawei Cloud) plus **PhilNITS** and
**TOPCIT**. Two halves:

- **`study/`** — an Obsidian vault of Markdown notes, flashcards, quizzes, mind
  maps and cross-cloud tables. This is what you study from.
- **`scripts/`** — a pipeline that turns source PDFs into that Markdown, using
  whichever engine you like (**Colab T4**, **local Ollama**, or a **hosted API**).

Everything is plain Markdown in git, so the editor is replaceable and every change
is auditable.

## Two kinds of user

### 1. I just want to study (consumer)
You need nothing but Obsidian.
1. Install [Obsidian](https://obsidian.md) (free).
2. **Open folder as vault** → select this repo's **`study/`** folder.
3. Enable the community plugins listed in [study/README.md](study/README.md).
4. Review. **Only vetted cards appear in the spaced-repetition queue.**

### 2. I want to add material (contributor)
Run the pipeline on a source file, then vet the output. Full guide:
[scripts/README.md](scripts/README.md). Short version:

```bash
pip install -r requirements.txt
cp config.example.yaml config.yaml      # then edit engine/model
python scripts/generate.py --subject aws --source sources/aws/your.pdf --artifact cards
python scripts/vet.py status            # see what needs vetting
```

## The vetting rule (the whole point)

Generated material is **never trusted automatically.** Every item carries
front-matter `status: unvetted` until a human checks it against its cited source.

- Fresh generations land in `study/<subject>/_inbox/`, tagged `unvetted`.
- A human verifies each item against its `source:`.
- `python scripts/vet.py approve <file>` flips `status: vetted` and swaps the
  `unvetted` tag for `flashcards` (the tag Obsidian's spaced-repetition plugin
  scans). **An unvetted card can never enter your review queue.**
- `python scripts/vet.py lint` enforces these invariants (run it in CI).

## The three engines

| Engine | Cost | Hardware | Best for |
|---|---|---|---|
| **Colab notebook** | free | none (cloud T4, 16 GB) | contributors without a GPU; ~14B models |
| **Local Ollama** | free | your GPU/CPU | offline/private; 7-8B on 6 GB, 14B on 16 GB+ |
| **Hosted API** | free tier / paid | none | accuracy-critical items (Huawei, hard questions) |

Pick per job: a cheap local model for bulk extraction, a stronger engine where a
plausible-but-wrong answer would mislead (**Huawei service names especially**).

## Layout

```
codigo-magnus/
├─ scripts/      # the generation + vetting pipeline (3 engines)
├─ sources/      # raw PDFs per subject — gitignored (size + copyright)
└─ study/        # the Obsidian vault: vetted Markdown == the product
   ├─ .obsidian/        # shared vault config (plugin list)
   ├─ Templates/        # note / card / quiz / mindmap / table templates
   ├─ _cross-cloud/     # concept -> per-platform service tables
   └─ <subject>/        # aws, azure, gcp, huawei, philnits, topcit
      └─ _inbox/         # freshly generated, unvetted
```

## Status

First-draft scaffold. The pipeline code imports and runs, but has **not** been
exercised against a live model end-to-end yet — treat generated output as a
starting point and rely on the vetting step. Contributor conventions live in
[CONTRIBUTING.md](CONTRIBUTING.md).
