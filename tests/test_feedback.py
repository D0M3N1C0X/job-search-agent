""""More like this" and "not for me": kept as events, read back into the score with its reason."""

import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

from jsa import cli
from jsa.esco import Esco
from jsa.feedback import Feedback, title_words
from jsa.models import Job
from jsa.score import explain, score_all
from jsa.serve import apply_update
from tests.esco_fixture import packed
from tests.test_cli import CliCase


def job(title, company="Acme", **kw):
    return Job(source="test", company=company, title=title, url=f"https://example.com/{company}/{title}",
               location=kw.pop("location", "Amsterdam, Netherlands"), country="NL",
               description=kw.pop("description", "Employee relations, HR policy, payroll, leave."), **kw)


class Marks(CliCase):
    def test_the_last_mark_counts_and_can_be_taken_back(self):
        jobs = self.seed(2)
        self.store.set_feedback(jobs[0].id, "more")
        self.store.set_feedback(jobs[0].id, "less")
        self.store.set_feedback(jobs[1].id, "more")
        self.assertEqual(self.store.feedback(), {jobs[0].id: "less", jobs[1].id: "more"})
        before = self.store.feedback_fingerprint()
        self.store.set_feedback(jobs[1].id, "")
        self.assertEqual(self.store.feedback(), {jobs[0].id: "less"})
        self.assertNotEqual(self.store.feedback_fingerprint(), before)
        with self.assertRaises(ValueError):
            self.store.set_feedback(jobs[0].id, "love")

    def test_the_dashboard_and_the_command_write_a_mark(self):
        posting = self.seed(1)[0]
        out = self.run_cmd(cli.cmd_feedback, job_id=posting.id[:8], mark="more")
        self.assertIn("more like this", out)
        self.assertEqual(self.store.feedback(), {posting.id: "more"})
        self.assertEqual(apply_update(self.store, posting.id, {"feedback": "less"})["feedback"], "less")
        self.assertEqual(apply_update(self.store, posting.id, {"feedback": ""})["feedback"], "")
        with self.assertRaises(ValueError):
            apply_update(self.store, posting.id, {"feedback": "meh"})

    def test_scoring_reruns_everything_once_when_marks_change(self):
        jobs = self.seed(3)
        with redirect_stdout(io.StringIO()):
            cli.cmd_score(self.ns(rescore=False))
        self.store.set_feedback(jobs[0].id, "less")
        out = io.StringIO()
        with redirect_stdout(out):
            cli.cmd_score(self.ns(rescore=False))
        self.assertIn("rescoring every posting", out.getvalue())
        self.assertIn("Scored 3 job(s)", out.getvalue())
        best = self.store.db.execute(
            "SELECT verdict FROM scores WHERE job_id = ? ORDER BY score DESC", (jobs[0].id,)).fetchone()
        self.assertEqual(best["verdict"], "reject")
        out = io.StringIO()
        with redirect_stdout(out):
            cli.cmd_score(self.ns(rescore=False))
        self.assertIn("Scored 0 job(s)", out.getvalue())


class Resemblance(unittest.TestCase):
    def setUp(self):
        self.profile = {"preferences": {"countries_allowed": ["NL"]}}
        self.track = {"id": "hr", "titles": {"strong": ["hr advisor"]}, "must_have_any": ["payroll"]}

    def best(self, posting, feedback):
        return score_all(posting, self.profile, [self.track], feedback)[0]

    def test_not_for_me_rejects_that_posting_and_says_why(self):
        disliked = job("HR Advisor")
        score = self.best(disliked, Feedback([(disliked, "less")]))
        self.assertEqual(score.verdict, "reject")
        self.assertEqual(score.breakdown["feedback"]["points"], -10.0)
        self.assertEqual(score.breakdown["feedback"]["less"]["how"], "this posting")
        self.assertIn("unlike HR Advisor at Acme: this posting", explain(score))

    def test_the_same_role_in_another_city_counts_in_full(self):
        liked = job("HR Advisor (m/f/d)")
        feedback = Feedback([(liked, "more")])
        again = job("HR Advisor", location="Rotterdam, Netherlands")
        self.assertEqual(self.best(again, feedback).breakdown["feedback"]["more"]["how"], "same role, same company")

    def test_a_similar_title_moves_part_of_the_way(self):
        feedback = Feedback([(job("HR Advisor Benelux", company="Other"), "more")])
        detail = self.best(job("Senior HR Advisor"), feedback).breakdown["feedback"]
        self.assertEqual((detail["more"]["how"], detail["points"]), ("similar title", 6.7))

    def test_an_unrelated_posting_does_not_move(self):
        feedback = Feedback([(job("Software Engineer", company="Other"), "less")])
        score = self.best(job("HR Advisor"), feedback)
        self.assertNotIn("feedback", score.breakdown)

    def test_no_marks_no_change(self):
        posting = job("HR Advisor")
        self.assertEqual(self.best(posting, None).score, self.best(posting, Feedback([])).score)

    def test_title_words(self):
        self.assertEqual(title_words("Senior HR Advisor (m/w/d) - Remote"), frozenset({"hr", "advisor"}))


class ThroughOccupations(unittest.TestCase):
    def test_a_mark_reaches_the_same_occupation_in_another_language(self):
        esco = Esco.load(directory=packed())
        feedback = Feedback([(job("Personalreferentin", company="Berlin GmbH"), "more"),
                             (job("Pflegefachkraft", company="Klinik"), "less")], esco)
        profile = {"preferences": {"countries_allowed": ["NL"]}}
        track = {"id": "hr", "titles": {"strong": ["hr officer"]}}
        same = score_all(job("HR Officer"), profile, [track], feedback)[0].breakdown["feedback"]
        self.assertEqual((same["points"], same["more"]["how"]), (10.0, "same occupation"))
        near = score_all(job("Recruiter"), profile, [track], feedback)[0].breakdown["feedback"]
        self.assertEqual((near["points"], near["more"]["how"]), (7.5, "same ISCO unit group"))
        nurse = score_all(job("Registered Nurse"), profile, [track], feedback)[0].breakdown["feedback"]
        self.assertEqual(nurse["points"], -10.0)

    def test_from_store_loads_esco_in_the_profiles_languages(self):
        case = CliCase("run")
        case.setUp()
        try:
            posting = case.seed(1)[0]
            case.store.set_feedback(posting.id, "more")
            with mock.patch("jsa.esco.DATA_DIR", packed()):
                feedback = Feedback.from_store(case.store, case.cfg.profile)
            self.assertIsNotNone(feedback)
            self.assertIsNotNone(feedback.esco)
            self.assertIn("en", feedback.esco.languages)
        finally:
            case.tearDown()
            case.doCleanups()


if __name__ == "__main__":
    unittest.main()
