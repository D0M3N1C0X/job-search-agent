"""The web app's engine (jsa/web.py) as the browser's worker drives it, here under CPython.

It runs on the synthetic ESCO of tests/esco_fixture.py and a feed of four postings written for each
test. What matters most: the settings it hands back for the page to keep never carry what identifies
the person, scoring reads those settings alone, and a shard that cannot be read is reported.
"""

import gzip
import json
import sys
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from jsa import feedback, web
from jsa.web import Engine, dispatch, seniority_for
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
        self.assertEqual(self.engine.cv["identity"], {})
        # Name, email, phone and city are not reported missing either: the page never asks for them.
        self.assertNotIn("email", read["read"]["missing"])

    def test_an_unreadable_file_is_a_reason_not_an_exception(self):
        read = self.engine.read_cv(b"\x00\x01binary", "cv.exe")
        self.assertFalse(read["ok"])
        self.assertTrue(read["error"])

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

    def test_scores_in_steps_and_ranks_the_best_first(self):
        self.ready()
        rows = self.engine.results()
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows, sorted(rows, key=lambda r: (-r["score"], r["company"].lower(), r["id"])))
        self.assertEqual(rows[-1]["title"], "Software Engineer")
        hr = next(r for r in rows if r["id"] == "j1")
        self.assertGreater(hr["score"], rows[-1]["score"])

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

    def test_a_shard_that_cannot_be_read_is_reported(self):
        loaded = self.engine.load_feed(["IT", "remote", "FR"])
        self.assertFalse(loaded["ok"])
        self.assertEqual(loaded["missing"], ["FR"])
        self.assertEqual(loaded["postings"], 4)
        self.assertEqual(loaded["generated"], "2026-12-08")

    def test_a_shard_served_unzipped_still_reads(self):
        (self.feed / "jobs-IT.json.gz").write_text(json.dumps({"jobs": FEED["IT"]}), encoding="utf-8")
        self.assertEqual(self.engine.load_feed(["IT"])["postings"], 3)

    def test_newest_postings_are_scored_first(self):
        self.engine.load_feed(["IT", "remote"])
        self.assertEqual(self.engine.order, ["j4", "j3", "j2", "j1"])


class Settings(unittest.TestCase):
    def test_years_set_the_levels_read_against(self):
        self.assertEqual(seniority_for(0), ["intern", "junior"])
        self.assertEqual(seniority_for(2), ["junior", "mid"])
        self.assertEqual(seniority_for(5), ["mid", "senior"])
        self.assertEqual(seniority_for(10), ["senior", "head"])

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
        (source / "index.json").write_text(json.dumps({"countries": {"DE": {"file": "../../etc/passwd"}}}))
        with self.assertRaises(build_web.BuildError):
            build_web.copy_feed(source, self.root / "feed2")


if __name__ == "__main__":
    unittest.main()
