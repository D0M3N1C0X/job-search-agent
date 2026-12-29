"""The privacy notice and the terms: committed as generated, linked from every page, true of the code they describe."""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import legal  # noqa: E402

DOCS = ROOT / "docs"


def text(rel: str) -> str:
    return (DOCS / rel).read_text(encoding="utf-8")


class Pages(unittest.TestCase):

    def test_committed_pages_are_what_build_site_writes(self):
        import build_site
        for (kind, lang), name in legal.FILES.items():
            self.assertEqual(text(name), legal.legal_page(kind, lang, build_site.CSS, build_site.MARK, build_site.NAME),
                             f"docs/{name} is stale: run python3 tools/build_site.py")

    def test_both_languages_say_the_same_things(self):
        for make in (legal.privacy, legal.terms):
            it, en = make("it"), make("en")
            self.assertEqual(len(it["sections"]), len(en["sections"]))
            for (_, a), (_, b) in zip(it["sections"], en["sections"]):
                self.assertEqual(len(a), len(b))
                self.assertEqual([re.findall(r'href="([^"]+)"', str(p)) for p in a],
                                 [re.findall(r'href="([^"]+)"', str(p)) for p in b])

    def test_every_page_of_the_site_links_them(self):
        for rel in ("index.html", "paesi/germania.html", "app/index.html"):
            self.assertIn("privacy.html", text(rel), rel)
            self.assertIn("termini.html", text(rel), rel)
        self.assertIn("privacy.en.html", text("index.en.html"))
        self.assertIn("terms.en.html", text("index.en.html"))
        i18n = text("app/i18n.js")
        self.assertIn("'../privacy.en.html'", i18n)
        self.assertIn("'../terms.en.html'", i18n)

    def test_no_script_and_no_request_elsewhere(self):
        for name in legal.FILES.values():
            page = text(name)
            self.assertNotIn("<script", page, name)
            self.assertIsNone(re.search(r'<(?:img|link|iframe)[^>]+(?:src|href)="https?://', page), name)

    def test_the_contact_address(self):
        if not legal.CONTACT:
            self.skipTest("tools/legal.py has no CONTACT yet: the pages are drafts until it does")
        for name in legal.FILES.values():
            self.assertNotIn(legal.CONTACT_MISSING, text(name), name)
            self.assertIn(f"mailto:{legal.CONTACT}", text(name), name)


class TrueOfTheCode(unittest.TestCase):
    """What the notice says the app keeps is what the app keeps."""

    def test_what_is_remembered(self):
        app = text("app/app.js")
        saved = re.search(r"const \{([^}]*)\} = S\.settings;", app).group(1)
        fields = {f.strip() for f in saved.split(",")}
        # "abroad" is the countries said in one word: all of Europe but Italy.
        self.assertEqual(fields, {"countries", "abroad", "remote", "languages", "years", "city", "skills", "has", "occupations", "marks"})
        notice = legal.privacy("en")["sections"][2][1][2]
        for word in ("occupations", "skills", "the licences, certificates and programs you have", "countries", "remote work", "languages", "years of experience", "city",
                     "more like this or not for me", "filters",
                     "the postings you saved and those you opened", "the applications you mark", "the date of the last", "The CV itself is never kept"):
            self.assertIn(word, notice)
        # And how to turn it off, in the words of the page itself.
        i18n = text("app/i18n.js")
        for lang, no, tick in (("it", "Non salvarla", "Ricorda le mie scelte su questo dispositivo"),
                               ("en", "Do not save it", "Remember my choices on this device")):
            self.assertIn(f"kept_stop: '{no}'", i18n)
            self.assertIn(f"remember: '{tick}'", i18n)
            told = legal.privacy(lang)["sections"][2][1][2]
            self.assertIn(no, told)
            self.assertIn(tick, told)
        self.assertIn("remember: false", app)

    def test_an_application_is_the_posting_its_stage_dates_and_notes(self):
        # What the person marks and writes, and what names the posting: no CV, no letter.
        app = text("app/app.js")
        self.assertIn("apps: S.apps,", re.search(r"function saved\(\) \{(.*?)\n\}", app, re.S).group(1))
        kept = re.search(r"const jobRecord = \(p\) => \(\{(.*?)\}\);", app).group(1)
        self.assertEqual(re.findall(r"(\w+): ", kept), ["title", "company", "url", "country", "location"])
        # Two dates and their hour, how it ended, and the note, which goes to nobody: not even to the calendar.
        self.assertEqual(re.findall(r"'(\w+)'", re.search(r"const EXTRAS = \[(.*?)\];", app).group(1)), ["note", "next", "at", "end"])
        self.assertIn("(the posting, where it stands, the dates and the notes you write)", legal.privacy("en")["sections"][2][1][2])
        event = re.search(r"function nextFacts\(id\) \{(.*?)\n\}", app, re.S).group(1)
        self.assertNotIn("note", event)
        self.assertIn("never your notes", legal.privacy("en")["sections"][2][1][4])

    def test_a_moving_plan_is_what_the_person_gave(self):
        app, plan = text("app/app.js"), text("app/plan.js")
        self.assertIn("plans: S.plans,", re.search(r"function saved\(\) \{(.*?)\n\}", app, re.S).group(1))
        kept = re.search(r"const blank = \(\) => \(\{(.*?)\}\);", plan).group(1)
        self.assertEqual(re.findall(r"(\w+): ", kept), ["arrival", "work", "home", "done", "own", "job", "money"])
        for lang, said in (("it", "i piani di trasferimento (il Paese, le date che scrivi, ciò che spunti e ciò che aggiungi, l’offerta da cui parti, i numeri del conto per partire: stipendio, affitto, spese)"),
                           ("en", "the moving plans (the country, the dates you give, what you tick and what you add, the posting you start from, the numbers of the budget to leave: pay, rent, spending)")):
            self.assertIn(said, legal.privacy(lang)["sections"][2][1][2])
        # Nothing is sent: the rules of every country come in one file, whichever the country.
        self.assertEqual(re.findall(r"fetch\(([^?)]*)", plan), ["`plan.json"])

    def test_an_interview_is_kept_without_the_cv(self):
        app, interview = text("app/app.js"), text("app/interview.js")
        self.assertIn("preps: followedPreps(),", re.search(r"function saved\(\) \{(.*?)\n\}", app, re.S).group(1))
        kept = re.search(r"S\.preps\[now\.id\] = \{(.*?)\};", interview).group(1)
        self.assertEqual(re.findall(r"\w+(?=[:,]|$)", re.sub(r"(\w+): [^,]+", r"\1", kept)), ["made", "isco", "written", "qs", "back", "pay", "notes", "ready", "done"])
        # The questions are kept with what they name, and never with the CV lines that answer them.
        self.assertIn("map(({id, what, need, asked, have}) => ({id,", interview)
        for lang, said in (("it", "i colloqui che prepari (le domande, quanto paga l’offerta, ciò che spunti e le tue risposte, con le righe del CV che ci metti tu)"),
                           ("en", "the interviews you prepare (the questions, what the posting pays, what you tick and your answers, with the lines of the CV you put in them)")):
            self.assertIn(said, legal.privacy(lang)["sections"][2][1][2])
        self.assertEqual(re.findall(r"fetch\(([^?)]*)", interview), ["`interview.json"])

    def test_the_copy_for_no_network_is_the_apps_own_pages(self):
        worker, phone, i18n = text("app/sw.js"), text("app/phone.js"), text("app/i18n.js")
        listed = re.findall(r"'([^']+)'", re.search(r"const SHELL = \[(.*?)\];", worker, re.S).group(1))
        for name in listed:
            self.assertNotRegex(name, r"feed|esco|pyodide|engine|build\.json", "only the app's own pages")
        self.assertLess(sum((DOCS / "app" / name).stat().st_size for name in listed if name != "plan.json"), 1_000_000, "the notice says less than 1 MB")
        # One way in: the list, at install. Nothing that is asked for later is ever added.
        self.assertEqual(re.findall(r"\.(?:addAll|add|put)\(", worker.replace("kept.add(", "")), [".addAll("])
        # Kept only for who has something to open, or has put the app on the home screen.
        self.assertIn("S.remember && (kept() || installed())", phone)
        for lang, said, button in (("it", "una copia delle pagine dell’app (meno di 1 MB)", "Cancella i miei dati"),
                                   ("en", "a copy of the app’s own pages (less than 1 MB)", "Delete my data")):
            told = legal.privacy(lang)["sections"][2][1][3]
            self.assertIn(said, told)
            self.assertIn(button, told)
            self.assertIn(f"forget: '{button}'", i18n)

    def test_a_tailored_cv_stays_in_the_page(self):
        app, resume = text("app/app.js"), text("app/resume.js")
        self.assertNotIn("resumes", re.search(r"function saved\(\) \{(.*?)\n\}", app, re.S).group(1))
        for way_out in ("fetch(", "localStorage", "sessionStorage", "sendBeacon", "XMLHttpRequest", "save("):
            self.assertNotIn(way_out, resume)
        i18n = text("app/i18n.js")
        for lang, said, button in (("it", "o adatti il CV a un’offerta", "Traduci il CV con il browser"),
                                   ("en", "or tailor your CV to a posting", "Translate the CV with the browser")):
            told = " ".join(legal.privacy(lang)["sections"][2][1])
            self.assertIn(said, told)
            self.assertIn(button, told)
            self.assertIn(f"resume_translate_btn: '{button}'", i18n)

    def test_a_job_sent_is_the_posting_alone(self):
        # The link names the posting; the ticket is drawn from it and from its row, and never from what the person said.
        app = text("app/app.js")
        link = re.search(r"function offerLink\(p\) \{(.*?)\n\}", app, re.S).group(1)
        self.assertEqual(set(re.findall(r"\bp\.(\w+)", link)), {"id", "country", "title"})
        facts = re.search(r"function ticketFacts\(\{p, row\}\) \{(.*?)\n\}", app, re.S).group(1)
        self.assertEqual(set(re.findall(r"\bS\.(\w+)", facts)), {"lang"})
        self.assertEqual(set(re.findall(r"\brow\.(\w+)", facts)), {"worth", "language"})
        for lang, said in (("it", "il tuo dispositivo disegna un biglietto con ciò che dice l’annuncio"),
                           ("en", "your device draws a ticket with what the posting says")):
            self.assertIn(said, legal.privacy(lang)["sections"][2][1][4])

    def test_the_visit_is_dates_only(self):
        # Besides the settings, the device keeps the feed's date at the last visit and the one before: never ids.
        app = text("app/app.js")
        self.assertIn("visit: S.visit,", re.search(r"function saved\(\) \{(.*?)\n\}", app, re.S).group(1))
        self.assertRegex(app, r"S\.visit = \{seen: day10\(visit\.seen\), since: day10\(visit\.since\)\};")


if __name__ == "__main__":
    unittest.main()
