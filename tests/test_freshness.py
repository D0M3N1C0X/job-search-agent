"""Freshness and trust signals: facts about a posting a person should see before spending an hour on it."""

import unittest

from jsa.freshness import signals
from jsa.models import Job
from jsa.store import Store


def job(**kw):
    base = dict(source="test", company="Acme", title="HR Advisor", url="https://example.com",
                description="Employee relations.")
    base.update(kw)
    return Job(**base)


class Age(unittest.TestCase):
    def test_age_from_the_board_or_first_seen(self):
        self.assertEqual(signals(job(posted_at="2026-12-01"), today="2026-12-08")["age_days"], 7)
        self.assertEqual(signals(job(posted_at="2026-12-01"), today="2026-12-08")["label"], "fresh")
        seen = signals(job(first_seen="2026-10-01T00:00:00+00:00"), today="2026-11-01")
        self.assertEqual((seen["age_days"], seen["age_from"], seen["label"]), (31, "first_seen", "recent"))
        self.assertEqual(signals(job(posted_at="2026-06-01"), today="2026-12-08")["label"], "old")

    def test_a_publication_date_in_the_future_is_not_trusted(self):
        out = signals(job(posted_at="2027-01-01", first_seen="2026-12-01T00:00:00+00:00"), today="2026-12-08")
        self.assertEqual(out["age_from"], "first_seen")


class Flags(unittest.TestCase):
    def test_evergreen_postings_in_several_languages(self):
        for title in ["Talent Pool - People Team", "Initiativbewerbung", "Candidatura spontanea",
                      "Candidature spontanée", "Open sollicitatie", "Åpen søknad - ASKO VEST - Sjåfør",
                      "Uopfordret ansøgning: Tekniker", "Avoin hakemus asiakaspalvelutehtäviin",
                      "Spontansökan till Orkla Foods Sverige i Eslöv", "Directeur adjoint - Vivier Alpes F/H",
                      "Candidatura Espontânea", "Spontane sollicitatie", "Future Opportunity: Service Designer",
                      "Register your interest: Account Executive", "Unsolicited - Junior Lawyer"]:
            with self.subTest(title=title):
                self.assertIn("evergreen", signals(job(title=title))["flags"])
        stated = "This is an evergreen role: there is no current vacancy, we review applications monthly."
        self.assertIn("evergreen", signals(job(description=stated))["flags"])

    def test_a_job_about_initiatives_or_talent_is_a_vacancy(self):
        for title in ["Strategic Initiatives Manager", "Talent Acquisition Partner", "Head of Talent",
                      "Senior Manager, Programs - New Initiatives", "Application Support Engineer"]:
            with self.subTest(title=title):
                self.assertEqual(signals(job(title=title))["flags"], [])

    def test_a_talent_community_footer_on_a_real_vacancy_is_not_a_pool(self):
        footer = "Not the right fit? Join our talent community for future opportunities."
        self.assertEqual(signals(job(description=footer))["flags"], [])

    def test_agencies_that_do_not_name_the_employer(self):
        for text in ["We are recruiting on behalf of our client, a fintech in Berlin.",
                     "Im Auftrag unseres Kunden suchen wir", "Per conto di un nostro cliente ricerchiamo",
                     "Pour le compte de notre client", "Dla naszego klienta poszukujemy"]:
            with self.subTest(text=text):
                self.assertIn("agency", signals(job(description=text))["flags"])
        self.assertIn("agency", signals(job(company="Hays Recruitment"))["flags"])

    def test_ordinary_customer_talk_is_not_an_agency(self):
        for text in ["We put the customer at the centre.", "Mettiamo il nostro cliente al centro.",
                     "Our clients include leading banks.", "We build software for our clients across Europe."]:
            with self.subTest(text=text):
                self.assertEqual(signals(job(description=text))["flags"], [])

    def test_reposted_after_coming_back_twice(self):
        self.assertNotIn("reposted", signals(job(), reopened=1)["flags"])
        self.assertIn("reposted", signals(job(), reopened=2)["flags"])


class Reopened(unittest.TestCase):
    def test_the_store_counts_a_posting_that_comes_back(self):
        store = Store(":memory:")
        posting = job(source="greenhouse")
        store.upsert_job(posting)
        for _ in range(2):
            store.mark_closed([job(source="greenhouse", title="Other role")], "greenhouse")
            store.upsert_job(job(source="greenhouse"))
        self.assertEqual(store.reopen_counts(), {posting.id: 2})

    def test_a_salary_from_the_board_survives_a_copy_without_one(self):
        store = Store(":memory:")
        stated = {"currency": "EUR", "min": 50000, "max": 60000, "interval": "year", "source": "lever"}
        store.upsert_job(job(raw={"team": "People", "pay": stated}))
        store.upsert_job(job(source="mailbox"))
        kept = store.get_job(job().id)
        self.assertEqual((kept.raw["pay"], kept.raw["team"]), (stated, "People"))


if __name__ == "__main__":
    unittest.main()
