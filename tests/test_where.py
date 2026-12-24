"""Where it pays to go (docs/dove/, docs/where/): the rule that picks a country, the jobs it knows, and the two pages.

tools/build_where.py counts and ranks, tools/where_page.py writes the pages. How they behave is tests/web/e2e.mjs's job.
"""

import base64
import hashlib
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_where  # noqa: E402
import where_page  # noqa: E402

from jsa.esco import Esco, title_key  # noqa: E402
from jsa.feed import write_json_gz  # noqa: E402

JOBS = json.loads(build_where.JOBS.read_text(encoding="utf-8"))["jobs"]
PAY = json.loads(build_where.PAY.read_text(encoding="utf-8"))
PAGES = {"it": ROOT / "docs" / "dove" / "index.html", "en": ROOT / "docs" / "where" / "index.html"}


def worth(**vs):
    return {c: {"vs": v} for c, v in vs.items()}


class Rule(unittest.TestCase):
    def test_only_countries_with_enough_offers_and_no_permit_are_ranked(self):
        offers = {"DE": 8, "FR": 7, "GB": 500, "IT": 900, "XK": 40}
        self.assertEqual(set(build_where.rank(offers, {}, worth(DE=20, FR=10, GB=30, IT=0, XK=5))), {"DE"})

    def test_a_country_with_no_known_pay_is_not_ranked(self):
        self.assertEqual(build_where.rank({"DE": 50}, {"DE": 1.0}, {}), {})

    def test_the_points_are_pay_half_offers_three_tenths_language_two(self):
        # Pay at the top of its span, the most offers, every text readable: 100. Each part alone is its own weight.
        self.assertEqual(build_where.rank({"CH": 100}, {"CH": 1.0}, worth(CH=80)), {"CH": 100})
        self.assertEqual(build_where.rank({"CH": 100}, {}, worth(CH=80)), {"CH": 80})
        self.assertEqual(build_where.rank({"CH": 100}, {}, worth(CH=-20)), {"CH": 30})
        self.assertEqual(build_where.rank({"CH": 100}, {}, worth(CH=300)), {"CH": 80}, "past the span nothing is added")
        self.assertAlmostEqual(sum(build_where.WEIGHTS.values()), 1.0)

    def test_the_page_states_the_weights_the_rule_uses(self):
        for lang, copy in where_page.COPY.items():
            self.assertEqual([int(n) for n, _, _ in copy["weights"]], [round(100 * w) for w in build_where.WEIGHTS.values()], lang)

    def test_nobody_is_told_to_leave_to_earn_less(self):
        pay = worth(FR=-1, NO=20)
        self.assertEqual(build_where.verdict({"FR": 200, "NO": 9}, {"FR": 90, "NO": 40}, pay), "NO")
        self.assertEqual(build_where.verdict({"FR": 200}, {"FR": 90}, pay), "")
        self.assertEqual(build_where.verdict({}, {}, pay), "")

    def test_a_tie_goes_to_the_country_with_more_offers(self):
        self.assertEqual(build_where.verdict({"DE": 20, "AT": 10}, {"DE": 50, "AT": 50}, worth(DE=1, AT=1)), "DE")


class Listed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.esco = Esco.load(["en", "it"])

    def test_every_code_is_an_occupation_and_every_group_has_a_pay(self):
        for job in JOBS:
            self.assertTrue(job["codes"], job["it"])
            for code in job["codes"]:
                self.assertIsNotNone(self.esco.find(code), f"{job['it']}: {code}")
            self.assertIn(job["codes"][0][0], PAY["countries"]["IT"]["groups"], job["it"])

    def test_each_job_has_one_address_in_each_language(self):
        for lang in ("it", "en"):
            slugs = [build_where.slug(job[lang]) for job in JOBS]
            self.assertEqual(len(slugs), len(set(slugs)), lang)
            self.assertTrue(all(re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", s) for s in slugs), lang)

    def test_the_words_are_written_as_titles_are_compared_and_name_one_job(self):
        named: dict[str, str] = {}
        for job in JOBS:
            for word in job.get("words", []) + job.get("not", []) + job.get("unless", []):
                self.assertEqual(word, title_key(word), job["it"])
            for word in job.get("words", []):
                self.assertNotIn(word, named, f"{job['it']} and {named.get(word)}")
                named[word] = job["it"]

    def test_a_longer_title_is_read_by_the_word_that_says_the_job(self):
        listed = build_where.Listed(Esco.load(["en", "it", "de", "fr"]), JOBS)
        for title, jobs in {
            "Infirmier ou Infirmière en neurologie - 80%": ["Infermiere"],
            "Examinierte Pflegefachkraft (m/w/d) für die Orthopädie": ["Infermiere"],
            "Elektriker / Instandhalter (m/w/x)": ["Elettricista", "Manutentore"],
            "VERKÄUFER/IN TEILZEIT (M/W/D) - Rastatt": ["Commesso"],
            "Sous Chef - Mon to Fri": ["Cuoco", "Chef"],
            "Chef de projet Data H/F": ["Project manager"],
            "Demi-Chef de Rang H/F - Restaurant": ["Cameriere"],
            "Commis de Cuisine, Chef de partie": ["Cuoco", "Chef"],
            "(Ober)Bauleiter (w/m/d) für Industrieprojekte": ["Capocantiere"],
            "Red Bull Student Marketeer - Zürich": [],
            "Document Controller": [],
            "New Business Sales, Gartner for HR Leaders": [],
            "Principal Engineer": [],
            # In Dutch a security officer guards data; elsewhere, a door.
            "Security Officer - Nights": ["Addetto alla sicurezza"],
            "Information Security Officer (ISO)": ["Esperto di sicurezza informatica"],
        }.items():
            self.assertEqual([JOBS[i]["it"] for i in listed.of(title)], jobs, title)

    def test_the_jobs_to_try_are_in_the_list(self):
        self.assertLessEqual(set(where_page.TRY), {build_where.slug(job["it"]) for job in JOBS})


class Counting(unittest.TestCase):
    def posting(self, n, title, text="", pay=None):
        return {"id": f"p{n}", "title": title, "description": text, "pay": pay}

    def test_what_the_feed_says_reaches_the_page(self):
        english = "You will prepare the food with the rest of the team and keep the kitchen clean. " * 6
        german = "Du bereitest mit dem Team die Speisen zu und hältst die Küche sauber, wir freuen uns auf dich. " * 6
        paid = {"annual_low_eur": 30000, "annual_high_eur": 34000}
        with tempfile.TemporaryDirectory() as tmp:
            feed = Path(tmp)
            (feed / "texts").mkdir()
            shard = [self.posting(n, "Cook", english if n < 6 else german, paid if n < 5 else None) for n in range(8)]
            # Two texts are kept apart from the list, as the night's feed does.
            texts = {p["id"]: {"text": p.pop("description")} for p in shard[:2]}
            write_json_gz(feed / "texts" / "DE-00.json.gz", {"texts": texts})
            write_json_gz(feed / "jobs-DE.json.gz", {"jobs": [*shard, self.posting(9, "Ninja of growth")]})
            write_json_gz(feed / "jobs-IT.json.gz", {"jobs": [self.posting(20, "Cuoco")]})
            index = {"generated": "2026-12-23T05:00:00+00:00", "postings": 10, "countries": {"DE": {}, "IT": {}, "remote": {}}}
            built = build_where.write_where(feed, index)
            self.assertEqual(json.loads((feed / "where.json").read_text(encoding="utf-8")), built)
        cook = next(j for j in built["jobs"] if j["en"][0] == "cook")
        self.assertEqual(cook["in"]["DE"]["n"], 8)
        self.assertEqual(cook["in"]["DE"]["r"], 75, "six texts out of eight are in English")
        self.assertEqual(cook["in"]["DE"]["m"], [5, 32000])
        self.assertEqual(cook["in"]["IT"], {"n": 1})
        self.assertEqual(cook["best"], "DE")
        self.assertEqual(len(built["jobs"]), len(JOBS))

    def test_a_part_time_pay_does_not_stand_beside_the_others(self):
        for code, less, enough in (("DE", 12000, 24000), ("GB", 15000, 26000), ("CH", 30000, 60000)):
            self.assertLess(less, build_where.full_time(code, PAY), code)
            self.assertGreater(enough, build_where.full_time(code, PAY), code)
        self.assertEqual(build_where.full_time("XK", PAY), 0, "where nothing tells, nothing is left out")

    def test_with_no_feed_the_file_is_there_and_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(build_where.write_where(Path(tmp), {})["jobs"], [])


class Pay(unittest.TestCase):
    def test_every_country_compares_with_italy(self):
        home = PAY["countries"]["IT"]["groups"]
        self.assertTrue(all(g["vs"] == 0 for g in home.values()))
        for code, country in PAY["countries"].items():
            for group, g in country["groups"].items():
                self.assertAlmostEqual(g["vs"], 100 * (g["worth"] / home[group]["worth"] - 1), delta=1, msg=f"{code} {group}")

    def test_the_shared_card_shows_the_figures_of_the_page(self):
        card = (ROOT / "tools" / "where_card.html").read_text(encoding="utf-8")
        shown = dict(re.findall(r"([A-Z]{2}): (\d+)", re.search(r"const PAY = \{(.*?)\}", card).group(1)))
        self.assertEqual({c: PAY["countries"][c]["groups"]["5"]["vs"] for c in shown}, {c: int(v) for c, v in shown.items()})
        self.assertIn(f"Eurostat {PAY['year']}", card)


class Pages(unittest.TestCase):
    def test_both_languages_say_the_same_things(self):
        def shape(value):
            if isinstance(value, dict):
                return {k: shape(v) for k, v in value.items()}
            return len(value) if isinstance(value, (list, tuple)) else type(value).__name__
        it, en = where_page.COPY["it"], where_page.COPY["en"]
        self.assertEqual({k: shape(v) for k, v in it["words"].items() if k != "go"} | {"net_in": None},
                         {k: shape(v) for k, v in en["words"].items() if k != "go"} | {"net_in": None})
        self.assertEqual(set(it), set(en))

    def test_the_script_asks_only_for_words_the_page_carries(self):
        script = (ROOT / "docs" / "dove" / "where.js").read_text(encoding="utf-8")
        asked = set(re.findall(r"\bW\.([a-zA-Z_]+)", script))
        for lang, page in PAGES.items():
            html = page.read_text(encoding="utf-8")
            words = json.loads(re.search(r'<script type="application/json" id="words">(.*?)</script>', html, re.S).group(1))
            self.assertEqual(asked - set(words), set(), lang)
            self.assertEqual({w for w in where_page.COPY[lang]["words"] if w not in asked}, set(), f"{lang}: words nothing shows")

    def test_no_script_or_style_but_its_own(self):
        for lang, page in PAGES.items():
            html = page.read_text(encoding="utf-8")
            policy = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', html).group(1)
            style = re.search(r"<style>(.*?)</style>", html, re.S).group(1)
            digest = base64.b64encode(hashlib.sha256(style.encode()).digest()).decode()
            self.assertIn(f"'sha256-{digest}'", policy, lang)
            self.assertNotIn("unsafe", policy, lang)
            self.assertNotRegex(html, r'<script(?![^>]*(src=|application/json))', lang)
            self.assertNotRegex(html, r"\son[a-z]+=", lang)

    def test_the_card_of_each_language_is_there(self):
        for lang, page in PAGES.items():
            self.assertIn(f"docs/img/where-{lang}.png", page.read_text(encoding="utf-8"))
            self.assertTrue((ROOT / "docs" / "img" / f"where-{lang}.png").exists())


if __name__ == "__main__":
    unittest.main()
