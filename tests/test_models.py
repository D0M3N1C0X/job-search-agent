import random
import unicodedata
import unittest

from jsa.models import Job, canonical, fold_marks, normalize_title


class TestNormalisation(unittest.TestCase):
    def test_canonical_strips_punctuation_and_case(self):
        self.assertEqual(canonical("HR Advisor (m/f/d) — Italian!"), "hr advisor m/f/d italian")

    def test_canonical_keeps_every_letter(self):
        # Letters Unicode does not split into a base and an accent, and whole other scripts.
        self.assertEqual(canonical("Specjalista ds. kadr i płac"), "specjalista ds kadr i plac")
        self.assertEqual(canonical("Straße, Søborg, Æblevej"), "strasse soborg aeblevej")
        self.assertEqual(canonical("Счетоводител / Λογιστής"), "счетоводител / λογιστης")

    def test_normalize_title_removes_boilerplate(self):
        self.assertEqual(normalize_title("Senior HR Advisor (m/f/d) - Full-time"), "senior hr advisor")
        self.assertEqual(normalize_title("People Analytics Analyst — Remote 2026"), "people analytics analyst")


class TestFingerprint(unittest.TestCase):
    def make(self, **kw):
        base = dict(source="greenhouse", company="Acme", title="HR Advisor",
                    url="https://example.com/1", location="Kraków, Poland")
        base.update(kw)
        return Job(**base)

    def test_same_role_from_two_sources_collapses(self):
        a = self.make(source="greenhouse", url="https://boards.greenhouse.io/acme/jobs/1")
        b = self.make(source="linkedin", url="https://linkedin.com/jobs/view/999",
                      title="HR Advisor (m/f/d)")
        self.assertEqual(a.id, b.id)

    def test_different_city_is_a_different_job(self):
        self.assertNotEqual(self.make().id, self.make(location="Warsaw, Poland").id)

    def test_different_company_is_a_different_job(self):
        self.assertNotEqual(self.make().id, self.make(company="Other Ltd").id)

    def test_html_description_is_flattened_on_construction(self):
        job = self.make(description="<p>Hello <b>world</b></p><ul><li>One</li></ul>")
        self.assertNotIn("<", job.description)
        self.assertIn("Hello world", job.description)


class TestFoldMarks(unittest.TestCase):
    def test_the_same_as_decomposing_the_whole_string(self):
        def whole(value):
            return "".join(c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c))

        rng = random.Random(8)
        alphabet = "abcXYZ 09-_.é\u0301\u0308\u0327ñøłßÅçŞĳﬁ²½한국Λογ\u00a0"
        for _ in range(500):
            value = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 24)))
            self.assertEqual(fold_marks(value), whole(value), repr(value))

    def test_ascii_comes_back_as_it_was(self):
        text = "HR Business Partner (m/w/d)"
        self.assertIs(fold_marks(text), text)


if __name__ == "__main__":
    unittest.main()
