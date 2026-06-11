from pipeline import textclean


def page(num, body):
    return f"[page {num}]\n{body}"


CONTENT = (
    "Software reuse is the use of existing software to build new software. "
    "It improves productivity and quality across the development lifecycle. "
    "Reusable assets include design, requirements, and architecture."
)


class TestSplitJoin:
    def test_roundtrip(self):
        text = "\n\n".join([page(1, "alpha"), page(2, "beta")])
        pages = textclean.split_pages(text)
        assert [n for n, _ in pages] == [1, 2]
        assert textclean.join_pages(pages) == text

    def test_unmarked_text_is_single_pseudo_page(self):
        assert textclean.split_pages("just text") == [(None, "just text")]


class TestBoilerplate:
    def test_near_empty_page_dropped(self):
        text = "\n\n".join([page(1, "Cover"), page(2, CONTENT), page(3, CONTENT)])
        result = textclean.clean_pages(text, repair_glued=False)
        assert result.dropped_pages.get(1) == "near-empty"
        assert result.kept_pages == [2, 3]

    def test_toc_page_dropped(self):
        toc = "\n".join(f"Chapter {i} ......... {i * 10}" for i in range(1, 8))
        text = "\n\n".join([page(1, toc), page(2, CONTENT)])
        result = textclean.clean_pages(text, repair_glued=False)
        assert result.dropped_pages.get(1) == "toc"

    def test_contents_column_header_not_dropped(self):
        # OCR'd tables use "Contents" as a column header — that is real content.
        body = CONTENT + "\nMaintenance procedure\nContents\n" + CONTENT
        text = "\n\n".join([page(1, body), page(2, CONTENT)])
        result = textclean.clean_pages(text, repair_glued=False)
        assert 1 in result.kept_pages

    def test_copyright_page_dropped_at_edge(self):
        text = "\n\n".join(
            [page(1, "Copyright 2020 Some Publisher. All rights reserved." + " filler" * 20)]
            + [page(i, CONTENT) for i in range(2, 6)]
        )
        result = textclean.clean_pages(text, repair_glued=False)
        assert result.dropped_pages.get(1) == "copyright/front-matter"


class TestHeadersAndHyphens:
    def test_repeating_header_stripped_anywhere(self):
        bodies = [f"intro line {i}\nTOPCIT ESSENCE\n{CONTENT}" for i in range(8)]
        text = "\n\n".join(page(i + 1, b) for i, b in enumerate(bodies))
        result = textclean.clean_pages(text, repair_glued=False)
        assert "TOPCIT ESSENCE" not in result.text
        assert "TOPCIT ESSENCE" in result.headers_removed

    def test_header_with_varying_page_number_stripped(self):
        bodies = [f"{10 + i} TOPCIT ESSENCE\n{CONTENT}" for i in range(8)]
        text = "\n\n".join(page(i + 1, b) for i, b in enumerate(bodies))
        result = textclean.clean_pages(text, repair_glued=False)
        assert "TOPCIT ESSENCE" not in result.text

    def test_dehyphenation(self):
        text = page(1, CONTENT + "\nsoftware devel-\nopment is hard")
        result = textclean.clean_pages(text, repair_glued=False)
        assert "development is hard" in result.text


class TestGluedWordRepair:
    def test_glued_words_repaired(self):
        text = page(1, CONTENT + "\nthe rightsof thecreator are protected")
        result = textclean.clean_pages(text, repair_glued=True)
        assert "rights of" in result.text
        assert "the creator" in result.text
        assert result.glued_repairs >= 2

    def test_mixed_case_service_names_untouched(self):
        text = page(1, CONTENT + "\nDynamoDB and CloudFront are AWS services")
        result = textclean.clean_pages(text, repair_glued=True)
        assert "DynamoDB" in result.text
        assert "CloudFront" in result.text

    def test_known_words_untouched(self):
        text = page(1, CONTENT + "\nengineering methodology refactoring")
        result = textclean.clean_pages(text, repair_glued=True)
        assert "engineering methodology refactoring" in result.text
