"""Getting ready for an interview: which questions a posting raises, what of the CV answers them, what it leaves unsaid."""

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from build_plan import EU  # noqa: E402

from jsa.interview import prepare, unsaid  # noqa: E402

TODAY = "2026-12-29"
WORDS = json.loads((ROOT / "docs" / "app" / "interview.json").read_text(encoding="utf-8"))
CV = {
    "experience": [
        {"title": "Staff nurse", "company": "San Luca Hospital", "start": "2019-03", "end": "",
         "bullets": [{"text": "Triage of 40 patients a shift in the emergency ward"}, {"text": "Trained six new colleagues"}]},
    ],
    "skill_groups": {"care": {"items": ["Triage"]}},
}


def posting(**facts):
    base = {"title": "Registered Nurse", "company": "North Clinic", "country": "IE", "location": "Cork", "pay": None, "remote": "onsite",
            "description": "We are a clinic with 80 beds in Cork, open since 1950. You will do triage in our emergency ward and look after "
                           "the patients of the night. We offer a permanent contract, and the rota is known a month ahead."}
    return {**base, **facts}


def ids(found):
    return [q["id"] for q in found["questions"]]


class Questions(unittest.TestCase):
    def ask(self, post, breakdown=None, settings=None, cv=CV, **more):
        return prepare(cv, post, breakdown or {}, settings or {"skills": ["Triage"]}, TODAY, "2221", **more)

    def test_the_usual_ones_open_and_close(self):
        found = ids(self.ask(posting()))
        self.assertEqual(found[:2], ["you", "why"])
        self.assertEqual(found[-3:], ["hard", "move", "pay"])

    def test_a_skill_of_mine_the_posting_names_comes_with_its_line(self):
        found = self.ask(posting())
        skill = next(q for q in found["questions"] if q["id"] == "skill:triage")
        self.assertEqual([found["lines"][i]["line"] for i in skill["lines"]], ["Triage of 40 patients a shift in the emergency ward"])

    def test_with_no_skill_of_mine_the_posting_s_own_words(self):
        post = posting(description="Service de Réanimation, 20 lits. Expérience PowerShell appréciée.")
        named = {"skills": {"must_have": ["reanimation", "powershell", "nurse"], "nice_to_have": []}}
        found = self.ask(post, named, {"skills": []}, cv={})
        self.assertEqual([q["what"]["en"] for q in found["questions"] if q["id"].startswith("named:")], ["Réanimation", "PowerShell"])

    def test_the_job_itself_is_not_a_question(self):
        post = posting(title="Pflegefachkraft", description="Pflege der Patienten auf Station.")
        found = self.ask(post, {"skills": {"must_have": ["pflege"], "nice_to_have": []}}, {"skills": []}, cv={})
        self.assertFalse([i for i in ids(found) if i.startswith("named:")])

    def test_a_paper_asked_for_and_not_held(self):
        post = posting(description=posting()["description"] + " A full driving licence is essential.")
        self.assertIn("paper:driving", ids(self.ask(post)))
        self.assertNotIn("paper:driving", ids(self.ask(post, settings={"skills": ["Triage", "Driving licence"]})))

    def test_the_language_asked_for_is_asked_about_once(self):
        german = posting(country="DE", description="Wir sind eine Klinik und suchen für unsere Station eine Pflegekraft mit Herz und Verstand. "
                                                   "Sie arbeiten mit uns und mit den Patienten in der Nacht.")
        gate = {"gates": [{"gate": "language", "reason": "requires German at ~B2 (profile: A2)"}]}
        self.assertEqual([i for i in ids(self.ask(german, gate)) if i.split(":")[0] in ("language", "written")], ["language:de"])
        self.assertEqual([i for i in ids(self.ask(german)) if i.split(":")[0] in ("language", "written")], ["written:de"])
        self.assertFalse([i for i in ids(self.ask(german, is_known=lambda code: code == "de")) if i.startswith("written")])

    def test_years_only_when_the_posting_wants_more(self):
        def years(asked, have):
            return [q for q in self.ask(posting(), {"seniority": {"years_required": asked, "years_profile": have}})["questions"] if q["id"] == "years"]
        self.assertEqual(years(5, 2), [{"id": "years", "asked": 5, "have": 2}])
        self.assertEqual(years(2, 5), [])
        self.assertEqual(years(5, None), [])          # years not said are not a lack of them

    def test_moving_and_the_right_to_work(self):
        self.assertNotIn("move", ids(self.ask(posting(country="IT"))))
        self.assertNotIn("permit", ids(self.ask(posting())))
        self.assertIn("permit", ids(self.ask(posting(country="GB"))))

    def test_an_application_whose_posting_is_gone(self):
        found = prepare({}, {"title": "Chef de partie", "company": "X", "country": "GB", "location": "Leeds"}, {}, {}, TODAY, "5120")
        self.assertEqual(ids(found), ["you", "why", "trade", "hard", "move", "permit", "pay"])
        self.assertEqual((found["posting"], found["quotes"], found["lines"], found["has_cv"], found["opening"]), ("", [], [], False, None))


class Unsaid(unittest.TestCase):
    def test_what_the_posting_says_is_not_asked(self):
        self.assertEqual(unsaid(posting(), "2221"), ["range", "help"])
        self.assertEqual(unsaid(posting(pay={"annual_low_eur": 40000}), "2221"), ["help"])

    def test_shifts_for_the_ward_and_days_at_home_for_the_desk(self):
        quiet = posting(description="A place to work.", remote="unknown")
        self.assertIn("shifts", unsaid(quiet, "5120"))
        self.assertNotIn("mode", unsaid(quiet, "5120"))
        self.assertIn("mode", unsaid(quiet, "2512"))
        self.assertNotIn("shifts", unsaid(quiet, "2512"))
        self.assertNotIn("mode", unsaid({**quiet, "remote": "remote"}, "2512"))

    def test_in_the_language_of_the_posting(self):
        for text in ("Unbefristeter Vertrag, Schichtdienst, Hilfe bei der Wohnungssuche", "Contrat en CDI, horaires de nuit, aide au logement",
                     "Contratto a tempo indeterminato, lavoro su turni, alloggio incluso", "Umowa o pracę, praca na zmiany, zakwaterowanie",
                     "Vast contract, diensten in overleg, hulp bij huisvesting", "Tillsvidareanställning, skiftarbete, hjälp med flytt"):
            self.assertEqual(unsaid(posting(description=text), "5120"), ["range"], text)


class Words(unittest.TestCase):
    """interview.json: every question the engine can name has its words, in both languages."""

    def test_every_question_has_its_words(self):
        source = (ROOT / "jsa" / "interview.py").read_text(encoding="utf-8")
        named = set(re.findall(r'"id": f?"([a-z]+)[:"]', source)) | {"paper", "tool"}
        self.assertEqual(named - {"trade"}, set(WORDS["questions"]))
        back = set(re.findall(r'out\.append\("(\w+)"\)', source)) | {"tongue", "first", "next"}
        self.assertEqual(back, set(WORDS["back"]))

    def test_both_languages_and_the_same_blanks(self):
        def pairs(node):
            if isinstance(node, dict):
                if set(node) == {"it", "en"}:
                    yield node
                else:
                    for value in node.values():
                        yield from pairs(value)
            elif isinstance(node, list):
                for value in node:
                    yield from pairs(value)
        found = list(pairs([WORDS["questions"], WORDS["trades"], WORDS["back"], WORDS["before"]]))
        self.assertGreater(len(found), 150)
        for words in found:
            self.assertTrue(words["it"].strip() and words["en"].strip(), words)
            self.assertEqual(sorted(re.findall(r"\{\w+\}", words["it"])), sorted(re.findall(r"\{\w+\}", words["en"])), words)
            self.assertNotIn("'", words["it"] + words["en"])           # the page's own apostrophe

    def test_a_kind_of_job_belongs_to_one_family(self):
        codes = [code for trade in WORDS["trades"] for code in trade["isco"]]
        self.assertEqual(len(codes), len(set(codes)))
        self.assertTrue(all(re.fullmatch(r"\d{1,4}", code) for code in codes))
        self.assertTrue(all(len(trade["ask"]) == 2 for trade in WORDS["trades"]))

    def test_a_rule_names_its_source_and_where_it_holds(self):
        for rule in WORDS["rules"]:
            self.assertEqual(set(rule["only"]), set(EU))
            self.assertRegex(rule["url"], r"^https://commission\.europa\.eu/")
            self.assertRegex(rule["checked"], r"^\d{4}-\d{2}-\d{2}$")
            self.assertTrue(rule["source"] and rule["source_en"] and rule["it"] and rule["en"])


if __name__ == "__main__":
    unittest.main()
