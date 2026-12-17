"""The site's own address: one domain in jsa/public_site.py and wrangler.jsonc, and everything the build writes with it."""

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_site  # noqa: E402
import build_web  # noqa: E402
import legal  # noqa: E402
import live_check  # noqa: E402

from jsa import public_site  # noqa: E402

DOCS = ROOT / "docs"


def jsonc(text: str) -> dict:
    """wrangler.jsonc as data: // comments dropped wherever they are outside a string."""
    out, in_string, i = [], False, 0
    while i < len(text):
        ch = text[i]
        if in_string:
            out.append(ch)
            if ch == "\\":
                out.append(text[i + 1])
                i += 1
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
            out.append(ch)
        elif text.startswith("//", i):
            while i < len(text) and text[i] != "\n":
                i += 1
            continue
        else:
            out.append(ch)
        i += 1
    return json.loads("".join(out))


class OneDomain(unittest.TestCase):

    def test_wrangler_routes_the_domain_public_site_names(self):
        config = jsonc((ROOT / "wrangler.jsonc").read_text(encoding="utf-8"))
        routes = config.get("routes", [])
        if not public_site.DOMAIN:
            self.assertEqual(routes, [], "wrangler.jsonc routes a domain that jsa/public_site.py does not name")
            return
        self.assertEqual(routes, [{"pattern": public_site.DOMAIN, "custom_domain": True},
                                  {"pattern": f"www.{public_site.DOMAIN}", "custom_domain": True}])

    def test_wrangler_serves_the_build_with_its_404_and_keeps_no_logs(self):
        config = jsonc((ROOT / "wrangler.jsonc").read_text(encoding="utf-8"))
        self.assertEqual(config["assets"]["directory"], "./_site")
        self.assertEqual(config["assets"]["not_found_handling"], "404-page")
        self.assertEqual(config["assets"]["html_handling"], "auto-trailing-slash")
        self.assertIs(config["observability"]["enabled"], False)
        self.assertNotIn("main", config, "a Worker script would make every request count against the free limit")

    def test_the_domain_is_a_bare_hostname(self):
        if public_site.DOMAIN:
            self.assertRegex(public_site.DOMAIN, r"^[a-z0-9-]+(\.[a-z0-9-]+)+$")
            self.assertFalse(public_site.DOMAIN.startswith("www."))
            self.assertEqual(public_site.SITE, f"https://{public_site.DOMAIN}")
        else:
            self.assertEqual(public_site.SITE, public_site.PAGES)

    def test_page_paths_are_what_both_hosts_serve_without_a_redirect(self):
        self.assertEqual(public_site.page_path("index.html"), "/")
        self.assertEqual(public_site.page_path("app/index.html"), "/app/")
        self.assertEqual(public_site.page_path("privacy.html"), "/privacy")
        self.assertEqual(public_site.page_path("paesi/germania.html"), "/paesi/germania")
        self.assertEqual(public_site.url("index.en.html"), public_site.SITE + "/index.en")
        self.assertEqual(public_site.url("app/build.json"), public_site.SITE + "/app/build.json")


class Addresses(unittest.TestCase):

    def setUp(self):
        self.out = Path(tempfile.mkdtemp())
        page = ('<!doctype html>\n<html lang="{lang}"><head><title>t</title>\n'
                '<link rel="alternate" hreflang="{other}" href="{href}">\n</head><body></body></html>')
        (self.out / "index.html").write_text(page.format(lang="it", other="en", href="index.en.html"), encoding="utf-8")
        (self.out / "index.en.html").write_text(page.format(lang="en", other="it", href="index.html"), encoding="utf-8")
        (self.out / "paesi").mkdir()
        (self.out / "paesi" / "germania.html").write_text(
            '<html lang="it"><head></head><body><a href="../privacy.html">p</a></body></html>', encoding="utf-8")
        (self.out / "404.html").write_text("<html><head></head><body></body></html>", encoding="utf-8")
        (self.out / "social-preview.html").write_text("<html><head></head><body></body></html>", encoding="utf-8")
        self.site = "https://example.com"
        self.listed = build_web.addresses(self.out, self.site)

    def read(self, rel: str) -> str:
        return (self.out / rel).read_text(encoding="utf-8")

    def test_each_page_says_its_own_address(self):
        self.assertIn('<link rel="canonical" href="https://example.com/">', self.read("index.html"))
        self.assertIn('<meta property="og:url" content="https://example.com/">', self.read("index.html"))
        self.assertIn('<link rel="canonical" href="https://example.com/paesi/germania">', self.read("paesi/germania.html"))

    def test_the_other_language_and_itself_as_full_addresses(self):
        home = self.read("index.html")
        self.assertIn('<link rel="alternate" hreflang="en" href="https://example.com/index.en">', home)
        self.assertIn('<link rel="alternate" hreflang="it" href="https://example.com/">', home)
        english = self.read("index.en.html")
        self.assertIn('<link rel="alternate" hreflang="it" href="https://example.com/">', english)
        self.assertIn('<link rel="alternate" hreflang="en" href="https://example.com/index.en">', english)
        self.assertNotIn("hreflang", self.read("paesi/germania.html"), "a page with one language names none")

    def test_the_sitemap_lists_the_pages_for_people_home_first(self):
        self.assertEqual(self.listed, ["https://example.com/", "https://example.com/index.en",
                                       "https://example.com/paesi/germania"])
        sitemap = self.read("sitemap.xml")
        self.assertEqual(re.findall(r"<loc>([^<]+)</loc>", sitemap), self.listed)
        self.assertNotIn("404", sitemap)
        self.assertNotIn("social-preview", self.read("404.html") + sitemap)
        self.assertNotIn("canonical", self.read("404.html"))
        self.assertEqual(self.read("robots.txt"), "User-agent: *\nAllow: /\n\nSitemap: https://example.com/sitemap.xml\n")

    def test_a_page_that_already_names_its_address_is_a_mistake(self):
        with self.assertRaises(build_web.BuildError):
            build_web.addresses(self.out, self.site)


class NotFound(unittest.TestCase):

    def test_committed_page_is_what_build_site_writes(self):
        self.assertEqual((DOCS / "404.html").read_text(encoding="utf-8"), build_site.not_found_page(),
                         "docs/404.html is stale: run python3 tools/build_site.py")

    def test_it_works_at_any_depth_and_stays_out_of_search(self):
        page = build_site.not_found_page()
        self.assertIn('<meta name="robots" content="noindex">', page)
        self.assertNotIn("<script", page)
        relative = [h for h in re.findall(r'(?:href|src)="([^"]+)"', page) if not h.startswith(("https://", "#"))]
        self.assertEqual(relative, [], "a relative link breaks when the page answers for /a/b/c")
        self.assertNotIn("url(fonts/", page)
        self.assertIn(f"url({public_site.SITE}/fonts/archivo-latin.woff2)", page)
        self.assertIn('lang="en"', page, "the English half says it is English")


class Hosting(unittest.TestCase):

    def test_until_the_domain_github_pages_alone(self):
        with mock.patch.object(public_site, "DOMAIN", ""):
            for lang in ("it", "en"):
                said = " ".join(legal.hosting(lang))
                self.assertIn("GitHub Pages", said)
                self.assertNotIn("Cloudflare", said)

    def test_with_the_domain_cloudflare_says_what_it_sees(self):
        with mock.patch.object(public_site, "DOMAIN", "example.com"), mock.patch.object(legal, "CONTACT", ""):
            it, en = legal.hosting("it"), legal.hosting("en")
            self.assertEqual(len(it), len(en))
            for said in (" ".join(it), " ".join(en)):
                self.assertIn("example.com", said)
                self.assertIn("Cloudflare", said)
                self.assertIn(legal.CLOUDFLARE_PRIVACY, said)
                self.assertIn("Data Privacy Framework", said)
                self.assertIn("GitHub Pages", said, "the copy on GitHub Pages is still a host")
                self.assertNotIn("inoltro", said)
            self.assertEqual([re.findall(r'href="([^"]+)"', p) for p in it], [re.findall(r'href="([^"]+)"', p) for p in en])

    def test_mail_on_the_domain_says_it_is_forwarded(self):
        with mock.patch.object(public_site, "DOMAIN", "example.com"), \
                mock.patch.object(legal, "CONTACT", "ciao@example.com"):
            self.assertIn("inoltro email di Cloudflare", " ".join(legal.hosting("it")))
            self.assertIn("email forwarding", " ".join(legal.hosting("en")))
        with mock.patch.object(public_site, "DOMAIN", "example.com"), \
                mock.patch.object(legal, "CONTACT", "someone@elsewhere.org"):
            self.assertNotIn("inoltro", " ".join(legal.hosting("it")))


LOG = """ ⛅️ wrangler 4.172.1
Uploaded job-search-agent (3.10 sec)
Deployed job-search-agent triggers (0.40 sec)
  https://job-search-agent.example-account.workers.dev
Current Version ID: 0f6c-example
"""


class LiveCheck(unittest.TestCase):

    def site(self, build_id: str, missing: int = 404):
        def get(url: str):
            if url.endswith("/"):
                return 200, b"<title>Abroadway</title>"
            if "/app/build.json" in url:
                return 200, json.dumps({"id": build_id}).encode()
            return missing, "<title>Pagina non trovata: Abroadway</title>".encode()
        return get

    def test_the_address_is_the_domain_or_else_workers_dev(self):
        self.assertEqual(live_check.address(LOG, ""), "https://job-search-agent.example-account.workers.dev")
        self.assertEqual(live_check.address(LOG, "example.com"), "https://example.com")
        self.assertEqual(live_check.address("Deployed, no address printed", ""), "")

    def test_this_build_is_live(self):
        self.assertEqual(live_check.checks("https://example.com", "abc", self.site("abc")), [])

    def test_an_older_build_or_a_soft_404_is_not(self):
        wrong = live_check.checks("https://example.com", "abc", self.site("old", missing=200))
        self.assertEqual(len(wrong), 2)
        self.assertIn("build old, not abc", wrong[0])
        self.assertIn("answered 200", wrong[1])

    def test_it_tries_again_and_says_what_is_wrong(self):
        out = Path(tempfile.mkdtemp())
        (out / "build.json").write_text(json.dumps({"id": "abc"}), encoding="utf-8")
        (out / "wrangler.log").write_text(LOG, encoding="utf-8")
        answers = iter([self.site("old"), self.site("abc")])
        current = {"get": next(answers)}
        waits = []

        def get(url):
            return current["get"](url)

        def sleep(seconds):
            waits.append(seconds)
            current["get"] = next(answers)

        argv = [str(out / "build.json"), "--deploy-log", str(out / "wrangler.log"), "--wait", "1"]
        with mock.patch.object(live_check, "DOMAIN", ""), mock.patch("sys.stdout"):
            self.assertEqual(live_check.main(argv, get=get, sleep=sleep), 0)
        self.assertEqual(waits, [1.0])
        with mock.patch.object(live_check, "DOMAIN", ""), mock.patch("sys.stderr"):
            self.assertEqual(live_check.main(argv + ["--tries", "2"], get=self.site("old"), sleep=lambda s: None), 1)
            self.assertEqual(live_check.main([str(out / "build.json"), "--tries", "1"], get=self.site("abc"),
                                             sleep=lambda s: None), 2)


if __name__ == "__main__":
    unittest.main()
