"""The pages of jobs abroad (lavoro/ on the built site): one per job, per country, and per job in a country.

tools/build_jobs.py says which pages there are and what stands on them, tools/jobs_page.py writes them, tools/jobs_links.py
leads to them, tools/build_web.py puts all of it on the site. They exist only with a feed, so nothing of them is committed.
"""

import json
import re
import sys
import tempfile
import unittest
from collections import Counter
from html import unescape
from pathlib import Path
from urllib.parse import urljoin, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_jobs  # noqa: E402
import build_site  # noqa: E402
import build_web  # noqa: E402
import build_where  # noqa: E402
import jobs_links  # noqa: E402
import jobs_page  # noqa: E402

from jsa.feed import write_json_gz  # noqa: E402

PAY = json.loads(build_where.PAY.read_text(encoding="utf-8"))
JOBS = json.loads(build_where.JOBS.read_text(encoding="utf-8"))["jobs"]
ENGLISH = "You will prepare the food with the rest of the team and keep the kitchen clean, and we look forward to meeting you. " * 5
GERMAN = "Du bereitest mit dem Team die Speisen zu und hältst die Küche sauber, wir freuen uns auf dich und deine Bewerbung. " * 5


def posting(n, title="Cook", company="", location="Berlin, Germany", text=GERMAN, pay=None, day="2026-12-01", **more):
    return {"id": f"p{n}", "title": title, "company": company or f"Kantine {n}", "location": location, "description": text,
            "url": f"https://jobs.example.org/{n}", "posted_at": f"{day}T08:00:00Z", "pay": pay, **more}


def yearly(low, high=None):
    return {"annual_low_eur": low, "annual_high_eur": high}


class Postings(unittest.TestCase):
    """What stands on a page: tools/build_jobs.py."""

    def of(self, *postings, country="DE", least=0):
        return build_jobs.offers([(p, "de") for p in postings], country, least)

    def test_a_title_open_in_many_towns_is_one_row(self):
        rows = self.of(posting(1, "Koch (m/w/d)", "Kantine", "München, Germany"), posting(2, "Koch", "Kantine", "Berlin"),
                       posting(3, "Koch", "Mensa", "Berlin"))
        self.assertEqual([(o.title, o.company, len(o.towns)) for o in rows], [("Koch", "Mensa", 1), ("Koch", "Kantine", 2)])

    def test_towns_have_their_italian_name_and_countries_are_not_towns(self):
        for written, country, town in (("Germany - Osnabrueck", "DE", "Osnabrueck"), ("München", "DE", "Monaco di Baviera"), ("SSI Berlin, Berlin", "DE", "Berlino"),
                                       ("Remote, Germany", "DE", ""), ("Paris, France", "FR", "Parigi"), ("Germany", "DE", "")):
            self.assertEqual(build_jobs.town(written, country), town, written)

    def test_a_pay_that_is_not_a_whole_years_is_left_out(self):
        least = build_where.full_time("DE", PAY)
        self.assertGreater(least, 12000)
        for paid, shown in ((yearly(9000, 11000), None), (yearly(420000 * 2), None), (yearly(35000, 41000), (35000, 41000)), (yearly(35000), (35000, None))):
            self.assertEqual(self.of(posting(1, pay=paid), least=least)[0].pay, shown, paid)
        # What an apprentice earns is low, and true.
        self.assertEqual(self.of(posting(1, "Azubi Koch", pay=yearly(11000, 12000)), least=least)[0].pay, (11000, 12000))

    def test_an_address_that_is_not_a_page_is_left_out(self):
        self.assertEqual(self.of(posting(1, url="javascript:alert(1)"), posting(2, url="")), [])

    def test_first_what_an_italian_can_read_then_the_rest_and_apprentices_last(self):
        rows = build_jobs.offers([(posting(1, "Koch", "A"), "de"), (posting(2, "Cook", "B"), "en"), (posting(3, "Azubi Koch", "C"), "en"),
                                  (posting(4, "Head cook", "B"), "en"), (posting(5, "Cuoco", "D"), "it")], "DE")
        self.assertEqual([o.title for o in build_jobs.arrange(rows)], ["Cuoco", "Head cook", "Cook", "Koch", "Azubi Koch"])

    def test_every_country_and_job_has_an_address_of_its_own(self):
        countries = [build_jobs.path_of(c) for c in build_jobs.COUNTRIES]
        jobs = [build_where.slug(j["it"]) for j in JOBS]
        self.assertEqual([k for k, n in Counter(countries + jobs).items() if n > 1], [])
        self.assertNotIn("index", countries + jobs)

    def test_the_first_job_of_each_area_is_in_the_list(self):
        self.assertEqual([first for _, first in jobs_page.AREAS], [j["it"] for j in JOBS if j["it"] in dict((f, a) for a, f in jobs_page.AREAS)])

    def test_the_pay_as_it_is_written(self):
        for pay, text in (((28000, 35000), "28.000–35.000 €"), ((32180, None), "da 32.200 €"), ((None, 50000), "fino a 50.000 €"), ((30000, 30000), "30.000 €"), (None, "")):
            self.assertEqual(jobs_page.pay_label(pay), text)


class Site(unittest.TestCase):
    """The site a feed makes: ten cooks in Germany, three in Switzerland, two in France, ten in Italy, nine nurses in Britain."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        root = Path(cls.tmp.name)
        feed, cls.out = root / "feed", root / "site"
        feed.mkdir()
        shards = {
            "DE": [posting(n, text=ENGLISH if n < 4 else GERMAN, pay=yearly(31000 + n * 100, 36000) if n < 6 else None, day=f"2026-12-{n + 1:02d}") for n in range(9)]
            + [posting(9, 'Cook <script>alert("x")</script> & more', 'Kantine "Neun" <b>')],
            "CH": [posting(20 + n, location="Zürich") for n in range(3)],
            "FR": [posting(30 + n, location="Paris") for n in range(2)],
            "IT": [posting(40 + n, "Cuoco", location="Milano") for n in range(10)],
            "GB": [posting(50 + n, "Registered nurse", location="London", text=ENGLISH) for n in range(9)],
        }
        for code, jobs in shards.items():
            write_json_gz(feed / f"jobs-{code}.json.gz", {"jobs": jobs})
        cls.index = {"version": 1, "generated": "2026-12-23T12:17:00Z", "postings": sum(map(len, shards.values())),
                     "countries": {c: {"jobs": len(j), "file": f"jobs-{c}.json.gz"} for c, j in shards.items()}}
        (feed / "index.json").write_text(json.dumps(cls.index), encoding="utf-8")
        build_web.build(cls.out, None, feed, "abroadway-test", "https://example.com")
        cls.pages = {p.relative_to(cls.out).as_posix(): p.read_text(encoding="utf-8") for p in sorted(cls.out.rglob("*.html"))}
        cls.jobs = {k: v for k, v in cls.pages.items() if k.startswith("lavoro/")}

    def test_a_page_for_each_job_country_and_both_from_three_offers_up(self):
        self.assertEqual(set(self.jobs), {f"lavoro/{p}index.html" for p in (
            "", "cuoco/", "cuoco/germania/", "cuoco/svizzera/", "infermiere/", "infermiere/regno-unito/", "germania/", "svizzera/", "regno-unito/")})

    def test_search_engines_get_only_the_pages_with_enough_on_them(self):
        kept_out = {k for k, page in self.jobs.items() if build_web.NOINDEX in page}
        self.assertIn("lavoro/cuoco/svizzera/index.html", kept_out, "three offers help who is here, not who searches")
        self.assertNotIn("lavoro/cuoco/germania/index.html", kept_out)
        self.assertNotIn("lavoro/index.html", kept_out)
        sitemap = (self.out / "sitemap.xml").read_text(encoding="utf-8")
        listed = dict(re.findall(r"<loc>https://example\.com([^<]*)</loc>(?:<lastmod>([^<]*)</lastmod>)?", sitemap))
        self.assertEqual(listed["/lavoro/cuoco/germania/"], "2026-12-23", "written anew from that night's feed")
        self.assertEqual(listed["/privacy"], "", "a build does not know when a committed page changed")
        for name, page in self.jobs.items():
            path = "/" + name.removesuffix("index.html")
            self.assertEqual(path in listed, name not in kept_out, name)
            self.assertEqual(f'<link rel="canonical" href="https://example.com{path}">' in page, name not in kept_out, name)

    def test_no_link_leads_nowhere(self):
        ids = {name: set(re.findall(r'id="([^"]+)"', page)) for name, page in self.pages.items()}
        for name, page in self.pages.items():
            if name.startswith(("lavoro/", "paesi/", "dove/")) or name in ("index.html", "404.html"):
                for link in re.findall(r"""<(?:a|link|img)\b[^>]*?(?:href|src)=["']([^"']+)["']""", page):
                    address = urlparse(urljoin(f"https://example.com/{name}", unescape(link).replace(build_site.SITE, "https://example.com")))
                    if address.netloc != "example.com":
                        continue
                    file = address.path.lstrip("/") + ("index.html" if address.path.endswith("/") else "")
                    self.assertTrue((self.out / file).is_file() or (self.out / f"{file}.html").is_file(), f"{name}: {link}")
                    if address.fragment and file.startswith("lavoro/"):
                        self.assertIn(address.fragment, ids[file], f"{name}: {link}")

    def test_the_committed_pages_lead_there_and_keep_no_mark(self):
        self.assertIn("href='lavoro/cuoco/'", self.pages["index.html"])
        self.assertIn('<a class="lnk" href="lavoro/">Offerte</a>', self.pages["index.html"])
        self.assertIn('<a class="lnk" href="../lavoro/">Offerte</a>', self.pages["dove/index.html"])
        self.assertIn(f'href="{build_site.SITE}/lavoro/"', self.pages["404.html"])
        self.assertIn("href='../lavoro/cuoco/germania/'", self.pages["paesi/germania.html"])
        self.assertNotIn("lavoro/", self.pages["paesi/austria.html"], "nobody hires there tonight")
        self.assertNotIn("lavoro/", self.pages["index.en.html"], "the pages are in Italian")
        for name, page in self.pages.items():
            self.assertNotIn("<!-- lavoro:", page, name)

    def test_the_comparison_knows_which_pages_there_are(self):
        where = json.loads((self.out / "app" / "feed" / "where.json").read_text(encoding="utf-8"))
        cook = next(j for j in where["jobs"] if j["it"][0] == "cuoco")
        self.assertEqual({c for c, cell in cook["in"].items() if cell.get("page")}, {"DE", "CH"})
        self.assertEqual(where["pages"], {"CH": "svizzera", "DE": "germania", "GB": "regno-unito"})

    def test_what_a_page_says(self):
        page = unescape(self.jobs["lavoro/cuoco/germania/index.html"])
        self.assertIn("<h1>Cuoco in Germania</h1>", page)
        self.assertIn("10 offerte aperte, trovate il 23 dicembre 2026", page)
        self.assertIn("31.000–36.000\u00a0€", page)
        self.assertIn("40%", page, "four texts out of ten are in English")
        self.assertIn(f"+{PAY['countries']['DE']['groups']['5']['vs']}%", page)
        self.assertIn("../../../paesi/germania.html", page)
        self.assertIn('href="../../../app/?lang=it#job=cuoco&to=DE"', page)
        self.assertIn("Serve un permesso di lavoro", self.jobs["lavoro/infermiere/regno-unito/index.html"])
        self.assertNotIn("Serve un permesso di lavoro", page)

    def test_what_an_employer_writes_stays_text(self):
        page = self.jobs["lavoro/cuoco/germania/index.html"]
        self.assertIn("&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; &amp; more", page)
        self.assertIn("Kantine &quot;Neun&quot; &lt;b&gt;", page)

    def test_nothing_runs_and_nothing_comes_from_elsewhere(self):
        for name, page in self.jobs.items():
            policy = re.search(r'Content-Security-Policy" content="([^"]+)"', page)[1]
            self.assertIn("default-src 'none'", policy, name)
            self.assertNotIn("script-src", policy, name)
            self.assertIn("img-src 'self' https://abroadway-test.goatcounter.com/count", policy, name)
            self.assertEqual(re.findall(r"<script(?! type=\"application/ld\+json\")", page), [], name)
            self.assertNotRegex(page, r"\sstyle=|<style|\son\w+=", name)

    def test_the_trail_for_search_engines_is_the_one_people_see(self):
        for name, page in self.jobs.items():
            trail = json.loads(re.search(r'<script type="application/ld\+json">(.+?)</script>', page)[1])
            self.assertEqual(trail["@type"], "BreadcrumbList", "a page that lists many jobs must not call itself one: no JobPosting")
            self.assertEqual(trail["itemListElement"][-1]["item"], f"{build_site.SITE}/{name.removesuffix('index.html')}", name)

    def test_titles_and_descriptions_differ(self):
        for what in (r"<title>([^<]+)</title>", r'<meta name="description" content="([^"]+)"'):
            said = [re.search(what, page)[1] for page in self.jobs.values()]
            self.assertEqual(len(said), len(set(said)), what)

    def test_a_language_in_the_list_has_an_italian_name(self):
        languages = {lang for spoken in build_where.COUNTRY_LANGUAGES.values() for lang in spoken}
        self.assertLessEqual(languages, set(jobs_page.SPOKEN))


class WithoutAFeed(unittest.TestCase):
    def test_there_are_no_pages_and_no_links_to_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            build_web.build(out, None, None)
            self.assertFalse((out / "lavoro").exists())
            for page in out.rglob("*.html"):
                self.assertNotRegex(page.read_text(encoding="utf-8"), r'<!-- lavoro:|href="[^"#]*lavoro/', page.name)

    def test_the_committed_pages_keep_the_places(self):
        kept = {p.relative_to(build_web.DOCS).as_posix(): jobs_links.PLACE.findall(p.read_text(encoding="utf-8")) for p in build_web.DOCS.rglob("*.html")}
        kept = {k: v for k, v in kept.items() if v}
        guides = {f"paesi/{g['slug']}.html": [g["country"]] for g in build_site.load_guides()[1]}
        self.assertEqual(kept, {"index.html": ["nav", "home"], "dove/index.html": ["nav"], "404.html": ["missing"], **guides})


if __name__ == "__main__":
    unittest.main()
