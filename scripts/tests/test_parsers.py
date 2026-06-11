from pipeline import parsers


class TestParseFacts:
    def test_three_fields(self):
        raw = "The incremental model develops core parts first ||| incremental model ||| 25"
        assert parsers.parse_facts(raw) == [
            ("The incremental model develops core parts first", "incremental model", "25")
        ]

    def test_two_fields_with_page(self):
        assert parsers.parse_facts("Some fact ||| 25") == [("Some fact", "", "25")]

    def test_two_fields_with_term_no_page_leak(self):
        # a digit inside the term ("GPL 3.0") must not be read as a page number
        facts = parsers.parse_facts("Apache combines with GPL ||| GPL 3.0")
        assert facts == [("Apache combines with GPL", "GPL 3.0", "")]

    def test_trailing_page_on_fact(self):
        assert parsers.parse_facts("Some fact (p.12) ||| term") == [("Some fact", "term", "12")]

    def test_dedup_and_junk(self):
        raw = "\n".join([
            "- 1. Fact one ||| t ||| 3",
            "Fact one ||| t ||| 3",
            "no delimiter here",
            "",
        ])
        assert len(parsers.parse_facts(raw)) == 1


class TestParseTypedCards:
    def test_typed_qa(self):
        cards = parsers.parse_typed_cards("qa ||| What is X? ||| Y ||| 12")
        assert cards == [parsers.Card(kind="qa", front="What is X?", back="Y", page="12")]

    def test_typed_cloze(self):
        raw = "cloze ||| The ==incremental model== builds core parts first. ||| incremental model ||| 25"
        [card] = parsers.parse_typed_cards(raw)
        assert card.kind == "cloze"
        assert "==incremental model==" in card.front
        assert card.page == "25"

    def test_untyped_qa(self):
        [card] = parsers.parse_typed_cards("What is X? ||| Y (p.12)")
        assert (card.kind, card.back, card.page) == ("qa", "Y", "12")

    def test_untyped_cloze_detected_by_highlight(self):
        [card] = parsers.parse_typed_cards("The ==waterfall model== is sequential. ||| waterfall model")
        assert card.kind == "cloze"

    def test_cloze_highlight_inserted_when_missing(self):
        raw = "cloze ||| The incremental model builds core parts first. ||| incremental model ||| 25"
        [card] = parsers.parse_typed_cards(raw)
        assert "==incremental model==" in card.front

    def test_cloze_unfixable_dropped(self):
        raw = "cloze ||| A sentence without the term. ||| missing term ||| 25"
        assert parsers.parse_typed_cards(raw) == []

    def test_cloze_back_defaults_to_highlight(self):
        [card] = parsers.parse_typed_cards("cloze ||| The ==waterfall== model is sequential.")
        assert card.back == "waterfall"

    def test_qa_question_equals_answer_dropped(self):
        assert parsers.parse_typed_cards("qa ||| Same text ||| same text ||| 3") == []

    def test_numbered_prefix_stripped(self):
        [card] = parsers.parse_typed_cards("2. qa ||| What is X? ||| Y ||| 4")
        assert card.front == "What is X?"


class TestTypedCardsToMarkdown:
    def test_renders_qa_and_cloze(self):
        cards = [
            parsers.Card(kind="qa", front="What is X?", back="Y", page="12"),
            parsers.Card(kind="cloze", front="The ==waterfall== model.", back="waterfall", page=""),
        ]
        md = parsers.typed_cards_to_markdown(cards)
        assert "What is X? :: Y (p.12)" in md
        assert "The ==waterfall== model." in md


class TestLegacyParsers:
    def test_parse_cards_still_works(self):
        cards = parsers.parse_cards("Q here ||| A here ||| 7")
        assert cards == [("Q here", "A here", "7")]

    def test_parse_quiz(self):
        items = parsers.parse_quiz("Which model? ||| Waterfall ;; *Incremental ;; Spiral ||| 25")
        [(q, options, page)] = items
        assert q == "Which model?"
        assert ("Incremental", True) in options
        assert page == "25"
