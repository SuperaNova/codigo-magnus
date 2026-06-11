from pipeline import quality
from pipeline.parsers import Card


def qa(front, back, page=""):
    return Card(kind="qa", front=front, back=back, page=page)


def cloze(front, back="", page=""):
    return Card(kind="cloze", front=front, back=back, page=page)


GOOD = qa("Which SDLC model develops core parts first to cut time?", "The incremental model", "25")


def reasons(cards, **kw):
    _, report = quality.gate(cards, **kw)
    return report.dropped


class TestRejectRules:
    def test_good_card_kept(self):
        kept, report = quality.gate([GOOD])
        assert kept == [GOOD]
        assert report.kept == report.total == 1

    def test_answer_in_question(self):
        bad = qa("What does the incremental model develop first in the incremental model?",
                 "the incremental model")
        assert reasons([bad])["answer-in-question"] == 1

    def test_placeholder_degenerate(self):
        bad = cloze("The <concept> in topcit is ==configuration==.", "configuration")
        assert reasons([bad])["degenerate-pattern"] == 1

    def test_vacuous_degenerate(self):
        bad = cloze("The concept in topcit is ==quality improvement==.", "quality improvement")
        assert reasons([bad])["degenerate-pattern"] == 1

    def test_concrete_the_x_is_cloze_kept(self):
        ok = cloze("The average search time for binary search is ==O(log n)==.", "O(log n)")
        kept, _ = quality.gate([ok])
        assert kept == [ok]

    def test_front_too_short(self):
        assert reasons([qa("Why?", "Because of reasons")])["front-too-short"] == 1

    def test_answer_too_long(self):
        bad = qa("Which principle applies here in this design?", "x" * 200)
        assert reasons([bad])["answer-too-long"] == 1

    def test_not_a_question(self):
        bad = qa("Software maintenance is the last phase of the SDLC", "maintenance")
        assert reasons([bad])["not-a-question"] == 1

    def test_imperative_question_kept(self):
        ok = qa("Name the three components of the MVC structure.", "Model, view, controller")
        kept, _ = quality.gate([ok])
        assert kept == [ok]

    def test_cloze_lacks_context(self):
        bad = cloze("==Continuous Integration== tool.", "Continuous Integration")
        assert reasons([bad])["cloze-lacks-context"] == 1

    def test_near_duplicate_doc_level(self):
        dup = qa("Which SDLC model develops core parts first to cut time?",
                 "the incremental model", "26")
        assert reasons([GOOD, dup])["near-duplicate"] == 1

    def test_bad_citation(self):
        bad = qa("Which model develops core parts first in development?", "Incremental", "99")
        assert reasons([bad], valid_pages={1, 2, 3})["bad-citation"] == 1

    def test_citation_in_range_kept(self):
        ok = qa("Which model develops core parts first in development?", "Incremental", "2-4")
        kept, _ = quality.gate([ok], valid_pages={1, 2, 3})
        assert kept == [ok]

    def test_uncited_card_passes_page_check(self):
        ok = qa("Which model develops core parts first in development?", "Incremental", "")
        kept, _ = quality.gate([ok], valid_pages={1, 2, 3})
        assert kept == [ok]


class TestReport:
    def test_format_mentions_counts(self):
        _, report = quality.gate([GOOD, qa("Why?", "x")])
        text = report.format()
        assert "kept 1/2" in text
        assert "front-too-short" in text
