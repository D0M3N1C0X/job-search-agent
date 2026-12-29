"""The CV put in the order one posting asks for (jsa/tailor.py): it selects and orders, and adds nothing."""

from __future__ import annotations

import io
import json
import unittest
import zipfile

from jsa.bridge import Bridge
from jsa.docx import extract_text
from jsa.esco import Esco
from jsa.tailor import MOST_LINES, outline, resume_docx, when

CV = {
    "identity": {"headline": "Infermiera"},
    "summaries": {"cv": "Infermiera con otto anni di esperienza in terapia intensiva."},
    "experience": [
        {"title": "Infermiera", "company": "Ospedale di Prova", "location": "Bologna", "start": "marzo 2019", "end": "presente", "bullets": [
            {"text": "Turni di notte e nei giorni festivi"},
            {"text": "Assistenza a 8 pazienti ventilati per turno"},
            {"text": "Somministrazione di farmaci con triage in ingresso"}]},
        {"title": "Commessa", "company": "Negozio Esempio", "location": "", "start": "2014", "end": "2016", "bullets": [
            {"text": "Vendita e cassa"}]},
    ],
    "skill_groups": {"cv": {"label": "Skills", "items": ["Medicazioni", "Triage"]}},
    "education": [{"degree": "Laurea in Infermieristica", "institution": "Università di Prova", "date": "novembre 2016", "grade": "110/110"}],
    "languages": [{"code": "it", "level": "native"}, {"code": "de", "level": "B1"}],
    "certifications": ["BLS"],
}
POSTING = {"title": "Nurse", "company": "Example Klinik", "description":
           "You look after ventilated patients and give medication. Triage is part of the job. ECMO is welcome."}
BREAKDOWN = {"skills": {"must_have": ["triage", "ECMO"], "nice_to_have": ["BLS"]}}
SENDER = {"name": "Giulia Esempio", "email": "giulia@example.com", "phone": "+39 000", "location": "Bologna"}


def made(**changes: object) -> dict[str, object]:
    return {"language": "en", "name": "Giulia Esempio", "headline": "Nurse", "contact": "Bologna · giulia@example.com",
            "summary": "Eight years in intensive care.", "skills": ["Triage", "BLS"],
            "roles": [{"title": "Nurse", "company": "Ospedale di Prova", "location": "Bologna", "dates": "March 2019 – present",
                       "lines": ["Cared for 8 ventilated patients"]}],
            "education": [{"title": "Nursing degree", "where": "Università di Prova", "date": "2016"}],
            "languages": ["Italian: native"], "certifications": ["BLS"], **changes}


class Outline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.esco = Esco.load(["en", "it"])
        cls.bridge = Bridge(cls.esco)

    def outline(self, cv: dict = CV, posting: dict = POSTING, language: str | None = None, **settings: object) -> dict:
        return outline(cv, SENDER, posting, BREAKDOWN, settings, language, self.esco, self.bridge)

    def test_the_lines_that_answer_come_first_in_another_language_too(self):
        lines = self.outline()["roles"][0]["lines"]
        self.assertEqual(lines[-1]["text"], "Turni di notte e nei giorni festivi")
        self.assertEqual(lines[0]["text"], "Somministrazione di farmaci con triage in ingresso")
        self.assertEqual(lines[0]["why"], ["Triage"])
        self.assertEqual(lines[1]["why"], ["ventilated"])      # "pazienti" and "patients" are likely, and not shown

    def test_every_line_is_the_cv_s_own_and_none_is_lost(self):
        for language in ("en", "it"):
            for role, was in zip(self.outline(language=language)["roles"], CV["experience"], strict=True):
                self.assertEqual({x["text"] for x in role["lines"]}, {b["text"] for b in was["bullets"]})
                self.assertEqual([was["bullets"][x["was"]]["text"] for x in role["lines"]], [x["text"] for x in role["lines"]])

    def test_the_jobs_stay_in_the_order_of_the_cv(self):
        self.assertEqual([r["company"] for r in self.outline()["roles"]], ["Ospedale di Prova", "Negozio Esempio"])

    def test_what_the_posting_names_and_the_cv_does_not_is_a_question(self):
        found = self.outline()
        self.assertEqual(found["not_said"], ["ECMO"])
        self.assertNotIn("ECMO", json.dumps([found["skills"], found["roles"], found["summary"]]))

    def test_the_skills_asked_for_go_first_with_those_confirmed_in_the_search(self):
        found = self.outline(skills=["triage", "Excel"])["skills"]
        self.assertEqual([(s["text"], s["asked"]) for s in found], [("Triage", True), ("Medicazioni", False), ("Excel", False)])

    def test_a_skill_is_said_in_english_or_marked_and_a_tool_is_neither(self):
        cv = {**CV, "skill_groups": {"cv": {"items": ["Contabilità", "Saldatura", "Medicazioni", "AutoCAD", "HACCP"]}}}
        found = {s["text"]: (s["said"], s["from"]) for s in self.outline(cv=cv)["skills"]}
        self.assertEqual(found, {"Contabilità": ("accounting", ""), "Saldatura": ("", "it"), "Medicazioni": ("", "it"),
                                 "AutoCAD": ("", ""), "HACCP": ("", "")})
        self.assertEqual({(s["said"], s["from"]) for s in self.outline(cv=cv, language="it")["skills"]}, {("", "")})

    def test_a_job_and_its_dates_are_said_in_the_language_of_the_application(self):
        role = self.outline()["roles"][0]
        self.assertEqual((role["title"], role["said_title"].lower(), role["from"]), ("Infermiera", "nurse", ""))
        self.assertEqual((role["start"], role["end"]), ("March 2019", "present"))
        self.assertEqual(role["lines"][0]["from"], "it")
        there = self.outline(language="it")
        self.assertEqual((there["roles"][0]["said_title"], there["roles"][0]["end"]), ("Infermiera", "oggi"))
        self.assertEqual({x["from"] for r in there["roles"] for x in r["lines"]}, {""})

    def test_the_languages_corrected_in_the_search_win(self):
        said = self.outline(languages=[{"code": "de", "level": "C1"}])["languages"]
        self.assertEqual(said, [{"code": "de", "level": "C1"}])

    def test_a_long_cv_starts_on_two_pages(self):
        many = {**CV, "experience": [{"title": "Cuoco", "company": f"Ristorante {i}", "start": "2010", "end": "2012",
                                      "bullets": [{"text": f"Preparazione dei piatti numero {j}"} for j in range(9)]} for i in range(9)]}
        roles = self.outline(cv=many)["roles"]
        on = [sum(x["on"] for x in r["lines"]) for r in roles]
        self.assertEqual(sum(on), MOST_LINES)
        self.assertEqual(on, sorted(on, reverse=True))
        self.assertEqual(sum(len(r["lines"]) for r in roles), 81)

    def test_no_cv(self):
        found = self.outline(cv={"experience": [], "education": []})
        self.assertFalse(found["has_cv"])
        self.assertEqual(found["roles"], [])


class Dates(unittest.TestCase):
    def test_months_and_today(self):
        for text, english, italian in (
            ("marzo 2019", "March 2019", "marzo 2019"), ("Sept. 2020", "September 2020", "settembre 2020"),
            ("dic 2021", "December 2021", "dicembre 2021"), ("May 2020", "May 2020", "maggio 2020"),
            ("in corso", "present", "oggi"), ("Presente", "present", "oggi"), ("09/2016", "09/2016", "09/2016"), ("2018", "2018", "2018"), ("", "", ""),
        ):
            with self.subTest(text=text):
                self.assertEqual((when(text, "en"), when(text, "it")), (english, italian))


class Word(unittest.TestCase):
    def test_it_opens_and_says_what_was_approved(self):
        data = resume_docx(made())
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertIn('w:val="en-GB"', z.read("word/styles.xml").decode())
        text = extract_text(io.BytesIO(data))
        for said in ("Giulia Esempio", "Nurse, Ospedale di Prova", "March 2019 – present", "Cared for 8 ventilated patients", "Triage · BLS", "Italian: native"):
            self.assertIn(said, text)
        self.assertLess(text.index("Experience"), text.index("Education"))

    def test_italian_headings_and_spelling(self):
        data = resume_docx(made(language="it"))
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertIn('w:val="it-IT"', z.read("word/styles.xml").decode())
        self.assertIn("Esperienza", extract_text(io.BytesIO(data)))

    def test_a_part_left_empty_has_no_heading(self):
        text = extract_text(io.BytesIO(resume_docx(made(summary=" ", skills=[], education=[], languages=[], certifications=[]))))
        for heading in ("Profile", "Skills", "Education", "Languages", "Certificates"):
            self.assertNotIn(heading, text)


if __name__ == "__main__":
    unittest.main()
