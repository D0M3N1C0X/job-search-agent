"""The web app's engine (jsa/web.py) as the browser's worker drives it, here under CPython.

It runs on the synthetic ESCO of tests/esco_fixture.py and a feed of four postings written for each
test. What matters most: the settings it hands back for the page to keep never carry what identifies
the person, scoring reads those settings alone, and a shard that cannot be read is reported.
"""

import base64
import gzip
import json
import sys
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from jsa import feedback, web
from jsa.models import Job
from jsa.score import Reading, seniority_rule
from jsa.sources.ats import EUROPE
from jsa.web import Engine, dispatch, seniority_for
from jsa.worth import usual, usual_abroad, worth
from tests import esco_fixture

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_web  # noqa: E402

CV = """Elena Zorvath
HR Advisor
Milano, Italia · elena.zorvath@example.org · +39 333 000 0000

ESPERIENZA
HR Advisor Mar 2021 – Feb 2024
Fabbrica Esempio · Milano
- Handled employee relations cases

COMPETENZE
Employee relations · Labour law · HR policy

LINGUE
Italiano madrelingua · Inglese C1
"""
IDENTIFYING = ("Zorvath", "zorvath", "333 000", "example.org", "Fabbrica")


def posting(number, title, country, description, remote="no", location="Milano, Italy"):
    return {"id": f"j{number}", "source": "greenhouse", "company": f"Company {number}", "title": title,
            "url": f"https://example.org/{number}", "location": location, "country": country, "remote": remote,
            "posted_at": "2026-12-01", "verified": f"2026-12-0{number}", "description": description}


FEED = {
    "IT": [posting(1, "HR Advisor", "IT", "An HR advisor for employee relations and labour law. English."),
           posting(2, "Software Engineer", "IT", "Python, SQL, debugging."),
           posting(3, "Recruiter", "IT", "Recruitment of employees, HRIS.")],
    "remote": [posting(4, "Human Resources Officer", "IT", "Remote HR officer: labour law, HR policy.",
                       remote="remote", location="Remote, Italy")],
}


class FakeUint8Array:
    """What Pyodide hands Python for a JavaScript Uint8Array: a proxy with `to_bytes`."""

    def __init__(self, data: bytes):
        self.data = data

    def to_bytes(self) -> bytes:
        return self.data


class EngineCase(unittest.TestCase):
    def setUp(self):
        self._dir = TemporaryDirectory()
        self.feed = Path(self._dir.name)
        for shard, jobs in FEED.items():
            body = json.dumps({"generated": "2026-12-08", "jobs": jobs}).encode()
            (self.feed / f"jobs-{shard}.json.gz").write_bytes(gzip.compress(body))
        self.engine = Engine(esco_fixture.packed(), self.feed, today="2026-12-08")

    def tearDown(self):
        self._dir.cleanup()

    def ready(self, **settings):
        """ESCO loaded, the CV read, the HR officer occupation chosen, the feed loaded and scored."""
        e = self.engine
        e.load_esco(e.languages_for({"ui": "it", "languages": [{"code": "it"}], "countries": ["IT"]}))
        read = e.read_cv(CV.encode(), "cv.txt")
        chosen = {**read["settings"], "occupations": ["2423.3"], "ui": "it", **settings}
        e.configure(chosen)
        e.load_feed(e.shards(["IT", "DE", "remote"]))
        while not e.score(2)["done"]:
            pass
        return chosen

    def everything(self):
        """Every row, the postings that do not fit included, as the page gets them when asked for all."""
        while not self.engine.score_low(2)["done"]:
            pass
        return self.engine.results(everything=True)


class TheCVForOnePosting(EngineCase):
    def test_it_is_the_cv_in_memory_and_goes_with_it(self):
        chosen = self.ready()
        made = self.engine.resume("j1", chosen)
        self.assertEqual((made["language"], made["company"], made["sender"]["name"]), ("en", "Company 1", "Elena Zorvath"))
        self.assertEqual([line["text"] for line in made["roles"][0]["lines"]], ["Handled employee relations cases"])
        self.assertEqual(made["roles"][0]["lines"][0]["why"], ["Employee relations"])
        self.assertEqual((made["roles"][0]["start"], made["roles"][0]["end"]), ("March 2021", "February 2024"))
        self.assertEqual(self.engine.resume("j1", chosen, "it")["roles"][0]["start"], "marzo 2021")
        self.assertIsNone(self.engine.resume("nowhere", chosen))
        self.engine.forget_cv()
        left = self.engine.resume("j1", chosen)
        self.assertFalse(left["has_cv"])
        self.assertFalse([w for w in IDENTIFYING if w in json.dumps(left)])

    def test_the_file_travels_as_text(self):
        out = json.loads(dispatch(self.engine, "resume_file", json.dumps([{"language": "it", "name": "Elena", "roles": []}])))
        self.assertEqual(base64.b64decode(out)[:2], b"PK")


class ReadingACV(EngineCase):
    def test_suggests_settings_from_the_cv(self):
        read = self.engine.read_cv(CV.encode(), "cv.txt")
        self.assertTrue(read["ok"])
        s = read["settings"]
        self.assertEqual(s["countries"], ["IT"])
        self.assertEqual(s["city"], "Milano")
        self.assertEqual(s["years"], 3)          # March 2021 to February 2024
        self.assertEqual([(lang["code"], lang["level"]) for lang in s["languages"]], [("it", "native"), ("en", "C1")])
        self.assertEqual(s["skills"], ["Employee relations", "Labour law", "HR policy"])
        self.assertEqual(read["read"]["titles"], ["HR Advisor"])

    def test_what_the_page_may_keep_says_nothing_of_who_wrote_it(self):
        read = self.engine.read_cv(CV.encode(), "cv.txt")
        kept = json.dumps(read["settings"], ensure_ascii=False)
        for word in IDENTIFYING:
            self.assertNotIn(word, kept)
        # The job named under the name helps choose the occupation; nothing else of the person stays with the CV.
        self.assertEqual(self.engine.cv["identity"], {"headline": "HR Advisor"})
        # Name, email, phone and city are not reported missing either: the page never asks for them.
        self.assertNotIn("email", read["read"]["missing"])

    def test_an_unreadable_file_is_a_reason_not_an_exception(self):
        read = self.engine.read_cv(b"\x00\x01binary", "cv.exe")
        self.assertFalse(read["ok"])
        self.assertTrue(read["error"])
        # The page says it in its own language from this one word, not from the English message.
        self.assertEqual(read["reason"], "unsupported")
        self.assertEqual(self.engine.read_cv(b"Alex Rivera", "cv.txt")["reason"], "too_short")
        self.assertEqual(self.engine.read_cv(b"\xd0\xcf\x11\xe0" + b"\0" * 600, "cv.docx")["reason"], "broken")

    def test_forgetting_the_cv_leaves_nothing_to_suggest_from(self):
        self.engine.load_esco(["en"])
        self.engine.read_cv(CV.encode(), "cv.txt")
        self.assertTrue(self.engine.suggestions())
        self.engine.forget_cv()
        self.assertEqual(self.engine.suggestions(), [])

    def test_a_job_title_is_enough_to_start(self):
        self.engine.load_esco(["en"])
        self.engine.from_title("recruiter")
        self.assertEqual(self.engine.suggestions()[0]["code"], "2423.6")


class Occupations(EngineCase):
    def test_names_follow_the_page_language(self):
        e = self.engine
        self.assertEqual(e.languages_for({"ui": "it", "countries": ["IT"]}), ["en", "it"])
        e.load_esco(["it"])
        e.read_cv(CV.encode(), "cv.txt")
        first = e.suggestions()[0]
        self.assertEqual((first["code"], first["name"]), ("2423.3", "addetto alle risorse umane"))
        self.assertIn("HR Advisor", first["titles"])

    def test_other_languages_are_fetched_when_asked_for(self):
        british = {"ui": "en", "countries": ["GB"]}
        self.assertEqual(self.engine.languages_for(british), ["en"])
        self.assertEqual(self.engine.languages_for(british, ["it", "xx"]), ["en", "it"], "xx is not packed")

    def test_all_of_europe_on_the_english_page_is_not_english_only(self):
        """The default search there names no country, and once knew no title but the English ones: 7 nurses for 468."""
        everywhere = {"ui": "en", "countries": []}
        self.assertEqual(sorted(self.engine.languages_for(everywhere)), ["de", "en", "it", "pl"], "all the packed ones")
        real = Engine(Path(__file__).resolve().parent.parent / "jsa" / "data" / "esco", self.feed, today="2026-12-08")
        self.assertEqual(real.languages_for(everywhere, reading=True), ["en"])
        real.load_esco(["en"])
        self.assertEqual(real.find("cashier")[0]["code"], "5230.1", "not the casino's, its name in another language")
        nurse = real.find("nurse")[0]["code"]
        real.load_esco(real.languages_for(everywhere))
        for title in ("Pflegefachkraft (m/w/d)", "Infirmier diplômé d'État", "Infermiere", "Enfermero"):
            self.assertEqual(real.find(title)[0]["code"], nurse, title)

    def test_a_job_keeps_the_name_the_person_gives_it(self):
        engine = Engine(Path(__file__).resolve().parent.parent / "jsa" / "data" / "esco", self.feed, today="2026-12-08")
        engine.load_esco(["it", "en"])
        said = {}
        for title in ("Mulettista", "Infermiera", "MULETTISTA", "autista", "Cuoco presso Hotel Prova"):
            engine.from_title(title)
            said[title] = [s["own"] for s in engine.suggestions()]
        self.assertEqual((said["Mulettista"][0], said["Infermiera"][0]), ("Mulettista", "Infermiera"))
        self.assertEqual(said["MULETTISTA"][0], "mulettista", "a word in capitals is said, not shouted")
        self.assertEqual([own for own in said["autista"] if own], ["autista"], "two jobs with the same name")
        self.assertEqual(said["Cuoco presso Hotel Prova"][0], "", "a title that says more is not the job's name")
        self.assertEqual(engine.find("mulettista")[0]["own"], "mulettista")
        for wrong, code in (("infermeire", "2221.2"), ("eletricista", "7411.1"), ("softwar enginer", "2512.4"), ("data analist", "2511.3")):
            first = engine.find(wrong)[0]
            self.assertEqual((first["code"], first["exact"], first["own"]), (code, False, ""), "a misspelt job is a guess")
        self.assertEqual(engine.find("asdfgh qwertyuiop"), [])

    def test_a_posting_leads_to_its_own_occupations(self):
        """"Offers like this one": what the feed read in the title, sure or not, the best first and each once."""
        self.engine.load_esco(["en"])
        found = self.engine.occupations_of("?2411.1 9999.9 2423.3 2411.1")
        self.assertEqual([o["code"] for o in found], ["2411.1", "2423.3"])
        self.assertGreater(found[0]["score"], found[1]["score"])
        self.assertEqual(self.engine.occupations_of("?"), [])

    def test_find_says_whether_the_title_was_known(self):
        self.engine.load_esco(["en"])
        self.assertTrue(self.engine.find("recruiter")[0]["exact"])
        self.assertEqual(self.engine.find("   "), [])

    def test_only_packed_languages_are_asked_for(self):
        self.assertNotIn("fr", self.engine.languages_for({"ui": "fr", "countries": ["FR"]}))

    def test_without_esco_nothing_is_suggested_and_nothing_breaks(self):
        e = Engine(Path(self._dir.name) / "nothing", self.feed)
        self.assertFalse(e.load_esco(["en"])["ok"])
        self.assertEqual(e.suggestions(), [])
        self.assertEqual(e.find("recruiter"), [])
        self.assertFalse(e.configure({"occupations": ["2423.3"]})["ok"])
        self.assertEqual(e.score()["error"], "no occupation")


class Scoring(EngineCase):
    def test_the_person_s_own_skills_are_looked_for_first(self):
        self.ready()
        track = self.engine.tracks[0]
        self.assertEqual(track["must_have_any"][:3], ["Employee relations", "Labour law", "HR policy"])
        self.assertEqual(track["esco"]["skills_from_person"], 3)
        self.assertEqual(track["label"], "addetto alle risorse umane")

    def test_a_skill_the_person_and_esco_both_name_counts_once(self):
        self.ready()
        track = self.engine.tracks[0]
        theirs = next(k for k in track["nice_to_have"] if k == k.lower())
        self.ready(skills=[theirs.upper()])
        track = self.engine.tracks[0]
        words = [w.lower() for w in [*track["must_have_any"], *track["nice_to_have"]]]
        self.assertEqual(words.count(theirs), 1)
        self.assertEqual(track["must_have_any"][0], theirs.upper())

    def test_scores_in_steps_and_ranks_the_best_first(self):
        self.ready()
        rows = self.everything()
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows, sorted(rows, key=lambda r: (-r["score"], r["company"].lower(), r["id"])))
        self.assertEqual(rows[-1]["title"], "Software Engineer")
        hr = next(r for r in rows if r["id"] == "j1")
        self.assertGreater(hr["score"], rows[-1]["score"])

    def test_the_list_holds_what_fits_and_the_rest_waits_to_be_asked_for(self):
        self.ready()
        rows = self.engine.results()
        self.assertEqual({r["id"] for r in rows}, {"j1", "j3", "j4"})
        self.assertIn("j2", self.engine.low)                       # the software engineer: set aside, not scored
        self.assertNotIn("j2", self.engine.scores)
        # Opened from elsewhere (the applications, a link), it is scored then, in full.
        alone = self.engine.detail("j2")
        self.assertEqual(alone["verdict"], "reject")
        self.assertEqual(self.engine.holds(["j2", "j4", "gone"]), ["j2", "j4"])
        everything = self.everything()
        self.assertEqual([r for r in everything if r["verdict"] != "reject"], rows)
        self.assertEqual(next(r["score"] for r in everything if r["id"] == "j2"), alone["score"])
        self.assertEqual(self.engine.low, [])

    def test_the_jobs_that_name_the_occupation_are_read_first(self):
        # j3 (Recruiter) is a sister occupation, j2 (Software Engineer) another job: the likeliest first, then the newest.
        self.ready()
        self.assertEqual(self.engine.order[-1], "j2")
        self.assertEqual(self.engine.order[:3], ["j4", "j3", "j1"])

    def test_a_row_says_why_in_the_posting_s_words(self):
        # The card's "why": the occupation's skills the posting names, must-haves first, at most four.
        self.ready()
        rows = {r["id"]: r for r in self.everything()}
        self.assertEqual(rows["j1"]["skills"], ["Employee relations", "Labour law"])
        self.assertEqual(rows["j2"]["skills"], [])
        self.assertTrue(all(len(r["skills"]) <= 4 and r["gate"] is None for r in rows.values()))
        self.assertTrue(rows["j1"]["own"])          # they are the person's, not only the occupation's
        self.assertFalse(rows["j2"]["own"])

    def test_a_row_says_a_language_not_spoken_and_the_years_asked(self):
        german = ("Wir suchen eine Fachkraft für die Personalabteilung mit mindestens 5 Jahren Berufserfahrung. "
                  "Sie arbeiten eng mit der Geschäftsführung zusammen und kennen das Arbeitsrecht. HR policy, labour law.")
        jobs = [posting(5, "HR Advisor", "DE", german, location="Berlin, Germany"),
                posting(6, "HR Advisor", "DE", "", location="Berlin, Germany")]
        (self.feed / "jobs-DE.json.gz").write_bytes(gzip.compress(json.dumps({"generated": "2026-12-08", "jobs": jobs}).encode()))
        self.ready(countries=["IT", "DE"])
        rows = {r["id"]: r for r in self.everything()}
        self.assertEqual((rows["j5"]["written"], rows["j5"]["years"]), ("de", [5, 3]))
        self.assertEqual((rows["j1"]["written"], rows["j1"]["years"]), ("", None))       # in English, which the CV names
        self.assertEqual(rows["j6"]["written"], "")                                      # a title alone says nothing
        self.assertEqual([rows[i]["language"] for i in ("j5", "j1", "j6")], ["de", "en", ""])      # known or not
        self.ready(countries=["IT", "DE"], languages=[{"code": "de", "level": "C1"}])
        self.assertEqual({r["id"]: (r["language"], r["written"]) for r in self.everything()}["j5"], ("de", ""))

    def test_years_never_told_turn_no_posting_down(self):
        asks = "HR policy, labour law and employee relations. At least 8 years of experience in a similar role."
        (self.feed / "jobs-DE.json.gz").write_bytes(gzip.compress(json.dumps({"generated": "2026-12-08", "jobs": [
            posting(5, "HR Advisor", "DE", asks, location="Berlin, Germany")]}).encode()))
        self.ready(countries=["DE"], years=0)
        beginner = {r["id"]: r for r in self.everything()}["j5"]
        self.assertEqual((beginner["verdict"], beginner["gates"]), ("reject", ["experience"]))
        for unknown in (None, ""):
            self.ready(countries=["DE"], years=unknown)
            row = {r["id"]: r for r in self.everything()}["j5"]
            self.assertNotEqual(row["verdict"], "reject")
            self.assertEqual((row["gates"], row["years"]), ([], [8, None]))        # and the card says what it asks

    def test_the_detail_explains_the_score(self):
        self.ready()
        detail = self.engine.detail("j1")
        self.assertEqual(detail["track"], "addetto alle risorse umane")
        self.assertIn("title", detail["breakdown"])
        self.assertIsNone(self.engine.detail("no-such-id"))

    def test_scoring_reads_the_settings_not_the_cv(self):
        chosen = self.ready()
        before = {r["id"]: r["score"] for r in self.engine.results()}
        # The same settings with the CV gone, as on a return visit: the same scores.
        fresh = Engine(esco_fixture.packed(), self.feed, today="2026-12-08")
        fresh.load_esco(fresh.languages_for(chosen))
        fresh.configure(chosen)
        fresh.load_feed(fresh.shards(["IT", "DE", "remote"]))
        fresh.score(100)
        self.assertEqual({r["id"]: r["score"] for r in fresh.results()}, before)

    def test_marks_are_kept_only_when_they_are_marks(self):
        self.ready(marks={"j2": {"value": feedback.LESS, "title": "Software Engineer", "company": "Company 2"},
                          "j3": {"value": "launch the rockets"}})
        self.assertEqual(list(self.engine.marks), ["j2"])

    def test_the_tracks_export_as_the_desktop_reads_them(self):
        self.ready()
        exported = self.engine.export()
        self.assertEqual(exported["tracks"][0]["esco"]["occupations"][0], "2423.3")


class Feed(EngineCase):
    def test_shards_follow_countries_and_remote(self):
        e = self.engine
        e.configure({"countries": ["IT"], "remote": True})
        self.assertEqual(e.shards(["IT", "DE", "remote"]), ["IT", "remote"])
        e.configure({"countries": ["IT"], "remote": False})
        self.assertEqual(e.shards(["IT", "DE", "remote"]), ["IT"])
        e.configure({"countries": [], "remote": True})
        self.assertEqual(e.shards(["IT", "DE", "remote"]), ["IT", "DE", "remote"])
        e.configure({"countries": ["it", "ITALY"], "remote": False})       # not codes: ignored
        self.assertEqual(e.shards(["IT", "DE", "remote"]), ["IT", "DE"])

    def test_all_of_europe_is_the_search_that_names_every_country(self):
        """Naming no country once made each of them "outside the targets", and let the remote jobs of other continents in."""
        abroad = posting(5, "HR Advisor", None, "HR policy and labour law. English.", remote="remote", location="Remote, Brazil")
        body = json.dumps({"generated": "2026-12-08", "jobs": [*FEED["remote"], abroad]}).encode()
        (self.feed / "jobs-remote.json.gz").write_bytes(gzip.compress(body))
        found = []
        for countries in ([], sorted(EUROPE)):
            self.ready(countries=countries, city="")
            found.append({r["id"]: (r["score"], r["gates"]) for r in self.everything()})
            self.assertIn("target country", self.engine.detail("j1")["breakdown"]["location"]["why"])
        self.assertEqual(*found)
        self.assertIn("location", found[0]["j5"][1])

    def test_a_shard_that_cannot_be_read_is_reported(self):
        loaded = self.engine.load_feed(["IT", "remote", "FR"])
        self.assertFalse(loaded["ok"])
        self.assertEqual(loaded["missing"], ["FR"])
        self.assertEqual(loaded["postings"], 4)
        self.assertEqual(loaded["generated"], "2026-12-08")

    def test_a_shard_served_unzipped_still_reads(self):
        (self.feed / "jobs-IT.json.gz").write_text(json.dumps({"jobs": FEED["IT"]}), encoding="utf-8")
        self.assertEqual(self.engine.load_feed(["IT"])["postings"], 3)

    def test_a_shard_is_read_once_and_again_when_it_is_written_again(self):
        self.assertTrue(self.engine.read_shard("IT"))
        self.assertFalse(self.engine.read_shard("FR"))
        with mock.patch.object(web, "read_json_gz", side_effect=AssertionError("read twice")):
            self.assertEqual(self.engine.load_feed(["IT"])["postings"], 3)
        body = json.dumps({"generated": "2026-12-09", "jobs": FEED["IT"][:1]}).encode()
        (self.feed / "jobs-IT.json.gz").write_bytes(gzip.compress(body))
        loaded = self.engine.load_feed(["IT"])
        self.assertEqual((loaded["postings"], loaded["generated"]), (1, "2026-12-09"))

    def test_the_shards_of_a_search_not_made_yet(self):
        self.engine.configure({"countries": ["DE"], "remote": False})
        self.assertEqual(self.engine.shards(["IT", "DE", "remote"], {"countries": ["IT"], "remote": True}), ["IT", "remote"])
        self.assertEqual(self.engine.shards(["IT", "DE", "remote"]), ["DE"])

    def test_newest_postings_are_scored_first(self):
        self.engine.load_feed(["IT", "remote"])
        self.assertEqual(self.engine.order, ["j4", "j3", "j2", "j1"])


class Worth(EngineCase):
    """What an offer's pay is worth in Italy: its own when it states one, its kind of job's when it does not."""

    PAID = {"currency": "EUR", "low": 40000, "high": 50000, "period": "year", "annual_low_eur": 40000, "annual_high_eur": 50000,
            "basis": "gross"}

    def rows(self, *jobs):
        (self.feed / "jobs-DE.json.gz").write_bytes(gzip.compress(json.dumps({"generated": "2026-12-08", "jobs": list(jobs)}).encode()))
        settings = {"ui": "it", "languages": [{"code": "it"}, {"code": "en", "level": "C1"}], "countries": ["DE"], "years": 3,
                    "skills": ["Labour law"], "occupations": ["2423.3"], "remote": True}
        self.engine.load_esco(self.engine.languages_for(settings))
        self.engine.configure(settings)
        self.engine.load_feed(["DE"])
        while not self.engine.score(10)["done"]:
            pass
        return {r["id"]: r for r in self.engine.results(True)}

    def test_an_offer_that_states_its_pay_says_what_buys_the_same_in_italy(self):
        rows = self.rows({**posting(1, "HR Advisor", "DE", AnotherJob.TEXT), "pay": self.PAID},
                         {**posting(2, "HR Advisor", "IT", AnotherJob.TEXT), "pay": self.PAID},
                         posting(3, "HR Advisor", "DE", AnotherJob.TEXT))
        self.assertEqual(rows["j1"]["worth"], worth("DE", 40000, 50000, "gross"))
        self.assertIsNone(rows["j2"]["worth"])
        self.assertIsNone(rows["j3"]["worth"])

    def test_without_a_pay_the_detail_gives_the_average_of_the_kind_and_names_it(self):
        self.rows(posting(1, "HR Advisor", "DE", AnotherJob.TEXT), {**posting(2, "HR Advisor", "DE", AnotherJob.TEXT), "pay": self.PAID},
                  posting(3, "HR Advisor", "IT", AnotherJob.TEXT))
        said = self.engine.detail("j1")["usual"]
        self.assertEqual((said["group"], said["vs"]), ("2", usual("DE", "2423")["vs"]))
        self.assertEqual(said["kind"], self.engine.esco.group_name("2", "it"))
        self.assertIsNone(self.engine.detail("j2")["usual"])
        self.assertIsNone(self.engine.detail("j3")["usual"])

    def test_each_job_searched_comes_with_what_its_kind_is_paid_in_every_country(self):
        settings = {"countries": ["DE"], "languages": [{"code": "en", "level": "C1"}], "occupations": ["2423.3"], "ui": "it"}
        self.engine.load_esco(self.engine.languages_for(settings))
        said = self.engine.configure(settings)["tracks"]
        self.assertEqual([t["usual"] for t in said], [usual_abroad("2423")])
        self.assertEqual(said[0]["usual"]["vs"]["DE"], usual("DE", "2423")["vs"])

    def test_side_by_side_each_offer_says_what_it_leaves_and_what_it_asks(self):
        german = AnotherJob.TEXT + " You speak fluent German. You have at least 2 years of experience in HR."
        either = AnotherJob.TEXT + " Fluent German or French is required."
        self.rows({**posting(1, "HR Advisor", "DE", german), "pay": self.PAID}, {**posting(2, "HR Advisor", "IT", either), "pay": self.PAID},
                  posting(3, "HR Advisor", "", AnotherJob.TEXT, remote="remote"))
        first, second, third = self.engine.compare(["j1", "j2", "no-such-id", "j3"])
        self.assertEqual([x["row"]["id"] for x in (first, second, third)], ["j1", "j2", "j3"])
        self.assertEqual(first["worth"], worth("DE", 40000, 50000, "gross"))
        self.assertEqual((second["worth"]["low"], second["prices"]["vs"]), (40000, 0))      # Italy beside the others
        self.assertEqual((third["worth"], third["prices"], third["asks"]), (None, None, []))
        self.assertEqual((first["asks"], first["years"]), ([{"codes": ["de"], "level": "C1"}], 2))
        self.assertEqual(second["asks"], [{"codes": ["de", "fr"], "level": "C1"}])

    def test_an_apprenticeship_does_not_get_the_average_of_the_job_it_trains_for(self):
        self.rows(posting(1, "Ausbildung HR Advisor (m/w/d)", "DE", AnotherJob.TEXT), posting(2, "HR Advisor", "DE", AnotherJob.TEXT))
        self.assertIsNone(self.engine.detail("j1")["usual"])
        self.assertIsNotNone(self.engine.detail("j2")["usual"])


class AnotherJob(EngineCase):
    """A text can say all the right words about a job that is not the one: what the title says of it comes first."""

    TEXT = "Labour law, employment law, HR policy, payroll, HRIS and recruitment: the tools our HR officers use. English."

    def rows(self, ui="it", **titles):
        e = self.engine
        jobs = [posting(int(k[1:]), t, "IT", self.TEXT, remote="remote") for k, t in titles.items()]
        (self.feed / "jobs-IT.json.gz").write_bytes(gzip.compress(json.dumps({"generated": "2026-12-08", "jobs": jobs}).encode()))
        settings = {"ui": ui, "languages": [{"code": "it"}, {"code": "en", "level": "C1"}], "countries": ["IT"], "years": 3,
                    "skills": ["Labour law"], "occupations": ["2423.3"], "remote": True}
        e.load_esco(e.languages_for(settings))
        e.configure(settings)
        e.load_feed(["IT"])
        while not e.score(10)["done"]:
            pass
        e.score_low(10)                    # another job waits with those left for whoever asks to see them all
        return {r["id"]: r for r in e.results(True)}

    def test_a_title_that_names_another_job_is_set_aside_and_says_which(self):
        rows = self.rows(j1="HR Advisor", j2="Software Engineer", j3="People Wizard")
        self.assertEqual({i: r["verdict"] == "reject" for i, r in rows.items()}, {"j1": False, "j2": True, "j3": False})
        gate = self.engine.detail("j2")["breakdown"]["gates"][-1]
        self.assertEqual((gate["gate"], gate["job"]), ("another_job", "software developer"))

    def test_the_other_job_is_named_in_the_pages_language(self):
        self.rows(ui="de", j2="Software Engineer")
        self.assertEqual(self.engine.detail("j2")["breakdown"]["gates"][-1]["job"], "Softwareentwickler")

    def test_a_skill_of_the_person_counts_once(self):
        made = web.track_for
        with mock.patch.object(web, "track_for", lambda *a, **k: {**made(*a, **k), "domain": ["labour law", "unions"]}):
            self.rows(j1="HR Advisor")
        track = self.engine.tracks[0]
        self.assertIn("unions", track["domain"])
        self.assertEqual(sum(k.lower() == "labour law" for name in ("must_have_any", "nice_to_have", "domain") for k in track[name]), 1)


class TextsApart(EngineCase):
    """Most employers' lists carry no text: the feed keeps those texts in numbered files, and a search asks for a few."""

    def setUp(self):
        super().setUp()
        jobs = [posting(1, "HR Advisor", "IT", ""), posting(2, "Software Engineer", "IT", ""),
                posting(3, "HR Advisor", "IT", "An HR advisor for employee relations and labour law. English."),
                posting(4, "HR Advisor", "IT", "")]
        jobs[0]["text_in"], jobs[1]["text_in"], jobs[2]["text_in"] = 7, 8, 9
        self.write("jobs-IT", {"generated": "2026-12-08", "jobs": jobs})
        (self.feed / "texts").mkdir()
        self.write("texts/7", {"texts": {"j1": {"text": "Employee relations and labour law. English.", "cut": True},
                                         "closed": {"text": "Gone since last night.", "cut": False}}})
        self.write("texts/8", {"texts": {"j2": {"text": "Python, SQL, debugging.", "cut": False}}})
        e = self.engine
        e.load_esco(e.languages_for({"ui": "it", "languages": [{"code": "it"}], "countries": ["IT"]}))
        read = e.read_cv(CV.encode(), "cv.txt")
        e.configure({**read["settings"], "occupations": ["2423.3"], "ui": "it", "countries": ["IT"], "remote": False})
        e.load_feed(["IT"])

    def write(self, name, data):
        (self.feed / f"{name}.json.gz").write_bytes(gzip.compress(json.dumps(data).encode()))

    def test_only_the_files_of_likely_jobs_are_wanted(self):
        # j2 is another job, j3 has its text already, j4 has none anywhere.
        self.assertEqual(self.engine.texts_wanted(), [7])

    def test_then_those_of_the_jobs_next_to_it_the_nearest_first_and_not_too_many(self):
        titles = {5: "Accountant", 6: "HR Manager", 7: "Software Engineer", 8: "Nurse"}
        for number, title in titles.items():
            self.engine.postings[f"j{number}"] = {**posting(number, title, "IT", ""), "text_in": number + 20}
        self.engine.restart()
        self.assertEqual(self.engine.texts_wanted(), [7])
        self.engine.load_texts([7])
        self.assertEqual(self.engine.texts_near(), [25, 26], "a nurse's text could not bring her job into the list")
        with mock.patch.object(web, "NEAR_FILES", 1), mock.patch.object(web, "NEAR_SHARE", 100):
            self.assertEqual(self.engine.texts_near(), [26], "a manager of HR is nearer to it than an accountant")
            with mock.patch.object(web, "NEAR_SHARE", 13):
                self.assertEqual(self.engine.texts_near(), [25, 26], "a feed with more files fetches more of them")

    def test_the_feed_says_what_a_title_names_so_the_title_is_not_read(self):
        self.engine.load_texts(self.engine.texts_wanted())
        for number, title, names in ((5, "Accountant", "2411.1"), (6, "Zahlenmensch", "2411.1"), (7, "Senior Accountant", "")):
            self.engine.postings[f"j{number}"] = {**posting(number, title, "IT", ""), "text_in": number + 20, "names": names}
        self.engine.restart()
        self.assertEqual(self.engine.texts_near(), [25, 26])

    def test_a_search_changed_gives_what_a_new_one_would(self):
        """The words, the readings and the texts of one search serve the next: only the time may show it."""
        def rows(engine, settings):
            engine.load_esco(engine.languages_for(settings))
            engine.configure(settings)
            engine.load_feed(engine.shards(["IT", "DE", "remote"]))
            engine.load_texts(engine.texts_wanted())
            while not (step := engine.score(1))["done"]:
                if step["named"]:
                    engine.load_texts(engine.texts_near())
            engine.score_low(100)
            return [engine.results(everything=True), [engine.detail(r["id"]) for r in engine.results()]]

        first = {"ui": "it", "languages": [{"code": "it", "level": "native"}], "countries": ["IT"], "remote": False,
                 "occupations": ["2423.3"], "skills": ["Employee relations"], "years": 3}
        changes = ({"years": 12}, {"languages": [{"code": "en", "level": "C1"}]}, {"countries": ["IT", "DE"], "remote": True},
                   {"skills": ["Labour law", "SQL"]}, {"occupations": ["2411.1"]}, {"city": "Milano"},
                   {"marks": {"j1": {"value": feedback.MORE, "title": "HR Advisor", "company": "Company 1"}}}, {})
        rows(self.engine, first)
        for change in changes:
            fresh = Engine(esco_fixture.packed(), self.feed, today="2026-12-08")
            self.assertEqual(rows(self.engine, {**first, **change}), rows(fresh, {**first, **change}), change)

    def test_a_text_that_no_filter_would_bring_in_is_read_once(self):
        def read(**change):
            self.engine.configure({**settings, **change})
            self.engine.load_feed(["IT"])
            self.engine.load_texts([8])
            with mock.patch.object(web.Sift, "out_of_reach", return_value=True) as asked:
                while not self.engine.score(10)["done"]:
                    pass
            return asked.call_count
        settings = {"ui": "it", "languages": [{"code": "it"}], "countries": ["IT"], "remote": False, "years": 3,
                    "occupations": ["2423.3"], "skills": ["SQL", "debugging"]}
        self.engine.nearness = None                   # nothing is said of a software engineer's title: the text decides
        self.assertEqual(read(), 1)
        self.assertEqual(read(years=9), 0, "the same text, the same job")
        self.assertEqual(read(skills=["Python", "SQL", "debugging"]), 1, "other skills can change it")
        self.write("texts/8", {"texts": {"j2": {"text": "Labour law, SQL, debugging.", "cut": False}}})
        self.assertEqual(read(skills=["Python", "SQL", "debugging"]), 1, "and so can another text")

    def test_the_jobs_named_are_all_scored_before_any_other(self):
        # Their texts come after: a posting scored without its own could have been set aside for good.
        steps = []
        while not steps or not steps[-1]["done"]:
            steps.append(self.engine.score(10))
        self.assertEqual([(s["scored"], s["named"], s["done"]) for s in steps], [(3, True, False), (4, True, True)])
        # How far the work is: the postings read in full, of those to read. It never goes past the end.
        self.assertTrue(all(s["read"] <= s["near"] <= s["total"] for s in steps), steps)
        self.assertEqual(steps[-1]["read"], steps[-1]["near"])
        self.assertEqual(self.engine.order[-1], "j2")

    def test_a_job_opened_wants_its_own_file_whatever_its_title(self):
        self.assertEqual(self.engine.texts_wanted(["j2", "j3", "j4", "unknown"]), [8])

    def test_a_number_that_is_not_one_is_never_asked_for(self):
        for wrong in ("../../x", True, -1, 1.5, None):
            self.engine.postings["j1"]["text_in"] = wrong
            self.assertEqual(self.engine.texts_wanted(), [], wrong)

    def test_the_texts_reach_the_postings_and_the_score(self):
        self.engine.score(10)
        before = self.engine.detail("j1")["score"]
        self.assertEqual(self.engine.load_texts([7]), {"ok": True, "read": 1, "missing": []})
        after = self.engine.detail("j1")
        self.assertEqual(after["posting"]["description"], "Employee relations and labour law. English.")
        self.assertTrue(after["posting"]["description_cut"])
        self.assertGreater(after["score"], before)
        self.assertEqual(after["row"], next(r for r in self.engine.results(True) if r["id"] == "j1"))
        self.assertEqual(self.engine.texts_wanted(), [], "what is here is not fetched again")

    def test_an_interview_reads_its_own_posting_when_no_search_has(self):
        # The copy was just brought to this device: there is an application, and nothing has been searched yet.
        engine = Engine(esco_fixture.packed(), self.feed, today="2026-12-08")
        engine.load_esco(["en"])
        job = {"title": "HR Advisor", "country": "IT"}
        self.assertEqual(engine.interview("j1", {}, job)["posting"], "")
        self.assertFalse(engine.hold("j1"))
        self.assertFalse(engine.hold("j1", "DE"), "a list that is not there")
        self.assertFalse(engine.hold("gone", "IT"))
        self.assertTrue(engine.hold("j1", "IT"))
        self.assertEqual(engine.texts_wanted(["j1", "gone"]), [7])
        engine.load_texts([7])
        self.assertEqual(engine.interview("j1", {}, job)["posting"], "Employee relations and labour law. English.")
        self.assertEqual((engine.postings, engine.results()), ({}, []), "it is not a search")
        # And the search made after it finds the list as it was.
        engine.load_feed(["IT"])
        self.assertEqual(engine.postings["j1"]["description"], "")

    def test_the_next_search_starts_without_the_texts_of_the_last(self):
        # The lists are read once and kept: what one search fetched must not change what the next one finds.
        self.engine.load_texts([7, 8])
        self.engine.load_feed(["IT"])
        self.assertEqual(self.engine.texts_wanted(), [7])
        self.assertEqual(self.engine.postings["j2"]["description"], "")
        self.assertTrue(self.engine.postings["j3"]["description"], "a text that came with the list stays")

    def test_a_file_that_is_not_there_or_not_a_file_of_texts_is_reported(self):
        self.write("texts/3", {"jobs": []})
        self.assertEqual(self.engine.load_texts([3, 5, 7]), {"ok": False, "read": 1, "missing": [3, 5]})

    def test_a_job_its_file_no_longer_holds_is_one_without_a_text(self):
        # The index of one night and the files of another: the numbers have changed in between.
        self.write("texts/7", {"texts": {"j2": {"text": "Python.", "cut": False}, "j1": {"cut": False}}})
        self.assertTrue(self.engine.load_texts([7])["ok"])
        self.assertEqual(self.engine.postings["j1"]["description"], "")
        self.assertIsNotNone(self.engine.detail("j1"))


class TwoPeopleTests(EngineCase):
    """The search of who leaves with the person, over the postings already read."""

    MINE = {"countries": ["IT"], "remote": True, "languages": [{"code": "it", "level": "native"}, {"code": "en", "level": "C1"}]}

    def setUp(self):
        super().setUp()
        self.engine.load_esco(["en", "it"])
        self.call = lambda method, *args: json.loads(dispatch(self.engine, method, json.dumps(args)))
        code = self.engine.find("HR Advisor")[0]["code"]
        self.engine.configure({**self.MINE, "occupations": [code]})
        self.engine.load_feed(["IT", "remote"])
        self.scored(self.engine)
        self.theirs = {**self.MINE, "languages": [{"code": "en", "level": "B2"}], "years": 1, "occupations": [self.engine.find("Software Engineer")[0]["code"]]}

    def scored(self, engine):
        while not engine.score()["done"]:
            pass
        return engine.results()

    def search_theirs(self):
        self.call("other", "configure", [self.theirs])
        while not self.call("other", "score", [500])["done"]:
            pass
        return self.call("other", "results", [])

    def test_the_two_searches_do_not_mix(self):
        before = self.engine.results()
        theirs = self.search_theirs()
        self.assertEqual(self.engine.results(), before)
        self.assertEqual([r["title"] for r in theirs], ["Software Engineer"])
        self.assertEqual(self.engine.companion.profile["years_experience"], 1)
        self.assertIsNone(self.engine.profile["years_experience"])

    def test_the_second_gives_what_it_would_alone(self):
        alone = Engine(esco_fixture.packed(), self.feed, today="2026-12-08")
        alone.load_esco(["en", "it"])
        alone.configure(self.theirs)
        alone.load_feed(["IT", "remote"])
        self.assertEqual(self.search_theirs(), json.loads(json.dumps(self.scored(alone))))

    def test_a_text_lent_by_one_search_is_read_by_the_other(self):
        # The jobs named are read for both first, then the rest of each: the texts of the one come while the other waits.
        self.call("other", "configure", [self.theirs])
        self.call("other", "score", [1])
        theirs = self.engine.companion
        self.assertIsNotNone(theirs.plan.within)
        theirs.plan.within.discard("j1")
        self.engine._lent.append(self.engine.postings["j1"])
        self.call("other", "score", [500])
        self.assertIn("j1", theirs.plan.within)

    def test_a_feed_read_again_is_read_again_for_both(self):
        self.search_theirs()
        self.engine.load_feed(["remote"])
        self.assertEqual(self.search_theirs(), [])
        self.assertIs(self.engine.companion.postings, self.engine.postings)

    def test_the_towns_with_work_for_both(self):
        theirs = [r["id"] for r in self.search_theirs()]
        out = self.call("together", [r["id"] for r in self.engine.results()], theirs)
        [italy] = out["countries"]
        self.assertEqual([italy["country"], italy["theirs"]], ["IT", 1])
        self.assertEqual([(t["name"], t["mine"], t["theirs"]) for t in italy["towns"]], [("Milan", ["j1", "j3"], ["j2"])])

    def test_a_list_stays_open_when_the_names_of_the_jobs_are_loaded_again(self):
        [found] = self.search_theirs()
        self.engine.load_esco(["en"])               # what looking up a job in the review does
        self.assertEqual(self.call("other", "detail", [found["id"]])["score"], found["score"])

    def test_the_second_has_a_cv_of_its_own_and_both_are_forgotten(self):
        self.engine.from_title("HR Advisor")
        cv = CV.replace("Elena", "Marta")
        read = json.loads(dispatch(self.engine, "other", json.dumps(["read_cv", ["marta.txt"]]), cv.encode()))
        self.assertTrue(read["ok"])
        self.assertEqual(self.engine.companion.sender["name"], "Marta Zorvath")
        self.assertEqual(self.engine.sender, {})
        self.engine.forget_cv()
        self.assertIsNone(self.engine.companion)

    def test_the_second_search_cannot_read_the_feed(self):
        for method in ("load_feed", "load_esco", "other", "together", "__init__"):
            with self.subTest(method), self.assertRaises(ValueError):
                self.engine.other(method, [])


class WhatIsMissing(EngineCase):
    """Engine.gaps: the count itself is tested in tests/test_gaps.py, here what the page gets of it."""

    TEXT = "Wir suchen Sie für die Personalabteilung: Sie sind für das Arbeitsrecht und die Mitarbeiter zuständig. Führerschein Klasse B"

    def many(self):
        """Jobs for an HR officer in Germany: six in German that want a driving licence, six in English that ask for German."""
        german = [posting(100 + i, "HR Officer", "DE", self.TEXT, location="Berlin, Germany") for i in range(6)]
        asked = [posting(200 + i, "HR Officer", "DE", "You will look after employee relations and labour law for the team. "
                         "Fluent German is required.", location="Berlin, Germany") for i in range(6)]
        body = json.dumps({"generated": "2026-12-08", "jobs": german + asked}).encode()
        (self.feed / "jobs-DE.json.gz").write_bytes(gzip.compress(body))

    def gaps(self, batch=5):
        steps = [self.engine.gaps(batch)]
        while not steps[-1]["done"]:
            steps.append(self.engine.gaps(batch))
        return steps

    def test_languages_and_papers_with_the_jobs_behind_them(self):
        self.many()
        self.ready(countries=["DE"])
        *before, out = self.gaps()
        self.assertTrue(before and all(step == {"done": False} for step in before), "it is counted in steps")
        [german] = out["languages"]
        shown = {r["id"] for r in self.engine.results()}
        self.assertEqual((german["code"], german["have"], len(german["written"]), len(german["asked"])), ("de", "", 6, 6))
        self.assertTrue(set(german["written"]) <= shown)
        self.assertFalse(set(german["asked"]) & shown, "those asked for are the ones the list leaves out")
        self.assertEqual({r["id"] for r in out["rows"]}, set(german["asked"]), "the page gets their rows")
        self.assertEqual([(a["id"], a["name"], len(a["ids"]), a["have"]) for a in out["asked"]], [("driving", "Patente di guida", 6, False)])
        json.dumps(out)

    def test_what_the_person_has_and_speaks_is_not_missing(self):
        self.many()
        self.ready(countries=["DE"], has=["driving"], languages=[
            {"code": "it", "level": "native"}, {"code": "en", "level": "C1"}, {"code": "de", "level": "C1"}])
        out = self.gaps()[-1]
        self.assertEqual((out["languages"], out["rows"]), ([], []))
        self.assertEqual([(a["id"], a["have"]) for a in out["asked"]], [("driving", True)], "said to be had: the page can take it back")

    def test_a_new_search_counts_again(self):
        self.many()
        self.ready(countries=["DE"])
        first = self.gaps()[-1]
        self.engine.restart()
        self.assertIsNone(self.engine._gaps)
        while not self.engine.score(50)["done"]:
            pass
        self.assertEqual(self.gaps()[-1], first)

    def test_a_cv_says_which_papers_it_names(self):
        read = self.engine.read_cv(CV.replace("HR policy", "HR policy · Patente B · Excel").encode(), "cv.txt")
        self.assertEqual(read["settings"]["has"], ["driving", "excel"])


class Settings(unittest.TestCase):
    def test_years_set_the_levels_read_against(self):
        self.assertEqual(seniority_for(None), ["junior", "mid", "senior"])
        self.assertEqual(seniority_for(0), ["intern", "junior"])
        self.assertEqual(seniority_for(2), ["junior", "mid"])
        self.assertEqual(seniority_for(5), ["mid", "senior"])
        self.assertEqual(seniority_for(10), ["mid", "senior", "head"])

    def test_more_years_never_cost_a_title_that_names_no_level(self):
        # "Cuoco", "Infirmier": most titles say no level and are read as "mid". From ten years on they lost eight points
        # of ten, and a cook's list went from 893 jobs to 217.
        job = Job(source="", company="Example", title="Cuoco", url="", description="")
        points = [seniority_rule(Reading(job), {"years_experience": y, "preferences": {"seniority_target": seniority_for(y)}})[0]
                  for y in range(2, 41)]
        self.assertEqual(set(points), {10.0})

    def test_settings_are_cleaned_before_scoring(self):
        profile = Engine("x", "y")._scoring_profile({
            "years": "lots", "city": "  Torino " + "x" * 80, "countries": ["IT", "<script>"],
            "languages": [{"code": "ITA"}, {"code": "it", "level": "Z9"}, {"code": "it", "level": "C2"}, "en"],
            "skills": ["SAP", "x", "a phrase that is far too long to be a skill", "sap", "Excel."],
        })
        self.assertEqual(profile["years_experience"], 0)
        self.assertEqual(profile["preferences"]["countries_allowed"], ["IT"])
        self.assertEqual(len(profile["preferences"]["locations_preferred"][0]), 60)
        self.assertEqual(profile["languages"], [{"code": "it", "name": "it", "level": "B2"}])
        self.assertEqual(profile["skills"], ["SAP", "Excel"])

    def test_skills_are_capped(self):
        self.assertEqual(len(web._skills([f"skill {n}" for n in range(50)])), web.MAX_SKILLS)


class Dispatch(EngineCase):
    def test_a_call_goes_through_as_json(self):
        self.engine.load_esco(["en"])
        found = json.loads(dispatch(self.engine, "find", json.dumps(["recruiter"])))
        self.assertEqual(found[0]["code"], "2423.6")

    def test_the_cv_arrives_as_bytes_from_javascript(self):
        read = json.loads(dispatch(self.engine, "read_cv", json.dumps(["cv.txt"]), FakeUint8Array(CV.encode())))
        self.assertEqual(read["settings"]["city"], "Milano")
        read = json.loads(dispatch(self.engine, "read_cv", json.dumps(["cv.txt"]), CV.encode()))
        self.assertTrue(read["ok"])

    def test_only_the_listed_calls_can_be_made(self):
        for name in ("__init__", "_tracks", "restart", "postings", "nope"):
            with self.assertRaises(ValueError):
                dispatch(self.engine, name, "[]")
        for name in web.CALLS:
            self.assertTrue(callable(getattr(self.engine, name)), name)


class BuildingTheSite(unittest.TestCase):
    def setUp(self):
        self._dir = TemporaryDirectory()
        self.root = Path(self._dir.name)

    def tearDown(self):
        self._dir.cleanup()

    def test_the_engine_zip_holds_what_the_browser_runs_and_nothing_else(self):
        package = self.root / "jsa"
        for rel in ("__init__.py", "web.py", "data/market_titles.json", "data/esco/core.json.gz",
                    "cloud/handler.py", "assets/app.js", "__pycache__/web.cpython-314.pyc", "data/notes.md"):
            (package / rel).parent.mkdir(parents=True, exist_ok=True)
            (package / rel).write_text("x", encoding="utf-8")
        original = build_web.PACKAGE
        build_web.PACKAGE = package
        try:
            first, second = build_web.engine_zip(), build_web.engine_zip()
        finally:
            build_web.PACKAGE = original
        self.assertEqual(first, second, "the same package must make the same bytes")
        with zipfile.ZipFile(__import__("io").BytesIO(first)) as z:
            self.assertEqual(z.namelist(), ["jsa/__init__.py", "jsa/data/market_titles.json", "jsa/web.py"])

    def test_pyodide_must_be_the_pinned_version_and_complete(self):
        source = self.root / "pyodide"
        source.mkdir()
        (source / "package.json").write_text(json.dumps({"version": "0.1"}), encoding="utf-8")
        with self.assertRaises(build_web.BuildError):
            build_web.copy_pyodide(source, self.root / "out")
        (source / "package.json").write_text(json.dumps({"version": build_web.PYODIDE_VERSION}), encoding="utf-8")
        with self.assertRaises(build_web.BuildError):
            build_web.copy_pyodide(source, self.root / "out")
        for name in build_web.PYODIDE_FILES:
            (source / name).write_bytes(b"x")
        build_web.copy_pyodide(source, self.root / "out")
        self.assertTrue((self.root / "out" / "pyodide.asm.wasm").is_file())
        self.assertIn("Mozilla Public License", (self.root / "out" / "NOTICE.md").read_text(encoding="utf-8"))

    def test_no_feed_is_said_so_not_shown_as_an_empty_list(self):
        index = build_web.copy_feed(None, self.root / "feed")
        self.assertTrue(index["missing"])
        self.assertTrue(json.loads((self.root / "feed" / "index.json").read_text())["missing"])

    def test_the_feed_s_index_must_name_files_that_are_there(self):
        source = self.root / "src"
        source.mkdir()
        (source / "jobs-IT.json.gz").write_bytes(b"x")
        (source / "index.json").write_text(json.dumps({"countries": {"IT": {"file": "jobs-IT.json.gz"}}}))
        build_web.copy_feed(source, self.root / "feed")
        self.assertTrue((self.root / "feed" / "jobs-IT.json.gz").is_file())
        self.assertFalse((self.root / "feed" / "texts").exists(), "a feed without texts apart has no folder for them")
        (source / "index.json").write_text(json.dumps({"countries": {"DE": {"file": "../../etc/passwd"}}}))
        with self.assertRaises(build_web.BuildError):
            build_web.copy_feed(source, self.root / "feed2")


    def test_the_texts_kept_apart_are_published_with_the_feed(self):
        source = self.root / "src"
        (source / "texts").mkdir(parents=True)
        (source / "index.json").write_text(json.dumps({"countries": {}}))
        for name in ("0.json.gz", "12.json.gz", "notes.json.gz"):
            (source / "texts" / name).write_bytes(b"x")
        build_web.copy_feed(source, self.root / "feed")
        self.assertEqual(sorted(p.name for p in (self.root / "feed" / "texts").iterdir()), ["0.json.gz", "12.json.gz"])


class CountingVisits(unittest.TestCase):
    """--count: one image per page with the page's path and nothing else, and the policy opened to it alone."""

    APP = ('<html><head><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
           'img-src \'self\' data:; style-src \'self\'"></head><body><p>app</p></body></html>')
    NO_IMAGES = ('<html><head><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
                 'style-src \'self\'"></head><body></body></html>')

    def setUp(self):
        self._dir = TemporaryDirectory()
        self.site = Path(self._dir.name)
        pages = {"index.html": "<html><body><p>home</p></body></html>", "app/index.html": self.APP,
                 "paesi/germania.html": "<html><body><p>Germania</p></body></html>",
                 "demo/index.html": self.NO_IMAGES, "social-preview.html": "<html><body></body></html>"}
        for rel, html in pages.items():
            (self.site / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.site / rel).write_text(html, encoding="utf-8")

    def tearDown(self):
        self._dir.cleanup()

    def page(self, rel: str) -> str:
        return (self.site / rel).read_text(encoding="utf-8")

    def test_each_page_counts_its_own_path_and_nothing_else(self):
        endpoint = build_web.count_visits(self.site, "jsa-test")
        self.assertEqual(endpoint, "https://jsa-test.goatcounter.com/count")
        for rel, path in (("index.html", "/"), ("app/index.html", "/app/"),
                          ("paesi/germania.html", "/paesi/germania"), ("demo/index.html", "/demo/")):
            html = self.page(rel)
            self.assertEqual(html.count("goatcounter"), 1 + ("Content-Security-Policy" in html), rel)
            self.assertIn(f'<img src="{endpoint}?p={path}" alt="" width="1" height="1" hidden '
                          'referrerpolicy="no-referrer">\n</body>', html)
        self.assertNotIn("goatcounter", self.page("social-preview.html"), "a page only screenshotted is not counted")

    def test_the_policy_allows_images_from_that_one_address_and_nothing_more(self):
        build_web.count_visits(self.site, "jsa-test")
        app, demo = self.page("app/index.html"), self.page("demo/index.html")
        self.assertIn("img-src 'self' data: https://jsa-test.goatcounter.com/count; style-src 'self'", app)
        self.assertIn("default-src 'none'; style-src 'self'; img-src https://jsa-test.goatcounter.com/count\"", demo)
        self.assertNotIn("connect-src", app + demo)
        self.assertNotIn("script-src", app + demo)

    def test_a_code_that_is_not_a_site_code_is_refused(self):
        for code in ("", "a", "Jsa", "jsa.evil.com/x", "jsa\" onerror=\"x", "-jsa", "x" * 41):
            with self.assertRaises(build_web.BuildError, msg=code):
                build_web.count_visits(self.site, code)
        self.assertNotIn("goatcounter", self.page("index.html"))

    def test_the_committed_pages_count_nothing(self):
        pages = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "docs").rglob("*.html"))
        # The privacy notice names GoatCounter and links its own privacy page; a counting image would ask /count.
        self.assertNotIn("goatcounter.com/count", pages, "only a build with --count counts visits")


class Hosting(unittest.TestCase):
    """Cloudflare serves the same folder the workflow builds, with headers a <meta> tag cannot set."""

    def test_cloudflare_serves_the_folder_the_workflow_builds(self):
        config = "\n".join(line for line in (ROOT / "wrangler.jsonc").read_text(encoding="utf-8").splitlines()
                           if not line.lstrip().startswith("//"))
        assets = json.loads(config)["assets"]
        workflow = (ROOT / ".github" / "workflows" / "site.yml").read_text(encoding="utf-8")
        self.assertEqual(assets["directory"], "./_site")   # the rest of wrangler.jsonc: tests/test_public_site.py
        self.assertIn("python tools/build_web.py --out _site ", workflow)
        self.assertIn('npx --yes "wrangler@$WRANGLER_VERSION" deploy', workflow)
        self.assertNotIn("wrangler-action", workflow, "a third-party action would need pinning to a commit")

    def test_no_other_site_may_frame_the_pages(self):
        headers = (ROOT / "docs" / "_headers").read_text(encoding="utf-8")
        rules = [line.strip() for line in headers.splitlines() if line.strip() and not line.startswith("#")]
        self.assertEqual(rules[0], "/*")
        self.assertIn("Content-Security-Policy: frame-ancestors 'none'", rules)
        self.assertIn("X-Content-Type-Options: nosniff", rules)


if __name__ == "__main__":
    unittest.main()
