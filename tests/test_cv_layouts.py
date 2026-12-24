"""The ways people lay out a CV, Italians above all: forms, exports, columns, seasons, and what a Word file hides."""

import io
import json
import unittest
import zipfile
from datetime import date

from jsa.cvimport import parse, years_of_experience
from jsa.docx import extract_text
from tools.bench_cvs import CVS, read, wrong

TODAY = date(2026, 12, 24)


def languages(text):
    return {lang["code"]: lang["level"] for lang in parse(text).languages}


def roles(text):
    return [(r["title"], r["company"], r["location"], r["start"], r["end"]) for r in parse(text).experience]


class TestLabelledCVs(unittest.TestCase):
    def test_every_cv_of_the_benchmark_reads_as_a_person_reads_it(self):
        data = json.loads(CVS.read_text("utf-8"))
        self.assertGreaterEqual(len(data["cvs"]), 40)
        for cv in data["cvs"]:
            with self.subTest(cv["id"]):
                got = read(cv["text"], date.fromisoformat(data["today"]))
                self.assertEqual({f: got[f] for f in wrong(cv, got)}, {})


class TestItalianForms(unittest.TestCase):
    FORM = """FORMATO EUROPEO PER IL CURRICULUM VITAE
INFORMAZIONI PERSONALI
Nome
Rossi Maria
Indirizzo
Via Roma 10, 47921 Rimini
ESPERIENZA LAVORATIVA
• Date (da – a)
Da marzo 2019 a oggi
• Nome e indirizzo del datore di lavoro
Hotel Miramare, Rimini
• Tipo di azienda o settore
Alberghiero
• Tipo di impiego
Cuoca
• Principali mansioni e responsabilità
Preparazione dei primi piatti
ISTRUZIONE E FORMAZIONE
• Date (da – a)
2016
• Nome e tipo di istituto di istruzione o formazione
Istituto alberghiero Malatesta
• Principali materie / abilità professionali oggetto dello studio
Cucina, merceologia
• Qualifica conseguita
Diploma alberghiero
CAPACITÀ E COMPETENZE PERSONALI
MADRELINGUA
ITALIANO
ALTRE LINGUE
INGLESE
• Capacità di lettura
Eccellente
• Capacità di scrittura
Buono
• Capacità di espressione orale
Buono
"""

    def test_the_old_european_format(self):
        draft = parse(self.FORM)
        self.assertEqual((draft.name, draft.location), ("Rossi Maria", "Rimini"))
        self.assertEqual(roles(self.FORM), [("Cuoca", "Hotel Miramare", "Rimini", "marzo 2019", "oggi")])
        self.assertEqual([b["text"] for b in draft.experience[0]["bullets"]], ["Preparazione dei primi piatti"])
        self.assertEqual(languages(self.FORM), {"it": "native", "en": "B2"})
        self.assertEqual([(e["degree"], e["institution"], e["date"]) for e in draft.education],
                         [("Diploma alberghiero", "Istituto alberghiero Malatesta", "2016")])
        self.assertEqual(draft.certifications, [])

    def test_a_label_for_each_fact(self):
        text = ("ESPERIENZE\nPeriodo: 01/2020 - oggi\nAzienda: Rossi Srl, Bari\nRuolo: Contabile\n"
                "Periodo: 2016 - 2019\nAzienda: Bianchi Snc\nRuolo: Segretaria\n")
        self.assertEqual([r[:2] for r in roles(text)], [("Contabile", "Rossi Srl"), ("Segretaria", "Bianchi Snc")])


class TestRoles(unittest.TestCase):
    def test_the_job_written_under_its_dates(self):
        text = ("ESPERIENZA\nElettrosud Srl, Marcianise\n(CE)\n2019 - in corso\nElettricista industriale\n"
                "Manutenzione di quadri e linee di produzione\nImpianti Coppola, Caserta\n2015 - 2018\nApprendista elettricista\n")
        self.assertEqual(roles(text), [
            ("Elettricista industriale", "Elettrosud Srl", "Marcianise (CE)", "2019", "in corso"),
            ("Apprendista elettricista", "Impianti Coppola", "Caserta", "2015", "2018")])

    def test_dates_italians_write(self):
        for dates in ("dal 2019 ad oggi", "Da febbraio 2019", "02/2019 - attuale", "febbraio 2019 – in corso", "Dal 1 febbraio 2019"):
            with self.subTest(dates):
                found = parse(f"ESPERIENZA\nCuoco - Hotel Miramare, Rimini\n{dates}\nCucina di pesce\n").experience
                self.assertEqual([(r["title"], r["company"]) for r in found], [("Cuoco", "Hotel Miramare")])
                self.assertIn(years_of_experience(found, TODAY), (7, 8))    # a year alone starts in January

    def test_a_season_counts_for_its_months(self):
        found = parse("ESPERIENZA\nCameriera - Bagno Nettuno, Rimini\nEstate 2024\nServizio in spiaggia\n").experience
        self.assertEqual([r["title"] for r in found], ["Cameriera"])
        self.assertEqual(years_of_experience(found, TODAY), 0)

    def test_marketing_is_not_march(self):
        self.assertEqual(roles("ESPERIENZA\nStudio Kappa\nResponsabile marketing\n2019 - 2021\n")[0][3:], ("2019", "2021"))


class TestWhoAndWhere(unittest.TestCase):
    def test_contacts_with_nothing_between_them(self):
        draft = parse("Noemi Ruggiero\nEstetista\nSalerno +39 333 0000000 noemi@example.com\nESPERIENZA\n")
        self.assertEqual((draft.name, draft.headline, draft.location, draft.phone),
                         ("Noemi Ruggiero", "Estetista", "Salerno", "+39 333 0000000"))

    def test_dates_are_not_a_phone_number(self):
        self.assertEqual(parse("Luca Neri\nNato il 12/03/1992\n2019 - 2021\n").phone, "")

    def test_a_side_column_read_first(self):
        text = "Contatti\nluca.neri@example.com\nLingue\nInglese B2\nLuca Neri\nIdraulico\nTrento\nEsperienza\nIdraulico\nRossi Srl\n2019 - 2021\n"
        draft = parse(text)
        self.assertEqual((draft.name, draft.headline, draft.location), ("Luca Neri", "Idraulico", "Trento"))
        self.assertEqual(roles(text)[0][:2], ("Idraulico", "Rossi Srl"))


class TestLanguages(unittest.TestCase):
    def test_an_italian_cv_that_does_not_name_italian(self):
        self.assertEqual(languages("Luca Neri\nESPERIENZA\nIdraulico\nRossi Srl\n2019 - 2021\nLINGUE\nInglese - elementare\n"),
                         {"it": "native", "en": "A2"})

    def test_who_has_another_mother_tongue_keeps_it(self):
        text = "Ana Silva\nESPERIENZA\nColf\nFamiglia Rossi\n2019 - 2021\nLINGUE\nPortoghese madrelingua\nInglese B1\n"
        self.assertEqual(languages(text), {"it": "C1", "pt": "native", "en": "B1"})

    def test_two_languages_with_one_level(self):
        self.assertEqual(languages("LINGUE\nFrancese e wolof: madrelingua\nItaliano: C1\n"),
                         {"fr": "native", "wo": "native", "it": "C1"})


class TestWordFiles(unittest.TestCase):
    """What a .docx holds beside its paragraphs."""

    @staticmethod
    def paragraph(text):
        return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"

    def text(self, body, header=""):
        file = io.BytesIO()
        with zipfile.ZipFile(file, "w") as z:
            z.writestr("word/document.xml", f"<w:document><w:body>{body}</w:body></w:document>")
            for number in (1, 2) if header else ():
                z.writestr(f"word/header{number}.xml", f"<w:hdr>{header}</w:hdr>")
        file.seek(0)
        return extract_text(file)

    def test_the_page_header_comes_first_and_once(self):
        header = self.paragraph("Luca Neri") + self.paragraph("Trento")
        self.assertEqual(self.text(self.paragraph("ESPERIENZA") + self.paragraph("Trento"), header), "Luca Neri\nESPERIENZA\nTrento")

    def test_a_text_box_is_read_once(self):
        inside = f"<w:txbxContent>{self.paragraph('Luca Neri')}</w:txbxContent>"
        box = ("<w:p><w:r><mc:AlternateContent><mc:Choice><wp:posOffset>123456</wp:posOffset>"
               f"{inside}</mc:Choice><mc:Fallback>{inside}</mc:Fallback></mc:AlternateContent></w:r></w:p>")
        self.assertEqual(self.text(box + self.paragraph("Idraulico")).split(), ["Luca", "Neri", "Idraulico"])

    def test_field_codes_and_deleted_words_are_not_text(self):
        body = ('<w:p><w:r><w:instrText xml:space="preserve"> HYPERLINK "mailto:x" </w:instrText></w:r>'
                "<w:r><w:t>luca@example.com</w:t></w:r><w:del><w:r><w:delText>old</w:delText></w:r></w:del></w:p>")
        self.assertEqual(self.text(body), "luca@example.com")


if __name__ == "__main__":
    unittest.main()
