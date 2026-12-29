"""What the web app shows before a CV and beside the results: the board of jobs with their numbers, and the map of Europe.

tools/build_board.py counts the board's jobs; tools/build_map.py drew docs/app/map.js. How they behave in a page, and that
a tap finds as many jobs as the board said, is tests/web/e2e.mjs's job.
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

from jsa.feed import write_json_gz  # noqa: E402
from jsa.sources.ats import EUROPE  # noqa: E402

APP = (ROOT / "docs" / "app" / "app.js").read_text(encoding="utf-8")


def posting(n, title, country):
    return {"id": f"p{n}", "title": title, "company": f"Employer {n}", "location": {"IT": "Milano, Italia", "DE": "Berlin, Deutschland"}[country],
            "country": country, "remote": "onsite", "url": f"https://jobs.example.org/{n}", "description": "Everyday work, described at length. " * 10,
            "description_cut": False, "pay": None, "source": "lever", "posted_at": "2026-12-10", "verified": "2026-12-21",
            "fresh": {"age_days": 11, "label": "recent", "reopened": 0, "flags": []}}


class Board(unittest.TestCase):
    def write(self, tmp, postings, **kw):
        countries = {}
        for code in ("IT", "DE"):
            jobs = [p for p in postings if p["country"] == code]
            write_json_gz(Path(tmp) / f"jobs-{code}.json.gz", {"version": 1, "jobs": jobs})
            countries[code] = {"file": f"jobs-{code}.json.gz", "jobs": len(jobs)}
        index = {"generated": "2026-12-21T05:00:00", "postings": len(postings), "boards": {"ok": 7}, "countries": countries}
        return build_board.write_board(Path(tmp), index, workers=1, **kw)

    def test_each_language_counts_where_its_page_looks(self):
        jobs = (("Contabile", "Accountant"), ("Commesso", ""), ("Infermiere", "Nurse"))
        postings = [posting(1, "Accountant", "IT"), posting(2, "Accountant", "DE"), posting(3, "Accountant", "DE"), posting(4, "Nurse", "DE")]
        with tempfile.TemporaryDirectory() as tmp:
            board = self.write(tmp, postings, jobs=jobs, least=2)
            # In Italian, Italy is left out; a job with too few open has no row, nor has one with no name in the language.
            self.assertEqual((board["it"], board["en"]), ([["Contabile", 2]], [["Accountant", 3]]))
            self.assertEqual((board["generated"], board["postings"], board["employers"]), ("2026-12-21", 4, 7))
            self.assertEqual(json.loads((Path(tmp) / "board.json").read_text(encoding="utf-8")), board)

    def test_a_feed_with_nothing_in_it_gives_an_empty_board(self):
        with tempfile.TemporaryDirectory() as tmp:
            board = build_board.write_board(Path(tmp), {})
            self.assertEqual((board["it"], board["en"], board["postings"]), ([], [], 0))
            self.assertTrue((Path(tmp) / "board.json").exists())

    def test_every_job_names_an_occupation_and_fits_the_flaps(self):
        for title, language, occupations in build_board.searches(build_board.JOBS):
            self.assertTrue(occupations, f"{title} ({language}) names no occupation: its row would search nothing")
            self.assertLessEqual(len(title), build_board.FLAPS, title)
        for place in (0, 1):
            names = [pair[place] for pair in build_board.JOBS if pair[place]]
            self.assertEqual(len(names), len(set(names)))

    def test_the_page_and_the_builder_agree(self):
        flaps, digits = map(int, re.search(r"BOARD_FLAPS = \[(\d+), (\d+)\]", APP).groups())
        self.assertEqual(flaps, build_board.FLAPS)
        self.assertGreaterEqual(digits, len("9,999"))
        self.assertIn(f"s.score >= best * {build_board.SECOND}", APP)       # when a second occupation is searched too
        self.assertIn("board.version !== 2", APP)
        rows = int(re.search(r"BOARD_ROWS = \[(\d+), \d+\]", APP).group(1))
        self.assertGreater(len([1 for pair in build_board.JOBS if pair[1]]), rows)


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
