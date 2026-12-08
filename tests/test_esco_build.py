"""Reading ESCO from its web service, offline: a small fake service with the shapes the real one returns."""

import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

from jsa import esco, esco_build as eb
from jsa.feed import read_json_gz
from jsa.util import FetchError

OCC = eb.OCCUPATION_PREFIX
SKILL = eb.SKILL_PREFIX
ISCO = eb.ISCO_PREFIX


def link(uri, title="x"):
    return {"uri": uri, "title": title, "href": "https://example.invalid/" + uri.rsplit("/", 1)[-1]}


def tree():
    """C2 > C24 > C242 > C2423 > HR officer > HR case officer; the other major groups are empty."""
    data = {ISCO + str(d): {"uri": ISCO + str(d), "preferredLabel": {"en": f"major group {d}"}, "_links": {}}
            for d in range(10)}
    data[ISCO + "2"]["_links"] = {"narrowerConcept": [link(ISCO + "24")]}
    data[ISCO + "24"] = {"uri": ISCO + "24", "preferredTerm": {"en": {"label": "Business professionals"}},
                         "_links": {"narrowerConcept": [link(ISCO + "242")]}}
    data[ISCO + "242"] = {"uri": ISCO + "242", "preferredLabel": {"en": "Administration professionals"},
                          "_links": {"narrowerConcept": [link(ISCO + "2423")]}}
    data[ISCO + "2423"] = {"uri": ISCO + "2423", "preferredLabel": {"en": "Personnel professionals",
                                                                    "de": "Personalfachleute"},
                           "_links": {"narrowerOccupation": [link(OCC + "hr-officer")]}}
    data[OCC + "hr-officer"] = {
        "uri": OCC + "hr-officer", "code": "2423.3", "title": "human resources officer",
        "preferredLabel": {"en": "human resources officer", "de": "Personalreferent/Personalreferentin",
                           "it": "addetto alle risorse umane/addetta alle risorse umane"},
        "alternativeLabel": {"en": ["HR officer", "personnel officer", "HR officer"],
                             "de": ["Personalsachbearbeiter"]},
        "_links": {"broaderIscoGroup": [link(ISCO + "2423")],
                   "narrowerOccupation": [link(OCC + "hr-case-officer")],
                   "hasEssentialSkill": [link(SKILL + "labour-law"), link(SKILL + "advise-on-policy")],
                   "hasOptionalSkill": [link(SKILL + "payroll")]}}
    data[OCC + "hr-case-officer"] = {
        "uri": OCC + "hr-case-officer", "code": "2423.3.1",
        "preferredLabel": {"en": "HR case officer"},
        "alternativeTerm": {"en": [{"label": "employee relations officer", "roles": ["standard"]}]},
        "_links": {"broaderOccupation": link(OCC + "hr-officer"),
                   "hasEssentialSkill": [link(SKILL + "labour-law")]}}
    for uri, (labels, kind) in {
            SKILL + "labour-law": ({"en": "labour law", "de": "Arbeitsrecht"}, "knowledge"),
            SKILL + "advise-on-policy": ({"en": "advise on HR policy"}, "skill"),
            SKILL + "payroll": ({"en": "payroll"}, "knowledge")}.items():
        data[uri] = {"uri": uri, "preferredLabel": labels,
                     "_links": {"hasSkillType": [link(f"http://data.europa.eu/esco/skill-type/{kind}")]}}
    for uri in eb.PROBE:
        data[uri] = {"uri": uri, "code": "5244.1", "preferredLabel": {"en": "probe"}, "_links": {}}
    return data


class FakeService:
    def __init__(self, *, several=True, concept=True, version_ok=True, embedded_as="dict", broken=()):
        self.data = tree()
        self.several, self.concept, self.version_ok = several, concept, version_ok
        self.embedded_as, self.broken = embedded_as, set(broken)
        self.urls = []

    def __call__(self, url):
        self.urls.append(url)
        parts = urllib.parse.urlsplit(url)
        query = urllib.parse.parse_qs(parts.query)
        endpoint = parts.path.rsplit("/", 1)[-1]
        if query.get("selectedVersion") and not self.version_ok:
            raise FetchError(f"{url} -> HTTP 400", status=400)
        if endpoint == "concept" and not self.concept:
            raise FetchError(f"{url} -> HTTP 404", status=404)
        if "uri" in query:
            uri = query["uri"][0]
            if uri in self.broken:
                raise FetchError(f"{url} -> HTTP 500", status=500)
            return dict(self.data[uri]) if uri in self.data else {"_embedded": {}}
        uris = query.get("uris", [])
        if not self.several:
            uris = uris[:1]
        if self.broken & set(uris):
            raise FetchError(f"{url} -> HTTP 500", status=500)
        found = {u: self.data[u] for u in uris if u in self.data}
        return {"total": len(found), "_embedded": found if self.embedded_as == "dict" else list(found.values())}


class ReadingOneResponse(unittest.TestCase):
    def test_labels_in_every_shape_the_service_uses(self):
        data = tree()
        names = eb.labels(data[OCC + "hr-officer"])
        self.assertEqual(names["en"], ["human resources officer", "HR officer", "personnel officer"])
        self.assertEqual(names["de"], ["Personalreferent/Personalreferentin", "Personalsachbearbeiter"])
        self.assertEqual(eb.labels(data[ISCO + "24"]), {"en": ["Business professionals"]})
        self.assertEqual(eb.labels(data[OCC + "hr-case-officer"])["en"],
                         ["HR case officer", "employee relations officer"])
        self.assertEqual(eb.labels({"uri": "u", "title": "only a title"}, "it"), {"it": ["only a title"]})

    def test_keys_that_are_not_languages_are_dropped(self):
        names = eb.labels({"uri": "u", "preferredLabel": {"en": "  analyst \n", "<script>": "x", "": "y"}})
        self.assertEqual(names, {"en": ["analyst"]})

    def test_resources_single_list_or_object(self):
        one = {"uri": OCC + "a"}
        self.assertEqual(eb.resources(one), [one])
        self.assertEqual(eb.resources({"_embedded": [one, {"no": "uri"}]}), [one])
        self.assertEqual(eb.resources({"_embedded": {OCC + "a": one}}), [one])
        self.assertEqual(eb.resources(["not", "a", "dict"]), [])

    def test_occupation_and_skill(self):
        data = tree()
        occ = eb.parse_occupation(data[OCC + "hr-officer"])
        self.assertEqual((occ["code"], occ["essential"], occ["optional"], occ["broader"]),
                         ("2423.3", [SKILL + "advise-on-policy", SKILL + "labour-law"], [SKILL + "payroll"],
                          [ISCO + "2423"]))
        self.assertEqual(eb.parse_occupation(data[OCC + "hr-case-officer"])["broader"], [OCC + "hr-officer"])
        self.assertEqual(eb.parse_skill(data[SKILL + "labour-law"])["type"], "knowledge")
        self.assertEqual(eb.children(data[ISCO + "2423"]), [OCC + "hr-officer"])

    def test_url(self):
        url = eb.resource_url("occupation", [OCC + "a", OCC + "b"])
        self.assertIn("uris=http%3A%2F%2Fdata.europa.eu%2Fesco%2Foccupation%2Fa&uris=", url)
        self.assertIn("selectedVersion=v1.2.0", url)
        self.assertIn("?uri=", eb.resource_url("skill", [SKILL + "a"], version=""))
        self.assertNotIn("selectedVersion", eb.resource_url("skill", [SKILL + "a"], version=""))


class TheCrawl(unittest.TestCase):
    def crawl(self, service):
        run = eb.Crawl(fetch=service, workers=2)
        run.run()
        return run

    def test_walks_from_the_major_groups_to_the_skills(self):
        run = self.crawl(FakeService())
        self.assertEqual(len(run.groups), 13)
        self.assertEqual(sorted(run.occupations), [OCC + "hr-case-officer", OCC + "hr-officer"])
        self.assertEqual(len(run.skills), 3)
        self.assertEqual(run.batch, eb.BATCH)
        self.assertEqual(run.endpoints["group"], "concept")
        self.assertEqual(set(run.samples), {"group", "occupation", "skill"})
        self.assertFalse(run.errors)

    def test_one_uri_per_call_when_the_service_ignores_the_rest(self):
        service = FakeService(several=False, embedded_as="list")
        run = self.crawl(service)
        self.assertEqual(run.batch, 1)
        self.assertEqual(len(run.occupations), 2)
        self.assertTrue(all("uris=" not in u for u in service.urls[3:]))

    def test_groups_from_the_occupation_endpoint_when_concept_fails(self):
        run = self.crawl(FakeService(concept=False))
        self.assertEqual(run.endpoints["group"], "occupation")
        self.assertEqual(len(run.groups), 13)

    def test_a_refused_version_falls_back_and_says_so(self):
        run = self.crawl(FakeService(version_ok=False))
        self.assertEqual(run.version, "")
        self.assertEqual((len(run.occupations), run.batch), (2, eb.BATCH))
        self.assertTrue(run.warnings)

    def test_a_failing_uri_is_retried_alone_and_counted(self):
        run = self.crawl(FakeService(broken={SKILL + "payroll"}))
        self.assertEqual(len(run.skills), 2)
        self.assertEqual(len(run.errors), 1)
        self.assertIn("payroll", run.errors[0])

    def test_too_little_is_a_failure_not_a_dataset(self):
        problems = self.crawl(FakeService()).check()
        self.assertTrue(any("occupations" in p for p in problems))
        with mock.patch.dict(eb.EXPECT_MIN, {"groups": 1, "occupations": 1, "skills": 1}):
            self.assertEqual(self.crawl(FakeService()).check(), [])

    def test_too_many_failed_calls_is_a_failure(self):
        run = self.crawl(FakeService(broken={SKILL + "payroll", SKILL + "labour-law"}))
        with mock.patch.dict(eb.EXPECT_MIN, {"groups": 1, "occupations": 1, "skills": 1}):
            self.assertTrue(any("failed calls" in p for p in run.check()))

    def test_no_isco_group_at_all_stops_the_crawl(self):
        service = FakeService(concept=False)
        service.data.pop(ISCO + "2")
        with self.assertRaises(eb.CrawlError):
            eb.Crawl(fetch=service).run()


class Packing(unittest.TestCase):
    def test_positions_line_up_across_files(self):
        run = eb.Crawl(fetch=FakeService(), workers=1)
        run.run()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            index = eb.pack(run.dump("2026-12-07"), out, ["en", "de"])
            core = read_json_gz(out / "core.json.gz")
            en = read_json_gz(out / "labels-en.json.gz")
            de = read_json_gz(out / "labels-de.json.gz")
            first = (out / "core.json.gz").read_bytes()
            eb.pack(run.dump("2026-12-07"), out, ["en", "de"])
            self.assertEqual((out / "core.json.gz").read_bytes(), first)    # deterministic
        self.assertEqual(index["counts"], {"occupations": 2, "skills": 3, "groups": 13})
        self.assertEqual(index["named"]["de"]["occupations"], 1)
        uuid, code, isco, parent, essential, optional = core["occupations"][1]
        self.assertEqual((uuid, code, isco, parent), ("hr-case-officer", "2423.3.1", "2423", 0))
        self.assertEqual(en["occupations"][1], "HR case officer")
        self.assertEqual(en["titles"][1], [["hr case officer"], ["employee relations officer"]])
        self.assertEqual((de["occupations"][1], de["titles"][1]), ("", [[], []]))
        self.assertEqual(index["title_keys"], esco.TITLE_KEYS)
        skill_names = [en["skills"][i] for i in core["occupations"][0][4]]
        self.assertEqual(skill_names, [[], ["labour law"]])   # "advise on HR policy" is not how postings write it
        self.assertEqual([core["skills"][i] for i in core["occupations"][0][5]], ["knowledge"])
        self.assertEqual(de["groups"][core["groups"].index("2423")], "Personalfachleute")


if __name__ == "__main__":
    unittest.main()
