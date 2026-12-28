"""Cover letters by rule (jsa/letters.py): what is offered is true, what could be false is left to the person."""

from __future__ import annotations

import base64
import io
import json
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from jsa.docx import extract_text, xml_text
from jsa.esco import COUNTRY_LANGUAGES, Esco
from jsa.letter_words import COUNTRY, destination, employer, said_in, spoken, written_in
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
    opening,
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

    def test_after_the_opening_the_job_is_this_one(self):
        self.assertEqual(as_sentence("Trained 12 colleagues", "Analyst", "Acme", "en", after=True), "In this job I trained 12 colleagues.")
        self.assertEqual(as_sentence("Gestione delle paghe", "Analista", "Acme", "it", after=True), "In questo lavoro: gestione delle paghe.")

    def test_a_present_verb_is_told_from_a_noun(self):
        for lang, line, said in (
            ("en", "Run a platform for 60 services", "As Analyst at Acme, I run a platform for 60 services."),
            ("en", "Lead a team of 5", "As Analyst at Acme, I lead a team of 5."),
            ("en", "Lead generation for 3 markets", "As Analyst at Acme: lead generation for 3 markets."),
            ("it", "Gestisco 200 cedolini", "In Acme, come Analyst, gestisco 200 cedolini."),
            ("it", "Diventata responsabile di turno", "In Acme, come Analyst, sono diventata responsabile di turno."),
        ):
            with self.subTest(line=line):
                self.assertEqual(as_sentence(line, "Analyst", "Acme", lang), said)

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


NURSE = {"experience": [
    {"title": "Infermiera", "company": "Clinica Esempio", "start": "03/2022", "end": "oggi", "bullets": [
        {"text": "Assistenza a 14 pazienti per turno"}, {"text": "Formazione di due colleghi neoassunti"}]},
    {"title": "Infermiera", "company": "RSA Prova", "start": "01/2019", "end": "02/2022", "bullets": [
        {"text": "Somministrazione delle terapie e medicazioni"}]},
    {"title": "Referente clienti privati", "company": "Banca Prova", "start": "2012", "end": "2014", "bullets": [
        {"text": "Consulenza su mutui e prestiti"}]},
]}


class AcrossLanguages(unittest.TestCase):
    """An Italian CV and a letter in English: what is known is said in English, what is not is marked."""

    @classmethod
    def setUpClass(cls):
        cls.esco = Esco.load(["en", "it"])

    def test_the_language_of_a_short_line(self):
        for line, otherwise, said in (
            ("report in Power BI, query SQL, pulizia dei dati in Python", "it", "it"),
            ("taglio, piega, colore, consulenza alle clienti", "", "it"),
            ("Run a Kubernetes platform; cut deploy time from 40 to 6 minutes", "it", "en"),
            ("Gestion des réclamations clients", "fr", "fr"),
            ("Betreuung der Kunden im Außendienst", "de", "de"),
            ("Excel, SAP", "it", "it"),
        ):
            with self.subTest(line=line):
                self.assertEqual(written_in(line, otherwise), said)

    def test_a_title_is_translated_whole_or_not_at_all(self):
        for title, language, said in (
            ("Infermiera", "en", "nurse"), ("Contabile senior", "en", "senior accountant"), ("Tornitore CNC", "en", "CNC operator"),
            ("Impiegata contabile", "en", "accounts clerk"), ("Tirocinante data analyst", "en", "trainee data analyst"),
            ("Senior Data Analyst", "en", "Senior Data Analyst"), ("Nurse", "it", "infermiere"),
            ("Cameriera ai piani", "it", "cameriera ai piani"),
            ("Medico in formazione specialistica", "en", ""), ("Referente clienti privati", "en", ""), ("", "en", ""),
        ):
            with self.subTest(title=title, language=language):
                self.assertEqual(said_in(self.esco, title, language), said)
        self.assertEqual(said_in(None, "Infermiera", "en"), "")

    def test_lines_come_marked_with_their_language(self):
        lines = {line["line"]: line for line in evidence(NURSE, POSTING, [], "en", self.esco)}
        nurse, bank = lines["Assistenza a 14 pazienti per turno"], lines["Consulenza su mutui e prestiti"]
        self.assertEqual(nurse["text"], "As nurse at Clinica Esempio: assistenza a 14 pazienti per turno.")
        self.assertEqual((nurse["foreign"], nurse["title_foreign"], nurse["from"]), (True, False, "it"))
        self.assertTrue(bank["title_foreign"])
        for line in evidence(NURSE, POSTING, [], "it", self.esco):
            self.assertEqual((line["foreign"], line["title_foreign"], line["from"], line["said_title"].lower()), (False, False, "", line["title"].lower()))

    def test_the_opening_counts_the_years_of_that_job(self):
        self.assertEqual(opening(NURSE, "en", "2026-12-24", self.esco)["text"], "I have 8 years of experience as a nurse, now at Clinica Esempio.")
        self.assertEqual(opening(NURSE, "it", "2026-12-24", self.esco)["text"],
                         "Ho 8 anni di esperienza come infermiera, oggi presso Clinica Esempio.")

    def test_the_opening_does_not_give_every_year_the_last_level(self):
        cv = {"experience": [{"title": "Contabile senior", "company": "Alfa, remote", "start": "2024", "end": "2025"},
                             {"title": "Contabile", "company": "Beta", "start": "2018", "end": "2023"}]}
        self.assertEqual(opening(cv, "en", "2026-12-24", self.esco)["text"], "I have 8 years of experience as an accountant, most recently at Alfa.")

    def test_the_opening_says_every_year_of_the_job_it_was(self):
        """Nine years, four of them as a business partner, are not nine years as one."""
        cv = {"experience": [
            {"title": "HR Business Partner", "company": "Alfa", "start": "2022", "end": "present", "bullets": [{"text": "Led the pay review for the whole of the company"}]},
            {"title": "HR Generalist", "company": "Beta", "start": "2017", "end": "2021", "bullets": [{"text": "Hired forty people for the shops of the north"}]}]}
        text = opening(cv, "en", "2026-12-24", self.esco)["text"]
        self.assertRegex(text, r"^I have \d+ years of experience as an HR Generalist and HR Business Partner, now at Alfa\.$")
        cv["experience"].append({"title": "HR Generalist", "company": "Gamma", "start": "2012", "end": "2016"})
        more = opening(cv, "en", "2026-12-24", self.esco)["text"]
        self.assertIn("as an HR Generalist and HR Business Partner, now", more)
        self.assertGreater(int(more.split()[2]), int(text.split()[2]))

    def test_a_title_written_in_capitals_is_not_shouted(self):
        for title, said in (("MULETTISTA", "mulettista"), ("HR BUSINESS PARTNER", "HR business partner"), ("OSS", "OSS"),
                            ("JAVA DEVELOPER", "Java developer"), ("R&D MANAGER", "R&D manager"), ("Data Analyst", "Data Analyst")):
            self.assertEqual(spoken(title), said)
        cv = {"experience": [{"title": "MULETTISTA", "company": "Prova Srl", "start": "2019", "end": "present", "bullets": [{"text": "Carico di 40 camion al giorno"}]}]}
        self.assertRegex(opening(cv, "it", "2026-12-24", self.esco)["text"], r"^Ho \d anni di esperienza come mulettista, oggi presso Prova Srl\.$")

    def test_a_kind_of_the_same_job_is_counted_and_not_named(self):
        cv = {"experience": [
            {"title": "Infermiera", "company": "Clinica Esempio", "start": "2020", "end": "present", "bullets": [{"text": "Assistenza a 14 pazienti per turno"}]},
            {"title": "Infermiera di reparto", "company": "Ospedale Prova", "start": "2015", "end": "2019", "bullets": [{"text": "Assistenza ai pazienti del reparto"}]}]}
        self.assertRegex(opening(cv, "it", "2026-12-24", self.esco)["text"], r"^Ho 1[12] anni di esperienza come infermiera, oggi presso Clinica Esempio\.$")

    def test_an_opening_without_dates_or_with_a_title_no_one_can_say(self):
        cv = {"experience": [{"title": "Referente clienti privati", "company": "Banca Prova", "bullets": [{"text": "Consulenza su mutui e prestiti"}]}]}
        said = opening(cv, "en", "2026-12-24", self.esco)
        self.assertEqual((said["title_foreign"], said["from"]), (True, "it"))
        self.assertEqual(opening(cv, "en", "2026-12-24", self.esco, "account manager")["text"], "I have worked as an account manager at Banca Prova.")
        for language, says in (("en", "now at Fabbrica Esempio S.p.A."), ("it", "oggi presso Fabbrica Esempio S.p.A.")):
            cv = {**NURSE, "experience": [{**NURSE["experience"][0], "company": "Fabbrica Esempio S.p.A."}]}
            text = opening(cv, language, "2026-12-24", self.esco)["text"]
            self.assertTrue(text.endswith(says), f"one full stop, not two: {text}")
        self.assertIsNone(opening({"experience": [{"title": "", "company": "Alfa"}]}, "en", "2026-12-24", self.esco))
        self.assertIsNone(opening({}, "en", "2026-12-24"))

    def test_an_employer_without_how_the_work_was_done(self):
        self.assertEqual([employer(n) for n in ("CloudSoft, remote", "Studio Neri (smart working)", "Freelance", "Remote Srl")],
                         ["CloudSoft", "Studio Neri", "", "Remote Srl"])

    def test_the_jobs_are_named_as_on_the_page_that_compares_countries(self):
        root = Path(__file__).resolve().parent.parent
        names = json.loads((root / "jsa/data/job_names.json").read_text(encoding="utf-8"))["names"]
        jobs = json.loads((root / "relocation/where_jobs.json").read_text(encoding="utf-8"))["jobs"]
        self.assertEqual(set(names), {job["codes"][0] for job in jobs})
        differ = [job["en"] for job in jobs if names[job["codes"][0]][0].lower() != job["en"].lower()]
        self.assertLessEqual(len(differ), 6, differ)


class Posting(unittest.TestCase):
    def test_what_it_says_of_itself_without_the_boilerplate(self):
        found = quotes(POSTING)
        self.assertEqual(found[0], "Acme GmbH was founded in 2010 and helps farmers across Europe sell what they grow.")
        self.assertFalse([q for q in found if "equal opportunity" in q or "application" in q])

    def test_in_the_posting_s_language_and_not_what_the_job_does(self):
        posting = {"title": "Koch (m/w/d)", "company": "Beispiel Hotels", "description": (
            "Beispiel Hotels ist seit 1950 ein Familienunternehmen mit 400 Mitarbeitenden in den Alpen.\n"
            "Du kochst mit uns für bis zu 200 Gäste und bist für die kalte Küche verantwortlich.\n"
            "Wir bieten dir eine Wohnung, die wir für die ganze Saison bezahlen, und viel mehr.")}
        self.assertEqual(quotes(posting), ["Beispiel Hotels ist seit 1950 ein Familienunternehmen mit 400 Mitarbeitenden in den Alpen."])
        self.assertEqual(quotes({"title": "Cook", "company": "Acme", "description": (
            "Prepare breakfast for our 200 guests and keep the kitchen of our hotel clean at all times.\n"
            "Acme is committed to an inclusive workplace, and we make reasonable accommodations for all.")}), [])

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

    def test_a_place_no_one_would_name_becomes_its_country(self):
        towns = {"Visp": 0, "Vienna": 1, "Aix en Provence": 1}
        for location, country, english, italian in (
            ("CH - Visp", "CH", "to Switzerland", "in Svizzera"), ("Vienna, Austria", "AT", "to Vienna", "a Vienna"),
            ("aix en Provence, fr", "FR", "to Aix en Provence", "ad Aix en Provence"),
            ("HQ Paris 4094|107 Avenue", "FR", "to France", "in Francia"), ("Community Based, gb", "GB", "to the United Kingdom", "nel Regno Unito"),
            ("België, be", "BE", "to Belgium", "in Belgio"), ("Amsterdam", "NL", "to the Netherlands", "nei Paesi Bassi"),
        ):
            with self.subTest(location=location):
                posting = {"location": location, "country": country, "remote": "unknown"}
                for language, said in (("en", english), ("it", italian)):
                    self.assertEqual(destination(posting, "Turin", language, lambda name, code: bool(towns.get(name))), said)
        self.assertEqual(destination({"location": "3 Hardman Square", "country": ""}, "", "en", lambda *_: True), "")

    def test_every_country_of_the_feed_can_be_named(self):
        self.assertFalse([code for code in COUNTRY_LANGUAGES if code not in COUNTRY and code != "UA"])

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

    def test_the_first_line_of_the_opening_s_job_has_a_way_to_follow_it(self):
        parts = self.outline()
        self.assertEqual(parts["opening"]["text"], "I have worked as a Data Analyst at Example Retail.")
        line = next(line for line in parts["evidence"] if line["role"] == parts["opening"]["role"])
        self.assertTrue(line["after"].startswith("In this job I built "))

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
