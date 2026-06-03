# Study vault

Open this folder in [Obsidian](https://obsidian.md): **Open folder as vault** → pick
this `study/` folder.

## Enable these community plugins
Settings → Community plugins → Browse, then install + enable:

| Plugin | ID | What it does |
|---|---|---|
| **Spaced Repetition** | `obsidian-spaced-repetition` | Flashcard review (FSRS). Scans the `#flashcards` tag. |
| **Quiz Generator** | `quiz-generator` | Make quizzes/cards from notes (supports local Ollama). Optional. |
| **Mind Map** | `obsidian-mind-map` | Renders a note's outline as a mind map (markmap). |
| **PDF++** | `pdf-plus` | Annotate PDFs, extract highlights into notes. |

Plugin code isn't committed (you install it once); the repo only carries the
enabled-plugins list and your personal review schedule stays local.

## How vetted vs unvetted works
- Every note/card has `status: vetted` or `unvetted` in its front-matter.
- **Only vetted cards carry the `#flashcards` tag**, so only they appear in Spaced
  Repetition review. You are never quizzed on unverified material.
- Anything in a `_inbox/` folder is freshly generated and **unvetted** — don't study
  it until it's been checked against its source.

## Reviewing
Open the command palette → *Spaced Repetition: Review flashcards*. Card syntax:
- Inline: `Question :: Answer`
- Cloze:  `... the answer is ==hidden== ...`

## Layout
- `<subject>/` — `aws`, `azure`, `gcp`, `huawei`, `philnits`, `topcit`
- `<subject>/_inbox/` — unvetted generated material
- `Templates/` — formats for new notes
