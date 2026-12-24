"""Reading a CV that somebody else wrote.

A CV has no schema. These tests pin the shapes the parser claims to handle and,
just as importantly, the cases where it must refuse rather than guess.
"""

import io
import unittest
import zipfile
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from datetime import date

from jsa.cvimport import (UnreadableCV, Draft, language_code, parse, read_bytes, read_text, to_profile,
                          years_of_experience, _heading)
from jsa import pdftext
from jsa.docx import extract_text as docx_text
from jsa.pdftext import extract, legibility
from jsa.util import read_json

OLD_WORD = Path(__file__).parent / "fixtures" / "cv-word97.doc"

EXAMPLE = Path(__file__).resolve().parent.parent / "profile.example" / "profile.json"

ENGLISH = """ALEX RIVERA
HR Operations | People Analytics
Amsterdam, Netherlands · EU Citizen
+31 6 12345678 · alex@example.com
linkedin.com/in/alexrivera · github.com/alexrivera

PROFILE
HR operations specialist working across three European entities.

CORE SKILLS
Employee Relations · HR Policy · Case Management · Python · SQL

PROFESSIONAL EXPERIENCE
HR Operations Specialist — Example CorpJan 2024 – Present
Example Corp · Amsterdam (Hybrid)
Resolved around 120 HR cases per week across three European entities.
Turned recurring case patterns into process changes.

HR AssistantSep 2022 – Dec 2023
Sample Group · Rotterdam
Supported onboarding for around 300 employees.

EDUCATION
MSc Human Resource Management — 110/1102022
Example University · Coursework: Labour Law

LANGUAGES & CERTIFICATIONS
English (C1) · Dutch (B1) · Spanish (native)
People Analytics — Some University, 2024
"""

ITALIAN = """GIULIA BIANCHI
Specialista Risorse Umane
Milano, Italia
+39 333 1234567 · giulia@example.com

PROFILO
Specialista HR con esperienza in amministrazione del personale.

COMPETENZE
Amministrazione del personale · Relazioni sindacali · Excel

ESPERIENZA PROFESSIONALE
HR SpecialistGen 2023 – Presente
Esempio SpA · Milano
Gestione di 150 pratiche al mese.

FORMAZIONE
Laurea Magistrale in Economia2021
Università di Bologna

LINGUE
Italiano (madrelingua) · Inglese (B2)
"""


class TestHeadings(unittest.TestCase):
    def test_english_and_italian_headings_are_both_recognised(self):
        self.assertEqual(_heading("PROFESSIONAL EXPERIENCE"), "experience")
        self.assertEqual(_heading("Esperienza professionale"), "experience")
        self.assertEqual(_heading("FORMAZIONE"), "education")
        self.assertEqual(_heading("Lingue"), "languages")

    def test_letter_spaced_headings_are_recognised(self):
        # Designers letter-space headings and a PDF preserves it faithfully.
        self.assertEqual(_heading("P R O F E S S I O N A L  E X P E R I E N C E"), "experience")
        self.assertEqual(_heading("E D U C A T I O N"), "education")

    def test_ordinary_sentences_are_not_headings(self):
        self.assertIsNone(_heading("Resolved around 120 HR cases per week."))
        self.assertIsNone(_heading("Example Corp · Amsterdam"))


class TestParsingEnglish(unittest.TestCase):
    def setUp(self):
        self.draft = parse(ENGLISH, "text")

    def test_identity(self):
        self.assertEqual(self.draft.name, "ALEX RIVERA")
        self.assertEqual(self.draft.email, "alex@example.com")
        self.assertEqual(self.draft.phone, "+31 6 12345678")
        self.assertEqual(self.draft.linkedin, "linkedin.com/in/alexrivera")
        self.assertEqual(self.draft.github, "github.com/alexrivera")
        self.assertEqual(self.draft.country, "NL")

    def test_experience_roles_and_bullets(self):
        self.assertEqual(len(self.draft.experience), 2)
        first = self.draft.experience[0]
        self.assertIn("HR Operations Specialist", first["title"])
        self.assertEqual(first["start"], "Jan 2024")
        self.assertEqual(first["end"], "Present")
        self.assertEqual(first["company"], "Example Corp")
        self.assertEqual(len(first["bullets"]), 2)

    def test_languages_with_levels(self):
        levels = {l["name"]: l["level"] for l in self.draft.languages}
        self.assertEqual(levels.get("English"), "C1")
        self.assertEqual(levels.get("Spanish"), "native")

    def test_skills_are_split_on_separators(self):
        self.assertIn("Employee Relations", self.draft.skills)
        self.assertIn("Python", self.draft.skills)

    def test_nothing_is_reported_missing(self):
        self.assertEqual(self.draft.missing, [])


class TestParsingItalian(unittest.TestCase):
    def test_an_italian_cv_parses_too(self):
        draft = parse(ITALIAN, "text")
        self.assertEqual(draft.name, "GIULIA BIANCHI")
        self.assertEqual(draft.country, "IT")
        self.assertEqual(len(draft.experience), 1)
        self.assertEqual(draft.experience[0]["end"], "Presente")
        levels = {l["name"]: l["level"] for l in draft.languages}
        self.assertEqual(levels.get("Italiano"), "native")   # madrelingua
        self.assertEqual(levels.get("Inglese"), "B2")


class TestRefusals(unittest.TestCase):
    def test_a_missing_file_is_refused_clearly(self):
        with self.assertRaises(UnreadableCV) as caught:
            read_text("/nowhere/cv.docx")
        self.assertIn("does not exist", str(caught.exception))
        self.assertEqual(caught.exception.reason, "missing")

    def test_an_unsupported_format_names_what_is_supported(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "cv.pages"
            path.write_text("x" * 500)
            with self.assertRaises(UnreadableCV) as caught:
                read_text(path)
        self.assertIn(".docx", str(caught.exception))
        self.assertEqual(caught.exception.reason, "unsupported")

    def test_an_almost_empty_file_is_refused(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "cv.txt"
            path.write_text("Alex Rivera")
            with self.assertRaises(UnreadableCV) as caught:
                read_text(path)
        self.assertEqual(caught.exception.reason, "too_short")

    def test_a_damaged_doc_renamed_to_docx_is_refused_without_a_traceback(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "cv.docx"
            path.write_bytes(b"\xd0\xcf\x11\xe0" + b"\0" * 600)   # the OLE header of a .doc
            with self.assertRaises(UnreadableCV) as caught:
                read_text(path)
        self.assertIn("does not open as a .docx", str(caught.exception))
        self.assertEqual(caught.exception.reason, "broken")

    def test_a_docx_that_inflates_to_gigabytes_is_refused_before_it_does(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "cv.docx"
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("word/document.xml", "<w:p>" + "x" * 5000 + "</w:p>")
            with mock.patch("jsa.docx.MAX_DOCUMENT_XML", 1000):
                with self.assertRaises(UnreadableCV):
                    read_text(path)


class TestToProfile(unittest.TestCase):
    def test_the_draft_fills_the_example_shape(self):
        profile = to_profile(parse(ENGLISH, "text"), read_json(EXAMPLE))
        self.assertEqual(profile["identity"]["name"], "ALEX RIVERA")
        self.assertEqual(profile["identity"]["email"], "alex@example.com")
        self.assertEqual(len(profile["experience"]), 2)
        self.assertIn("preferences", profile)          # defaults survive
        self.assertIn("NL", profile["preferences"]["countries_allowed"])

    def test_an_empty_draft_leaves_the_example_untouched(self):
        base = read_json(EXAMPLE)
        profile = to_profile(Draft(), base)
        self.assertEqual(profile["identity"]["name"], base["identity"]["name"])


def minimal_pdf(text: str, compress: bool) -> bytes:
    """A hand-built PDF with one uncompressed or deflated content stream."""
    content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    if compress:
        stream, filt = zlib.compress(content), b"/Filter /FlateDecode "
    else:
        stream, filt = content, b""
    objs = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<<" + filt + b"/Length " + str(len(stream)).encode() + b">>stream\n" + stream + b"\nendstream",
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    out = b"%PDF-1.4\n"
    for i, body in enumerate(objs, 1):
        out += str(i).encode() + b" 0 obj\n" + body + b"\nendobj\n"
    return out + b"trailer<</Root 1 0 R>>\n%%EOF"


def placed_pdf(content: bytes) -> bytes:
    """A PDF whose font has /Widths: every glyph 500/1000 em, the space 250."""
    stream = zlib.compress(content)
    cmap = (b"/CIDInit /ProcSet findresource begin begincmap 1 begincodespacerange <00> <FF> "
            b"endcodespacerange 1 beginbfrange <20> <7E> <0020> endbfrange endcmap end")
    widths = b" ".join(b"250" if c == 32 else b"500" for c in range(32, 127))
    objs = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<</Filter /FlateDecode /Length " + str(len(stream)).encode() + b">>stream\n"
        + stream + b"\nendstream",
        b"<</Type/Font/Subtype/TrueType/BaseFont/X/FirstChar 32/LastChar 126/Widths["
        + widths + b"]/ToUnicode 6 0 R>>",
        b"<</Length " + str(len(cmap)).encode() + b">>stream\n" + cmap + b"\nendstream",
    ]
    out = b"%PDF-1.4\n"
    for i, body in enumerate(objs, 1):
        out += str(i).encode() + b" 0 obj\n" + body + b"\nendobj\n"
    return out + b"trailer<</Root 1 0 R>>\n%%EOF"


class TestPdfText(unittest.TestCase):
    def read_placed(self, content: bytes) -> str:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.pdf"
            path.write_bytes(placed_pdf(content))
            return extract(path)

    def test_glyphs_placed_one_by_one_still_make_words(self):
        # Chrome's "Save as PDF" draws runs of glyphs at explicit positions.
        # Only the widths say that "Op" + "erations" is one word: 2 glyphs of
        # 5 points end exactly where the next run starts.
        content = (b"BT /F1 10 Tf 1 0 0 1 0 700 Tm (Op) Tj 10 0 Td (erations) Tj "
                   b"40 0 Td ( ) Tj 2.5 0 Td (lead) Tj ET")
        self.assertEqual(self.read_placed(content), "Operations lead")

    def test_a_gap_wider_than_a_glyph_step_is_a_word_break(self):
        content = b"BT /F1 10 Tf 1 0 0 1 0 700 Tm (Sales) Tj 60 0 Td (Apr 2026) Tj ET"
        self.assertEqual(self.read_placed(content), "Sales Apr 2026")

    def test_a_new_text_block_on_the_same_baseline_is_the_same_line(self):
        # BT resets the origin, so "72 700 Td" after BT is an absolute position.
        content = (b"BT /F1 10 Tf 72 700 Td (Role) Tj ET "
                   b"BT /F1 10 Tf 400 700 Td (2026) Tj ET "
                   b"BT /F1 10 Tf 72 686 Td (Next line) Tj ET")
        self.assertEqual(self.read_placed(content), "Role 2026\nNext line")

    def test_ligatures_are_spelled_out(self):
        self.assertEqual(pdftext._LIGATURES and "workﬂow".translate(pdftext._LIGATURES), "workflow")

    def read(self, compress: bool) -> str:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.pdf"
            path.write_bytes(minimal_pdf("Hello world", compress))
            return extract(path)

    def test_a_deflated_stream_is_read(self):
        self.assertIn("Hello world", self.read(compress=True))

    def test_a_stream_with_no_filter_is_read(self):
        # Declaring no /Filter means the bytes are already plain; inflating
        # them anyway silently loses the whole page.
        self.assertIn("Hello world", self.read(compress=False))

    def test_a_stream_that_inflates_past_any_cv_is_dropped(self):
        with mock.patch.object(pdftext, "MAX_STREAM", 1000):
            self.assertIsNone(pdftext._inflate(zlib.compress(b"\0" * 50_000)))
            self.assertEqual(pdftext._inflate(zlib.compress(b"short")), b"short")

    def test_legibility_separates_prose_from_rubbish(self):
        self.assertGreater(legibility("Employee relations and HR policy, 2026."), 0.95)
        self.assertLess(legibility("\x01\x9a\xffÍÑkpãº9A&^>n#?QY>kDMý"), 0.6)
        self.assertEqual(legibility(""), 0.0)


GERMAN = """Jonas Beispiel
Personalreferent
München, Deutschland · jonas@example.org

BERUFSERFAHRUNG
Personalreferent 03/2019 – heute
Beispiel GmbH · München
- Betreuung von 400 Mitarbeitenden
Personalsachbearbeiter 01.2016 bis 02.2019
Muster AG · Augsburg

AUSBILDUNG
B.A. Personalmanagement 2012 – 2015
Hochschule München

KENNTNISSE
Arbeitsrecht · SAP HCM · Lohnabrechnung

SPRACHKENNTNISSE
Deutsch Muttersprache · Englisch verhandlungssicher · Französisch Grundkenntnisse
"""

POLISH = """Anna Przykład
Kraków, Polska

DOŚWIADCZENIE ZAWODOWE
Specjalista ds. kadr sty 2020 – obecnie
Przykład Sp. z o.o. · Kraków
Asystent HR wrz 2018 – gru 2019
Firma SA · Kraków

UMIEJĘTNOŚCI
Prawo pracy · Płace · Excel

JĘZYKI
Polski ojczysty · Angielski B2 · Niemiecki podstawowy
"""

FRENCH = """EXPÉRIENCE PROFESSIONNELLE
Chargée RH janv. 2021 – aujourd'hui
Exemple SAS · Lyon

LANGUES
Français langue maternelle · Anglais courant · Espagnol intermédiaire
"""


class TestCVsInOtherLanguages(unittest.TestCase):
    """CVs across Europe are written in their own language: headings, dates and levels included."""

    def test_a_german_cv(self):
        d = parse(GERMAN, "text")
        self.assertEqual([r["title"] for r in d.experience], ["Personalreferent", "Personalsachbearbeiter"])
        self.assertEqual((d.experience[0]["start"], d.experience[0]["end"]), ("03/2019", "heute"))
        self.assertEqual((d.experience[1]["start"], d.experience[1]["end"]), ("01.2016", "02.2019"))
        self.assertEqual(d.education[0]["institution"], "Hochschule München")
        self.assertEqual(d.skills, ["Arbeitsrecht", "SAP HCM", "Lohnabrechnung"])
        self.assertEqual([(x["code"], x["level"]) for x in d.languages], [("de", "native"), ("en", "C1"), ("fr", "A2")])
        self.assertEqual((d.location, d.country), ("München, Deutschland", "DE"))

    def test_a_polish_cv(self):
        d = parse(POLISH, "text")
        self.assertEqual([r["company"] for r in d.experience], ["Przykład Sp. z o.o.", "Firma SA"])
        self.assertEqual(d.experience[0]["end"], "obecnie")
        self.assertEqual([(x["code"], x["level"]) for x in d.languages], [("pl", "native"), ("en", "B2"), ("de", "A2")])
        self.assertEqual(d.country, "PL")

    def test_a_french_cv(self):
        d = parse(FRENCH, "text")
        self.assertEqual((d.experience[0]["start"], d.experience[0]["end"]), ("janv. 2021", "aujourd'hui"))
        self.assertEqual([(x["code"], x["level"]) for x in d.languages], [("fr", "native"), ("en", "C1"), ("es", "B1")])

    def test_language_names_in_any_of_the_languages_read(self):
        self.assertEqual([language_code(n) for n in ("Deutsch", "Inglés", "Język polski", "Français", "Klingon")],
                         ["de", "en", "pl", "fr", ""])

    def test_the_contact_line_is_not_the_location(self):
        d = parse("Elena Esempio\nMilano, Italia · elena@example.org · +39 333 000 0000\n\nCOMPETENZE\nPaghe\n", "text")
        self.assertEqual((d.location, d.country, d.email), ("Milano, Italia", "IT", "elena@example.org"))


# The way most English CVs are written in Word or Google Docs: lists with commas, levels in brackets,
# a job title alone under the name. Found by dropping such CVs on the web app: no skill and half the
# languages were read, because commas were not separators.
COMMAS = """Jordan Ellis
Senior Backend Engineer
Austin, TX, USA · jordan.ellis@example.com

EXPERIENCE
Senior Software Engineer    Jan 2021 – Present
Example Fintech Inc. · Austin, TX
- Ran Go services on Kubernetes, AWS and PostgreSQL

SKILLS
Go, Python (Django, FastAPI), Kubernetes, AWS, PostgreSQL, CI/CD
Cloud: Terraform, Docker

LANGUAGES
English (native), Spanish (B1), German (fluent, C1), Dutch (basic)
"""


class TestCommaSeparatedLists(unittest.TestCase):
    def setUp(self):
        self.draft = parse(COMMAS, "text")

    def test_skills_split_on_commas_but_not_inside_brackets(self):
        self.assertEqual(self.draft.skills, ["Go", "Python (Django, FastAPI)", "Kubernetes", "AWS", "PostgreSQL",
                                             "CI/CD", "Terraform", "Docker"])

    def test_languages_split_on_commas_with_levels_in_brackets(self):
        self.assertEqual([(x["code"], x["level"]) for x in self.draft.languages],
                         [("en", "native"), ("es", "B1"), ("de", "C1"), ("nl", "A2")])
        self.assertEqual([x["name"] for x in self.draft.languages], ["English", "Spanish", "German", "Dutch"])

    def test_a_job_title_alone_under_the_name_is_the_headline(self):
        self.assertEqual(self.draft.headline, "Senior Backend Engineer")
        self.assertEqual((self.draft.location, self.draft.country), ("Austin, TX, USA", "US"))

    def test_a_street_address_under_the_name_is_not_a_headline(self):
        d = parse("Ada Example\nVia Roma 12, 20100 Milano\nada@example.org\n\nSKILLS\nPayroll\n", "text")
        self.assertEqual(d.headline, "")

    def test_the_bullet_separated_lists_read_as_before(self):
        d = parse(ENGLISH, "text")
        self.assertIn("Employee Relations", d.skills)
        self.assertEqual([(x["code"], x["level"]) for x in d.languages], [("en", "C1"), ("nl", "B1"), ("es", "native")])


class TestYearsOfExperience(unittest.TestCase):
    TODAY = date(2026, 12, 8)

    def years(self, *spans):
        return years_of_experience([{"start": a, "end": b} for a, b in spans], self.TODAY)

    def test_dates_in_several_forms_and_languages(self):
        self.assertEqual(years_of_experience(parse(GERMAN, "text").experience, self.TODAY), 11)   # 01.2016 to today
        self.assertEqual(years_of_experience(parse(POLISH, "text").experience, self.TODAY), 8)

    def test_overlapping_roles_count_once(self):
        self.assertEqual(self.years(("Jan 2018", "Dec 2020"), ("Jun 2019", "Jan 2020")), 3)

    def test_a_year_alone_covers_the_whole_year(self):
        self.assertEqual(self.years(("2019", "2021")), 3)

    def test_unreadable_or_backwards_ranges_are_skipped(self):
        self.assertEqual(self.years(("soon", "2020"), ("2022", "2020")), 0)

    def test_present_is_today(self):
        self.assertEqual(self.years(("Dec 2016", "Present")), 10)

    def test_at_most_fifty(self):
        self.assertEqual(self.years(("1900", "Present")), 50)


# The same two roles, laid out the ways CV templates lay them out. Found by turning seven CVs into
# the files people upload (Word, LibreOffice and Chrome PDFs, one and two columns): the role's title
# is not always on the line of its dates, and a title on the wrong role picks the wrong occupation.
LAYOUTS = {
    "title, company, then the dates": """EXPERIENCE
Senior Software Engineer
Example Fintech Inc.
Jan 2021 – Present
- Ran Go services on Kubernetes
Software Engineer
Sample Logistics LLC
Jun 2016 – Dec 2020
- Built Python APIs
""",
    "company first, then title and dates": """EXPERIENCE
Example Fintech Inc.
Senior Software Engineer
Jan 2021 – Present
- Ran Go services on Kubernetes
Sample Logistics LLC
Software Engineer
Jun 2016 – Dec 2020
- Built Python APIs
""",
    "Europass: the dates first": """WORK EXPERIENCE
01/2021 – Current
Senior Software Engineer
Example Fintech Inc.
- Ran Go services on Kubernetes
06/2016 – 12/2020
Software Engineer
Sample Logistics LLC
""",
    "one line with separators": """EXPERIENCE
Senior Software Engineer | Example Fintech Inc. | Jan 2021 – Present
- Ran Go services on Kubernetes
Software Engineer | Sample Logistics LLC | Jun 2016 – Dec 2020
""",
    "title at company": """EXPERIENCE
Senior Software Engineer at Example Fintech Inc., Jan 2021 – Present
- Ran Go services on Kubernetes
Software Engineer at Sample Logistics LLC, Jun 2016 – Dec 2020
""",
    "the dates before the title, on its line": """EXPERIENCE
Jan 2021 – Present · Senior Software Engineer · Example Fintech Inc.
- Ran Go services on Kubernetes
Jun 2016 – Dec 2020 · Software Engineer · Sample Logistics LLC
""",
}


class TestRoleLayouts(unittest.TestCase):
    def test_every_layout_gives_the_same_two_roles(self):
        for layout, text in LAYOUTS.items():
            with self.subTest(layout):
                d = parse(text, "text")
                self.assertEqual([r["title"] for r in d.experience], ["Senior Software Engineer", "Software Engineer"])
                self.assertEqual([r["company"] for r in d.experience], ["Example Fintech Inc.", "Sample Logistics LLC"])
                self.assertEqual(years_of_experience(d.experience, date(2026, 12, 22)), 10)

    def test_the_lines_above_the_next_dates_are_not_the_last_roles_bullets(self):
        d = parse(LAYOUTS["title, company, then the dates"], "text")
        self.assertEqual([b["text"] for b in d.experience[0]["bullets"]], ["Ran Go services on Kubernetes"])

    def test_without_a_company_suffix_the_job_title_is_told_apart(self):
        d = parse("EXPERIENCE\nAcme\nProduct Designer\n2019 – 2021\n- Ran research\n", "text")
        self.assertEqual((d.experience[0]["title"], d.experience[0]["company"]), ("Product Designer", "Acme"))

    def test_a_wrapped_list_is_one_list(self):
        # A narrow column in a PDF breaks "machine learning" and "German (B2)" across lines.
        d = parse("Ana Example\nBerlin, Germany ·\nana@example.org\n\nSKILLS\nPython, SQL, machine\n"
                  "learning, A/B testing,\nLooker\n\nLANGUAGES\nEnglish (fluent), German\n(B2)\n", "text")
        self.assertEqual(d.skills, ["Python", "SQL", "machine learning", "A/B testing", "Looker"])
        self.assertEqual([(x["code"], x["level"]) for x in d.languages], [("en", "C1"), ("de", "B2")])
        self.assertEqual(d.location, "Berlin, Germany")

    def test_one_skill_per_line_stays_one_per_line(self):
        d = parse("Ana Example\n\nSKILLS\nPython\nSQL\nMachine Learning\n", "text")
        self.assertEqual(d.skills, ["Python", "SQL", "Machine Learning"])

    def test_a_line_break_inside_a_word_paragraph(self):
        # Shift+Enter in Word; pandoc and Google Docs write it <w:br />.
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "cv.docx"
            body = ('<w:p><w:r><w:t>Jordan Ellis</w:t><w:br /><w:t>Senior Backend Engineer</w:t>'
                    '<w:br w:type="textWrapping"/><w:t>Austin, TX, USA</w:t></w:r></w:p>')
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("word/document.xml", f'<w:document><w:body>{body}</w:body></w:document>')
            self.assertEqual(docx_text(path).splitlines(), ["Jordan Ellis", "Senior Backend Engineer", "Austin, TX, USA"])


class TestReadingFromMemory(unittest.TestCase):
    def test_the_same_reading_as_from_disk(self):
        text, how = read_bytes(ENGLISH.encode(), "cv.txt")
        self.assertEqual((text.strip(), how), (ENGLISH.strip(), "text"))

    def test_an_unknown_kind_of_file_is_refused(self):
        with self.assertRaises(UnreadableCV) as caught:
            read_bytes(b"MZ\x90\x00", "cv.exe")
        self.assertEqual(caught.exception.reason, "unsupported")

    def test_a_pdf_without_text_is_refused_as_such(self):
        # The web app tells a scanned PDF apart from the other refusals, to say what to try instead.
        with self.assertRaises(UnreadableCV) as caught:
            read_bytes(b"%PDF-1.4\n%%EOF", "cv.pdf")
        self.assertEqual(caught.exception.reason, "pdf_unreadable")


# As Word writes it: fonts first, a header, a list's own bullet, a link, a text box and its copy for older programs.
RICH = rb"""{\rtf1\ansi\ansicpg1252\deff0{\fonttbl{\f0\fnil\fcharset0 Calibri;}{\f1\fcharset2 Symbol;}{\f2\fcharset238 Arial CE;}}
{\colortbl;\red0\green0\blue0;}{\stylesheet{\s0 Normal;}}{\info{\author Someone Else}}
{\header\pard Luigi Esempio\par Bergamo \'b7 luigi@example.org\par}{\footer Pagina 1\par}
\pard Perch\'e9 citt\'e0: \u8220"preciso\u8221" \u-10179?\u-9159? \'80 1.800\par
{\field{\*\fldinst{HYPERLINK "https://example.org/hidden"}}{\fldrslt linkedin.com/in/luigi}}\par
{\listtext\f1\'b7\tab}Muratura{\v parola nascosta} e intonaci\line {\f1\'b7} ponteggi {\f2 \'b3\'f3d\'9f}\par
{\shp{\*\shpinst\shpleft0{\sp{\sn shapeType}{\sv 202}}{\shptxt\pard COMPETENZE\par Gru e ponteggi\par}}{\shprslt COPIA\par}}
{\*\unknown Not a word of the page}{\pict\pngblip 89504e470d0a1a0a}{\pict\bin5 {{{{{}2019\~\endash  oggi\cell Muratore\cell\row
\pard """ + b"Ristrutturazione di facciate, tetti e interni. " * 5 + rb"\par}"


class TestOtherFiles(unittest.TestCase):
    """A CV saved years ago, or by a program that is not Word."""

    def test_an_rtf_reads_as_the_page_shows_it(self):
        text, how = read_bytes(RICH, "cv.rtf")
        self.assertEqual(how, "rtf")
        lines = text.split("\n")
        self.assertEqual(lines[:2], ["Luigi Esempio", "Bergamo · luigi@example.org"])
        self.assertIn("Perché città: “preciso” 🐹 € 1.800", lines)
        self.assertIn("linkedin.com/in/luigi", lines)
        self.assertIn("Muratura e intonaci", lines)
        self.assertIn("• ponteggi łódź", lines)
        self.assertEqual(lines[lines.index("COMPETENZE") + 1], "Gru e ponteggi")
        self.assertEqual(lines[lines.index("2019 – oggi") + 1], "Muratore")
        for unseen in ("Calibri", "Someone", "Pagina", "HYPERLINK", "hidden", "nascosta", "202", "COPIA", "Not a word", "8950", "{"):
            self.assertNotIn(unseen, text)

    def test_an_rtf_from_textedit(self):
        # A backslash at the end of a line is its line break, and \uc0 says no letter stands in for the character.
        said = (b"{\\rtf1\\ansi\\ansicpg1252\\cocoartf2639{\\fonttbl\\f0\\fswiss\\fcharset0 Helvetica;}\\f0\\fs24 \\cf0 Anna Prova\\"
                b"\n\\uc0\\u8226 Cuoca\\\n" + b"Cucina di mare e di terra. " * 9 + b"}")
        text, _ = read_bytes(said, "cv.rtf")
        self.assertEqual(text.split("\n")[:2], ["Anna Prova", "•Cuoca"])

    def test_a_word_97_file(self):
        # Saved by LibreOffice from an invented CV with a page header, a link, a table and a text box.
        data = OLD_WORD.read_bytes()
        text, how = read_bytes(data, "cv.doc")
        self.assertEqual(how, "doc")
        lines = text.split("\n")
        self.assertEqual(lines[:2], ["Luigi Esempio", "Bergamo · luigi@example.org · +39 333 000 0001"])
        self.assertIn("Qualità: così, perché, città, è già — “preciso” 👷 € 1.800", lines)
        self.assertIn("linkedin.com/in/luigi-esempio", lines)
        self.assertEqual(lines[lines.index("2019 – oggi") + 1], "Muratore, Edil Rossi Srl")
        self.assertEqual(lines[lines.index("COMPETENZE") + 1], "Muratura, intonaci, ponteggi")
        self.assertNotIn("nascosto", text)              # the address behind the link
        self.assertNotIn("PIE DI PAGINA", text)
        self.assertEqual(read_bytes(data, "cv.docx"), (text, "doc"))          # whatever it is called

    def test_a_password_is_said_as_such(self):
        data = OLD_WORD.read_bytes()
        at = data.index(b"\xec\xa5")                                         # where the Word document begins
        locked = data[:at + 11] + bytes([data[at + 11] | 1]) + data[at + 12:]
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("content.xml", b"\x93\x01\xfe")
            z.writestr("META-INF/manifest.xml", "<manifest:encryption-data/>")
        for name, file in (("cv.doc", locked), ("cv.odt", out.getvalue())):
            with self.subTest(name), self.assertRaises(UnreadableCV) as caught:
                read_bytes(file, name)
            self.assertEqual(caught.exception.reason, "protected")

    def test_an_opendocument_file(self):
        body = ("<office:document-content><office:automatic-styles/><office:body><office:text>"
                "<text:tracked-changes><text:p>Cancellato</text:p></text:tracked-changes>"
                "<text:h>ESPERIENZA</text:h><text:p>2019 –<text:s/>oggi<text:tab/>Cuoca,\n   <text:span>Trattoria &amp; Co</text:span></text:p>"
                "<text:p>Pasta<text:s text:c=\"3\"/>fresca<text:line-break/>Dolci<office:annotation><text:p>Nota</text:p></office:annotation></text:p>"
                "<text:p>" + "Cucina di mare e di terra. " * 9 + "</text:p></office:text></office:body></office:document-content>")
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("content.xml", body)
            z.writestr("styles.xml", "<style:header><text:p>Anna Prova</text:p></style:header><style:footer><text:p>Pagina</text:p></style:footer>")
        text, how = read_bytes(out.getvalue(), "cv.odt")
        self.assertEqual(how, "odt")
        self.assertEqual(text.split("\n")[:5], ["Anna Prova", "ESPERIENZA", "2019 – oggi\tCuoca, Trattoria & Co", "Pasta   fresca", "Dolci"])
        for unseen in ("Cancellato", "Nota", "Pagina"):
            self.assertNotIn(unseen, text)
        with mock.patch("jsa.cvfiles.MAX_TEXT_XML", 100), self.assertRaises(UnreadableCV) as caught:
            read_bytes(out.getvalue(), "cv.odt")
        self.assertEqual(caught.exception.reason, "broken")

    def test_a_doc_that_is_something_else_inside(self):
        # Word opens an .rtf or a web page called .doc, and many sites hand those out as "the CV in Word".
        self.assertEqual(read_bytes(RICH, "cv.doc")[1], "rtf")
        page = ("<html><head><title>CV</title></head><body><!-- [if gte mso 9] Normal 0 14 false --><table><tr><td>2019 –\n oggi</td>"
                "<td>Cuoca</td></tr></table><p>" + "Cucina di mare e di terra. " * 9 + "</p></body></html>")
        text, how = read_bytes(page.encode("cp1252"), "cv.doc")
        self.assertEqual((how, text.split("\n")[:2]), ("html", ["2019 – oggi", "Cuoca"]))
        self.assertNotIn("mso", text)

    def test_a_text_file_from_notepad(self):
        said = "Perché così: 1.800 € al mese. " * 10
        for encoding in ("utf-8", "utf-8-sig", "utf-16", "cp1252"):
            with self.subTest(encoding):
                self.assertEqual(read_bytes(said.encode(encoding), "cv.txt")[0], said)

    def test_a_damaged_file_is_refused_never_a_crash(self):
        whole = OLD_WORD.read_bytes()
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("content.xml", "<office:text>" + "x" * 900)
        opendocument = out.getvalue()
        loop = bytearray(whole)                                              # sectors whose chain comes back to itself
        table = (int.from_bytes(whole[76:80], "little") + 1) * 512
        loop[table:table + 512] = b"\0" * 512
        for name, data in [("cv.odt", opendocument[:-9]), ("cv.odt", b"PK\x03\x04"), ("cv.rtf", b"not rich text" * 30),
                           ("cv.doc", bytes(loop)), ("cv.doc", b"nothing known" * 30)] + [("cv.doc", whole[:n]) for n in range(8, 9000, 997)]:
            with self.subTest(name, size=len(data)), self.assertRaises(UnreadableCV) as caught:
                read_bytes(data, name)
            self.assertIn(caught.exception.reason, ("broken", "too_short"))


if __name__ == "__main__":
    unittest.main()
