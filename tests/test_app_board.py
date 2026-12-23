"""What the web app shows before a CV and beside the results: the board of real jobs, and the map of Europe.

tools/build_board.py picks the board's postings by rule; tools/build_map.py drew docs/app/map.js. How they behave
in a page is tests/web/e2e.mjs's job.
"""

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_board  # noqa: E402
import build_map  # noqa: E402

from jsa.esco import Esco  # noqa: E402
from jsa.feed import write_json_gz  # noqa: E402
from jsa.sources.ats import EUROPE  # noqa: E402

TEXT = "Everyday work, described at the length a real posting has. " * 10


def posting(n, title, **changed):
    base = {"id": f"p{n}", "title": title, "company": f"Employer {n}", "location": "Milano, Italia", "country": "IT", "remote": "onsite",
            "url": f"https://jobs.example.org/{n}", "description": TEXT, "description_cut": False, "pay": None, "source": "lever",
            "posted_at": "2026-12-10", "verified": "2026-12-21",
            "fresh": {"age_days": 11, "label": "recent", "reopened": 0, "flags": []}}
    return {**base, **changed}


class Choice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.esco = Esco.load(["en", "it"])

    def titles(self, postings, **kw):
        return [p["title"] for p, _ in build_board.choose(postings, self.esco, **kw)]

    def test_what_cannot_stand_on_the_board(self):
        self.assertTrue(build_board.fits(posting(1, "Accountant")))
        old = {"age_days": 90, "label": "old", "reopened": 0, "flags": []}
        for what, changed in {
            "a title in capitals": {"title": "ACCOUNTANT WANTED"}, "a title too long for a row": {"title": "Accountant " * 8},
            "no place": {"location": ""}, "a text too short to open": {"description": "Apply now."},
            "a link that is not a web address": {"url": "javascript:alert(1)"}, "months old": {"fresh": old},
            "opened again": {"fresh": {**old, "age_days": 3, "reopened": 2}}, "flagged": {"fresh": {**old, "age_days": 3, "flags": ["evergreen"]}},
            "a place in the United States": {"location": "Mobile, AL"}, "the same in the title": {"title": "Accountant (Fort Myers, FL)"},
        }.items():
            self.assertFalse(build_board.fits(posting(1, "Accountant") | changed), what)

    def test_a_european_place_is_not_taken_for_an_american_one(self):
        for place in ("Milano, MI", "Palermo, Italia", "Almere, NL", "Paris, FR", "Wien, AT", "Bruxelles, BE"):
            if place != "Milano, MI":       # Michigan and Milan write the same: better one posting fewer
                self.assertTrue(build_board.fits(posting(1, "Accountant", location=place)), place)

    def test_pay_first_then_the_newest(self):
        paid = {"annual_low_eur": 40000, "annual_high_eur": 50000, "snippet": "not for the board"}
        newer = {"age_days": 2, "label": "new", "reopened": 0, "flags": []}
        self.assertEqual(self.titles([posting(1, "Accountant"), posting(2, "Civil engineer", fresh=newer), posting(3, "Graphic designer", pay=paid)]),
                         ["Graphic designer", "Civil engineer", "Accountant"])
        self.assertEqual(build_board.pay_of(posting(3, "x", pay=paid)), {"annual_low_eur": 40000, "annual_high_eur": 50000})

    def test_the_languages_the_page_speaks_come_before_the_pay(self):
        paid = {"annual_low_eur": 40000, "annual_high_eur": 50000}
        german = "Wir suchen eine Person für das Team und bieten dir einen Platz, an dem du mit uns wachsen kannst. " * 6
        self.assertEqual(self.titles([posting(1, "Graphic designer", pay=paid, description=german), posting(2, "Accountant")]),
                         ["Accountant", "Graphic designer"])

    def test_one_for_each_employer_and_kind_of_work(self):
        self.assertEqual(self.titles([posting(1, "Accountant"), posting(2, "Civil engineer", company="employer 1"),
                                      posting(3, "Financial analyst"), posting(4, "Software developer"), posting(5, "Web developer")]),
                         ["Accountant", "Software developer"])

    def test_only_titles_that_name_an_occupation(self):
        # "Jobs like this" searches the row's occupation, so a title that names none, or names it in passing, stays out.
        self.assertEqual(self.titles([posting(1, "Ninja of growth"), posting(2, "Accountant")]), ["Accountant"])

    def test_no_more_than_the_limit(self):
        many = [posting(1, "Accountant"), posting(2, "Civil engineer"), posting(3, "Graphic designer")]
        self.assertEqual(len(self.titles(many, limit=2)), 2)


class Mix(unittest.TestCase):
    def row(self, n, country, company, kind):
        return {"id": f"{country}{n}", "country": country, "company": company, "kind": kind, "title": f"{kind} {company}"}

    def test_every_country_before_any_second(self):
        boards = {c: [self.row(n, c, f"{c}{n}", f"{c}{n}") for n in range(2)] for c in ("DE", "FR", "IT", "NL", "ES", "PL")}
        self.assertEqual(build_board.mix(boards, list(boards))[:6], ["DE0", "FR0", "IT0", "NL0", "ES0", "PL0"])

    def test_the_same_posting_in_two_countries_goes_by_once(self):
        boards = {"DE": [self.row(1, "DE", "Acme", "251")], "FR": [self.row(1, "FR", "Acme", "251")]}
        self.assertEqual(build_board.mix(boards, ["DE", "FR"]), ["DE1"])

    def test_the_same_kind_of_work_waits_its_turn(self):
        boards = {"DE": [self.row(1, "DE", "Acme", "251")], "FR": [self.row(1, "FR", "Bolt", "251")], "IT": [self.row(1, "IT", "Casa", "222")]}
        self.assertEqual(build_board.mix(boards, ["DE", "FR", "IT"]), ["DE1", "IT1", "FR1"])


class Files(unittest.TestCase):
    def test_rows_are_light_and_texts_apart(self):
        with tempfile.TemporaryDirectory() as tmp:
            feed = Path(tmp)
            write_json_gz(feed / "jobs-IT.json.gz", {"version": 1, "jobs": [posting(1, "Accountant"), posting(2, "Ninja of growth")]})
            write_json_gz(feed / "jobs-DE.json.gz", {"version": 1, "jobs": []})
            index = {"generated": "2026-12-21", "postings": 2, "boards": {"ok": 2}, "countries": {"IT": {"jobs": 2}, "DE": {"jobs": 0}, "remote": {"jobs": 0}}}
            build_board.write_board(feed, index)
            board = json.loads((feed / "board.json").read_text(encoding="utf-8"))
            self.assertEqual((board["postings"], board["employers"], board["mix"], list(board["countries"])), (2, 2, ["p1"], ["IT"]))
            row = board["countries"]["IT"]["rows"][0]
            self.assertEqual(row["trade"]["en"], "accountant")
            self.assertNotIn(TEXT[:40], json.dumps(board))
            self.assertEqual(json.loads((feed / "board" / "IT.json").read_text(encoding="utf-8")), {"p1": {"text": TEXT, "cut": False}})

    def test_a_text_kept_apart_counts_as_the_posting_s(self):
        with tempfile.TemporaryDirectory() as tmp:
            feed = Path(tmp)
            (feed / "texts").mkdir()
            write_json_gz(feed / "jobs-PL.json.gz", {"version": 1, "jobs": [
                posting(1, "Accountant", country="PL", location="Kraków, Polska", description="", text_in=0),
                posting(2, "Civil engineer", country="PL", location="Kraków, Polska", description="", text_in=1)]})
            write_json_gz(feed / "texts" / "0.json.gz", {"texts": {"p1": {"text": TEXT, "cut": True}}})
            board = build_board.write_board(feed, {"countries": {"PL": {"jobs": 2}}})
            self.assertEqual(board["mix"], ["p1"])          # the other's file is not there: a posting without a text
            self.assertEqual(json.loads((feed / "board" / "PL.json").read_text(encoding="utf-8")), {"p1": {"text": TEXT, "cut": True}})

    def test_a_feed_with_nothing_in_it_gives_an_empty_board(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(build_board.write_board(Path(tmp), {})["mix"], [])
            self.assertTrue((Path(tmp) / "board.json").exists())

    def test_the_trades_are_named_in_every_language_of_the_page(self):
        words = (ROOT / "docs" / "app" / "i18n.js").read_text(encoding="utf-8")
        self.assertEqual(set(build_board.NAMES), set(re.findall(r"^  ([a-z]{2}): \{$", words, re.M)))


class Map(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (ROOT / "docs" / "app" / "map.js").read_text(encoding="utf-8")
        cls.map = json.loads(re.search(r"window\.JSA_MAP = (\{.*\});\n$", source, re.S).group(1))

    def test_every_country_of_the_feed_is_on_it(self):
        self.assertEqual(sorted(EUROPE - set(self.map["countries"])), [])

    def test_a_country_is_drawn_inside_the_frame_and_its_count_too(self):
        for code, c in self.map["countries"].items():
            self.assertRegex(c["d"], r"^M\d", code)
            self.assertTrue(0 < c["x"] < self.map["width"] and 0 < c["y"] < self.map["height"], f"{code} at {c['x']}, {c['y']}")

    def test_it_stays_light(self):
        self.assertLess((ROOT / "docs" / "app" / "map.js").stat().st_size, 30_000)

    def test_a_border_keeps_its_ends_and_what_stands_out(self):
        line = [(0.0, 0.0), (1.0, 0.1), (2.0, 5.0), (3.0, 0.1), (4.0, 0.0)]
        self.assertEqual(build_map.simplify(line, 1.0), [(0.0, 0.0), (2.0, 5.0), (4.0, 0.0)])

    def test_what_falls_outside_the_frame_is_cut_off(self):
        square = [(-500.0, 100.0), (500.0, 100.0), (500.0, 200.0), (-500.0, 200.0)]
        self.assertEqual(min(x for x, _ in build_map.clip(square)), -build_map.MARGIN)


if __name__ == "__main__":
    unittest.main()
