"""The nightly feed, built offline from fake boards: what is published, what is carried, what fails."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from jsa.esco import Esco
from jsa.feed import (DESCRIPTION_CHARS, TEXT_FAILURES, TEXTS_PER_FILE, FeedError, build, by_occupation, merge_state,
                      read_archive, read_json_gz, read_texts, shard_for, write_json_gz)
from jsa.models import Job
from jsa.score import job_title
from jsa.util import FetchError

RATES = ({"EUR": 1.0, "PLN": 4.0, "GBP": 0.8}, "test rates")


def job(company, title, location, country="", remote="unknown", description="", **kw):
    return Job(source="greenhouse", company=company, title=title, url="https://example.com/" + title.replace(" ", "-"),
               location=location, country=country, remote=remote, description=description, **kw)


BOARDS = [
    {"company": "Acme", "provider": "greenhouse", "handle": "acme"},
    {"company": "Borealis", "provider": "lever", "handle": "borealis"},
    {"company": "Cobalt", "provider": "ashby", "handle": "cobalt"},
]


def boards(night):
    """A fake fetch: what each board lists on a given night, or the error it raises."""
    def fetch(entry):
        listed = night[entry["handle"]]
        if isinstance(listed, Exception):
            raise listed
        return listed
    return fetch


class Feed(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)

    def night(self, name, listing, previous=None, today="2026-12-08", **kw):
        out = self.dir / name
        index = build(out, BOARDS, previous=previous, fetch=boards(listing), rates=RATES, today=today, **kw)
        return out, index

    def test_postings_by_country_with_pay_and_age(self):
        out, index = self.night("one", {
            "acme": [job("Acme", "HR Advisor", "Kraków, Poland", "PL",
                         description="Wynagrodzenie: 12 000 - 15 000 zł brutto/mies.", posted_at="2026-12-01"),
                     job("Acme", "Recruiter", "Austin, TX", "US")],
            "borealis": [job("Borealis", "People Partner", "Remote - Europe", remote="remote")],
            "cobalt": [],
        })
        self.assertEqual(sorted(index["countries"]), ["PL", "remote"])
        self.assertEqual((index["outside_europe"], index["boards"]), (1, {"ok": 2, "empty": 1, "error": 0}))
        posting = read_json_gz(out / "jobs-PL.json.gz")["jobs"][0]
        self.assertEqual(posting["pay"]["annual_low_eur"], 36000)          # 12,000 PLN x 12 at 4.0
        self.assertEqual((posting["fresh"]["age_days"], posting["verified"]), (7, "2026-12-08"))
        self.assertEqual(index["countries"]["PL"]["with_pay"], 1)
        sources = json.loads((out / "sources.json").read_text())["boards"]
        self.assertEqual(sources[0]["state"], "empty")                     # problems first

    def test_a_failed_board_is_a_state_and_its_postings_are_carried(self):
        first, _ = self.night("one", {
            "acme": [job("Acme", "HR Advisor", "Berlin, Germany", "DE")],
            "borealis": [job("Borealis", "People Partner", "Paris, France", "FR")],
            "cobalt": [job("Cobalt", "Analyst", "Madrid, Spain", "ES")],
        }, today="2026-12-07")
        second, index = self.night("two", {
            "acme": [job("Acme", "HR Advisor", "Berlin, Germany", "DE")],
            "borealis": TimeoutError("timed out"),
            "cobalt": [],
        }, previous=first)
        self.assertEqual(index["carried_over"], 1)                         # Borealis, unknown tonight
        self.assertEqual(index["changes"]["closed"], 1)                    # Cobalt's analyst is gone
        carried = read_json_gz(second / "jobs-FR.json.gz")["jobs"][0]
        self.assertEqual(carried["verified"], "2026-12-07")                # says when it was last seen
        sources = json.loads((second / "sources.json").read_text())["boards"]
        self.assertEqual((sources[0]["board"], sources[0]["state"]), ("lever/borealis", "error"))
        self.assertIn("timed out", sources[0]["error"])
        self.assertFalse((second / "jobs-ES.json.gz").exists())
        acme = read_json_gz(second / "jobs-DE.json.gz")["jobs"][0]
        self.assertEqual(acme["first_seen"], "2026-12-07")                 # first seen the night before

    def test_a_posting_over_a_year_old_is_left_out_and_counted(self):
        listing = {
            "acme": [job("Acme", "Old", "Paris", "FR", posted_at="2025-12-07"),
                     job("Acme", "A year to the day", "Paris", "FR", posted_at="2025-12-08"),
                     job("Acme", "No date", "Paris", "FR"),
                     job("Acme", "Odd date", "Paris", "FR", posted_at="last spring")],
            "borealis": [job("Borealis", "Ageing", "Lyon", "FR", posted_at="2025-12-08")], "cobalt": []}
        first, index = self.night("one", listing)
        titles = {p["title"] for p in read_json_gz(first / "jobs-FR.json.gz")["jobs"]}
        self.assertEqual(titles, {"A year to the day", "No date", "Odd date", "Ageing"})
        self.assertEqual((index["too_old"], index["changes"]["closed"]), (1, 0))
        _, index = self.night("two", {**listing, "borealis": FetchError("down")}, previous=first, today="2026-12-09")
        self.assertEqual((index["too_old"], index["carried_over"]), (2, 0))   # a board that fails does not bring it back

    def test_too_many_failures_publish_nothing(self):
        failing = {"acme": OSError("down"), "borealis": OSError("down"), "cobalt": []}
        with self.assertRaises(FeedError):
            self.night("bad", failing)
        self.assertFalse((self.dir / "bad").exists())

    def test_a_posting_that_comes_back_is_counted(self):
        state = {"x": {"first_seen": "2026-10-01", "last_seen": "2026-11-01", "closed_at": "2026-11-02",
                       "reopened": 1, "board": "greenhouse/acme"}}
        merged, counts = merge_state("2026-12-08", {"x": "greenhouse/acme"}, set(), state)
        self.assertEqual((merged["x"]["reopened"], "closed_at" in merged["x"], counts["reopened"]), (2, False, 1))

    def test_old_closed_postings_are_forgotten(self):
        state = {"old": {"first_seen": "2026-01-01", "last_seen": "2026-02-01", "closed_at": "2026-02-02",
                         "board": "greenhouse/acme"}}
        merged, _ = merge_state("2026-12-08", {}, set(), state)
        self.assertEqual(merged, {})

    def test_the_same_night_twice_writes_the_same_bytes(self):
        night = {"acme": [job("Acme", "HR Advisor", "Berlin, Germany", "DE")], "borealis": [], "cobalt": []}
        a, _ = self.night("a", night)
        b, _ = self.night("b", night)
        self.assertEqual((a / "jobs-DE.json.gz").read_bytes(), (b / "jobs-DE.json.gz").read_bytes())


def listed(title, posted, **kw):
    """A posting as SmartRecruiters lists it: everything but its text."""
    return Job(source="smartrecruiters", company="Acme", title=title, url=f"https://example.com/{title}",
               location="Berlin, de", country="DE", posted_at=posted, source_id=title, raw={"handle": "acme"}, **kw)


class Texts(unittest.TestCase):
    night = Feed.night
    setUp = Feed.setUp

    def test_a_text_is_read_once_and_kept(self):
        body = "Salary: €50,000 - €60,000 per year. " + "Payroll and reporting. " * 200
        roles = {"acme": [listed("Analyst", "2026-12-01")], "borealis": [], "cobalt": []}
        first, index = self.night("one", roles, today="2026-12-07", text_seconds=60, read=lambda job: body)
        self.assertEqual((index["texts"]["read"], index["countries"]["DE"]["with_text"]), (1, 1))

        def never(job):
            raise AssertionError("read twice")
        roles["acme"] = [listed("Analyst", "2026-12-01")]
        second, index = self.night("two", roles, previous=first, text_seconds=60, read=never)
        self.assertEqual(index["texts"], {"read": 0, "failed": 0, "kept": 1, "files": 1, "with_text": 1})
        old, new = (read_json_gz(d / "jobs-DE.json.gz")["jobs"][0] for d in (first, second))
        self.assertEqual(old["remote"], new["remote"])
        self.assertEqual((new["description"], new["text_in"]), ("", 0))     # the text travels apart
        for night in (first, second):
            row = read_json_gz(night / "texts" / "0.json.gz")["texts"][new["id"]]
            self.assertEqual((len(row["text"]), row["cut"]), (DESCRIPTION_CHARS, True))
        self.assertEqual(new["pay"]["annual_low_eur"], 50000)

        roles["acme"] = []                                                  # closed: its text goes too
        third, _ = self.night("three", roles, previous=second)
        self.assertEqual(read_archive(third), {})

    def test_a_failed_board_keeps_its_texts(self):
        roles = {"acme": [listed("Analyst", "2026-12-01")], "borealis": [], "cobalt": []}
        first, _ = self.night("one", roles, today="2026-12-07", text_seconds=60, read=lambda job: "Payroll.")
        second, index = self.night("two", {**roles, "acme": TimeoutError("slow")}, previous=first)
        self.assertEqual((index["carried_over"], index["texts"]["with_text"], len(read_archive(second))), (1, 1, 1))

    def test_a_text_the_board_gives_whole_travels_apart_too_and_follows_the_board(self):
        def role(text):
            return {"acme": [job("Acme", "HR Advisor", "Berlin, Germany", "DE", description=text)], "borealis": [], "cobalt": []}
        first, _ = self.night("one", role("Old duties."), today="2026-12-07")
        second, index = self.night("two", role("New duties."), previous=first)
        posting = read_json_gz(second / "jobs-DE.json.gz")["jobs"][0]
        self.assertEqual((posting["description"], posting["text_in"], index["countries"]["DE"]["with_text"]), ("", 0, 1))
        self.assertEqual(read_archive(second), {posting["id"]: {"text": "New duties.", "cut": False}})
        third, _ = self.night("three", {**role(""), "acme": TimeoutError("slow")}, previous=second)
        self.assertEqual(read_archive(third), read_archive(second))

    def test_every_posting_names_the_file_that_holds_its_text(self):
        titles = ["Accountant", "Nurse", "Software Developer"]
        roles = [listed(f"{titles[n % 3]} {n}", "2026-12-01") for n in range(TEXTS_PER_FILE * 2 + 5)]
        out, index = self.night("one", {"acme": roles, "borealis": [], "cobalt": []}, text_seconds=60,
                                read=lambda job: f"About {job.title}")
        self.assertEqual((index["texts"]["files"], len(list(out.glob("texts/*")))), (3, 3))
        for p in read_json_gz(out / "jobs-DE.json.gz")["jobs"]:
            row = read_json_gz(out / "texts" / f"{p['text_in']}.json.gz")["texts"][p["id"]]
            self.assertEqual(row["text"], f"About {p['title']}")

    def test_similar_jobs_sit_together(self):
        titles = ["Nurse", "Accountant", "Registered Nurse", "Senior Accountant", "Zzyx"]
        for esco in (Esco.load(), None):
            order = [p["title"] for p in by_occupation([{"id": t, "title": t} for t in titles], esco)]
            self.assertEqual(sorted(order), sorted(titles))
            if esco:
                self.assertEqual(abs(order.index("Nurse") - order.index("Registered Nurse")), 1)
                self.assertEqual(abs(order.index("Accountant") - order.index("Senior Accountant")), 1)
                self.assertEqual(order[-1], "Zzyx")

    def test_a_posting_says_what_job_its_title_names(self):
        titles = ["Registered Nurse (m/f/d)", "Head of Growth Wizardry", "Zzyx"]
        roles = {"acme": [job("Acme", t, "Berlin, Germany", "DE") for t in titles], "borealis": [], "cobalt": []}
        esco = Esco.load()
        first, _ = self.night("one", roles, esco=esco, today="2026-12-07")
        said = {p["title"]: p["names"] for p in read_json_gz(first / "jobs-DE.json.gz")["jobs"]}
        self.assertEqual(esco.occupations[esco.find(said["Registered Nurse (m/f/d)"].split()[0])].isco[:3], "222")
        self.assertEqual(said["Zzyx"], "")
        self.assertEqual({t: esco.names_in(job_title(t)) for t in titles}, said)
        # One carried over is told again, by tonight's names; without them the app is told nothing and reads the title.
        failed = {**roles, "acme": TimeoutError("slow")}
        second, _ = self.night("two", failed, previous=first, esco=None)
        self.assertEqual([p.get("names") for p in read_json_gz(second / "jobs-DE.json.gz")["jobs"]], [None] * 3)
        third, _ = self.night("three", failed, previous=second, esco=esco)
        self.assertEqual({p["title"]: p["names"] for p in read_json_gz(third / "jobs-DE.json.gz")["jobs"]}, said)

    def test_the_first_archive_layout_is_still_read(self):
        write_json_gz(self.dir / "texts-a.json.gz", {"texts": {"a1": {"text": "Hello", "cut": False}}})
        self.assertEqual(read_archive(self.dir)["a1"]["text"], "Hello")

    def test_newest_first_until_the_time_is_up(self):
        roles = [listed(f"R{day:02}", f"2026-12-{day:02}") for day in range(1, 21)]
        now, order = [0.0], []

        def read(job):
            order.append(job.title)
            now[0] += 1
            return "Text."
        counts = read_texts(roles, 5, read, clock=lambda: now[0])
        self.assertEqual(counts["read"], sum(1 for r in roles if r.description))
        self.assertLess(counts["read"], 10)
        self.assertEqual(sorted(order), [r.title for r in roles if r.description])
        self.assertTrue(roles[-1].description)
        self.assertFalse(roles[0].description)

    def test_a_system_that_keeps_refusing_is_left_alone(self):
        def refused(job):
            raise FetchError("too many requests", status=429)
        roles = [listed(f"R{n}", "2026-12-01") for n in range(100)]
        counts = read_texts(roles, 60, refused)
        self.assertLess(counts["failed"], TEXT_FAILURES + 5)

        def closed(job):
            raise FetchError("gone", status=404)
        self.assertEqual(read_texts(roles, 60, closed)["failed"], 100)      # closed postings are not a refusal


class Shards(unittest.TestCase):
    def test_where_a_posting_is_filed(self):
        self.assertEqual(shard_for(job("A", "x", "Lisbon, Portugal", "PT")), "PT")
        self.assertEqual(shard_for(job("A", "x", "Remote - EMEA")), "remote")
        self.assertEqual(shard_for(job("A", "x", "Remote", remote="remote")), "remote")
        self.assertEqual(shard_for(job("A", "x", "Remote - Americas", remote="remote")), "")
        self.assertEqual(shard_for(job("A", "x", "Tokyo, Japan", "JP")), "")
        self.assertEqual(shard_for(job("A", "x", "Head office")), "")


class ReadingAShard(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def test_gzipped_or_already_unzipped(self):
        import gzip

        (self.folder / "a.json.gz").write_bytes(gzip.compress(b'{"jobs": [1]}'))
        (self.folder / "b.json.gz").write_bytes(b'{"jobs": [2]}')       # a web server that unzipped it
        self.assertEqual(read_json_gz(self.folder / "a.json.gz"), {"jobs": [1]})
        self.assertEqual(read_json_gz(self.folder / "b.json.gz"), {"jobs": [2]})

    def test_unreadable_is_none(self):
        import gzip

        (self.folder / "cut.json.gz").write_bytes(gzip.compress(b'{"jobs": []}')[:12])
        (self.folder / "html.json.gz").write_bytes(b"<html>not found</html>")
        for name in ("cut.json.gz", "html.json.gz", "missing.json.gz"):
            self.assertIsNone(read_json_gz(self.folder / name), name)


if __name__ == "__main__":
    unittest.main()
