import json
import random
import unittest
from unittest import mock
from pathlib import Path

from jsa.models import Job, canonical
from jsa.score import (
    Sift, _alternation, _matches, check_gates, detect_language, detect_seniority, domain_rule, explain, job_title,
    level_years, names_the_job, required_years, score_all, score_job, skills_rule, title_parts, title_rule,
)

ROOT = Path(__file__).resolve().parent.parent
PROFILE = json.loads((ROOT / "profile.example" / "profile.json").read_text())
TRACKS = json.loads((ROOT / "profile.example" / "tracks.json").read_text())["tracks"]


def track(track_id):
    return next(t for t in TRACKS if t["id"] == track_id)


def job(**kw):
    base = dict(source="test", company="Acme", title="HR Advisor",
                url="https://example.com", location="Amsterdam, Netherlands")
    base.update(kw)
    return Job(**base)


class TestDomainAlone(unittest.TestCase):
    """The words of an industry, with neither the title nor one skill of the job."""

    POSTING = dict(title="Support Agent", description="You help the students of our school of accounting and taxation.")

    def points(self, **more):
        made = {"id": "t", "label": "T", "titles": {"strong": ["accountant"], "good": [], "weak": [], "avoid": []},
                "must_have_any": ["ifrs"], "nice_to_have": [], "domain": ["accounting", "taxation"], "domain_target": 2, "anti": [], **more}
        return score_job(job(**self.POSTING), PROFILE, made).breakdown["domain"]["points"]

    def test_they_say_nothing_of_the_job_in_a_track_made_from_an_occupation(self):
        self.assertEqual(self.points(esco={"occupations": ["2411.1"]}), 0)
        self.assertGreater(self.points(esco={"occupations": ["2411.1"]}, must_have_any=["students"]), 0)

    def test_in_a_track_written_by_hand_they_are_what_the_person_asked_for(self):
        self.assertGreater(self.points(), 0)


class TestDetectors(unittest.TestCase):
    def test_language_detection(self):
        self.assertEqual(detect_language("We are looking for a candidate with experience in the team"), "en")
        self.assertEqual(detect_language("Siamo alla ricerca di un candidato con esperienza nel nostro team e nella nostra azienda"), "it")
        self.assertEqual(detect_language("Poszukujemy kandydata do pracy w naszej firmie oraz na stanowisko"), "pl")
        # The other languages Europe's employers write in: taken for English, a German advert would pass for one
        # that anybody who reads English can answer.
        for lang, text in {
            "de": "Wir suchen eine Fachkraft für das Lager und bieten dir ein Team, das sich auf dich freut",
            "nl": "Wij zoeken een collega voor het magazijn. Je werkt met ons team en krijgt een vast contract",
            "fr": "Nous cherchons une personne pour le poste de comptable, avec le sens du service et de la rigueur",
            "es": "Buscamos una persona para el puesto de contable, con experiencia y ganas de crecer en la empresa",
            "pt": "Procuramos uma pessoa para a nossa equipa, com experiencia em vendas e gosto pelo contacto",
            "sv": "Vi söker en medarbetare som har erfarenhet av lager och som trivs med att arbeta i ett team",
            "da": "Vi søger en medarbejder, der har erfaring med lager og er god til at arbejde i et team af kolleger",
            "cs": "Hledáme kolegu na pozici skladníka. Práce je na směny a nabízíme zázemí stabilní firmy pro vás",
            "ro": "Căutăm un coleg pentru echipa din București, cu experiență în vânzări și dorință de a învăța",
            "hu": "Raktárost keresünk a budapesti csapatba. Fontos, hogy legyen tapasztalat és egy jó hozzáállás",
            "fi": "Etsimme varastotyöntekijää. Sinulla on kokemusta ja olet valmis oppimaan uutta, työ on vuorotyötä",
        }.items():
            self.assertEqual(detect_language(text), lang)

    def test_seniority_detection(self):
        self.assertEqual(detect_seniority("Senior HR Advisor"), "senior")
        self.assertEqual(detect_seniority("Head of People"), "head")
        self.assertEqual(detect_seniority("HR Intern"), "intern")
        self.assertEqual(detect_seniority("HR Specialist"), "mid")

    def test_training_is_read_in_the_language_of_the_place(self):
        for title in ("Stage - Assistant Manager", "Ausbildung zum Koch (m/w/d)", "Praktikant*in Marketing", "Lehre Metalltechnik",
                      "Alternance - Achats IT", "Apprenti·e cuisinier·ère", "Tirocinio in contabilità", "BECARIO/A Finanzas",
                      "Estágio Team Manager", "Duales Studium BWL", "Adatelemző gyakornok", "Staż w dziale IT", "Master Thesis: heat pumps",
                      "Harjoittelija, vesihuolto", "Project Controls Apprentice (Level 3)", "Werkstudentin Controlling"):
            self.assertEqual(detect_seniority(title), "intern", title)
        for title in ("Internship Coordinator", "Apprentice Programme Manager", "Stage Manager", "Leiter Ausbildung",
                      "Elevator Technician", "Internal Auditor", "Professor für Forschung und Lehre", "Student Advisor"):
            self.assertNotEqual(detect_seniority(title), "intern", title)
        self.assertEqual(detect_seniority("Store Manager Trainee"), "junior")

    def test_training_and_first_jobs_as_the_feed_writes_them(self):
        # Titles from the feed of 27 December 2026.
        for title in ("Berufsausbildung Kfz-Mechatroniker (m/w/d) Schwerpunkt Pkw-Technik", "Tischlerlehrling (d/w/m)*",
                      "AIRzubi als Zerspanungsmechaniker (m/w/d) zum 16.08.2027", "Pflichtpraktikum Purchasing Quality",
                      "Doppellehre Maschinenbautechniker & Elektrotechniker (m/w/d)", "Detailhandelslehre EBA/EFZ (m/w/d)",
                      "KESÄTYÖ - Kuntotutkijaharjoittelija", "Sommarjobb - Lagermedarbetare till JYSK", "Logistikklærling i ASKO NORD",
                      "Industrial Placement Software Engineer", "Filton Plant Production Support Placement (12.5 months)",
                      "Summer Jobs at the Department of Electronics", "V.I.E Electrical Design Engineer (all gender)",
                      "Marketing Associate - VIE Contract", "PFE - Ingénieur méthodes TP", "Jobstudent(e) Verkoop",
                      "Reconversion Développeur(se) - Java - Bordeaux", "Employé Commercial H/F - Contrat de professionnalisation"):
            self.assertEqual(detect_seniority(title), "intern", title)
        for title in ("Auxiliaire de vie sociale H/F", "Finance Officer (Maternity Leave Replacement)", "Placement Officer",
                      "Praxisanleitung (m/w/d) für unsere Ausbildungsstation", "Professor für Betriebswirtschaftslehre",
                      "Chargé de mission - Contrat de projet", "Sommarvikarier Ronneby", "Gestionnaire Assurance Vie"):
            self.assertNotEqual(detect_seniority(title), "intern", title)
        for title in ("Nachwuchsführungskraft (m/w/d)", "Data Engineer – Jeune diplômé·e (H/F)", "Neolaureati Area IT"):
            self.assertEqual(detect_seniority(title), "junior", title)

    def test_the_years_a_title_stands_for(self):
        for title, years in {"Senior Supply Chain Specialist": 5, "Développeur Java Senior": 5, "Starszy Doradca Klienta (k/m)": 5,
                             "Retail & ECommerce | Senior Software Engineer": 5, "Sr. Technical Recruiter (London)": 5,
                             "Senior Account Executive, Mid-Market": 5, "Head of Internal Controls": 8, "Chief Financial Officer": 8,
                             "(Senior) Software Engineer": 0, "Cost Manager / Senior Cost Manager (MEP)": 0,
                             "Data Scientist - Junior/Mid/Senior": 0, "Alternatives Analyst - Assistant Vice President": 0,
                             "Project Manager": 0, "Seniorenbetreuer (m/w/d)": 0}.items():
            self.assertEqual(level_years(title), years, title)

    def test_a_stage_in_the_body_is_not_an_internship(self):
        self.assertEqual(detect_seniority("QA Engineer", "You'll be involved at every stage of the product lifecycle."), "mid")
        self.assertEqual(detect_seniority("Robotics Engineer", "An early-stage startup. You will mentor our interns."), "mid")
        self.assertEqual(detect_seniority("Marketing", "This internship starts in May."), "intern")

    def test_required_years(self):
        self.assertEqual(required_years("You have 5+ years of experience and 2 years in HR"), 5)
        self.assertEqual(required_years("no numbers here"), 0)
        self.assertEqual(required_years("founded 1999 years ago"), 0)


class TestGates(unittest.TestCase):
    def test_language_gate_rejects_when_below_level(self):
        posting = job(description="Fluent Dutch is required for this role.")
        gates = check_gates(posting, PROFILE)
        self.assertTrue(any(g.name == "language" for g in gates))

    def test_language_gate_passes_when_only_nice_to_have(self):
        posting = job(description="Dutch is a plus. English is our working language.")
        self.assertEqual([g.name for g in check_gates(posting, PROFILE)], [])

    def test_seniority_gate_rejects_head_of_roles(self):
        posting = job(title="Head of People Operations")
        self.assertTrue(any(g.name == "seniority" for g in check_gates(posting, PROFILE)))

    def test_country_outside_targets_is_gated(self):
        posting = job(location="Tokyo, Japan", country="JP")
        self.assertTrue(any(g.name == "location" for g in check_gates(posting, PROFILE)))


class TestTermsGate(unittest.TestCase):
    """Employment terms, not vocabulary. These are real posting phrasings."""

    def test_volunteering_days_as_a_benefit_are_not_a_red_flag(self):
        posting = job(
            title="HR Operations Specialist",
            description=("Employee relations and HR policy. Benefits include 25 days holiday "
                         "and up to 40 hours each year to use toward volunteer projects."),
        )
        self.assertEqual([g.name for g in check_gates(posting, PROFILE)], [])

    def test_a_genuinely_unpaid_role_is_still_rejected(self):
        for phrasing in ("This is an unpaid internship.",
                         "A volunteer position with our foundation.",
                         "The role is commission only, there is no basic salary.",
                         "The work is done on a voluntary basis."):
            with self.subTest(phrasing=phrasing):
                posting = job(title="HR Assistant", description=phrasing)
                self.assertTrue(any(g.name in ("terms", "keyword")
                                    for g in check_gates(posting, PROFILE)), phrasing)

    def test_paid_time_off_for_charity_work_is_fine(self):
        posting = job(title="HR Advisor",
                      description="We give every employee two paid days for volunteering.")
        self.assertEqual([g.name for g in check_gates(posting, PROFILE)], [])


class TestScoring(unittest.TestCase):
    def test_strong_match_passes(self):
        posting = job(
            title="HR Operations Specialist",
            description=("You will handle employee relations, HR policy and case management "
                         "across our EMEA entities. Experience with payroll, leave, onboarding "
                         "and HRIS required. GDPR awareness. Stakeholder management. 2 years experience."),
        )
        score = score_job(posting, PROFILE, track("hr_advisory"))
        self.assertEqual(score.verdict, "pass")
        self.assertGreaterEqual(score.score, 70)

    def test_irrelevant_role_is_rejected(self):
        posting = job(
            title="Warehouse Driver",
            description="Deliver packages on a fixed route. Forklift licence required.",
        )
        score = score_job(posting, PROFILE, track("hr_advisory"))
        self.assertEqual(score.verdict, "reject")

    def test_gate_failure_overrides_a_high_score(self):
        posting = job(
            title="HR Operations Specialist",
            description=("Employee relations, HR policy, case management, payroll, leave, "
                         "onboarding, HRIS, GDPR. Fluent Dutch is required."),
        )
        score = score_job(posting, PROFILE, track("hr_advisory"))
        self.assertEqual(score.verdict, "reject")
        self.assertTrue(score.breakdown["gates"])

    def test_best_track_wins_for_an_analytics_role(self):
        posting = job(
            title="People Analytics Analyst",
            description=("Build dashboards in SQL and Python. Attrition and retention analysis, "
                         "engagement survey reporting, pay equity. Work with the HR team."),
        )
        best = score_all(posting, PROFILE, TRACKS)[0]
        self.assertEqual(best.track, "people_analytics")

    def test_scoring_is_deterministic(self):
        posting = job(title="HR Advisor", description="Employee relations and HR policy work.")
        first = score_job(posting, PROFILE, track("hr_advisory"))
        second = score_job(posting, PROFILE, track("hr_advisory"))
        self.assertEqual(first.score, second.score)
        self.assertEqual(first.breakdown["title"], second.breakdown["title"])

    def test_breakdown_explains_every_dimension(self):
        posting = job(title="HR Advisor", description="Employee relations and HR policy.")
        score = score_job(posting, PROFILE, track("hr_advisory"))
        for dimension in ("title", "skills", "domain", "location", "seniority"):
            self.assertIn(dimension, score.breakdown)
            self.assertIn("points", score.breakdown[dimension])

    def test_remote_role_with_unknown_country_is_not_gated(self):
        posting = job(title="HR Advisor", location="Remote", country="", remote="remote",
                      description="Fully remote employee relations role.")
        self.assertEqual([g.name for g in check_gates(posting, PROFILE)], [])

    def test_remote_does_not_rescue_a_role_in_an_excluded_country(self):
        posting = job(title="HR Advisor", location="Remote, United States", country="US",
                      remote="remote", description="We are a remote-first company.")
        self.assertTrue(any(g.name == "location" for g in check_gates(posting, PROFILE)))

    def test_a_remote_role_placed_outside_europe_is_gated(self):
        posting = job(title="HR Generalist", location="Home Based - Americas", country="", remote="remote",
                      description="Remote HR generalist role.")
        gates = check_gates(posting, PROFILE)
        self.assertIn("hires in Americas", " ".join(g.reason for g in gates))
        open_to_europe = job(title="HR Generalist", location="Home Based - Americas; Home based - EMEA",
                             country="", remote="remote", description="Remote HR generalist role.")
        self.assertEqual([g.name for g in check_gates(open_to_europe, PROFILE)], [])
        in_the_title = job(title="HR Operations Specialist, APAC (Full-time)", location="Hybrid", country="",
                           description="HR operations for the region.")
        self.assertIn("hires in APAC", " ".join(g.reason for g in check_gates(in_the_title, PROFILE)))

    def test_a_language_from_outside_europe_in_the_title(self):
        posting = job(title="HR Operations Specialist, Japanese Speaking", location="Remote", country="",
                      remote="remote", description="Support employees across the region.")
        self.assertIn("requires Japanese", " ".join(g.reason for g in check_gates(posting, PROFILE)))

    def test_a_title_that_names_another_job_is_not_kept_for_review(self):
        # An engineering role at an HR-tech company: HR vocabulary in the body,
        # an "avoid" word in the title. It used to reach review on skills alone.
        posting = job(title="Senior Platform Engineer", location="Amsterdam, Netherlands", country="NL",
                      description=("Build the HRIS platform our people team relies on: payroll, onboarding, "
                                   "leave and employee relations workflows, GDPR, Workday integrations."))
        named = [s for s in score_all(posting, PROFILE, TRACKS) if s.breakdown["title"]["avoid"]]
        self.assertTrue(named)                  # "engineer" is on the demo tracks' avoid lists
        for score in named:
            self.assertEqual(score.verdict, "reject", score.track)
            self.assertIn("rejected on this track", explain(score))


class TestFloor(unittest.TestCase):
    """With a floor, what cannot reach it gets no score; whatever can scores to the point as it does without."""

    POSTINGS = [
        job(title="HR Advisor", description="Employee relations, labour law and HR policy. 3 years of experience in HR."),
        job(title="Payroll Specialist", description="Payroll, HRIS, reporting on absence and employee relations."),
        job(title="Software Engineer", description="Python and Kubernetes. You know your employment law."),
        job(title="Forklift Driver", description=""),
        job(title="Something Else", description="As an HR advisor you handle employee relations, HR policy and HRIS."),
    ]

    @mock.patch("jsa.models.now", return_value="2026-12-23T12:00:00+00:00")     # two runs can fall in two seconds
    def test_the_same_scores_above_it_and_none_below(self, _now):
        kept = 0
        for posting in self.POSTINGS:
            full = score_all(posting, PROFILE, TRACKS)
            for floor in (1, 45, 70, 101):
                quick = score_all(posting, PROFILE, TRACKS, floor=floor)
                self.assertEqual(quick, score_all(posting, PROFILE, TRACKS, floor=floor, sift=Sift(TRACKS)))
                if quick:
                    kept += 1
                    self.assertEqual([(s.track, s.score, s.verdict, s.breakdown) for s in quick],
                                     [(s.track, s.score, s.verdict, s.breakdown) for s in full])
                else:
                    self.assertTrue(all(s.verdict == "reject" or s.score < floor for s in full), (posting.title, floor))
        self.assertGreater(kept, 3)
        self.assertEqual(score_all(self.POSTINGS[3], PROFILE, TRACKS, floor=45), [])

    def test_what_is_out_of_reach_would_get_no_score_either(self):
        sift = Sift(TRACKS)
        said = [sift.out_of_reach(45, job_title(p.title), canonical(p.text())) for p in self.POSTINGS]
        self.assertEqual(said, [False, False, True, True, False])
        for posting, out in zip(self.POSTINGS, said, strict=True):
            if out:
                self.assertEqual(score_all(posting, PROFILE, TRACKS, floor=45), [])


class TestTheWordAlone(unittest.TestCase):
    """A word many jobs share counts only when a part of the title is that word and nothing else."""

    def test_the_parts_of_a_title(self):
        for title, parts in {"Senior Architekt (m/w/d) für Wohnungsbau": {"architekt"},
                             "Solution Architect": {"solution architect"},
                             "(Ober)Bauleiter – Hochbau": {"oberbauleiter", "hochbau"},
                             "Mechaniker / Mechatroniker (all genders)": {"mechaniker", "mechatroniker"},
                             "Teacher, full-time": {"teacher"}, "": set()}.items():
            self.assertEqual(title_parts(title), parts, title)

    def test_the_employers_name_is_no_part(self):
        self.assertEqual(title_parts("Business Development Executive - Gartner", "Gartner"), {"business development executive"})

    def test_only_by_itself(self):
        track = {"titles": {"strong": ["architekt", "projektarchitekt"], "alone": ["architekt"]}}
        for title, points in {"Architekt (m/w/d)": True, "Architekten (m/w/d) gesucht": False, "Cloud Architekt": False,
                              "Projektarchitekt (m/w/d)": True}.items():
            self.assertEqual(names_the_job(title, [track]), points, title)
        self.assertEqual(title_rule("consulente", "lavora con un architekt", track)[0], 0)      # nor from the text

    def test_the_postings_town_is_no_job(self):
        # "Tata" is a town in Hungary and a nanny in Italian; "Oss" a Dutch town and an Italian care worker.
        nanny, oss = ({"id": t, "label": t, "titles": {"strong": [t], "alone": [t]}} for t in ("tata", "oss"))
        for title, location, track, found in (("Személy- és vagyonőr (Tata)", "Tata, hu", nanny, []),
                                              ("Tata", "Milano, Italy", nanny, ["tata"]),
                                              ("Servicemedewerker ongediertebestrijding - Oss", "Oss, nl", oss, []),
                                              ("OSS (m/f)", "Oss, nl | Verona, it", oss, []),
                                              ("OSS (m/f)", "Verona, it", oss, ["oss"])):
            scored = score_all(job(title=title, location=location), PROFILE, [track])[0]
            self.assertEqual(scored.breakdown["title"]["strong"], found, (title, location))


class TestKeywordShortcut(unittest.TestCase):
    """`_matches` looks only for the terms whose words are all there; it must find what the alternation finds."""

    POOL = ["hr", "hrs", "policy", "policies", "data", "dashboard", "dashboards", "analyst", "people", "class",
            "classes", "box", "boxes", "sap", "c", "net", "node", "js", "ux", "a", "employee", "relations", "law",
            "c++", "c#", "node.js", ".net", "e-commerce", "s", "es", "_x", "x_", "search", "searches",
            "approach", "approaches", "searchess"]
    SEPARATORS = [" ", " ", " ", "-", ".", "/", "+", ", ", "#"]

    def test_the_same_hits_as_the_alternation(self):
        rng = random.Random(20261208)
        for _ in range(40):                 # each list compiles once; ten postings each
            terms = list(dict.fromkeys(" ".join(rng.choice(self.POOL) for _ in range(rng.randint(1, 3)))
                                       for _ in range(rng.randint(1, 8))))
            for _ in range(10):
                haystack = "".join(rng.choice(self.POOL) + rng.choice(self.SEPARATORS)
                                   for _ in range(rng.randint(0, 30)))
                hits = _alternation(terms, haystack)
                self.assertEqual(_matches(terms, haystack), [t for t in terms if t in hits], (terms, haystack))

    def test_the_sift_never_says_less_than_the_rules_give(self):
        rng = random.Random(20261223)

        def words(n):
            return " ".join(rng.choice(self.POOL) for _ in range(rng.randint(1, n)))

        for _ in range(60):
            track = {"titles": {how: [words(3) for _ in range(rng.randint(0, 3))] for how in ("strong", "good", "weak", "others")},
                     **{key: [words(2) for _ in range(rng.randint(0, 8))] for key in ("must_have_any", "nice_to_have", "domain")},
                     "must_have_target": rng.randint(1, 4)}
            sift = Sift([track])
            for _ in range(10):
                title = canonical(words(4))
                text = f"{title} {canonical(words(25))}"
                given = title_rule(title, text, track)[0] + skills_rule(text, track)[0] + domain_rule(text, track)[0]
                self.assertGreaterEqual(sift.most(0, title, text), given, (track, title, text))
                if names_the_job(title, [track]):
                    self.assertTrue(sift.may_name(title), (track, title))

    def test_the_longest_term_wins_whether_or_not_it_has_a_plural(self):
        for terms in (["mecanicien", "mecanicien poids lourds"], ["mecanicien poids lourds", "mecanicien"]):
            self.assertEqual(_matches(terms, "mecanicien poids lourds"), ["mecanicien poids lourds"])
            self.assertEqual(_alternation(terms, "mecanicien poids lourds"), {"mecanicien poids lourds"})

    def test_plurals_and_boundaries(self):
        self.assertEqual(_matches(["hr policy", "dashboard", "hr"], "hr policies and dashboards for hrs"),
                         ["hr policy", "dashboard"])
        self.assertEqual(_matches(["data"], "a database"), [])
        self.assertEqual(_matches(["c++", "node.js"], canonical("C++ and Node.js")), ["c++", "node.js"])


if __name__ == "__main__":
    unittest.main()
