"""Wiring check: run generate_full end-to-end with a scripted fake backend.

Not a pytest test (it reads the real TOPCIT PDF + OCR cache); run manually:
    cd scripts && ../.venv/Scripts/python.exe tests/e2e_fake_backend.py
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline import generators
from pipeline.sources import extract_source


class FakeBackend:
    """Answers pass-1 prompts with delimited facts and pass-2 with typed cards,
    echoing real terms from the prompt so citations/pages are plausible."""

    def __init__(self):
        self.calls = 0

    def complete(self, system: str, user: str) -> str:
        self.calls += 1
        if "Extract up to" in user:  # pass 1: facts
            pages = re.findall(r"\[page (\d+)\]", user) or ["?"]
            return "\n".join(
                f"Fact number {i} about the section content here ||| term{i} ||| {pages[0]}"
                for i in range(1, 4)
            )
        # pass 2: cards (one good qa, one cloze, one duplicate, one degenerate),
        # citing the page that pass 1 put in the FACTS block
        page = (re.search(r"\(p\.(\d+)\)", user) or [None, "?"])[1]
        return "\n".join([
            f"qa ||| Which concept does this section define first? ||| term1 ||| {page}",
            f"cloze ||| The ==term2== governs how the section content behaves over time. ||| term2 ||| {page}",
            f"qa ||| Which concept does this section define first? ||| term1 ||| {page}",
            f"cloze ||| The <concept> in topcit is ==term3==. ||| term3 ||| {page}",
        ])


def main():
    pdf = Path(__file__).resolve().parents[2] / "sources" / "topcit" / "01 Software Development.pdf"
    full_text, extraction = extract_source(pdf, max_chars=None)
    backend = FakeBackend()
    doc = generators.generate_full(
        backend,
        artifact="cards",
        subject="topcit",
        full_text=full_text,
        source_file=pdf,
        title="E2E wiring test",
        n=12,
        model_name="fake:test",
        max_chunks=3,
        extraction=extraction,
        pdf_path=pdf,
    )
    print("\n--- frontmatter meta ---")
    for k, v in doc.meta.items():
        print(f"  {k}: {v}")
    print("\n--- body ---")
    print(doc.body)
    assert "##" in doc.body, "expected section headings"
    assert ":: term1" in doc.body, "expected a rendered qa card"
    assert "==term2==" in doc.body, "expected a rendered cloze card"
    assert "<concept>" not in doc.body, "degenerate card should be gated out"
    print(f"\nOK — {backend.calls} fake model calls")


if __name__ == "__main__":
    main()
