"""`jsa mcp`: the protocol (jsa/mcp.py), the three tools (jsa/mcp_tools.py), the feed they read (jsa/public_feed.py) and
the file Claude Desktop opens (tools/build_bundle.py).

No network: the "site" is a dictionary of files, on the synthetic ESCO of tests/esco_fixture.py.
"""

import gzip
import io
import json
import logging
import os
import signal
import subprocess
import sys
import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path
from unittest import mock

from jsa import __version__
from jsa.mcp import HANDSHAKE, STATELESS, SUPPORTED, Server, problem, serve
from jsa.mcp_tools import TOOLS, Asked, Cancelled, ToolError, Tools, city_names
from jsa.public_feed import RECHECK, PublicFeed
from jsa.util import FetchError
from jsa.worth import worth
from tests import esco_fixture

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_bundle  # noqa: E402
import build_web  # noqa: E402

SITE = "https://site.test/"
CLIENT = {"io.modelcontextprotocol/protocolVersion": STATELESS, "io.modelcontextprotocol/clientCapabilities": {}}


def posting(number, title, country, text="", **more):
    return {"id": f"j{number}", "source": "greenhouse", "company": f"Company {number}", "title": title,
            "url": f"https://example.org/{number}", "location": "Berlin, de" if country == "DE" else "Milano, Italy",
            "country": country, "remote": "no", "posted_at": "2026-12-01", "verified": "2026-12-08", "description": text, **more}


GERMAN = "Fließende Deutschkenntnisse (C1) sind erforderlich. Sie beraten unsere Führungskräfte zum Arbeitsrecht und betreuen die Mitarbeiter."
JOBS = {
    "DE": [posting(1, "HR Advisor", "DE", "You will advise managers on labour law and HR policy, in an English-speaking team."),
           posting(2, "Personalreferent (m/w/d)", "DE", text_in=0, location="München, Bayern"),
           posting(3, "Software Engineer", "DE", "You will write Python and SQL."),
           posting(5, "HR Officer", "DE", "You will look after the people of the company and its payroll.", posted_at="2026-06-01",
                   pay={"currency": "EUR", "low": 50000, "high": 60000, "period": "year", "annual_low_eur": 50000,
                        "annual_high_eur": 60000})],
    "IT": [posting(6, "HR Advisor", "IT", "You will advise managers on labour law.")],
    "remote": [posting(4, "Human Resources Officer", "", "You will work from home on labour law and HR policy.",
                       remote="remote", location="Remote, Europe")],
}
WHERE = {"generated": "2026-12-08", "year": 2022, "free": ["DE", "IT"],
         "countries": {"DE": {"groups": {"OC2": {"net": 40000, "worth": 38000, "vs": 20}}},
                       "GB": {"groups": {"OC2": {"net": 42000, "worth": 36000, "vs": 14}}},
                       "IT": {"groups": {"OC2": {"net": 32000, "worth": 32000, "vs": 0}}}},
         "jobs": [{"it": ["addetto-hr", "Addetto HR"], "en": ["hr-officer", "HR officer"], "also": ["risorse umane"],
                   "codes": ["2423.3"], "search": {"en": "human resources officer"}, "group": "OC2", "best": "DE",
                   "in": {"DE": {"n": 30, "r": 40, "p": 70}, "IT": {"n": 90, "r": 100}, "GB": {"n": 50, "r": 100}}},
                  {"it": ["infermiere", "Infermiere"], "en": ["nurse", "Nurse"], "also": [], "codes": ["2221.1"], "regulated": True,
                   "search": {"en": "nurse"}, "group": "OC2", "best": "", "in": {"DE": {"n": 2}}}]}


class Site:
    """The files of one night, and which of them were asked for."""

    def __init__(self, generated="2026-12-08", jobs=None):
        jobs = JOBS if jobs is None else jobs
        zipped = lambda data: gzip.compress(json.dumps(data).encode())  # noqa: E731
        self.files = {"index.json": json.dumps({"generated": generated, "postings": sum(map(len, jobs.values())),
                                                "countries": {c: {"jobs": len(js)} for c, js in jobs.items()}}).encode(),
                      "where.json": json.dumps(WHERE).encode(),
                      "texts/0.json.gz": zipped({"texts": {"j2": {"text": GERMAN, "cut": True}}}),
                      **{f"jobs-{c}.json.gz": zipped({"generated": generated, "jobs": js}) for c, js in jobs.items()}}
        self.asked = []

    def get(self, url):
        name = url.removeprefix(SITE + "app/feed/")
        self.asked.append(name)
        if name not in self.files:
            raise FetchError(f"{url} -> HTTP 404", status=404)
        return self.files[name]


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        logging.disable(logging.WARNING)
        self.addCleanup(logging.disable, logging.NOTSET)
        self.cache = Path(folder.name) / "feed"
        self.site = Site()
        self.now = 1_000.0
        self.feed = PublicFeed(self.cache, SITE, lambda url: self.site.get(url), lambda: self.now)
        self.tools = Tools(self.feed, esco_fixture.packed(), today=lambda: date(2026, 12, 8))

    def search(self, job="HR officer", **more):
        return self.tools.search_jobs({"job": job, **more}, Asked())

    @staticmethod
    def ids(found):
        return {j["id"] for j in found["jobs"]} if "jobs" in found else set()


class Searching(Case):
    def test_finds_the_job_in_the_language_of_each_country(self):
        found = self.search()
        self.assertEqual(found["read_as"], "human resources officer")
        self.assertEqual(self.ids(found), {"DE-j1", "DE-j2", "DE-j5", "IT-j6", "remote-j4"})
        self.assertEqual(found["found_by_country"], {"DE": 3, "IT": 1, "remote": 1})
        self.assertEqual(found["feed"], {"date": "2026-12-08", "postings": 6})

    def test_a_title_in_any_language(self):
        self.assertEqual(self.ids(self.search("Personalreferentin")), self.ids(self.search()))

    def test_countries_in_and_out(self):
        self.assertEqual(self.ids(self.search(countries=["it"], remote="no")), {"IT-j6"})
        self.assertNotIn("IT-j6", self.ids(self.search(exclude_countries=["IT"])))
        with self.assertRaisesRegex(ToolError, "No postings from XX.*DE, IT"):
            self.search(countries=["XX", "DE"])
        with self.assertRaisesRegex(ToolError, "excluded"):
            self.search(countries=["DE"], exclude_countries=["DE"])

    def test_what_a_posting_requires_is_said_until_the_person_is_known(self):
        asks = {j["id"]: j.get("asks") for j in self.search()["jobs"]}
        self.assertEqual(asks["DE-j2"], ["requires German at about C1"])
        known = self.search(languages=[{"code": "en", "level": "C1"}])
        self.assertNotIn("DE-j2", self.ids(known))
        self.assertEqual(known["left_out"], {"requires a language the person does not speak well enough": 1})
        self.assertIn("DE-j2", self.ids(self.search(languages=[{"code": "de", "level": "C2"}])))

    def test_filters_say_how_many_they_left_out(self):
        paid = self.search(min_pay_eur=55000)
        self.assertEqual((self.ids(paid), paid["left_out"]), ({"DE-j5"}, {"lower pay, or none stated": 4}))
        self.assertEqual(paid["jobs"][0]["pay_eur_a_year"], [50000, 60000])
        same = worth("DE", 50000, 60000)
        self.assertEqual(paid["jobs"][0]["gross_pay_in_italy_that_buys_the_same_eur"], [same["low"], same["high"]])
        self.assertNotIn("DE-j5", self.ids(self.search(posted_within_days=30)))
        self.assertEqual(self.ids(self.search(written_in=["de"])), {"DE-j2"})
        self.assertEqual(self.ids(self.search(remote="only")), {"remote-j4"})
        self.assertNotIn("remote-j4", self.ids(self.search(remote="no")))

    def test_a_city_by_any_of_its_names(self):
        for name in ("Monaco di Baviera", "Munich", "münchen"):
            self.assertEqual(self.ids(self.search(city=name)), {"DE-j2"}, name)
        self.assertEqual(city_names("Smallville"), {"smallville"})

    def test_nothing_found_is_said_as_zero(self):
        found = self.search("nurse")
        self.assertEqual(found["found"], 0)
        self.assertNotIn("jobs", found)

    def test_a_title_nobody_knows(self):
        with self.assertRaisesRegex(ToolError, "\"astronaut\" is not a job title.*English one"):
            self.search("astronaut")
        self.assertEqual(self.tools._holding("a tax astronaut"), ["tax advisor"])

    def test_the_closest_title_is_searched_and_said(self):
        found = self.search("human resources")
        self.assertEqual(found["read_as"], "human resources officer")
        self.assertIn("no occupation's name: the closest one was searched", found["notes"][0])

    def test_the_next_page_searches_nothing_again(self):
        first = self.search(limit=2)
        before = list(self.site.asked)
        second = self.search(limit=2, offset=2)
        self.assertEqual((first["showing"], second["showing"]), ("1 to 2", "3 to 4"))
        self.assertFalse(self.ids(first) & self.ids(second))
        self.assertEqual(self.site.asked, before)

    def test_a_remote_job_of_no_country_comes_with_a_warning(self):
        self.assertIn("may hire only in some", self.search()["notes"][0])
        self.assertNotIn("notes", self.search(remote="no"))

    def test_the_country_is_said_once(self):
        self.assertEqual({j["id"]: j["location"] for j in self.search()["jobs"]}["DE-j1"], "Berlin")

    def test_a_country_that_cannot_be_read_is_named(self):
        del self.site.files["jobs-IT.json.gz"]
        self.assertIn("The postings of IT could not be fetched and are not counted.", self.search()["notes"])
        self.site = Site()          # and asked for again the next time
        self.assertIn("IT-j6", self.ids(self.search(limit=20, skills=["payroll"])))

    def test_only_what_is_needed_is_fetched_and_never_what_was_asked(self):
        self.search(countries=["IT"], remote="no", city="Milano", skills=["payroll"])
        self.assertEqual(sorted(set(self.site.asked)), ["index.json", "jobs-IT.json.gz", "where.json"])

    def test_a_search_no_longer_wanted_stops(self):
        with self.assertRaises(Cancelled):
            self.tools.search_jobs({"job": "HR officer"}, Asked(dropped=lambda: True))


class Reading(Case):
    def test_a_posting_in_full(self):
        job = self.tools.get_job({"id": "DE-j1"}, Asked())
        self.assertTrue(job["text_by_the_employer"].startswith("You will advise managers"))
        self.assertEqual((job["posted_days_ago"], job["last_seen_open"], job["url"]), (7, "2026-12-08", "https://example.org/1"))

    def test_a_text_kept_apart_is_fetched_and_a_cut_is_said(self):
        job = self.tools.get_job({"id": "DE-j2"}, Asked())
        self.assertEqual(job["text_by_the_employer"], GERMAN)
        self.assertIn("The text is cut here", job["notes"][0])

    def test_a_posting_without_its_text_says_where_it_is(self):
        del self.site.files["texts/0.json.gz"]
        job = self.tools.get_job({"id": "DE-j2"}, Asked())
        self.assertNotIn("text_by_the_employer", job)
        self.assertIn("on the employer's page", job["notes"][0])

    def test_a_posting_that_is_gone(self):
        for unknown in ("DE-nothere", "XX-j1"):
            with self.assertRaises(ToolError):
                self.tools.get_job({"id": unknown}, Asked())


class Comparing(Case):
    def compare(self, job):
        return self.tools.compare_countries({"job": job}, Asked())

    def test_the_figures_of_the_page(self):
        for name in ("HR officer", "addetto hr", "Risorse Umane"):
            found = self.compare(name)
            self.assertEqual((found["job"], found["best_country"]), ("HR officer", "DE"), name)
        self.assertEqual(found["countries"][0], {
            "country": "DE", "points": 70, "average_net_pay_eur": 40000, "worth_at_italian_prices_eur": 38000,
            "worth_compared_with_italy_percent": 20, "open_postings": 30, "written_in_english_or_italian_percent": 40})
        self.assertTrue(next(c for c in found["countries"] if c["country"] == "GB")["eu_citizens_need_a_permit"])

    def test_no_best_country_is_said(self):
        found = self.compare("nurse")
        self.assertEqual(found["best_country"], "none")
        self.assertTrue(any("recognised" in line for line in found["how_to_read"]))
        self.assertNotIn("", found["how_to_read"])

    def test_a_job_not_compared(self):
        with self.assertRaisesRegex(ToolError, "not one of the 2 jobs"):
            self.compare("astronaut")

    def test_no_figures_on_the_site(self):
        del self.site.files["where.json"]
        with self.assertRaisesRegex(ToolError, "not on the site"):
            self.compare("nurse")


class Fetching(Case):
    def test_the_site_is_asked_again_after_an_hour(self):
        self.assertTrue(self.feed.refresh())
        self.now += RECHECK - 1
        self.assertFalse(self.feed.refresh())
        self.assertEqual(self.site.asked, ["index.json"])
        self.now += 1
        self.assertFalse(self.feed.refresh(), "asked, and the same feed is there")
        self.assertEqual(self.site.asked, ["index.json"] * 2)

    def test_a_new_night_is_searched_and_the_oldest_dropped(self):
        self.search()
        for day in ("2026-12-09", "2026-12-10"):
            self.site = Site(day, {"DE": [posting(9, "HR Advisor", "DE", "You will advise managers.")]})
            self.now += RECHECK
            self.assertEqual(self.ids(self.search()), {"DE-j9"})
        self.assertEqual(sorted(p.name[:10] for p in self.cache.iterdir()), ["2026-12-09", "2026-12-10"])

    def test_without_a_connection_the_last_feed_is_used_and_said(self):
        self.search()
        self.site.files = {}
        again = PublicFeed(self.cache, SITE, self.site.get)
        found = Tools(again, esco_fixture.packed()).search_jobs({"job": "HR officer"}, Asked())
        self.assertEqual(found["found"], 5)
        self.assertIn("The site could not be reached: this is the feed of 2026-12-08, fetched before.", found["notes"])

    def test_with_no_feed_at_all_it_is_an_error(self):
        self.site.files = {}
        with self.assertRaisesRegex(FetchError, "none was fetched before"):
            self.feed.refresh()

    def test_a_page_in_place_of_the_feed_is_not_taken_for_one(self):
        for body in (b"<html>", b"[]", b'{"generated": "2026-12-08"}', b'{"generated": "../../x", "countries": {"DE": {}}}'):
            self.site.files["index.json"] = body
            with self.assertRaises(FetchError):
                self.feed.refresh()
        self.assertFalse(self.cache.exists() and any(self.cache.iterdir()))

    def test_no_name_from_outside_becomes_a_path(self):
        self.feed.refresh()
        self.assertEqual(self.feed.fetch_shards(["../../etc", "de"]), [])
        self.assertEqual(self.site.asked, ["index.json"])


class Protocol(Case):
    def setUp(self):
        super().setUp()
        self.sent = []
        self.server = Server(self.tools, self.sent.append)

    def ask(self, method, params=None, asked=1):
        self.sent.clear()
        self.server.handle({"jsonrpc": "2.0", "id": asked, "method": method, **({} if params is None else {"params": params})})
        return self.sent[-1]

    def call(self, name, arguments, **meta):
        return self.ask("tools/call", {"name": name, "arguments": arguments, "_meta": meta})

    def test_the_handshake_settles_on_a_version_both_know(self):
        for wanted, given in ((HANDSHAKE[-1], HANDSHAKE[-1]), (HANDSHAKE[0], HANDSHAKE[0]), ("1999-01-01", HANDSHAKE[0])):
            result = self.ask("initialize", {"protocolVersion": wanted, "capabilities": {}, "clientInfo": {}})["result"]
            self.assertEqual(result["protocolVersion"], given)
        self.assertEqual(result["serverInfo"]["version"], __version__)
        self.assertNotIn("resultType", self.ask("tools/list")["result"])
        self.assertEqual(self.ask("ping")["result"], {})

    def test_the_revision_without_a_handshake(self):
        found = self.ask("server/discover", {"_meta": CLIENT})["result"]
        self.assertEqual((found["resultType"], found["supportedVersions"]), ("complete", list(SUPPORTED)))
        listed = self.ask("tools/list", {"_meta": CLIENT})["result"]
        self.assertEqual((listed["resultType"], listed["cacheScope"]), ("complete", "public"))
        self.assertEqual(listed["_meta"]["io.modelcontextprotocol/serverInfo"]["name"], "abroadway")
        self.assertEqual(self.ask("ping", {"_meta": CLIENT})["error"]["code"], -32601)
        self.assertEqual(self.ask("server/discover")["error"]["code"], -32602)
        self.assertEqual(self.ask("tools/list", {"_meta": {k: v for k, v in CLIENT.items() if "Cap" not in k}})["error"]["code"], -32602)
        wrong = self.ask("tools/list", {"_meta": {**CLIENT, "io.modelcontextprotocol/protocolVersion": "2030-01-01"}})["error"]
        self.assertEqual((wrong["code"], wrong["data"]["requested"]), (-32022, "2030-01-01"))

    def test_a_search_and_how_it_is_going(self):
        answer = self.call("search_jobs", {"job": "HR officer", "city": None}, progressToken="t")
        found = json.loads(answer["result"]["content"][0]["text"])
        self.assertEqual((answer["result"]["isError"], found["found"]), (False, 5))
        steps = [m["params"] for m in self.sent[:-1]]
        self.assertEqual([s["progress"] for s in steps], list(range(1, len(steps) + 1)))
        self.assertEqual({s["progressToken"] for s in steps}, {"t"})
        self.assertEqual(steps[0]["message"], "Looking for the latest feed")

    def test_what_the_assistant_can_put_right_comes_back_as_an_answer(self):
        for arguments, said in (({}, "must have job"), ({"job": "x"}, "Job must have 2 to 120 characters"),
                                ({"job": "nurse", "countries": ["Germany"]}, "two-letter country code"),
                                ({"job": "nurse", "limit": 500}, "Limit must be between 1 and 25"),
                                ({"job": "nurse", "limit": True}, "Limit must be an integer"),
                                ({"job": "nurse", "company": "x"}, "Company: no such argument"),
                                ({"job": "nurse", "remote": "yes"}, "one of any, only, no"),
                                ({"job": "nurse", "languages": [{"code": "en", "level": "good"}]}, "must be one of"),
                                ({"job": "nurse", "countries": ["XX"]}, "No postings from XX")):
            result = self.call("search_jobs", arguments)["result"]
            self.assertTrue(result["isError"], arguments)
            self.assertIn(said, result["content"][0]["text"])

    def test_what_it_cannot_is_an_error_and_the_next_request_is_answered(self):
        self.assertEqual(self.call("apply", {})["error"]["code"], -32602)
        self.assertEqual(self.ask("resources/list")["error"]["code"], -32601)
        self.assertEqual(self.ask("tools/list", [])["error"]["code"], -32602)
        with mock.patch.object(self.tools, "get_job", side_effect=RuntimeError("a bug")), self.assertLogs("jsa", "ERROR"):
            self.assertEqual(self.call("get_job", {"id": "DE-j1"})["error"]["code"], -32603)
        self.assertFalse(self.call("get_job", {"id": "DE-j1"})["result"]["isError"])

    def test_with_no_connection_the_assistant_is_told(self):
        self.site.files = {}
        result = self.call("get_job", {"id": "DE-j1"})["result"]
        self.assertTrue(result["isError"])
        self.assertIn("cannot be reached", result["content"][0]["text"])

    def test_notifications_get_no_answer(self):
        self.server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertEqual(self.sent, [])
        self.server.handle([])
        self.assertEqual(self.sent[0]["error"]["code"], -32600)

    def test_lines_in_and_lines_out(self):
        said = [b"not json", b"", json.dumps({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 7}}).encode(),
                json.dumps({"jsonrpc": "2.0", "id": 7, "method": "tools/call",
                            "params": {"name": "search_jobs", "arguments": {"job": "HR officer"}}}).encode(),
                json.dumps({"jsonrpc": "2.0", "id": 8, "method": "ping"}).encode()]
        out = io.BytesIO()
        serve(self.tools, io.BytesIO(b"\n".join(said) + b"\n"), out)
        answers = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([(a["id"], a.get("error", {}).get("code")) for a in answers], [(None, -32700), (8, None)])

    @unittest.skipIf(os.name == "nt", "signals")
    def test_a_client_that_interrupts_it_leaves_no_crash(self):
        code = "import sys; print('up', file=sys.stderr, flush=True); from jsa.mcp import start; start()"
        with subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              cwd=ROOT) as running:
            running.stdin.write(b'{"jsonrpc":"2.0","id":1,"method":"ping"}\n')
            running.stdin.flush()
            self.assertIn(b'"id":1', running.stdout.readline())
            running.send_signal(signal.SIGINT)
            self.assertEqual(running.wait(20), 0, running.stderr.read().decode())

    def test_the_tools_say_what_they_are(self):
        for tool in TOOLS:
            self.assertRegex(tool["name"], r"^[a-z_]{1,64}$")
            self.assertTrue(tool["annotations"]["readOnlyHint"] and not tool["annotations"]["destructiveHint"])
            self.assertTrue(tool["annotations"]["title"])
            self.assertEqual(problem(tool["inputSchema"], {}), f"the arguments must have {tool['inputSchema']['required'][0]}")


class Bundle(unittest.TestCase):
    """abroadway.mcpb: a server that starts with nothing of this repository at hand."""

    @classmethod
    def setUpClass(cls):
        cls.raw = build_bundle.bundle()
        cls.zip = zipfile.ZipFile(io.BytesIO(cls.raw))

    def test_the_same_code_is_the_same_file(self):
        self.assertEqual(self.raw, build_bundle.bundle())

    def test_the_manifest(self):
        manifest = json.loads(self.zip.read("manifest.json"))
        self.assertEqual((manifest["version"], manifest["server"]["type"]), (__version__, "uv"))
        self.assertIn(f'version = "{__version__}"', self.zip.read("pyproject.toml").decode())
        self.assertEqual([t["name"] for t in manifest["tools"]], [t["name"] for t in TOOLS])
        self.assertLessEqual({manifest["icon"], manifest["server"]["entry_point"], "LICENSE"}, set(self.zip.namelist()))
        self.assertTrue((ROOT / manifest["documentation"].partition("/blob/main/")[2]).is_file())

    def test_it_starts_on_its_own(self):
        with tempfile.TemporaryDirectory() as folder:
            self.zip.extractall(folder)
            env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"} | {"HOME": folder, "USERPROFILE": folder}
            asked = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n"
            ran = subprocess.run([sys.executable, str(Path(folder) / "server.py")], input=asked.encode(), capture_output=True,
                                 cwd=folder, env=env, timeout=60, check=False)
        self.assertEqual(len(json.loads(ran.stdout)["result"]["tools"]), len(TOOLS), ran.stderr.decode())

    def test_the_browser_does_not_download_the_server(self):
        names = zipfile.ZipFile(io.BytesIO(build_web.engine_zip())).namelist()
        self.assertIn("jsa/web.py", names)
        self.assertFalse([n for n in names if "mcp" in n or "public_feed" in n or n.startswith("jsa/cli/")])


if __name__ == "__main__":
    unittest.main()
