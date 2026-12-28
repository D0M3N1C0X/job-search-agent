"""Each scoring rule on its own, against a small track written here, so a failure names the rule."""

import unittest

from jsa.models import Job
from jsa.score import (PASS_AT, REVIEW_AT, WEIGHTS, Reading, domain_rule, job_title, location_rule, names_the_job, penalty_rule,
                       seniority_rule, skills_rule, title_rule, verdict_for)

TRACK = {
    "id": "t",
    "titles": {"strong": ["hr advisor"], "good": ["people partner"], "weak": ["hr"], "avoid": ["payroll"]},
    "must_have_any": ["employee relations", "labour law", "onboarding"], "must_have_target": 3,
    "nice_to_have": ["workday"], "nice_to_have_target": 1,
    "domain": ["saas"], "domain_target": 1,
    "anti": ["sales quota"],
}
PREFS = {"locations_preferred": ["Kraków"], "countries_allowed": ["PL", "NL"], "remote_ok": True}


def job(**kw):
    base = dict(source="test", company="Acme", title="HR Advisor", url="https://example.com",
                location="Amsterdam, Netherlands", country="NL")
    base.update(kw)
    return Job(**base)


def said(title, description=""):
    """A posting as the rules read it."""
    return Reading(job(title=title, description=description))


class TitleRule(unittest.TestCase):
    def test_strong_good_weak_and_body(self):
        self.assertEqual(title_rule("hr advisor", "", TRACK)[0], WEIGHTS["title"])
        self.assertAlmostEqual(title_rule("people partner", "", TRACK)[0], WEIGHTS["title"] * 0.7)
        self.assertAlmostEqual(title_rule("hr generalist", "", TRACK)[0], WEIGHTS["title"] * 0.4)
        self.assertAlmostEqual(title_rule("talent lead", "you will act as hr advisor", TRACK)[0],
                               WEIGHTS["title"] * 0.2)
        self.assertEqual(title_rule("talent lead", "", TRACK)[0], 0.0)

    def test_a_title_naming_another_job_scores_nothing_unless_strong(self):
        points, detail = title_rule("payroll and hr", "", TRACK)
        self.assertEqual(points, 0.0)
        self.assertEqual(detail["avoid"], ["payroll"])
        self.assertEqual(title_rule("hr advisor payroll", "", TRACK)[0], WEIGHTS["title"])


    def test_a_piece_of_another_jobs_longer_name_is_not_the_job(self):
        track = {"id": "cook", "titles": {"strong": ["cook", "chef de partie"], "good": ["chef"],
                                          "others": ["chef de", "chef de projet", "data steward"]}}
        self.assertEqual(title_rule("chef de projet it", "", track)[0], 0.0)
        self.assertEqual(title_rule("chef de produit", "", track)[0], 0.0)
        self.assertEqual(title_rule("chef de partie patisserie", "", track)[0], WEIGHTS["title"])     # its own longer name
        self.assertAlmostEqual(title_rule("chef restaurant", "", track)[0], WEIGHTS["title"] * 0.7)
        self.assertAlmostEqual(title_rule("chef chef de projet", "", track)[0], WEIGHTS["title"] * 0.7)    # both are there
        self.assertTrue(names_the_job("Chef(fe) de partie", [track]))
        self.assertFalse(names_the_job("Chef·fe de projet", [track]))

    def test_a_title_written_for_both_genders(self):
        for written, read in {"Chargé(e) de recrutement H/F": "charge de recrutement", "Infirmier·ère": "infirmier",
                              "Techniker:in Service": "techniker service", "Lehrer/-in": "lehrer",
                              "Impiegato/a amministrativo/a": "impiegato amministrativo", "Cuisinier-ère": "cuisinier",
                              "Programador PL/1": "programador pl/1", "UI/UX Designer": "ui/ux designer",
                              "Node.js Developer": "node js developer", "SAP R/3 Consultant": "sap r/3 consultant"}.items():
            self.assertTrue(job_title(written).startswith(read), (written, job_title(written)))


class ContentRules(unittest.TestCase):
    def test_skills_weigh_must_have_seventy_nice_thirty(self):
        self.assertAlmostEqual(skills_rule("employee relations labour law onboarding workday", TRACK)[0],
                               WEIGHTS["skills"])
        self.assertAlmostEqual(skills_rule("workday", TRACK)[0], WEIGHTS["skills"] * 0.3)
        points, detail = skills_rule("onboarding", TRACK)
        self.assertAlmostEqual(points, WEIGHTS["skills"] * 0.7 / 3)
        self.assertEqual(detail["must_have"], ["onboarding"])

    def test_domain_counts_against_its_target(self):
        self.assertEqual(domain_rule("a saas company", TRACK)[0], WEIGHTS["domain"])
        self.assertEqual(domain_rule("a bank", TRACK)[0], 0.0)

    def test_penalties_weigh_more_in_the_title_and_stop_at_25(self):
        self.assertEqual(penalty_rule(said("hr advisor", "no quotas"), TRACK, {}), (0.0, None))
        points, detail = penalty_rule(said("hr advisor", "a sales quota applies"), TRACK, {})
        self.assertEqual((points, detail["points"]), (6.0, -6.0))
        points, detail = penalty_rule(said("sales quota hr", "sales quota"), TRACK, {})
        self.assertEqual(points, 18.0)
        self.assertEqual(detail["in_title"], ["sales quota"])
        many = {"soft_reject_keywords": ["a1", "b1", "c1", "d1", "e1"]}
        self.assertEqual(penalty_rule(said("x", "a1 b1 c1 d1 e1"), TRACK, many)[0], 25.0)


class LocationRule(unittest.TestCase):
    def test_remote_preferred_city_target_country_unknown_and_elsewhere(self):
        full = WEIGHTS["location"]
        self.assertEqual(location_rule(job(remote="remote"), PREFS)[1]["why"], "remote")
        self.assertEqual(location_rule(job(location="Kraków, Poland", country="PL"), PREFS)[0], full)
        self.assertAlmostEqual(location_rule(job(), PREFS)[0], full * 0.5)
        self.assertAlmostEqual(location_rule(job(), {**PREFS, "relocation": True})[0], full * 0.8)
        self.assertAlmostEqual(location_rule(job(remote="hybrid"), PREFS)[0], full * 0.6)
        self.assertAlmostEqual(location_rule(job(country="", location=""), PREFS)[0], full * 0.5)
        self.assertAlmostEqual(location_rule(job(country="US", location="Boston"), PREFS)[0], full * 0.2)


class SeniorityRule(unittest.TestCase):
    PROFILE = {"years_experience": 2, "preferences": {"seniority_target": ["junior", "mid"]}}

    def test_on_target_scores_in_full(self):
        points, detail, capped = seniority_rule(said("HR Specialist"), self.PROFILE)
        self.assertEqual((points, detail["detected"], capped), (WEIGHTS["seniority"], "mid", False))

    def test_years_beyond_the_profile_cost_points_and_cap_the_verdict(self):
        posting = said("HR Specialist", "You have 6+ years of experience in HR.")
        points, detail, capped = seniority_rule(posting, self.PROFILE)
        self.assertEqual(detail["years_required"], 6)
        self.assertEqual(points, WEIGHTS["seniority"] - 6.0)
        self.assertTrue(capped)

    def test_a_senior_title_is_read_not_prepared_by_who_has_just_started(self):
        senior = said("Senior HR Specialist")
        beginner = {"years_experience": 1, "preferences": {"seniority_target": ["intern", "junior"]}}
        self.assertTrue(seniority_rule(senior, beginner)[2])
        self.assertEqual(seniority_rule(senior, beginner)[1]["years_required"], 0)      # the text states none: none is claimed
        self.assertFalse(seniority_rule(senior, {**beginner, "years_experience": 4})[2])
        self.assertFalse(seniority_rule(said("(Senior) HR Specialist"), beginner)[2])
        stated = said("Senior HR Specialist", "At least 2 years of experience in HR.")
        self.assertFalse(seniority_rule(stated, beginner)[2])                           # its own figure comes first


class Verdict(unittest.TestCase):
    def test_thresholds_gates_avoid_and_cap(self):
        self.assertEqual(verdict_for(PASS_AT, gated=False, names_another_job=False, capped=False), "pass")
        self.assertEqual(verdict_for(PASS_AT, gated=False, names_another_job=False, capped=True), "review")
        self.assertEqual(verdict_for(REVIEW_AT, gated=False, names_another_job=False, capped=False), "review")
        self.assertEqual(verdict_for(REVIEW_AT - 1, gated=False, names_another_job=False, capped=False), "reject")
        self.assertEqual(verdict_for(100, gated=True, names_another_job=False, capped=False), "reject")
        self.assertEqual(verdict_for(100, gated=False, names_another_job=True, capped=False), "reject")
