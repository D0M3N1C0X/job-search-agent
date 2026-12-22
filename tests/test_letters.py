"""Cover letters by rule (jsa/letters.py): what is offered is true, what could be false is left to the person."""

from __future__ import annotations

import base64
import io
import json
import unittest
import zipfile
from xml.etree import ElementTree

from jsa.docx import extract_text, xml_text
from jsa.letters import (
    EMPTY_PHRASES,
    LANGUAGES,
    as_posted,
    as_sentence,
    closings,
    evidence,
    gaps,
    letter_docx,
    letter_language,
    listed,
    long_date,
    outline,
    quotes,
)

CV = {
    "experience": [
        {"title": "Data Analyst", "company": "Example Retail", "bullets": [
            {"text": "Built forecasting models in Python and SQL for 40 stores"},
            {"text": "Weekly reporting for the sales team"},
            {"text": "Trained 12 colleagues on Tableau"}]},
        {"title": "Junior Analyst", "company": "Sample Bank", "bullets": [
            {"text": "Cleaned customer data in SQL"},
            {"text": "short"}]},
    ],
    "skill_groups": {"tools": {"label": "Tools", "items": ["Python", "SQL", "Tableau"]}},
}
POSTING = {
    "title": "Data Analyst", "company": "Acme GmbH", "location": "Berlin, Germany", "remote": "onsite",
    "description": "Acme GmbH was founded in 2010 and helps farmers across Europe sell what they grow.\n"
                   "You will build forecasting models with Python and SQL for our stores and our partners.\n"
                   "We are an equal opportunity employer and welcome everyone regardless of age.\n"
                   "Apply with your CV: we answer every application within two weeks of receiving it.",
}
SENDER = {"name": "Anna Example", "email": "anna@example.com", "phone": "+39 000 000", "location": "Turin"}


def letter(**changes: object) -> dict[str, object]:
    return {"name": "Anna Example", "contact": "anna@example.com", "company": "Acme GmbH", "date": "22 December 2026",
            "subject": "Application: Data Analyst", "greeting": "Dear Hiring Team,", "paragraphs": ["One.", "Two."],
            "sign_off": "Kind regards,", **changes}


class Sentences(unittest.TestCase):
    """A CV line becomes a sentence that says what the line says."""

    def test_english(self):
        for line, said in (
            ("Built models in Python", "As Analyst at Acme, I built models in Python."),
            ("SQL models for sales.", "As Analyst at Acme: SQL models for sales."),
            ("Led a team of 5;", "As Analyst at Acme, I led a team of 5."),
            ("Need analysis for 3 markets", "As Analyst at Acme: need analysis for 3 markets."),
        ):
            with self.subTest(line=line):
                self.assertEqual(as_sentence(line, "Analyst", "Acme", "en"), said)

    def test_italian(self):
        for line, said in (
            ("Ridotto i tempi del 20%", "In Acme, come Analista, ho ridotto i tempi del 20%."),
            ("Ho gestito 200 cedolini", "In Acme, come Analista, ho gestito 200 cedolini."),
            ("Gestione delle paghe", "In Acme, come Analista: gestione delle paghe."),
            ("Mercato italiano e spagnolo", "In Acme, come Analista: mercato italiano e spagnolo."),
        ):
            with self.subTest(line=line):
                self.assertEqual(as_sentence(line, "Analista", "Acme", "it"), said)

    def test_a_job_with_no_name_or_no_title(self):
        self.assertEqual(as_sentence("Built models", "", "Acme", "en"), "At Acme, I built models.")
        self.assertEqual(as_sentence("Built models", "Analyst", "", "en"), "As Analyst, I built models.")
        self.assertEqual(as_sentence("Built models", "", "", "en"), "I built models.")
        self.assertEqual(as_sentence("Gestito le paghe", "", "", "it"), "Ho gestito le paghe.")

    def test_a_second_line_of_the_same_job_does_not_name_it_again(self):
        for lang, line, said in (
            ("en", "Trained 12 colleagues", "In the same job I also trained 12 colleagues."),
            ("en", "Weekly reporting", "In the same job: weekly reporting."),
            ("it", "Formato 12 colleghi", "Nello stesso lavoro ho anche formato 12 colleghi."),
            ("it", "Ridotto gli errori", "Nello stesso lavoro ho anche ridotto gli errori."),
            ("it", "Gestione delle paghe", "Nello stesso lavoro: gestione delle paghe."),
        ):
            with self.subTest(line=line):
                self.assertEqual(as_sentence(line, "Analyst", "Acme", lang, again=True), said)

    def test_a_name_keeps_its_capital(self):
        self.assertEqual(as_sentence("SAP rollout", "", "Acme", "en"), "At Acme: SAP rollout.")

    def test_lists_and_dates(self):
        self.assertEqual(listed([], "en"), "")
        self.assertEqual(listed(["a", "b", "c"], "en"), "a, b and c")
        self.assertEqual(listed(["a", "b"], "it"), "a e b")
        self.assertEqual(long_date("2026-12-01T10:00:00Z", "it"), "1 dicembre 2026")


class Evidence(unittest.TestCase):
    def test_a_skill_is_written_as_the_posting_writes_it(self):
        posting = {"description": "Recruitment is what we do. You own recruitment in Python shops and SAP."}
        self.assertEqual([as_posted(s, posting) for s in ("Recruitment", "Python", "SAP", "Excel")],
                         ["recruitment", "Python", "SAP", "Excel"])

    def test_the_lines_that_answer_the_posting_come_first(self):
        lines = evidence(CV, POSTING, ["Python", "SQL", "Tableau"], "en")
        self.assertEqual(lines[0]["line"], "Built forecasting models in Python and SQL for 40 stores")
        self.assertEqual(lines[0]["skills"], ["Python", "SQL"])
        self.assertEqual([line["chosen"] for line in lines], [True, True, False, False])
        self.assertEqual([line["id"] for line in lines], list(range(len(lines))))

    def test_every_line_offered_is_in_the_cv(self):
        written = {b["text"] for r in CV["experience"] for b in r["bullets"]}
        for line in evidence(CV, POSTING, [], "it"):
            self.assertIn(line["line"], written)

    def test_no_cv_no_lines(self):
        self.assertEqual(evidence({}, POSTING, ["Python"], "en"), [])


class Posting(unittest.TestCase):
    def test_what_it_says_of_itself_without_the_boilerplate(self):
        found = quotes(POSTING)
        self.assertEqual(found[0], "Acme GmbH was founded in 2010 and helps farmers across Europe sell what they grow.")
        self.assertFalse([q for q in found if "equal opportunity" in q or "application" in q])

    def test_the_letter_s_language(self):
        self.assertEqual(letter_language(POSTING), "en")
        self.assertEqual(letter_language({"title": "Addetto paghe", "description": (
            "Siamo alla ricerca di una persona per il nostro ufficio che si occupi delle paghe e dei contributi "
            "con esperienza nella gestione del personale e che sappia lavorare con i colleghi della sede.")}), "it")
        self.assertEqual(letter_language({"title": "Entwickler", "description": (
            "Wir suchen eine Person für unser Team, die mit uns an der Entwicklung der Software arbeitet und "
            "nicht nur die Aufgaben, sondern auch die Kunden kennt.")}), "en")


class HonestGaps(unittest.TestCase):
    GATE = {"gate": "language", "reason": "requires German at ~C1 (profile: B2)"}

    def test_a_language_and_the_years(self):
        found = gaps({"gates": [self.GATE], "seniority": {"years_required": 5, "years_profile": 3}}, "en")
        self.assertEqual(found, [{"id": "language", "text": "You ask for German at C1; mine is B2."},
                                 {"id": "years", "text": "You ask for 5 years of experience; I have 3."}])
        self.assertEqual(gaps({"gates": [{**self.GATE, "reason": "requires German at ~native (profile: none)"}]}, "it"),
                         [{"id": "language", "text": "Chiedete il tedesco a livello madrelingua; io non lo parlo ancora."}])
        self.assertEqual(gaps({"seniority": {"years_required": 3, "years_profile": 1}}, "it")[0]["text"],
                         "Chiedete 3 anni di esperienza; io ne ho uno.")

    def test_nothing_missing_nothing_said(self):
        self.assertEqual(gaps({"gates": [], "seniority": {"years_required": 2, "years_profile": 8}}, "en"), [])
        self.assertEqual(gaps({"gates": [{"gate": "location", "reason": "outside targets"}]}, "en"), [])


class Closings(unittest.TestCase):
    def test_moving_is_offered_never_assumed(self):
        move = next(c for c in closings(POSTING, "Turin", "en") if c["id"] == "move")
        self.assertEqual(move["text"], "I live in Turin and can move to Berlin.")
        self.assertFalse(move["chosen"])
        self.assertEqual(next(c for c in closings(POSTING, "", "it") if c["id"] == "move")["text"], "Posso trasferirmi a Berlin.")

    def test_no_moving_for_a_remote_job_or_the_same_city(self):
        for posting, city in (({**POSTING, "remote": "remote"}, "Turin"), (POSTING, "berlin"), ({**POSTING, "location": ""}, "")):
            self.assertEqual([c["id"] for c in closings(posting, city, "en")], ["talk"])


class Outline(unittest.TestCase):
    def outline(self, **changes):
        return outline(CV, SENDER, POSTING, {"gates": []}, {"skills": ["Python"], "city": "Turin"}, "2026-12-22", **changes)

    def test_the_parts(self):
        parts = self.outline()
        self.assertEqual((parts["language"], parts["date"], parts["greeting"]), ("en", "22 December 2026", "Dear Hiring Team,"))
        self.assertEqual(parts["asks"], "You ask for Python and SQL: skills I have.")
        self.assertEqual(parts["sender"], SENDER)
        self.assertTrue(parts["has_cv"])
        self.assertFalse(parts["translate"])

    def test_the_other_language_says_the_cv_needs_translating(self):
        parts = self.outline(language="it")
        self.assertEqual((parts["language"], parts["subject"]), ("it", "Candidatura: Data Analyst"))
        self.assertTrue(parts["translate"])

    def test_a_language_it_cannot_write_falls_back(self):
        self.assertEqual(self.outline(language="de")["language"], "en")

    def test_without_a_cv_the_page_still_has_a_letter(self):
        parts = outline({}, {}, POSTING, {}, {}, "2026-12-22")
        self.assertFalse(parts["has_cv"])
        self.assertEqual((parts["evidence"], parts["asks"], parts["sender"]["name"]), ([], "", ""))

    def test_the_letter_s_own_words_are_not_empty_phrases(self):
        for lang in LANGUAGES:
            parts = self.outline(language=lang)
            said = " ".join([parts["greeting"], parts["sign_off"], parts["asks"], *(c["text"] for c in parts["closings"])]).lower()
            self.assertFalse([p for p in EMPTY_PHRASES[lang] if p in said])


class WordFile(unittest.TestCase):
    def test_it_says_what_the_page_said(self):
        text = extract_text(io.BytesIO(letter_docx(letter())))
        for said in ("Anna Example", "Acme GmbH", "Application: Data Analyst", "Dear Hiring Team,", "One.", "Two.", "Kind regards,"):
            self.assertIn(said, text)

    def test_no_name_no_empty_heading(self):
        self.assertIn("One.", extract_text(io.BytesIO(letter_docx(letter(name="", contact="")))))

    def test_pasted_text_never_breaks_the_file(self):
        # A vertical tab from Word, a half emoji, markup: XML refuses the first two, and Word would refuse the file.
        pasted = "Before\x0bafter \ud83d & <b>bold</b>\x00"
        with zipfile.ZipFile(io.BytesIO(letter_docx(letter(paragraphs=[pasted], subject=pasted, name=pasted)))) as z:
            for part in ("word/document.xml", "docProps/core.xml"):
                ElementTree.fromstring(z.read(part))  # noqa: S314 - made a line above
            self.assertIn("&lt;b&gt;bold&lt;/b&gt;", z.read("word/document.xml").decode("utf-8"))

    def test_what_xml_can_hold_is_left_alone(self):
        self.assertEqual(xml_text("Perché\tŁódź 😀\nend"), "Perché\tŁódź 😀\nend")
        self.assertEqual(xml_text("one\x0btwo\x0cthree\x1f\ufffe"), "one two three")


class ThroughTheEngine(unittest.TestCase):
    def test_the_file_travels_as_text(self):
        from jsa.web import dispatch

        class Stub:
            from jsa.web import Engine
            letter_file = Engine.letter_file

        out = json.loads(dispatch(Stub(), "letter_file", json.dumps([letter()])))  # type: ignore[arg-type]
        self.assertEqual(base64.b64decode(out)[:2], b"PK")


if __name__ == "__main__":
    unittest.main()
