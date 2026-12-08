"""Occupations in any language: titles, CVs and generated tracks, on a small synthetic ESCO."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from jsa import cli, config
from jsa.esco import Esco, search_languages, suggest, title_key, track_for
from jsa.models import Job
from jsa.score import score_job
from tests.esco_fixture import packed
from tests.test_cli import CliCase


def esco(languages=None):
    loaded = Esco.load(languages, packed())
    assert loaded is not None
    return loaded


class Loading(unittest.TestCase):
    def test_missing_data_is_none_not_an_empty_classification(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(Esco.load(directory=Path(tmp)))

    def test_only_the_languages_asked(self):
        self.assertEqual(esco(["de", "xx"]).languages, ("de",))
        self.assertEqual(esco().languages, ("de", "en", "it", "pl"))

    def test_names_and_lookup(self):
        e = esco()
        hr = e.find("2423.3")
        self.assertEqual(e.find("http://data.europa.eu/esco/occupation/hr-officer"), hr)
        self.assertEqual(e.name(hr), "human resources officer")
        self.assertEqual(e.name(hr, "de"), "Personalreferent")
        self.assertIn("Personalreferentin", e.labels(hr, ["de"]))
        self.assertEqual(e.group_name("2423"), "Personnel and careers professionals")
        self.assertIsNone(e.find("0000.0"))


class Titles(unittest.TestCase):
    def test_the_same_job_in_four_languages(self):
        e = esco()
        hr = e.find("2423.3")
        for title in ["HR Officer", "Senior Personalreferent (m/w/d)", "Personalreferentin - Teilzeit",
                      "Addetta alle Risorse Umane", "Specjalista do spraw kadr", "HR Advisor, EMEA"]:
            with self.subTest(title=title):
                self.assertEqual(e.classify(title)[0].occupation, hr)

    def test_the_longest_name_wins(self):
        e = esco()
        self.assertEqual(e.classify("Human Resources Manager DACH")[0].occupation, e.find("1212.1"))
        self.assertEqual(e.classify("Lead Software Engineer, Payments")[0].occupation, e.find("2512.4"))

    def test_no_name_no_occupation(self):
        self.assertEqual(esco().classify("Wizard of Light Bulb Moments"), [])
        self.assertEqual(esco().classify(""), [])

    def test_confidence_is_the_share_of_the_title_covered(self):
        match = esco().classify("Senior Data Analyst")[0]
        self.assertEqual((match.label, match.confidence), ("data analyst", 0.67))

    def test_title_key(self):
        self.assertEqual(title_key("Buchhalter (m/w/d) – Vollzeit"), "buchhalter vollzeit")
        self.assertEqual(title_key("Comptable H/F"), "comptable")

    def test_proximity(self):
        e = esco()
        hr, case, recruiter, manager, nurse = (e.find(c) for c in ("2423.3", "2423.3.1", "2423.6", "1212.1",
                                                                   "2221.1"))
        self.assertEqual(e.proximity(hr, hr), 1.0)
        self.assertEqual(e.proximity(case, hr), 0.9)
        self.assertEqual(e.proximity(hr, recruiter), 0.75)
        self.assertEqual(e.proximity(hr, manager), 0.0)
        self.assertEqual(e.proximity(hr, nurse), 0.0)
        self.assertEqual(e.siblings(hr), [recruiter])


class ReadingACV(unittest.TestCase):
    def profile(self, titles, skills, bullets=()):
        return {"identity": {"headline": ""}, "skill_groups": {"core": {"items": list(skills)}},
                "experience": [{"title": t, "bullets": [{"text": b} for b in bullets]} for t in titles]}

    def test_an_hr_cv(self):
        e = esco()
        ranked = suggest(e, self.profile(["HR Operations Specialist", "HR Advisor"],
                                         ["Employment law", "Payroll", "HRIS"],
                                         ["Handled employee grievances", "Applied HR policy across three countries"]))
        top = ranked[0]
        self.assertEqual(top.occupation, e.find("2423.3"))
        self.assertEqual(top.titles, [("HR Advisor", "hr advisor")])
        self.assertEqual(top.skills, ["employment law", "hr policy", "hris", "payroll"])
        self.assertNotIn(e.find("2512.4"), [s.occupation for s in ranked])

    def test_a_cv_in_german_finds_the_same_occupations(self):
        e = esco()
        ranked = suggest(e, self.profile(["Buchhalterin"], ["Buchhaltung", "Lohnabrechnung"]))
        self.assertEqual(ranked[0].occupation, e.find("2411.1"))

    def test_skills_alone_can_point_to_an_occupation(self):
        e = esco()
        ranked = suggest(e, self.profile(["Kitchen porter"], ["Python", "SQL", "debugging", "software design"]))
        self.assertEqual(ranked[0].occupation, e.find("2512.4"))
        self.assertEqual(ranked[0].titles, [])

    def test_generic_skills_earn_nothing(self):
        e = esco()
        ranked = suggest(e, self.profile(["Volunteer"], ["Work in teams"]))
        self.assertEqual(ranked, [])

    def test_search_languages(self):
        profile = {"languages": [{"code": "it"}, {"code": "pl"}],
                   "preferences": {"countries_allowed": ["DE", "AT", "BE", "XX"]}}
        self.assertEqual(search_languages(profile), ["en", "it", "pl", "de", "nl", "fr"])


class GeneratedTracks(unittest.TestCase):
    def test_a_track_from_an_occupation(self):
        e = esco()
        track = track_for(e, [e.find("2423.3")], ["de", "it"])
        self.assertEqual(track["id"], "esco_human_resources_officer")
        strong = track["titles"]["strong"]
        for name in ["human resources officer", "hr officer", "personalreferentin", "addetta alle risorse umane",
                     "employee relations officer"]:
            self.assertIn(name, strong)
        self.assertNotIn("specjalista do spraw kadr", strong)                 # Polish was not asked for
        self.assertIn("recruiter", track["titles"]["good"])
        self.assertIn("arbeitsrecht", track["must_have_any"])
        self.assertIn("employment law", track["must_have_any"])
        self.assertNotIn("work in teams", track["must_have_any"])             # generic
        self.assertNotIn("manage employee grievances", track["must_have_any"] + track["nice_to_have"])
        self.assertIn("payroll", track["nice_to_have"])
        self.assertEqual(track["esco"]["occupations"], ["2423.3"])

    def test_the_scorer_reads_a_german_posting_with_it(self):
        e = esco()
        track = track_for(e, [e.find("2423.3")], ["de"])
        job = Job(source="test", company="Acme", title="Personalreferent (m/w/d)", url="https://example.com",
                  country="DE", description="Du berätst Führungskräfte im Arbeitsrecht und zur Lohnabrechnung.")
        score = score_job(job, {"preferences": {"countries_allowed": ["DE"]}}, track)
        self.assertEqual(score.breakdown["title"]["strong"], ["personalreferent"])
        self.assertIn("arbeitsrecht", score.breakdown["skills"]["must_have"])


class Benchmark(unittest.TestCase):
    def test_the_benchmark_reads_and_runs(self):
        import importlib.util
        import json as json_module

        spec = importlib.util.spec_from_file_location("bench", Path("tools/bench_occupations.py"))
        bench = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bench)
        cases = json_module.loads(bench.BENCHMARK.read_text(encoding="utf-8"))
        self.assertEqual(len(cases["profiles"]), 5)
        result = bench.run(esco(), cases)
        self.assertEqual(len(result["titles"]), len(cases["titles"]))
        right = {t["title"] for t in result["titles"] if t["right"]}
        self.assertIn("Personalreferent (m/w/d)", right)
        self.assertTrue(all(len(c["isco"][0]) == 4 for c in cases["titles"] + cases["profiles"]))


class Command(CliCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch("jsa.esco.DATA_DIR", packed())
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_what_the_example_cv_points_to(self):
        out = self.run_cmd(cli.cmd_occupations, title=None, add=None, limit=5)
        self.assertIn(" 1. human resources assistant", out)
        self.assertIn("HR Assistant → hr assistant", out)
        self.assertIn("skills: hr policy, payroll", out)
        self.assertIn("--add 4416.1", out)

    def test_add_writes_a_track_once(self):
        self.run_cmd(cli.cmd_occupations, title=None, add=["2423.3"], limit=5)
        self.run_cmd(cli.cmd_occupations, title=None, add=["2423.3"], limit=5)
        tracks = config.load(self.home).tracks
        made = [t for t in tracks if t["id"] == "esco_human_resources_officer"]
        self.assertEqual(len(made), 1)
        self.assertEqual(made[0]["skill_groups"], tracks[0]["skill_groups"])   # lent by the first track
        self.assertIn("personalreferent", made[0]["titles"]["strong"])        # the example searches Germany

    def test_a_title_an_unknown_code_and_no_data(self):
        out = self.run_cmd(cli.cmd_occupations, title="Buchhalterin (m/w/d)", add=None, limit=5, json=True)
        self.assertEqual(json.loads(out)[0]["code"], "2411.1")
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            code = cli.cmd_occupations(self.ns(title=None, add=["0000.0"], limit=5, json=True))
        self.assertEqual(code, 1)
        self.assertIn("0000.0", err.getvalue())
        with TemporaryDirectory() as tmp, mock.patch("jsa.esco.DATA_DIR", Path(tmp)):
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = cli.cmd_occupations(self.ns(title=None, add=None, limit=5))
        self.assertEqual(code, 1)
        self.assertIn("not in this copy", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
