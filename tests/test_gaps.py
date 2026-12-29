"""What stands between a person and more jobs (jsa/gaps.py): counted on postings written here, by hand."""

import json
import unittest

from jsa.gaps import DATA, Gaps, Requirements, language_asked, speaks
from jsa.models import canonical
from jsa.score import _matches

LISTED = Requirements()


def cook(company, text, country="FR"):
    return {"company": company, "description": text, "country": country}


def gate(reason, name="language"):
    return {"gate": name, "reason": reason}


class TheList(unittest.TestCase):
    """The data file itself: a mistake in it is a wrong count on the page."""

    def test_every_entry_has_a_name_in_both_languages_and_its_words(self):
        for r in LISTED.listed:
            with self.subTest(r.get("id")):
                self.assertRegex(r["id"], r"^[a-z0-9_]+$")
                self.assertIn(r["kind"], ("paper", "tool"))
                self.assertTrue(r["it"].strip() and r["en"].strip() and r["terms"])

    def test_no_word_belongs_to_two_entries(self):
        owner = {}
        for r in LISTED.listed:
            for term in r["terms"]:
                key = canonical(term)
                self.assertEqual(owner.setdefault(key, r["id"]), r["id"], f"{term!r} is in two entries")
        self.assertEqual(len({r["id"] for r in LISTED.listed}), len(LISTED.listed))

    def test_every_word_is_found_where_it_stands(self):
        for r in LISTED.listed:
            for term in r["terms"]:
                with self.subTest(term):
                    self.assertIn(r["id"], LISTED.named(f"We ask for {term} from day one"))

    def test_words_that_only_look_like_one_do_not_count(self):
        for r in LISTED.listed:
            for phrase in r.get("not", ()):
                with self.subTest(phrase):
                    self.assertNotIn(r["id"], LISTED.named(f"you will {phrase} our team"))
                    self.assertTrue(_matches([canonical(t) for t in r["terms"]], canonical(phrase)),
                                    "an exception that no term would have matched is not needed")

    def test_the_file_says_how_it_was_made(self):
        self.assertIn("_comment", json.loads(DATA.read_text(encoding="utf-8")))


class Naming(unittest.TestCase):
    def test_a_program_and_the_verb_it_is_spelled_like(self):
        self.assertIn("excel", LISTED.named("Sehr gute Kenntnisse in Excel und Word"))
        self.assertNotIn("excel", LISTED.named("You will excel in a fast-moving kitchen"))
        # Company prose, read in the postings of 27 December: sales visits asked for Spark, building surveyors for the bar.
        self.assertNotIn("spark", LISTED.named("Multifaceted thought processes spark innovation, and we spark curiosity"))
        self.assertIn("spark", LISTED.named("Data pipelines with Apache Spark, and ideas that spark innovation"))
        self.assertNotIn("law", LISTED.named("MRICS qualification, with 3-5 years PQE in a commercial consultancy"))

    def test_a_person_s_skills_cover_what_they_name(self):
        self.assertEqual(LISTED.held(["HACCP", "Gemüse schneiden"]), {"haccp"})
        self.assertEqual(LISTED.held([LISTED.name("haccp", "it")]), {"haccp"})
        self.assertEqual(LISTED.held([]), set())

    def test_levels(self):
        self.assertTrue(speaks("B1") and speaks("C2") and speaks("native"))
        self.assertFalse(speaks("A2") or speaks(""))


class LanguageGates(unittest.TestCase):
    def test_the_reason_the_score_writes_is_read(self):
        self.assertEqual(language_asked("requires German at ~C1 (profile: none)"), ("de", "C1"))
        self.assertEqual(language_asked("requires French at ~B2 (profile: A2)"), ("fr", "B2"))
        self.assertIsNone(language_asked("asks for 10 years"))

    def test_a_posting_counts_only_when_one_language_is_all_that_stands_in_its_way(self):
        g = Gaps(LISTED, {"it": "native"})
        german, french = gate("requires German at ~C1 (profile: none)"), gate("requires French at ~C1 (profile: none)")
        self.assertTrue(g.set_aside("a", cook("A", ""), [german]))
        self.assertTrue(g.set_aside("b", cook("B", ""), [german, german]))
        self.assertFalse(g.set_aside("c", cook("C", ""), [german, french]))
        self.assertFalse(g.set_aside("d", cook("D", ""), [german, gate("asks for 10 years", "years")]))
        self.assertFalse(g.set_aside("e", cook("E", ""), []))
        self.assertEqual([i for _, i in g.blocked["de"]], ["a", "b"])


class Counting(unittest.TestCase):
    def count(self, postings, **person):
        g = Gaps(LISTED, person.pop("levels", {"it": "native"}), **person)
        for i, (company, text, language) in enumerate(postings):
            g.shown(f"j{i}", cook(company, text), language)
        return g

    def test_a_language_counts_until_the_person_can_read_it(self):
        postings = [(f"Bistrot {i}", "Cuisine du marché", "fr") for i in range(6)]
        [french] = self.count(postings).languages()
        self.assertEqual((french["code"], french["have"], len(french["written"]), french["countries"]), ("fr", "", 6, ["FR"]))
        [french] = self.count(postings, levels={"it": "native", "fr": "A2"}).languages()
        self.assertEqual(french["have"], "A2")
        self.assertEqual(self.count(postings, levels={"it": "native", "fr": "B1"}).languages(), [])

    def test_too_few_postings_say_nothing(self):
        self.assertEqual(self.count([(f"Bistrot {i}", "Cuisine", "fr") for i in range(4)]).languages(), [])

    def test_a_posting_without_its_text_is_not_read(self):
        g = self.count([(f"Bistrot {i}", "", "fr") for i in range(9)])
        self.assertEqual((g.read, g.languages(), dict(g.written)), (0, [], {}))

    def test_what_postings_ask_for_and_the_person_lacks(self):
        postings = [(f"Kitchen {i}", "HACCP certificate required" if i % 2 else "Come as you are", "en") for i in range(12)]
        [haccp] = self.count(postings).asked("it")
        self.assertEqual((haccp["id"], haccp["name"], len(haccp["ids"]), haccp["have"]), ("haccp", LISTED.name("haccp", "it"), 6, False))
        self.assertEqual(self.count(postings, skills=["HACCP"]).asked("it"), [])

    def test_what_the_person_ticked_stays_so_that_it_can_be_unticked(self):
        postings = [(f"Kitchen {i}", "HACCP certificate required", "en") for i in range(6)]
        [haccp] = self.count(postings, has=["haccp"]).asked("en")
        self.assertTrue(haccp["have"])

    def test_one_employer_s_template_is_not_the_market(self):
        self.assertEqual(self.count([("Chain", "HACCP certificate required", "en")] * 40).asked("en"), [])
        crowd = [("Chain", "HACCP certificate required", "en")] * 300 + [(f"Kitchen {i}", "Driving licence", "en") for i in range(30)]
        self.assertEqual([a["id"] for a in self.count(crowd).asked("en")], ["driving"], "a chain hiring 300 is one voice")


if __name__ == "__main__":
    unittest.main()
