"""Adapter tests run entirely offline: fetch and parse are separate functions,
so every provider is exercised against a captured payload."""

import unittest
from unittest import mock

from jsa.sources import ats, linkedin, mailbox

TEAMTAILOR_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:tt="https://teamtailor.com/locations"><channel><title>Acme</title>
<item><title>Civil &amp; Hydraulic Engineer</title>
<description>&lt;p&gt;Design &lt;b&gt;flood defences&lt;/b&gt;.&lt;/p&gt;</description>
<pubDate>Mon, 14 Dec 2026 10:20:14 +0100</pubDate><link>https://acme.teamtailor.com/jobs/1-civil</link>
<remoteStatus>hybrid</remoteStatus><guid>a-1</guid>
<tt:locations><tt:location><tt:name>HQ</tt:name><tt:city>Padova</tt:city><tt:country>Italy</tt:country></tt:location>
</tt:locations><tt:department>Water</tt:department></item>
<item><title>Analyst</title><description>Numbers.</description><pubDate></pubDate>
<link>https://acme.teamtailor.com/jobs/2-analyst</link><remoteStatus>none</remoteStatus><guid>a-2</guid>
<tt:locations><tt:location><tt:city>Boston</tt:city><tt:country>United States</tt:country></tt:location>
<tt:location><tt:city>Malmö</tt:city><tt:country>Sweden</tt:country></tt:location></tt:locations></item>
</channel></rss>"""

GREENHOUSE = {
    "jobs": [{
        "id": 4567, "title": "HR Advisor (m/f/d)",
        "absolute_url": "https://boards.greenhouse.io/acme/jobs/4567",
        "location": {"name": "Kraków, Poland"},
        "content": "&lt;p&gt;Employee relations and &lt;b&gt;HR policy&lt;/b&gt;.&lt;/p&gt;",
        "updated_at": "2026-08-30T10:00:00-04:00",
        "departments": [{"name": "People"}],
    }]
}

LEVER = [{
    "id": "abc-123", "text": "People Analytics Analyst",
    "hostedUrl": "https://jobs.lever.co/acme/abc-123",
    "categories": {"location": "Milan, Italy", "team": "People", "commitment": "Full-time"},
    "descriptionPlain": "Build dashboards in SQL and Python.",
    "lists": [{"text": "Requirements", "content": "<li>SQL</li><li>Python</li>"}],
    "createdAt": 1756500000000,
}]

ASHBY = {
    "jobs": [{
        "id": "x1", "title": "People Operations Specialist",
        "location": "Remote - EU", "isRemote": True,
        "jobUrl": "https://jobs.ashbyhq.com/acme/x1",
        "descriptionPlain": "Own the employee lifecycle.",
        "publishedAt": "2026-08-01T00:00:00Z", "team": "People",
    }]
}

RECRUITEE = {
    "offers": [{
        "id": 99, "title": "HR Specialist", "city": "Warsaw", "country_code": "pl",
        "careers_url": "https://acme.recruitee.com/o/hr-specialist",
        "description": "<p>Payroll and leave.</p>", "requirements": "<p>2 years experience.</p>",
        "published_at": "2026-07-15", "department": "HR",
    }]
}

WORKABLE = {
    "name": "Acme BV",
    "jobs": [{
        "shortcode": "AB12", "title": "HR Operations Coordinator",
        "location": {"city": "Amsterdam", "country": "Netherlands"},
        "url": "https://apply.workable.com/acme/j/AB12",
        "description": "<p>HR case management.</p>", "requirements": "<p>HRIS.</p>",
        "published_on": "2026-08-20", "telecommuting": False, "department": "People",
    }]
}

PERSONIO_XML = """<?xml version="1.0"?><workzag-jobs><position>
<id>777</id><name>HR Advisor Italy</name><office>Milan</office><department>People</department>
<jobDescriptions>
<jobDescription><name>Your tasks</name><value>&lt;p&gt;Advise on Italian labour law.&lt;/p&gt;</value></jobDescription>
</jobDescriptions><createdAt>2026-08-10</createdAt></position></workzag-jobs>"""


class TestAtsParsers(unittest.TestCase):
    def test_greenhouse(self):
        job = ats.parse_greenhouse(GREENHOUSE, "Acme")[0]
        self.assertEqual(job.title, "HR Advisor (m/f/d)")
        self.assertEqual(job.country, "PL")
        self.assertIn("HR policy", job.description)
        self.assertNotIn("&lt;", job.description)

    def test_lever_reads_european_boards_from_their_own_host(self):
        asked = []
        with mock.patch.object(ats, "http_json", side_effect=lambda url, **_: asked.append(url) or []):
            ats.lever("acme")
            ats.lever("seb@eu")
        self.assertEqual(asked, ["https://api.lever.co/v0/postings/acme?mode=json",
                                 "https://api.eu.lever.co/v0/postings/seb?mode=json"])

    def test_lever_dates_are_days_and_a_broken_one_is_left_out(self):
        self.assertEqual(ats.parse_lever(LEVER, "Acme")[0].posted_at, "2025-08-29")
        for stamp in (None, "soon", 10**30):
            self.assertEqual(ats.parse_lever([{**LEVER[0], "createdAt": stamp}], "Acme")[0].posted_at, "")

    def test_lever_merges_requirement_lists(self):
        job = ats.parse_lever(LEVER, "Acme")[0]
        self.assertEqual(job.country, "IT")
        self.assertIn("SQL", job.description)
        self.assertIn("Requirements", job.description)

    def test_ashby_marks_remote(self):
        job = ats.parse_ashby(ASHBY, "Acme")[0]
        self.assertEqual(job.remote, "remote")

    def test_recruitee_country_code(self):
        job = ats.parse_recruitee(RECRUITEE, "Acme")[0]
        self.assertEqual(job.country, "PL")
        self.assertIn("Payroll", job.description)

    def test_workable_prefers_account_name(self):
        job = ats.parse_workable(WORKABLE, "acme-handle")[0]
        self.assertEqual(job.company, "Acme BV")
        self.assertEqual(job.country, "NL")

    def test_workable_reads_the_place_from_the_posting_itself(self):
        # The shape the live widget returns (December 2026): no "location" key.
        job = ats.parse_workable({"name": "Acme", "jobs": [{
            "shortcode": "12BA", "title": "Account Director", "url": "https://apply.workable.com/j/12BA",
            "city": "Milan", "state": "Metropolitan City of Milan", "country": "Italy", "telecommuting": False,
            "locations": [{"country": "Italy", "countryCode": "IT", "city": "Milan"}]}]}, "acme")[0]
        self.assertEqual((job.location, job.country), ("Milan, Italy", "IT"))

    def test_personio_xml(self):
        job = ats.parse_personio(PERSONIO_XML, "Acme", handle="acme")[0]
        self.assertEqual(job.title, "HR Advisor Italy")
        self.assertEqual(job.country, "IT")
        self.assertIn("Italian labour law", job.description)

    def test_teamtailor_feed(self):
        job, abroad = ats.parse_teamtailor(TEAMTAILOR_RSS, "Acme", handle="acme")
        self.assertEqual((job.title, job.location, job.country), ("Civil & Hydraulic Engineer", "Padova, Italy", "IT"))
        self.assertEqual((job.remote, job.posted_at), ("hybrid", "2026-12-14"))
        self.assertIn("Design flood defences", job.description)
        self.assertNotIn("<", job.description)
        self.assertEqual((abroad.location, abroad.country), ("Malmö, Sweden", "SE"))  # not its first office, Boston

    def test_teamtailor_error_page_is_an_error_not_an_empty_board(self):
        for body in ("<html><body>Not found</body></html>", "<html><br></html>"):
            with self.assertRaises(ats.FetchError):
                ats.parse_teamtailor(body, "Acme", handle="acme")

    def test_teamtailor_hostile_item(self):
        body = ("<rss><channel><item><title>Dev</title><guid>1</guid><link>javascript:alert(1)</link>"
                "<pubDate>Mon, 99 Foo 2026</pubDate><description>&lt;script&gt;alert(1)&lt;/script&gt;"
                "&lt;img src=x onerror=alert(2)&gt;Real text</description></item></channel></rss>")
        job, = ats.parse_teamtailor(body, "Acme", handle="acme")
        self.assertEqual((job.url, job.posted_at, job.location, job.country), ("", "", "", ""))
        self.assertIn("Real text", job.description)
        self.assertNotIn("alert", job.description)

    def test_teamtailor_stops_when_the_site_ignores_the_offset(self):
        item = "<item><title>T{0}</title><guid>{0}</guid><link>https://acme.teamtailor.com/jobs/{0}</link></item>"
        page = "<rss><channel>" + "".join(item.format(i) for i in range(ats.TEAMTAILOR_PAGE)) + "</channel></rss>"
        with mock.patch.object(ats, "http_get", return_value=page) as get:
            jobs = ats.teamtailor("acme")
        self.assertEqual((len(jobs), get.call_count), (ats.TEAMTAILOR_PAGE, 2))

    def test_every_provider_is_registered(self):
        self.assertEqual(
            set(ats.PROVIDERS),
            {"greenhouse", "lever", "ashby", "smartrecruiters", "recruitee", "workable", "personio", "workday",
             "teamtailor"},
        )

    def test_country_and_remote_guessing(self):
        self.assertEqual(ats.guess_country("Kraków, Poland"), "PL")
        self.assertEqual(ats.guess_country("Nowhere"), "")

    def test_us_states_that_share_a_european_code(self):
        # Delaware is not Germany and Alabama is not Albania or Britain.
        self.assertEqual(ats.guess_country("Wilmington, DE"), "US")
        self.assertEqual(ats.guess_country("Birmingham, AL"), "US")
        self.assertEqual(ats.guess_country("Indianapolis, IN"), "US")
        self.assertEqual(ats.guess_country("Paris, TX"), "US")
        # ...while the European reading still wins where it is the right one.
        self.assertEqual(ats.guess_country("Berlin, DE"), "DE")
        self.assertEqual(ats.guess_country("Birmingham, United Kingdom"), "GB")
        self.assertEqual(ats.guess_country("Tirana, AL"), "AL")
        for town in ("Mobile, AL", "Prattville, AL", "Laurel, MD", "Augusta, ME", "Billings, MT"):
            self.assertEqual(ats.guess_country(town), "US", town)
        self.assertEqual(ats.guess_country("Vlorë, al"), "AL")
        self.assertEqual(ats.guess_country("Sliema, MT"), "MT")

    def test_a_european_town_name_in_an_address_outside_europe(self):
        # Dozens of postings of one feed were shown in Britain, Switzerland or Portugal for these.
        for location, code in [
                ("Lake Zurich, Illinois, United States", "US"), ("Cambridge, MA, USA", "US"),
                ("Flex - Cambridge, Massachusetts", "US"), ("Cambridge, MA - Hybrid", "US"),
                ("PC Circle, Dublin, OH (Virtual)", "US"), ("Athens, Georgia, United States of America", "US"),
                ("Porto Alegre,Rio Grande do Sul,Brazil", "BR"), ("North Ryde, New South Wales, Australia", "AU"),
                ("Virtual - London, Ontario", "CA"),
                # A list of offices, or an address in Europe, stays where it was.
                ("Cambridge, MA; London", "GB"), ("London; New York, United States", "GB"),
                ("London, Singapore", "GB"), ("Cardiff, Wales", "GB"), ("Paris, London, Canada", "FR"),
                ("Pero, 20016, MI, Italy", "IT")]:
            self.assertEqual(ats.guess_country(location), code, location)

    def test_an_italian_province_is_not_a_state(self):
        for town in ("Milano, MI", "Palermo, PA", "Catania, CT", "Messina, ME", "Cagliari, CA", "Como, CO",
                     "Milano, MI (Hybrid)"):
            self.assertEqual(ats.guess_country(town), "IT", town)
        self.assertEqual(ats.guess_country("Venice, CA"), "US")
        self.assertEqual(ats.guess_country("Verona, WI"), "US")

    def test_a_title_escaped_twice_is_read(self):
        self.assertEqual(ats._mk("greenhouse", "acme", title="Tax &amp; Legal", url="u").title, "Tax & Legal")

    def test_an_island_is_not_iceland(self):
        self.assertEqual(ats.guess_country("Long Island, New York, United States"), "US")
        self.assertEqual(ats.guess_country("Little Island, Cork, Ireland"), "IE")
        self.assertEqual(ats.guess_country("Fogo Island, ca"), ats.guess_country("Toronto, ca"))
        self.assertEqual(ats.guess_country("Reykjavik, Island"), "IS")

    def test_smartrecruiters_country_is_the_boards_own(self):
        page = {"totalFound": 1, "content": [{"id": "1", "name": "Dev", "location": {
            "city": "Little Island, Cork", "country": "ie"}}]}
        with mock.patch.object(ats, "http_json", return_value=page):
            job, = ats.smartrecruiters("acme")
        self.assertEqual(job.country, "IE")
        self.assertEqual(ats.guess_remote("Hybrid - Milan"), "hybrid")

    def test_the_short_names_and_the_us_tech_towns(self):
        # 300 postings in one run read "Remote US", "US-CA-Menlo Park" or "Remote UK"
        # and passed the location gate as if their country were unknown.
        for location, code in [("Remote US", "US"), ("US-CA-Menlo Park", "US"), ("US-WA-Bellevue", "US"),
                               ("Remote (US)", "US"), ("Palo Alto", "US"), ("Remote UK", "GB"),
                               ("Campus Milan", "IT"), ("Busto Arsizio, Italy", "IT")]:
            self.assertEqual(ats.guess_country(location), code, location)

    def test_a_region_says_where_the_employer_hires(self):
        self.assertEqual(ats.outside_europe_region("Home Based - Americas"), "americas")
        self.assertEqual(ats.outside_europe_region("Remote, APAC"), "apac")
        self.assertEqual(ats.outside_europe_region("Asia-Pacific"), "asia pacific")
        # A role open to Europe too, or a region-free location, is not placed outside it.
        self.assertEqual(ats.outside_europe_region("Home Based - Americas; Home based - EMEA"), "")
        self.assertEqual(ats.outside_europe_region("Remote - Europe"), "")
        self.assertEqual(ats.outside_europe_region("Hybrid"), "")
        self.assertEqual(ats.guess_remote("Fully remote"), "remote")


LINKEDIN_HTML = """
<li><div class="base-card" data-entity-urn="urn:li:jobPosting:3912345678">
<a class="base-card__full-link" href="https://pl.linkedin.com/jobs/view/hr-advisor-at-acme-3912345678?trk=x">
<h3 class="base-search-card__title">HR Advisor with Italian</h3></a>
<h4 class="base-search-card__subtitle"><a class="hidden-nested-link" href="#">Acme Services</a></h4>
<span class="job-search-card__location">Kraków, Ma&#322;opolskie, Poland</span>
<time class="job-search-card__listdate" datetime="2026-08-29">3 days ago</time>
</div></li>
<li><div class="base-card"><h3 class="base-search-card__title">Broken card</h3></div></li>
"""


class TestLinkedIn(unittest.TestCase):
    def test_parses_cards_and_skips_incomplete_ones(self):
        jobs = linkedin.parse_cards(LINKEDIN_HTML)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].company, "Acme Services")
        self.assertEqual(jobs[0].source_id, "3912345678")
        self.assertTrue(jobs[0].url.startswith("https://pl.linkedin.com/jobs/view/"))
        self.assertIn("Poland", jobs[0].location)


ALERT_EMAIL = """Your job alert for HR advisor

HR Advisor with Italian
Acme Services · Kraków, Poland
https://www.linkedin.com/comm/jobs/view/3912345678?trk=eml-alert

People Analytics Specialist
https://boards.greenhouse.io/globex/jobs/778899

See all jobs
"""


DETAIL_HTML = """<section><div class="show-more-less-html__markup relative">
<p>Employee relations and HR policy for the Italian market.</p></div></section>"""


class TestLinkedInSearch(unittest.TestCase):
    """The search entry point, not just the parser.

    `search` forwards the caller's options to the detail fetch. Passing an
    option the caller had already set used to raise TypeError at runtime and
    take the whole pipeline down with it.
    """

    def run_search(self, **kwargs):
        seen = []

        def fake_get(url, **opts):
            seen.append(url)
            return DETAIL_HTML if "jobPosting/" in url else LINKEDIN_HTML

        with mock.patch.object(linkedin, "http_get", fake_get), \
             mock.patch.object(linkedin.time, "sleep", lambda *_: None):
            return linkedin.search(queries=[{"keywords": "HR Advisor", "location": "Poland"}],
                                   pages=1, **kwargs), seen

    def test_caller_supplied_retries_does_not_collide(self):
        jobs, _ = self.run_search(retries=1)
        self.assertEqual(len(jobs), 1)
        self.assertIn("Employee relations", jobs[0].description)

    def test_descriptions_can_be_skipped(self):
        jobs, urls = self.run_search(with_descriptions=False)
        self.assertEqual(len(jobs), 1)
        self.assertFalse(any("jobPosting/" in u for u in urls))

    def test_a_failing_query_does_not_lose_the_others(self):
        from jsa.util import FetchError

        def flaky(url, **opts):
            if "keywords=HR+Advisor" in url:
                raise FetchError("429 Too Many Requests", status=429)
            return DETAIL_HTML if "jobPosting/" in url else LINKEDIN_HTML

        with mock.patch.object(linkedin, "http_get", flaky), \
             mock.patch.object(linkedin.time, "sleep", lambda *_: None):
            jobs = linkedin.search(queries=[{"keywords": "HR Advisor"}, {"keywords": "People"}],
                                   pages=1)
        self.assertEqual(len(jobs), 1)

    def test_every_query_failing_is_an_error_not_an_empty_week(self):
        from jsa.util import FetchError

        def blocked(url, **opts):
            raise FetchError(f"{url} -> Tunnel connection failed: 403 Forbidden")

        with mock.patch.object(linkedin, "http_get", blocked), \
             mock.patch.object(linkedin.time, "sleep", lambda *_: None):
            with self.assertRaises(FetchError) as caught:
                linkedin.search(queries=[{"keywords": "HR"}, {"keywords": "People"}], pages=1)
        self.assertIn("all 2 queries failed -> Tunnel connection failed: 403", str(caught.exception))


class TestMailbox(unittest.TestCase):
    def test_extracts_linkedin_and_ats_links(self):
        jobs = {j.source: j for j in mailbox.extract(ALERT_EMAIL, sender="jobs-noreply@linkedin.com")}
        self.assertIn("email:linkedin", jobs)
        self.assertIn("email:greenhouse", jobs)
        self.assertEqual(jobs["email:linkedin"].source_id, "3912345678")
        self.assertEqual(jobs["email:greenhouse"].company, "Globex")

    def test_ignores_bodies_without_job_links(self):
        self.assertEqual(mailbox.extract("Just a newsletter, nothing to see."), [])

    def test_mbox_and_eml_give_the_same_jobs(self):
        """Regression: mbox exports used to yield legacy messages whose bodies came out empty."""
        import tempfile
        from pathlib import Path

        headers = "From: Job alerts <jobs-noreply@linkedin.com>\nSubject: New jobs\nContent-Type: text/plain; charset=utf-8\n\n"
        with tempfile.TemporaryDirectory() as d:
            eml, mbox = Path(d) / "alert.eml", Path(d) / "alerts.mbox"
            eml.write_text(headers + ALERT_EMAIL, encoding="utf-8")
            mbox.write_text("From jobs-noreply@linkedin.com Mon Oct 12 09:00:00 2026\n" + headers + ALERT_EMAIL + "\n",
                            encoding="utf-8")
            found = {}
            for path in (eml, mbox):
                (message,) = list(mailbox.iter_messages(path))
                found[path.suffix] = sorted(j.source_id for j in mailbox.extract(mailbox._body(message)))
        self.assertTrue(found[".eml"])
        self.assertEqual(found[".mbox"], found[".eml"])


if __name__ == "__main__":
    unittest.main()


class TestWorkday(unittest.TestCase):
    FACETS = [{"facetParameter": "locationMainGroup", "values": [
        {"facetParameter": "locationHierarchy1", "descriptor": "Country/Region", "values": [
            {"descriptor": "Germany", "id": "de1", "count": 49},
            {"descriptor": "Poland", "id": "pl1", "count": 29},
            {"descriptor": "United States", "id": "us1", "count": 300},
        ]}]},
        {"facetParameter": "jobFamilyGroup", "values": [
            {"descriptor": "Engineering", "id": "x", "count": 9},
            {"descriptor": "Sales", "id": "y", "count": 3}]}]

    def test_the_country_facet_is_found_by_its_values_wherever_it_is_nested(self):
        param, by_country = ats._country_facet(self.FACETS)
        self.assertEqual(param, "locationHierarchy1")
        self.assertEqual(by_country, {"DE": ["de1"], "PL": ["pl1"], "US": ["us1"]})

    def test_no_country_facet_is_none(self):
        self.assertIsNone(ats._country_facet(self.FACETS[1:]))

    def test_postings_parse_with_the_country_they_were_asked_for(self):
        page = {"jobPostings": [
            {"title": "HR Specialist", "externalPath": "/job/Krakow/HR-Specialist_R1",
             "locationsText": "3 Locations", "postedOn": "Posted Today", "bulletFields": ["R1"]},
            {"title": "No path"}]}
        jobs = ats.parse_workday(page, "Acme", handle="acme/wd3/Careers", country="PL")
        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertEqual(job.country, "PL")
        self.assertEqual(job.location, "")           # "3 Locations" says nothing
        self.assertEqual(job.url, "https://acme.wd3.myworkdayjobs.com/Careers/job/Krakow/HR-Specialist_R1")
        self.assertEqual(job.raw["handle"], "acme/wd3/Careers")
        self.assertTrue(job.posted_at)

    def test_posted_on_becomes_a_date_and_30_plus_days_stays_approximate(self):
        self.assertEqual(ats._posted("Posted 30+ Days Ago")[:4].isdigit(), True)
        self.assertEqual(ats._posted("whenever"), "")

    def test_a_malformed_handle_is_refused(self):
        with self.assertRaises(ats.FetchError):
            ats._workday_parts("acme/Careers")

    def test_a_national_employer_is_read_whole(self):
        def reply(facets, asked):
            def answer(url, body=None, **_):
                asked.append((url, body["appliedFacets"], body["offset"]))
                start = body["offset"]
                return {"total": 25, "facets": facets, "jobPostings": [
                    {"title": f"Job {n}", "externalPath": f"/job/Shop/Job_{n}", "locationsText": "Joker Sagene"}
                    for n in range(start, min(start + 20, 25))]}
            return answer
        country = [{"facetParameter": "locationMainGroup", "values": [
            {"facetParameter": "locationCountry", "values": [{"descriptor": "Denmark", "id": "dk1"}]}]}]
        for handle, facets, code, applied in (("acme/wd3/Jobs", country, "DK", {"locationCountry": ["dk1"]}),
                                              ("acme/wd3/Jobs@NO", [], "NO", {})):
            asked = []
            with mock.patch.object(ats, "http_json", reply(facets, asked)), mock.patch.object(ats.time, "sleep"):
                jobs = ats.workday(handle, "Acme")
            self.assertEqual((len(jobs), {j.country for j in jobs}), (25, {code}))
            self.assertEqual([a[1:] for a in asked[1:]], [(applied, 0), (applied, 20)])
            self.assertTrue(all("@" not in a[0] for a in asked) and "@" not in jobs[0].url)

    def test_a_posting_without_a_link_does_not_end_the_board(self):
        def board(lost=()):
            def answer(url, body=None, **_):
                start = body["offset"]
                rows = [] if start in lost else [
                    {"title": f"Job {n}", "externalPath": "" if n == 3 else f"/job/Job_{n}"}
                    for n in range(start, min(start + 20, 70))]
                return {"total": 0 if start else 70, "facets": [], "jobPostings": rows}
            return answer
        with mock.patch.object(ats.time, "sleep"):
            with mock.patch.object(ats, "http_json", board()):
                self.assertEqual(len(ats.workday("acme/wd3/Jobs@IT", "Acme")), 69)
            # Pages that stay empty before the end: an error, never a shorter board.
            with mock.patch.object(ats, "http_json", board(lost=(20,))), self.assertRaises(ats.FetchError):
                ats.workday("acme/wd3/Jobs@IT", "Acme")

    def test_too_many_requests_is_waited_out(self):
        answers = [ats.FetchError("slow down", status=429), ats.FetchError("slow down", status=429), {"jobPostings": []}]
        with mock.patch.object(ats, "http_json", side_effect=answers), \
                mock.patch.object(ats.time, "sleep") as sleep:
            self.assertEqual(ats._workday_ask("https://x", {}), {"jobPostings": []})
        self.assertEqual([c.args[0] for c in sleep.call_args_list], list(ats.WORKDAY_WAITS))

    def test_probing_never_guesses_a_workday_board(self):
        seen = []
        fakes = {name: (lambda n: lambda *a, **k: seen.append(n) or [])(name) for name in ats.PROVIDERS}
        with mock.patch.dict(ats.PROVIDERS, fakes):
            ats.probe("acme")
        self.assertIn("greenhouse", seen)
        self.assertNotIn("workday", seen)
