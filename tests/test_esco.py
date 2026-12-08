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
from jsa.esco import Esco, search_languages, split_label, suggest, title_key, track_for
from jsa.models import Job
from jsa.score import score_job
from tests.esco_fixture import packed
from tests.test_cli import CliCase


def esco(languages=None):
    loaded = Esco.load(languages, packed(), market=packed() / "market_titles.json")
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
        self.assertIn("personalreferentin", e.labels(hr, ["de"]))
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
        match = esco().classify("Data Analyst Benelux")[0]
        self.assertEqual((match.label, match.confidence), ("data analyst", 0.67))
        self.assertEqual(esco().classify("Senior Data Analyst")[0].confidence, 1.0)   # seniority is not the job

    def test_without_a_name_only_a_guess_from_its_rare_words(self):
        self.assertEqual(esco().classify("Recruitment Wizard"), [])
        match = esco().guess("Recruitment Wizard")[0]
        self.assertEqual((match.occupation, match.exact, match.confidence), (esco().find("2423.6"), False, 0.25))
        self.assertEqual(esco().guess("Wizard of Light Bulb Moments"), [])

    def test_a_lone_word_many_occupations_share_names_none(self):
        with mock.patch("jsa.esco.GENERIC_TITLE_WORD", 1):   # in the fixture every word is shared by few
            e = esco()
            self.assertEqual(e.classify("Accountant"), [])
            self.assertEqual(e.classify("Chartered Accountant")[0].occupation, e.find("2411.1"))
            nurse = e.classify("Nurse")[0]                    # a market title still counts alone
            self.assertEqual((nurse.occupation, nurse.market), (e.find("2221.1"), True))

    def test_a_market_title_comes_before_an_esco_name_of_the_same_length(self):
        e = esco()
        found = e.classify("Personnel Assistant")      # and instead of ESCO's own reading of that title
        self.assertEqual([(m.occupation, m.market) for m in found], [(e.find("2423.3"), True)])
        self.assertEqual(e.classify("HR Advisor")[0].occupation, e.find("2423.3"))
        self.assertEqual(e.classify("HR Referentin")[0].occupation, e.find("2423.3"))
        self.assertEqual(esco(["en"]).classify("HR Referentin"), [])      # only in the languages loaded
        without = Esco.load(directory=packed(), market=None)
        self.assertEqual(without.classify("HR Referentin"), [])

    def test_gendered_names_with_a_slash(self):
        self.assertEqual(split_label("tecnico/tecnica alimentare"), ["tecnico alimentare", "tecnica alimentare"])
        self.assertEqual(split_label("dog/cat kennel supervisor"), ["dog kennel supervisor", "cat kennel supervisor"])
        self.assertEqual(split_label("cnc setter/operator"), ["cnc setter", "cnc operator"])
        self.assertEqual(split_label("Dozent/in für Chemie"), ["Dozent für Chemie", "Dozentin für Chemie"])
        self.assertEqual(split_label("redactor/a de revista"), ["redactor de revista", "redactora de revista"])
        self.assertEqual(split_label("Import-/Exportmanager"), ["Exportmanager"])
        self.assertEqual(split_label("addetto alle vendite/addetta alle vendite"),
                         ["addetto alle vendite", "addetta alle vendite"])
        self.assertEqual(split_label("listonoša (m/f)"), ["listonoša"])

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

    def test_titles_postings_use_count_with_esco_s_own(self):
        e = esco()
        occ = e.find("2423.3")
        self.assertEqual(e.market_labels(occ, ["en"]), ["hr advisor", "personnel assistant"])
        self.assertEqual(e.market_labels(occ, ["de", "pl"]), ["hr referentin"])
        track = track_for(e, [occ], ["de"])
        self.assertIn("hr referentin", track["titles"]["strong"])
        self.assertNotIn("hr referentin", track["titles"]["good"])

    def test_the_scorer_reads_a_german_posting_with_it(self):
        e = esco()
        track = track_for(e, [e.find("2423.3")], ["de"])
        job = Job(source="test", company="Acme", title="Personalreferent (m/w/d)", url="https://example.com",
                  country="DE", description="Du berätst Führungskräfte im Arbeitsrecht und zur Lohnabrechnung.")
        score = score_job(job, {"preferences": {"countries_allowed": ["DE"]}}, track)
        self.assertEqual(score.breakdown["title"]["strong"], ["personalreferent"])
        self.assertIn("arbeitsrecht", score.breakdown["skills"]["must_have"])


class CommittedData(unittest.TestCase):
    """The packed ESCO in jsa/data/esco is read by this version of the matcher, and the market list fits it."""

    def setUp(self):
        from jsa import esco as esco_module
        from jsa.feed import read_json_gz

        self.module = esco_module
        self.index = json.loads((esco_module.DATA_DIR / "index.json").read_text(encoding="utf-8"))
        self.codes = {row[1] for row in read_json_gz(esco_module.DATA_DIR / "core.json.gz")["occupations"]}

    def test_the_packed_keys_are_what_the_code_makes_today(self):
        from jsa import esco_build

        self.assertEqual((self.index["pack"], self.index["title_keys"]),
                         (esco_build.PACK_VERSION, self.module.TITLE_KEYS))
        self.assertGreater(len(self.index["sample"]), 50)
        for name, keys in self.index["sample"].items():
            made = [title_key(part) for part in split_label(name.split(":", 1)[1])]
            made = list(dict.fromkeys(k for k in made if len(k) >= 3 and len(k.split()) <= self.module.TITLE_MAX_WORDS))
            self.assertEqual(made, keys, f"{name}: pack again with tools/build_esco.py and bump TITLE_KEYS")

    def test_every_market_title_names_an_occupation_that_exists(self):
        market = json.loads(self.module.MARKET_FILE.read_text(encoding="utf-8"))["titles"]
        self.assertEqual([code for code in market if code not in self.codes], [])
        self.assertGreater(sum(len(t) for langs in market.values() for t in langs.values()), 500)


class Benchmark(unittest.TestCase):
    def test_the_benchmark_reads_and_runs(self):
        import importlib.util
        import json as json_module

        spec = importlib.util.spec_from_file_location("bench", Path("tools/bench_occupations.py"))
        bench = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bench)
        cases = json_module.loads(bench.BENCHMARK.read_text(encoding="utf-8"))
        self.assertEqual(len(cases["profiles"]), 5)
        result = bench.run(esco, cases)
        self.assertEqual(len(result["titles"]), len(cases["titles"]))
        right = {t["title"] for t in result["titles"] if t["right"]}
        self.assertIn("Personalreferent (m/w/d)", right)
        for path in bench.SETS.values():      # both sets: labels are ISCO unit groups, no title in both
            labelled = json_module.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(all(len(code) == 4 for c in labelled["titles"] + labelled["profiles"] for code in c["isco"]))
        dev, holdout = (json_module.loads(bench.SETS[k].read_text(encoding="utf-8"))["titles"] for k in ("dev", "holdout"))
        self.assertFalse({t["title"] for t in dev} & {t["title"] for t in holdout})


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
