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
from jsa.esco import Esco, Nearness, _said_of_a_woman, search_languages, split_label, suggest, title_key, track_for
from jsa.models import Job
from jsa.score import names_the_job, score_job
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

    def test_joining_words_do_not_count(self):
        e = esco()
        for title in ("Addetto risorse umane", "addetto alle risorse umane", "Addetto per le risorse umane"):
            found = e.classify(title)
            self.assertEqual([m.occupation for m in found], [e.find("2423.3")], title)
            self.assertEqual(found[0].confidence, 1.0, title)
        self.assertEqual(e.classify("Of and for the"), [])

    def test_an_italian_job_is_also_a_womans(self):
        forms = {"tecnico informatico": ["tecnica informatico", "tecnica informatica"],
                 "addetto alle vendite": ["addetta alle vendite"], "saldatore": ["saldatrice"],
                 "infermiere": ["infermiera"], "professore di storia": ["professoressa di storia"],
                 "dottore commercialista": ["dottoressa commercialista"], "farmacista": [], "badante": [], "": []}
        for his, hers in forms.items():
            self.assertEqual(_said_of_a_woman(his), hers, his)

    def test_the_word_that_is_the_job_comes_first(self):
        market = {"2423.6": {"it": ["selezionatore"]}, "2411.1": {"it": ["contabile"]}}
        e = Esco.load(["en", "it"], packed(), market=None)
        e.market = market                                   # Italian opens with the job, English closes with it
        self.assertEqual([m.occupation for m in e.classify("Selezionatrice contabile")], [e.find("2423.6"), e.find("2411.1")])
        self.assertEqual([m.occupation for m in e.classify("Nurse programmer")], [e.find("2512.4"), e.find("2221.1")])

    def test_a_guess_is_the_occupation_with_the_name_most_like_the_title(self):
        e = esco(["en"])
        for title, code in (("Tax wizard", "2411.2"), ("Chartered wizard", "2411.1"), ("Employee wizard", "2423.3.1")):
            guesses = e.guess(title)
            self.assertEqual(guesses[0].occupation, e.find(code), title)
            self.assertEqual(guesses[0].standing, 1.0)
            self.assertTrue(all(0 < g.standing <= 1.0 for g in guesses))

    def test_an_occupations_own_name_counts_more_than_anothers_further_name(self):
        e = Esco.load(["en"], packed(), market=None)
        nurse, officer = e.find("2221.1"), e.find("2423.3")
        e.names["en"]["titles"][officer][1].append("nurse responsible for general care")    # a further name of another
        found = e.classify("Nurse responsible for general care")
        self.assertEqual([(m.occupation, m.standing) for m in found], [(nurse, 1.0), (officer, 0.5)])
        first, second = suggest(e, {"identity": {"headline": "Nurse responsible for general care"}})[:2]
        self.assertEqual((first.occupation, second.occupation), (nurse, officer))
        self.assertGreater(first.score, second.score)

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

    def test_titles_italians_write_name_their_job(self):
        e = Esco.load(["en", "it"])
        for title, isco in {"Sviluppatore software": "2512", "Magazziniere": "9333", "OSS": "5321",
                            "Commercialista": "2411", "Impiegata amministrativa": "4110", "Infermiera": "2221",
                            "Meccanico": "7231", "Responsabile qualità": "1321", "Saldatrice": "7212"}.items():
            found = suggest(e, {"identity": {"headline": title}})
            self.assertEqual(e.occupations[found[0].occupation].isco, isco, title)

    def test_postings_a_search_must_and_must_not_take_for_the_job(self):
        # Titles from the feed of 22 December 2026, each found by one of ESCO's further names or by its tree.
        e = Esco.load(["en", "de", "es", "fr", "it"])
        right = {"5120.1": ["Koch (m/w/d)", "Chef(fe) de partie - Saison 2027", "Commis de cuisine H/F", "Cocinero/a"],
                 "5131.2": ["Chef(fe) de Rang", "Serveur H/F", "Waiter / Waitress"],
                 "1221.3.2": ["Trade Marketing Manager", "Social Media Manager", "Head of Marketing"],
                 "2411.1": ["Senior Accountant", "Assistant(e) comptable", "Financial Controller"],
                 "2221.2": ["Infirmier(ère) H/F", "Gesundheits- und Krankenpfleger (m/w/d)"],
                 "7233.7": ["Technicien(ne) de maintenance H/F", "Servicetechniker:in", "Maintenance Technician"],
                 "9333.8": ["Mozo/a de almacén", "Magasinier H/F"]}
        wrong = {"5120.1": ["Chef de projet IT", "Chef(fe) d'équipe", "Réceptionniste tournant", "Project Controls Apprentice"],
                 "5131.2": ["Data Steward", "Mozo de almacén", "Maître Chocolatier"],
                 "1221.3.2": ["Area Sales Manager", "Sales Executive", "Senior Bid Manager"],
                 "2411.1": ["Night Auditor", "QA Auditor", "Quantity Surveyor"],
                 "7212.3": ["Elevator Maintenance Technician"], "2611.1": ["Senior Developer Advocate"],
                 "2221.2": ["BDR Team Manager", "Automation Service Manager", "Management Berater - Operations"],
                 "2511.3": ["Embedded Software Engineer", "Enterprise Architect", "UX Designer"]}
        for expected, cases in ((True, right), (False, wrong)):
            for code, titles in cases.items():
                track = track_for(e, [e.find(code)], ["de", "es", "fr", "it"])
                for title in titles:
                    self.assertEqual(names_the_job(title, [track]), expected, (e.name(e.find(code)), title))

    def test_a_word_that_says_little_and_a_licence(self):
        # Titles from the feed of 24 December 2026.
        langs = ["de", "es", "fr", "it", "nl", "ro"]
        e = Esco.load(["en", *langs])
        right = {"2161.1": ["Architekt (m/w/d)", "Senior Architekt für Wohnungsbau", "Architetto/a - Milano", "Project Architect"],
                 "2310.1.41": ["Research Associate", "Lab Technician / Research Associate", "Postdoctoral Researcher"],
                 "5321.1": ["Pflegehelfer (m/w/d)", "Aide-soignant H/F", "Healthcare Assistant"],
                 "2221.2": ["Infirmier (IDE) H/F"], "8322.2": ["Van Driver", "Driver"],
                 "7231.10": ["Mécanicien Poids Lourds H/F", "Mechaniker (m/w/d)"],
                 "5414.1": ["Security Officer", "Mobiel surveillant", "Agent de securitate (Bucuresti)"],
                 "2141.4.2": ["Ingénieur Méthodes (H/F)", "Industrial Engineer"]}
        wrong = {"2161.1": ["Solution Architect", "Azure Cloud Architect", "Enterprise Architekt"],
                 "2310.1.41": ["Clinical Research Associate II"],
                 "5321.1": ["Infirmier (IDE) H/F", "Gesundheits- und Krankenpfleger (m/w/d)"],    # the nurse's, with a licence
                 "2221.2": ["Pflegehelfer (m/w/d)"], "8322.2": ["Device Driver Developer"],
                 "5414.1": ["Data Protection Officer", "Information Security Officer", "Surveillant de piscine (H/F/X)"],
                 "1211.1": ["Ingénieur chargé d'affaires CFO-CFA", "Konsulter till CFO Services"],
                 "2522.1": ["HR Admin & Benefits Specialist"]}
        for expected, cases in ((True, right), (False, wrong)):
            for code, titles in cases.items():
                track = track_for(e, [e.find(code)], ["en", *langs])
                for title in titles:
                    self.assertEqual(names_the_job(title, [track]), expected, (e.name(e.find(code)), title))

    def test_a_job_near_is_one_that_shares_the_work(self):
        e = Esco.load(["en"])
        cook, chef, bid, marketing = (e.find(code) for code in ("5120.1", "3434.1", "1221.7", "1221.3.2"))
        self.assertGreater(e.alike(cook)[chef], 0.5)               # filed far apart, nearly the same work
        self.assertLess(e.alike(marketing)[bid], 0.1)              # filed together, another job
        self.assertAlmostEqual(e.alike(cook)[cook], 1.0)
        self.assertAlmostEqual(e.alike(cook)[chef], e.alike(chef)[cook])

    def test_a_title_says_how_near_its_job_is(self):
        e = Esco.load(["en", "fr"])
        analyst, accountant = (Nearness(e, [e.find(code)]) for code in ("2511.3", "2411.1"))
        self.assertGreater(analyst.of("Senior Data Engineer"), analyst.of("Software Engineer"))
        self.assertEqual(e.name(analyst.another("Senior Software Engineer (Python)")), "software developer")
        self.assertEqual(e.name(analyst.another("Développeur Java H/F")), "software developer")
        self.assertIsNone(analyst.another("Data Analyst"))
        self.assertIsNone(accountant.another("Financial Analyst"))                 # another job, with work in common
        for vague in ("Principal Engineer", "Engineering Manager - Python", "Cloud Field Engineer", "Growth Wizard"):
            self.assertIsNone(analyst.another(vague), vague)                       # not a headteacher, nor a soldier
        both = Nearness(e, [e.find("2511.3"), e.find("2512.4")])
        self.assertIsNone(both.another("Senior Software Engineer (Python)"))

    def test_what_the_feed_says_of_a_title_is_what_reading_it_says(self):
        e = Esco.load(["en", "fr"])
        titles = ("Senior Data Engineer", "Senior Software Engineer (Python)", "Développeur Java H/F", "Financial Analyst",
                  "Principal Engineer", "Engineering Manager - Python", "Growth Wizard", "Nurse", "Waiter/Waitress")
        said = {t: e.names_in(t) for t in titles}
        self.assertEqual(said["Growth Wizard"], "")
        self.assertTrue(any(s.startswith("?") for s in said.values()) and any(s[:1].isdigit() for s in said.values()), said)
        for code in ("2511.3", "2411.1"):
            read, told = (Nearness(e, [e.find(code)]) for _ in range(2))
            self.assertEqual([(told.of(t, said[t]), told.another(t, said[t])) for t in titles],
                             [(read.of(t), read.another(t)) for t in titles])
        # A code of a later release of ESCO, which these files do not have.
        self.assertEqual(Nearness(e, [e.find("2511.3")]).of("Data Whisperer", "9999.9"), 0.0)

    def test_titles_esco_does_not_know_or_takes_for_another_job(self):
        e = Esco.load(["en", "fr", "sv"])
        for title, isco in {"Solutions Architect": "2511", "Software Development Engineer III": "2512",
                            "Développeur Java confirmé H/F": "2512", "Développeur commercial": "2431",
                            "Senior Application Security Engineer": "2529", "QA Automation Engineer": "2519",
                            "Lab Technician": "3141", "Mekanikkonstruktör": "2144", "MLOps Engineer": "2512"}.items():
            self.assertEqual(e.occupations[e.classify(title)[0].occupation].isco, isco, title)

    def test_the_titles_the_feed_writes_most_and_the_jobs_filed_beside_them(self):
        # Titles from the feed of 27 December 2026.
        langs = ["de", "es", "fr", "it", "nl", "sv"]
        e = Esco.load(["en", *langs])
        right = {"5223.4": ["Employé Commercial H/F", "Sales Advisor - ECI Marbella"], "9412.1": ["Mitarbeiter Küche (m/w/d)"],
                 "1420.2": ["Manager de rayon Poissonnerie (H/F)", "Responsable Fruits et Légumes H/F"],
                 "2514.2.1": ["Senior Embedded Software Engineer", "Firmware Engineer (m/f/d)"], "2421.6": ["BIM-Manager (m/w/d)"],
                 "2411.1.9": ["AML Analyst", "KYC Officer"], "7127.1": ["Frigorista", "HVAC Technician"],
                 "7422.5": ["Installationstechniker Sicherheitstechnik (m/w/d)"], "4214.1": ["Collection Specialist with Spanish"],
                 "8311.1": ["Triebfahrzeugführer (m/w/d)"], "7232.5": ["Aircraft Mechanic", "Fluggerätmechaniker (m/w/d)"],
                 "2423.7": ["Compensation & Benefits Specialist"], "3251.1": ["Dental Nurse"]}
        wrong = {"2221.2": ["Dental Nurse"], "7231.10": ["Aircraft Mechanic"], "2431.14": ["Transfer Pricing Specialist"],
                 "2411.1": ["AML Analyst", "KYC Officer"], "1420.4": ["Area Sales Manager"],                  # families of ESCO's
                 "2269.8": ["Occupational Therapist", "Ergotherapeut (m/w/d)"], "1219.6": ["Security Manager"]}  # its leftovers
        for expected, cases in ((True, right), (False, wrong)):
            for code, titles in cases.items():
                track = track_for(e, [e.find(code)], ["en", *langs])
                for title in titles:
                    self.assertEqual(names_the_job(title, [track]), expected, (e.name(e.find(code)), title))

    def test_a_trade_is_the_job_an_italian_means(self):
        e = Esco.load(["en", "it"])
        for title, code in {"Gelatiere": "7512.5", "Governante d'albergo": "5151.2", "Macchinista treni": "8311.1",
                            "Tubista": "7126.8", "Recupero crediti": "4214.1", "Programmatore PLC": "3119.2",
                            "Operatore ecologico": "9611.1", "Tecnico fibra ottica": "7422.8", "Attrezzista stampi": "7222.5",
                            "Export area manager": "1221.3.2.1", "Insegnante di italiano per stranieri": "2353.1"}.items():
            found = suggest(e, {"identity": {"headline": title}})
            self.assertEqual(e.occupations[found[0].occupation].code, code, title)

    def test_who_never_named_a_shoe_is_no_footwear_technician(self):
        e = Esco.load(["en", "it"])
        role = {"title": "Tirocinante in laboratorio", "company": "Istituto", "bullets": []}
        lab = {"items": ["PCR", "colture cellulari", "western blot", "controllo di qualità"]}
        names = [e.name(s.occupation) for s in suggest(e, {"experience": [role], "skill_groups": {"lab": lab}})]
        self.assertTrue(names)
        self.assertFalse([n for n in names if "footwear" in n or "leather" in n or "textile" in n], names)
        shoes = {"title": "Tecnico qualità calzature", "company": "Calzaturificio", "bullets": []}
        self.assertIn("footwear", e.name(suggest(e, {"experience": [shoes]})[0].occupation))

    def test_a_title_of_two_jobs_is_read_as_the_two(self):
        e = Esco.load(["en", "it"])
        for title, first, second in (("Massaggiatrice e operatrice spa", "masseur", "spa attendant"),
                                     ("Addetto alle vendite e cassiere", "sales assistant", "cashier"),
                                     ("Segretaria e contabile", "secretary", "accountant")):
            names = [e.name(s.occupation) for s in suggest(e, {"identity": {"headline": title}})]
            self.assertLessEqual({first, second}, set(names[:3]), f"{title}: {names[:4]}")
        for title, one in (("Food and beverage manager", "restaurant manager"),
                           ("Direttore amministrativo e finanziario", "financial manager")):
            self.assertEqual(e.name(suggest(e, {"identity": {"headline": title}})[0].occupation), one, "one job, two words")

    def test_an_ordinary_word_is_no_skill(self):
        # ESCO lists "data" and "scale" among the further names of skills. Any posting has them.
        e = Esco.load(["en"])
        for code, skill, words in (("2511.3", "business intelligence", {"data"}), ("2142.1", "autocad", {"scale", "design"})):
            track = track_for(e, [e.find(code)], ["en"])
            listed = {*track["must_have_any"], *track["nice_to_have"], *track["domain"]}
            self.assertFalse(listed & words, code)
            self.assertGreater(len(listed), 50, (code, skill))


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
        for path in bench.SETS.values():      # every set: labels are ISCO unit groups, no title in two
            labelled = json_module.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(all(len(code) == 4 for c in labelled["titles"] + labelled["profiles"] for code in c["isco"]))
        titles = [t["title"].lower() for path in bench.SETS.values()
                  for t in json_module.loads(path.read_text(encoding="utf-8"))["titles"]]
        self.assertEqual(sorted(titles), sorted(set(titles)))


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
