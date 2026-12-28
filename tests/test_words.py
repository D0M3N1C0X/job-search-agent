"""The index of words answers as reading every posting would."""

import random
import unittest

from jsa.models import canonical
from jsa.score import Sift, job_title
from jsa.words import WordIndex

TRACK = {"id": "hr", "titles": {"strong": ["HR Advisor", "Payroll Specialist"], "good": ["Advisor"], "weak": ["Payroll"]},
         "must_have_any": ["employee relations", "payroll", "labour law"], "must_have_target": 2,
         "nice_to_have": ["Excel", "SAP", "SAP"], "domain": ["human resources"], "domain_target": 1}
OTHER = {"id": "it", "titles": {"strong": ["Python Developer"], "good": ["Developer"]}, "must_have_any": ["Python", "SQL"]}
SAID = ("HR", "Advisor", "Payroll", "Specialist", "Nurse", "Python", "Developer", "employee", "relations", "labour", "law",
        "Excel", "SAP", "SQL", "human", "resources", "night", "shift", "(m/w/d)", "Società")


def postings(how_many):
    """Titles and texts put together at random from the words above, the same ones each time."""
    dice = random.Random(7)
    for _ in range(how_many):
        yield tuple(" ".join(dice.choices(SAID, k=dice.randint(1, most))) for most in (4, 2, 1, 12))


class Words(unittest.TestCase):
    def test_a_posting_has_the_words_of_its_title_company_and_place(self):
        words = WordIndex()
        self.assertEqual(words.add(job_title("Payroll Specialist"), "Payroll Specialist", "Società Prova", "Milano"), 0)
        self.assertEqual(words.add(job_title("Nurse"), "Nurse", "Payroll Prova", "Milano", "Night shift"), 1)
        self.assertEqual(sorted(words.having("payroll", (), False)), [0, 1])
        self.assertEqual(sorted(words.having("payroll", (), True)), [0], "a company is not a title")
        self.assertEqual(sorted(words.having("night", ("shift",), False)), [1])
        self.assertEqual(sorted(words.having("payroll", ("nurse",), True)), [])
        self.assertEqual(sorted(words.having("nothing", ("prova",), False)), [])

    def test_a_posting_that_comes_after_a_question_is_in_the_next_answer(self):
        words = WordIndex()
        words.add("payroll specialist", "Payroll Specialist", "", "")
        self.assertEqual(sorted(words.having("payroll", ("specialist",), True)), [0])
        words.add("payroll specialist", "Payroll Specialist", "", "")
        self.assertEqual(sorted(words.having("payroll", ("specialist",), True)), [0, 1])

    def test_it_keeps_the_postings_that_reading_each_would(self):
        for tracks in ([TRACK], [TRACK, OTHER]):
            sift, words, said = Sift(tracks), WordIndex(), []
            for title, company, place, text in postings(600):
                words.add(job_title(title), title, company, place, text)
                said.append((job_title(title), canonical(" ".join((title, company, place, text)))))
            for floor in (45, 60, 75):
                read = {n for n, (title, text) in enumerate(said) if not sift.out_of_reach(floor, title, text)}
                self.assertEqual(read - sift.within(floor, words), set(), f"lost at {floor}")
                self.assertTrue(0 < len(read) < len(said), "a test where all or none pass says nothing")
            self.assertEqual(sift.naming(words), {n for n, (title, _) in enumerate(said) if sift.may_name(title)})

    def test_it_leaves_to_reading_what_words_cannot_tell(self):
        signs = {**TRACK, "must_have_any": ["++"]}                     # no word in it to look up
        self.assertIsNone(Sift([signs]).within(45, WordIndex()))
        self.assertIsNone(Sift([signs]).naming(WordIndex()))


if __name__ == "__main__":
    unittest.main()
