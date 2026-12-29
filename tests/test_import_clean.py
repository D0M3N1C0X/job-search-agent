"""`jsa import` must never leave the example's invented person inside someone's profile.

The example profile is where the settings of a new one come from. Its degree, certificates, projects, phone and answers
to application forms belong to nobody, and a CV built with them would say something false.
"""

import contextlib
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from jsa import cli, config
from jsa.cvimport import Draft, starting_profile, to_profile
from jsa.daily import prepare_best
from jsa.doctor import run_checks
from jsa.docx import extract_text
from jsa.render import build_cv
from jsa.store import Store
from tests._example import EXAMPLE, copy_example

# Says nothing of studies, skills, certificates, languages, phone or links.
COOK = """Giulia Neri
Cuoca
Bologna, Italy
giulia.neri@example.org

PROFILO
Cuoca con cinque anni di esperienza in trattorie e ristoranti d'albergo, abituata a servizi da ottanta coperti.

ESPERIENZA
Cuoca | Trattoria Verdi, Bologna
Mar 2021 - Present
- Preparo i primi piatti per 80 coperti a sera.
- Gestisco gli ordini ai fornitori e la dispensa.
"""
PERSON = json.loads((EXAMPLE / "profile.json").read_text(encoding="utf-8"))
ANSWERS = json.loads((EXAMPLE / "answers.json").read_text(encoding="utf-8"))
TRACKS = json.loads((EXAMPLE / "tracks.json").read_text(encoding="utf-8"))["tracks"]


def said(value):
    """Every piece of text somewhere in a value."""
    if isinstance(value, dict):
        return [t for k, v in value.items() if not k.startswith("_") for t in said(v)]
    if isinstance(value, list):
        return [t for v in value for t in said(v)]
    return [value] if isinstance(value, str) and value else []


# What the example says of its person: everything but the settings and the names of things.
INVENTED = {t for k in ("identity", "summaries", "skill_groups", "experience", "projects", "education", "certifications", "search")
            for t in said(PERSON[k])} - {"week", "Present", "*", "European Union"}


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main([str(a) for a in argv])
    return code, out.getvalue() + err.getvalue()


class TestImport(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.home = self.dir / "home"
        self.cv = self.dir / "cv.txt"
        self.cv.write_text(COOK, encoding="utf-8")

    def read(self, name):
        return json.loads((self.home / name).read_text(encoding="utf-8"))

    def test_nothing_of_the_invented_person_is_left(self):
        code, printed = run("import", self.cv, self.home)
        self.assertEqual(code, 0, printed)
        profile = self.read("profile.json")
        self.assertEqual(profile["identity"]["name"], "Giulia Neri")
        self.assertEqual({t for t in said(profile) if t in INVENTED}, set())
        self.assertEqual([profile[k] for k in ("education", "certifications", "research", "additional_experience")], [[], [], [], []])
        self.assertEqual(profile["projects"]["items"], [])
        self.assertEqual([lang["code"] for lang in profile["languages"]], ["it"])

    def test_the_settings_of_a_new_profile_stay(self):
        run("import", self.cv, self.home)
        prefs = self.read("profile.json")["preferences"]
        self.assertIn("NL", prefs["countries_allowed"])
        self.assertEqual(prefs["follow_up_days"], PERSON["preferences"]["follow_up_days"])
        # Where that person would live, and the language they lack, are theirs too.
        self.assertEqual((prefs["locations_preferred"], prefs["language_gates"]), ([], []))

    def test_the_answers_to_forms_are_the_persons_or_still_to_write(self):
        run("import", self.cv, self.home)
        answers = self.read("answers.json")
        self.assertEqual({t for t in said(answers) if t in said(ANSWERS)} - {"Available on request.", ANSWERS["why_this_company"]}, set())
        self.assertEqual(answers["current_location"], "Bologna, Italy")
        self.assertEqual(answers["languages"], "Italiano (native)")
        for key in ("work_authorisation", "relocation", "notice_period", "salary_expectation", "driving_licence"):
            self.assertTrue(answers[key].startswith("TODO"), key)
        self.assertNotIn("criminal_record", answers)

    def test_the_cv_it_builds_says_only_what_the_cv_said(self):
        run("import", self.cv, self.home)
        profile = self.read("profile.json")
        for track in TRACKS:
            text = extract_text(build_cv(profile, track, path=self.dir / f"{track['id']}.docx")).replace(track["label"], "")
            self.assertIn("Trattoria Verdi", text)
            self.assertEqual([t for t in INVENTED if len(t) > 3 and t in text], [], track["id"])
            for heading in ("EDUCATION", "CORE SKILLS"):       # nothing under them: no heading either
                self.assertNotIn(heading, text.upper(), track["id"])

    def test_answers_copied_from_the_example_by_an_earlier_import_are_replaced(self):
        self.home.mkdir()
        (self.home / "answers.json").write_text(json.dumps(ANSWERS), encoding="utf-8")
        run("import", self.cv, self.home)
        self.assertEqual(self.read("answers.json")["current_location"], "Bologna, Italy")

    def test_answers_someone_wrote_are_kept(self):
        self.home.mkdir()
        (self.home / "answers.json").write_text('{"notice_period": "Two months"}', encoding="utf-8")
        run("import", self.cv, self.home)
        self.assertEqual(self.read("answers.json"), {"notice_period": "Two months"})

    def test_an_empty_draft_is_nobody(self):
        profile = to_profile(Draft(), starting_profile(PERSON, TRACKS))
        self.assertEqual({t for t in said(profile) if t in INVENTED}, set())
        self.assertIsNone(profile["years_experience"])     # never said, which is not none


class TestLeftovers(unittest.TestCase):
    """Profiles made before this was put right may still hold them: they are named, and no document is built."""

    def mixed(self, **changes):
        return {**PERSON, "identity": {**PERSON["identity"], "name": "Giulia Neri", "email": "giulia.neri@example.org"}, **changes}

    def test_they_are_named(self):
        found = " / ".join(config.leftovers(self.mixed(), ANSWERS))
        for word in ("phone", "linkedin", "education", "certifications", "projects", "answers.json"):
            self.assertIn(word, found)

    def test_the_example_itself_is_whole(self):
        self.assertEqual(config.leftovers(PERSON, ANSWERS), [])

    def test_a_profile_of_ones_own_has_none(self):
        self.assertEqual(config.leftovers(to_profile(Draft(name="Giulia Neri"), starting_profile(PERSON, TRACKS)), {}), [])

    def test_the_same_languages_alone_prove_nothing(self):
        own = to_profile(Draft(name="Pau", email="pau@example.org"), starting_profile(PERSON, TRACKS))
        self.assertEqual(config.leftovers({**own, "languages": PERSON["languages"]}, {"languages": ANSWERS["languages"]}), [])

    def test_answers_that_say_other_languages_than_the_profile_are_named(self):
        own = to_profile(Draft(name="Pau", email="pau@example.org"), starting_profile(PERSON, TRACKS))
        self.assertEqual(config.leftovers(own, {"languages": ANSWERS["languages"]}), ["answers.json"])

    def test_the_daily_round_says_it_once_and_the_doctor_says_what_to_do(self):
        with TemporaryDirectory() as tmp:
            home = copy_example(Path(tmp) / "home")
            mixed = self.mixed(preferences={**PERSON["preferences"], "prepare": {"per_week": 5}})
            (home / "profile.json").write_text(json.dumps(mixed), encoding="utf-8")
            store = Store(home / "jobs.db")
            with self.assertLogs("jsa", level="WARNING") as logged:
                self.assertEqual(prepare_best(config.load(home), store), [])
            store.close()
            self.assertEqual(len(logged.records), 1)
            self.assertIn("education", logged.output[0])
            said_so = [c for c in run_checks(home=home, network=False).checks if "invented" in c.detail]
            self.assertEqual(len(said_so), 1)
            self.assertIn("import", said_so[0].fix)

    def test_no_document_is_built_from_a_mixed_profile(self):
        with TemporaryDirectory() as tmp:
            home = copy_example(Path(tmp) / "home")
            (home / "profile.json").write_text(json.dumps(self.mixed()), encoding="utf-8")
            code, printed = run("--home", home, "add", "--title", "HR Advisor", "--company", "Acme", "--location", "Amsterdam, Netherlands",
                                "--url", "https://example.com/job", "--text", "HR advisor for employee relations and case work. " * 8)
            self.assertEqual(code, 0, printed)
            self.assertTrue(any("invented" in w for w in config.load(home).warnings))
            store = Store(home / "jobs.db")
            job = store.db.execute("SELECT id FROM jobs").fetchone()["id"]
            store.close()
            for argv in (("docs", job), ("apply", job, "--no-open")):
                code, printed = run("--home", home, *argv)
                self.assertNotEqual(code, 0, argv)
                self.assertIn("education", printed)
                self.assertEqual(list((home / "output").rglob("*.docx")) if (home / "output").exists() else [], [])


if __name__ == "__main__":
    unittest.main()
