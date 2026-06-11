from pipeline import chunking


class TestHeuristicHeading:
    def test_numbered(self):
        assert chunking._heuristic_heading("01 Data Structure") == ("01 Data Structure", 1)
        assert chunking._heuristic_heading("3.2 Coupling")[1] == 2

    def test_lettered(self):
        title, level = chunking._heuristic_heading("A) Overview of software reuse")
        assert level == 2

    def test_markdown(self):
        assert chunking._heuristic_heading("## Sorting") == ("Sorting", 2)

    def test_all_caps(self):
        assert chunking._heuristic_heading("SOFTWARE REUSE") == ("Software Reuse", 1)

    def test_measurements_are_not_headings(self):
        assert chunking._heuristic_heading("40 hours/week") is None

    def test_sentences_are_not_headings(self):
        assert chunking._heuristic_heading("1. This is a sentence, with a clause.") is None
        assert chunking._heuristic_heading("Plain body text continues here") is None


def _doc(*pages):
    return "\n\n".join(f"[page {i + 1}]\n{body}" for i, body in enumerate(pages))


PARA = "Body text about the topic at hand. " * 8  # ~280 chars


class TestChunkDocument:
    def test_sections_split_at_headings(self):
        text = _doc(
            f"01 First Topic\n{PARA * 4}",
            f"02 Second Topic\n{PARA * 4}",
        )
        chunks = chunking.chunk_document(text, subject="t", min_chars=100)
        assert [c.title for c in chunks] == ["01 First Topic", "02 Second Topic"]
        assert chunks[0].pages == "1"
        assert chunks[1].pages == "2"

    def test_small_sections_merge_forward(self):
        text = _doc(f"01 Tiny\nshort line\n02 Big Topic\n{PARA * 6}")
        chunks = chunking.chunk_document(text, subject="t", min_chars=400)
        assert len(chunks) == 1
        assert "short line" in chunks[0].text
        assert chunks[0].title == "02 Big Topic"

    def test_oversized_sections_split_into_parts(self):
        text = _doc(f"01 Long Topic\n{PARA * 10}")
        chunks = chunking.chunk_document(text, subject="t", min_chars=100, max_chars=1500)
        assert len(chunks) > 1
        assert all("(part" in c.title for c in chunks)

    def test_repeating_headings_are_running_headers(self):
        pages = [f"BOOK TITLE\n01 Topic {i}\n{PARA * 2}" for i in range(5)]
        chunks = chunking.chunk_document(_doc(*pages), subject="t", min_chars=100)
        assert not any("Book Title" in c.title for c in chunks)

    def test_title_path_nests_levels(self):
        text = _doc(f"01 Chapter\n{PARA * 2}\nA) Section One\n{PARA * 2}")
        chunks = chunking.chunk_document(text, subject="t", min_chars=100)
        assert chunks[-1].title_path == ("01 Chapter", "A) Section One")

    def test_record_schema(self):
        text = _doc(f"01 Topic\n{PARA * 2}")
        [chunk] = chunking.chunk_document(
            text, subject="aws", source_file="x.pdf", extraction="ocr", min_chars=100
        )
        record = chunk.to_record()
        assert set(record) == {
            "chunk_id", "text", "title", "pages", "subject", "source_file", "extraction",
        }
        assert record["subject"] == "aws"
        assert record["extraction"] == "ocr"

    def test_no_headings_degrades_to_page_packing(self):
        pages = [PARA * 4 for _ in range(6)]
        chunks = chunking.chunk_document(_doc(*pages), subject="t", min_chars=100, max_chars=3000)
        assert len(chunks) > 1
        assert all(c.pages for c in chunks)
