"""Which programming languages a posting is written in (jsa/stack.py), and what the scorer makes of it."""

import gzip
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from jsa import stack
from jsa.cvimport import skill_name
from jsa.models import Job
from jsa.score import LANGUAGE_IN_TEXT, LANGUAGE_IN_TITLE, score_job
from jsa.web import Engine
from tests import esco_fixture
from tests.test_web_engine import posting


class InATitle(unittest.TestCase):
    def test_titles_as_employers_write_them(self):
        for title, named in {
            "Développeur Java / Spring Boot - Crédit - F/H – Lyon": ("java",),
            "[ISO] Senior Back-end Software Engineer (.NET + AI)": ("dotnet",),
            "Oracle PL/SQL & C#/.NET Developer": ("dotnet",),
            "Senior Full Stack Engineer (React, Node & Nest)": ("javascript",),
            "Senior Software Engineer – Go/Rust/C++ - AI Native Platform": ("cpp", "go", "rust"),
            "Analista Programador Android (Java/Kotlin)": ("java", "kotlin", "android"),
            "Développeur PHP / Symfony - Flutter (H/F)": ("php", "flutter"),
            "Senior Backend Engineer -Go": ("go",),
            "Front End Software Engineer": ("javascript",),
            "Salesforce Developer": ("salesforce",),
        }.items():
            with self.subTest(title):
                self.assertEqual(stack.in_title(title), named)

    def test_words_that_only_look_like_a_language(self):
        for title in ("Senior Project Manager (Net Zero Carbon)", "Go-To-Market Manager", "Conducteur de travaux GO/TCE H/F",
                      "Go to Market Strategy Intern", "Senior Endpoint Engineer - Flutter UKI, Hybrid", "Salesforce Administrator",
                      "Salesforce Business Developement Director", "SWIFT Payments Analyst", "Spring Internship 2027",
                      "Front End Engineering Design & Funding Engineer", "Software Engineer Frontend / Backend / DevOps",
                      "R&D Software Engineer", "Painter for rust protection", "Software Engineer"):
            with self.subTest(title):
                self.assertEqual(stack.in_title(title), ())

    def test_a_typed_title_gives_the_words_to_look_for(self):
        self.assertEqual(stack.words_in("java developer"), ["Java"])
        self.assertEqual(stack.words_in("Senior React Developer"), ["React"])
        self.assertEqual(stack.words_in("sviluppatore C# .net"), ["C#", ".NET"])
        self.assertEqual(stack.words_in("Backend Engineer (Go)"), ["Go"])
        self.assertEqual(stack.words_in("Frontend Developer"), [], "which language is for the person to say")
        self.assertEqual(stack.words_in("cuoco"), [])


class InAText(unittest.TestCase):
    def test_a_text(self):
        self.assertEqual(stack.in_text("You know Java 17, Spring Boot and Angular."), ("java", "javascript"))
        self.assertEqual(stack.in_text("You know JavaScript and ASP.NET Core."), ("dotnet", "javascript"))
        self.assertEqual(stack.in_text("We react to change, go to market and pay a net salary. No rust here!"), ())

    def test_every_way_of_naming_one_is_found_by_the_quick_look_too(self):
        for key, ways in {"java": "JAVA|J2EE|JEE|Spring-Boot|Spring Boot", "dotnet": "ASP.NET|.net|DotNet|C#|f#", "python": "PYTHON|Django|FastAPI",
                          "php": "PHP|Symfony|Laravel|Drupal|Magento", "cpp": "C++|C/C++", "go": "Golang", "ruby": "Ruby", "rust": "Rust",
                          "javascript": "JavaScript|TypeScript|React.js|ReactJS|React Native|AngularJS|Vue.js|NodeJS|Next.js",
                          "scala": "Scala", "kotlin": "Kotlin", "cobol": "COBOL", "abap": "ABAP"}.items():
            for way in ways.split("|"):
                self.assertEqual(stack.in_text(f"You write {way} every day."), (key,), way)


class APersonsLanguages(unittest.TestCase):
    def test_skills_as_a_cv_lists_them(self):
        self.assertEqual(stack.written_by(["C#", ".NET Core", "SQL Server"]), ["dotnet"])
        self.assertEqual(stack.written_by(["NET"]), ["dotnet"], "as the settings kept it before the dot was read")
        self.assertEqual(stack.written_by(["Django", "React", "Spring", "Go", "C"]), ["cpp", "go", "java", "javascript", "python"])
        self.assertEqual(stack.written_by(["Employee relations", "Excel", "SAP", "Docker"]), [])
        self.assertEqual(stack.written_by(["Apex", "Salesforce", "JavaScript"]), ["salesforce"], "the script of its pages")
        self.assertEqual(stack.written_by(["Salesforce", "JavaScript"]), ["javascript", "salesforce"], "a site that talks to it")

    def test_others_are_only_the_ones_that_leave_the_person_out(self):
        self.assertEqual(stack.others(("java",), ["python"]), ["java"])
        self.assertEqual(stack.others(("java", "python"), ["python"]), [], "one of the two is theirs")
        self.assertEqual(stack.others(("java",), []), [], "who lists no language is not judged by one")
        self.assertEqual(stack.others(("kotlin",), ["java"]), [], "Kotlin runs beside Java")
        self.assertEqual(stack.others(("android",), ["java"]), ["android"], "an app is another trade than a server")

    def test_the_dot_of_net_is_its_name(self):
        self.assertEqual([skill_name(s) for s in (" .NET", ".NET Core.", "• .Excel ,".strip("• "), "ASP.NET.", "...Python")],
                         [".NET", ".NET Core", ".Excel", "ASP.NET", "Python"])


TRACK = {"id": "developer", "titles": {"strong": ["software developer", "developer"]}, "must_have_any": ["docker", "git"],
         "stack": ["python"], "writes_code": True}


def scored(title, text, **track):
    job = Job(source="t", company="Acme", title=title, url="https://example.org/1", description=text)
    return score_job(job, {"preferences": {}}, {**TRACK, **track})


class TheScore(unittest.TestCase):
    def test_a_title_in_another_language(self):
        plain = scored("Software Developer", "Docker and Git.")
        java = scored("Java Developer", "Docker and Git.")
        self.assertEqual(plain.score - java.score, LANGUAGE_IN_TITLE)
        self.assertEqual(java.breakdown["penalties"], {"points": -LANGUAGE_IN_TITLE, "matched": ["Java"],
                                                       "languages": ["Java"], "languages_in": "title"})
        self.assertNotIn("penalties", plain.breakdown)

    def test_a_text_in_other_languages_costs_less(self):
        plain, dotnet = scored("Software Developer", "Docker and Git."), scored("Software Developer", "Docker, Git and C#.")
        self.assertAlmostEqual(plain.score - dotnet.score, LANGUAGE_IN_TEXT, delta=1)       # a score is a whole number
        self.assertEqual(scored("Software Developer", "Docker, Git, C# or Python.").score, plain.score)

    def test_a_title_in_the_persons_language_settles_it(self):
        self.assertNotIn("penalties", scored("Python Developer", "Our old services are in Java.").breakdown)

    def test_who_lists_no_language_and_who_does_not_write_code(self):
        self.assertNotIn("penalties", scored("Java Developer", "Docker.", stack=[]).breakdown)
        self.assertNotIn("penalties", scored("Software Developer", "Docker and Java.", writes_code=False).breakdown)

    def test_with_an_unwanted_word_both_count(self):
        both = scored("Java Developer", "Docker, on commission.", anti=["on commission"]).breakdown["penalties"]
        self.assertEqual((both["points"], both["matched"]), (-6.0 - LANGUAGE_IN_TITLE, ["on commission", "Java"]))


class ATrackFromAnOccupation(unittest.TestCase):
    def test_what_the_track_is_told(self):
        for code, writes in {"2512.4": True, "2423.3": False}.items():
            track = {"esco": {"occupations": [code]}}
            stack.onto(track, ["Python", "Docker"])
            self.assertEqual((track["stack"], track["writes_code"]), (["python"], writes))


class ThroughTheEngine(unittest.TestCase):
    def setUp(self):
        self._dir = TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        jobs = [posting(1, "Java Software Engineer", "IT", "Java, debugging, SQL and Git."),
                posting(2, "Software Engineer", "IT", "Python, debugging and Git."),
                posting(3, "Software Engineer", "IT", "Python, debugging, SQL and Git.")]
        (Path(self._dir.name) / "jobs-IT.json.gz").write_bytes(
            gzip.compress(json.dumps({"generated": "2026-12-08", "jobs": jobs}).encode()))
        self.engine = Engine(esco_fixture.packed(), Path(self._dir.name), today="2026-12-08")
        self.engine.load_esco(["en"])

    def search(self, skills):
        self.engine.configure({"countries": ["IT"], "occupations": ["2512.4"], "skills": skills, "years": 4,
                               "languages": [{"code": "en", "level": "C1"}]})
        self.engine.load_feed(["IT"])
        while not self.engine.score(50)["done"]:
            pass
        return [r["id"] for r in self.engine.results(everything=True)]

    def test_the_persons_language_comes_first_and_more_skills_before_fewer(self):
        self.assertEqual(self.search(["Python", "Git", "SQL", "debugging"]), ["j3", "j2", "j1"])
        self.assertEqual(self.search(["Java", "Git", "SQL", "debugging"])[0], "j1")

    def test_the_language_of_a_title_is_a_skill(self):
        self.assertEqual(self.engine.from_title("java developer"), {"ok": True, "skills": ["Java"]})
        cv = "Ada Esempio\nJava Developer\nMilano, Italia · ada@example.org\n\nSKILLS\nDocker · Git · .NET\n\n" \
             "EXPERIENCE\nJava Developer Mar 2021 – Present\nAcme · Milano\n- " + "Built services. " * 15
        self.assertEqual(self.engine.read_cv(cv.encode(), "cv.txt")["settings"]["skills"], ["Docker", "Git", ".NET", "Java"])

    def test_the_rule_is_in_the_breakdown_the_page_reads(self):
        self.search(["Python", "Git"])
        self.assertIn('"languages": ["Java"]', json.dumps(self.engine.detail("j1")))


if __name__ == "__main__":
    unittest.main()
