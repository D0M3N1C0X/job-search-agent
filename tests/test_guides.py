"""The moving guides publish legal facts: every one must carry its source."""

import json
import re
import struct
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from jsa.places import NAMES, guide_urls

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import guide_art  # noqa: E402

GUIDES = ROOT / "relocation" / "guides"
PAGES = ROOT / "docs" / "paesi"
PICTURES = ROOT / "docs" / "img" / "countries"
SECTIONS = ("before", "registration", "tax", "health", "home")


def guides():
    return {p.name: json.loads(p.read_text(encoding="utf-8")) for p in sorted(GUIDES.glob("*.json"))}


class TestGuideData(unittest.TestCase):
    def test_every_fact_names_an_official_https_source(self):
        for name, guide in guides().items():
            for key in SECTIONS:
                for item in guide.get(key, []):
                    with self.subTest(guide=name, text=item.get("text", "")[:40]):
                        self.assertTrue(item["text"].strip())
                        self.assertTrue(item["source"].strip())
                        self.assertTrue(item["url"].startswith("https://"), item["url"])

    def test_each_guide_says_when_it_was_checked(self):
        for name, guide in guides().items():
            self.assertRegex(guide["checked"], r"^\d{4}-\d{2}-\d{2}$", name)

    def test_country_guides_are_unique_and_known(self):
        countries = [g for n, g in guides().items() if n != "common.json"]
        self.assertEqual(len({g["slug"] for g in countries}), len(countries))
        for g in countries:
            self.assertIn(g["country"], NAMES)
            self.assertRegex(g["slug"], r"^[a-z-]+$")

    def test_the_dashboard_links_to_each_guide(self):
        urls = guide_urls(GUIDES)
        for g in (g for n, g in guides().items() if n != "common.json"):
            self.assertTrue(urls[g["country"]].endswith(f"/paesi/{g['slug']}.html"))
        self.assertNotIn("", urls)


class TestDrawings(unittest.TestCase):
    """Every guide has a drawing of its own, and the picture that goes with its link."""

    countries = {g["country"]: g["slug"] for n, g in guides().items() if n != "common.json"}

    def test_every_guide_has_one(self):
        self.assertEqual(set(guide_art.DRAWINGS), set(self.countries))
        self.assertEqual(set(guide_art.SAYS), set(self.countries))
        self.assertLessEqual(set(guide_art.FOCUS), set(self.countries))
        self.assertEqual(len(set(guide_art.DRAWINGS.values())), len(self.countries), "no two countries share a drawing")

    def test_the_files_are_the_drawings(self):
        for code, slug in self.countries.items():
            with self.subTest(slug):
                written = (PICTURES / f"{slug}.svg").read_text(encoding="utf-8")
                self.assertEqual(written, guide_art.drawing(code), "run python3 tools/build_site.py")
                self.assertEqual(ET.fromstring(written).get("viewBox"), "0 0 300 380")  # noqa: S314 (a file of ours)

    def test_they_keep_to_the_colours_of_the_board(self):
        known = {v for k, v in vars(guide_art).items() if k.isupper() and isinstance(v, str)}
        for code in self.countries:
            extra = set(re.findall(r"#[0-9A-Fa-f]{6}\b", guide_art.drawing(code))) - known
            self.assertFalse(extra, f"{code}: {extra}")

    def test_a_page_shows_its_drawing_and_shares_its_card(self):
        for code, slug in self.countries.items():
            with self.subTest(slug):
                page = (PAGES / f"{slug}.html").read_text(encoding="utf-8")
                self.assertIn(f'src="../img/countries/{slug}.svg" alt="{guide_art.SAYS[code]}"', page)
                self.assertRegex(page, rf'og:image" content="https://[^"]+/img/countries/{slug}\.png"')
                self.assertEqual(struct.unpack(">II", (PICTURES / f"{slug}.png").read_bytes()[16:24]), (1200, 630))
                others = set(re.findall(r"src='\.\./img/countries/([a-z-]+)\.svg'", page))
                self.assertEqual(others, set(self.countries.values()) - {slug})

    def test_the_home_pages_show_them_all(self):
        for home in ("index.html", "index.en.html"):
            page = (ROOT / "docs" / home).read_text(encoding="utf-8")
            self.assertEqual(set(re.findall(r"img/countries/([a-z-]+)\.svg", page)), set(self.countries.values()))

    def test_the_title_says_the_country_as_italian_does(self):
        self.assertIn("<h1>Lavorare nei Paesi Bassi da italiano.</h1>", (PAGES / "paesi-bassi.html").read_text(encoding="utf-8"))
        self.assertIn("<h1>Lavorare in Austria da italiano.</h1>", (PAGES / "austria.html").read_text(encoding="utf-8"))


class TestBars(unittest.TestCase):
    """The bars of a guide say what the figures say."""

    facts = json.loads((ROOT / "relocation" / "countries.json").read_text(encoding="utf-8"))["countries"]

    def test_the_longer_bar_is_full_and_the_other_in_proportion(self):
        italy = self.facts["IT"]["facts"]["net_earnings"]["value"]
        for code, slug in TestDrawings.countries.items():
            with self.subTest(slug):
                page = (PAGES / f"{slug}.html").read_text(encoding="utf-8")
                bars = [float(w) for w in re.findall(r"--w:([\d.]+)'", page)]
                self.assertIn(len(bars), (6, 8), "three pairs, and unemployment where it is published")
                for here, home in zip(bars[::2], bars[1::2], strict=True):
                    self.assertEqual(max(here, home), 1)
                    self.assertGreater(min(here, home), 0)
                net = self.facts[code]["facts"]["net_earnings"]["value"]
                self.assertAlmostEqual(bars[0] / bars[1], net / italy, places=1)
                worth = 1 + self.facts[code]["facts"]["vs_italy"]["value"] / 100
                self.assertAlmostEqual(bars[2] / bars[3], worth, places=1)


if __name__ == "__main__":
    unittest.main()
