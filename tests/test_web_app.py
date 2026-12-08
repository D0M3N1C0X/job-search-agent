"""The web app's page (docs/app/), read as text: its words, and the rules its markup keeps.

What it does in a browser, and that nothing of a CV leaves it, is tests/web/e2e.mjs's job; these checks
need no browser and catch what is easy to break by hand: a key missing in one language, a word the page
asks for that no language has, an inline script the page's policy would block.
"""

import re
import unittest
from pathlib import Path

from jsa.score import SENIORITY_ORDER

APP = Path(__file__).resolve().parent.parent / "docs" / "app"
_STRING = re.compile(r"'(?:[^'\\\n]|\\.)*'")


def words() -> dict[str, dict[str, str]]:
    """i18n.js as {language: {key: text}}. Its values are single-quoted strings, one object per language."""
    source = (APP / "i18n.js").read_text(encoding="utf-8")
    body = source[source.index("window.JSA_I18N = {"):]
    out: dict[str, dict[str, str]] = {}
    for lang, block in re.findall(r"^  ([a-z]{2}): \{\n(.*?)^  \},?$", body, re.M | re.S):
        strings = _STRING.findall(block)
        bare = _STRING.sub("''", block)
        keys = re.findall(r"([a-z][a-z0-9_]*)\s*:\s*''", bare)
        out[lang] = dict(zip(keys, (s[1:-1] for s in strings), strict=True))
    return out


def inline_code(page: str) -> list[str]:
    """Inline scripts, event handler attributes and style attributes: what the page's policy would block."""
    return (re.findall(r"<script\b(?![^>]*\bsrc\s*=)[^>]*>", page, re.I)
            + re.findall(r"\son[a-z]+\s*=", page, re.I)
            + re.findall(r"\sstyle\s*=", page, re.I))


class Words(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.words = words()
        cls.page = (APP / "index.html").read_text(encoding="utf-8")
        cls.script = (APP / "app.js").read_text(encoding="utf-8")

    def test_italian_and_english_first(self):
        self.assertEqual(list(self.words)[:2], ["it", "en"])
        self.assertGreater(len(self.words["it"]), 150)

    def test_every_language_has_every_key(self):
        reference = set(self.words["it"])
        for lang, table in self.words.items():
            self.assertEqual(set(table) ^ reference, set(), f"{lang}: keys differ from Italian")

    def test_no_empty_translation(self):
        for lang, table in self.words.items():
            self.assertEqual([k for k, v in table.items() if not v.strip()], [], lang)

    def test_the_same_placeholders_in_every_language(self):
        for key, text in self.words["it"].items():
            wanted = sorted(re.findall(r"\{(\w+)\}", text))
            for lang, table in self.words.items():
                self.assertEqual(sorted(re.findall(r"\{(\w+)\}", table[key])), wanted, f"{lang}.{key}")

    def test_every_key_the_page_names_exists(self):
        named = set(re.findall(r'data-i18n(?:-ph|-aria)?="([a-z0-9_]+)"', self.page))
        named |= set(re.findall(r"\bT\('([a-z0-9_]+)'", self.script))
        named |= {f"lvl_{level}" for level in SENIORITY_ORDER}
        named |= {f"flag_{flag}" for flag in ("reposted", "evergreen", "agency")}       # jsa/freshness.py
        self.assertGreater(len(named), 100)
        self.assertEqual(sorted(named - set(self.words["it"])), [])

    def test_language_names_for_the_switcher(self):
        self.assertEqual(self.words["it"]["lang_name"], "Italiano")
        self.assertEqual(self.words["en"]["lang_name"], "English")


class Markup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = (APP / "index.html").read_text(encoding="utf-8")

    def test_the_policy_allows_this_site_only(self):
        policy = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', self.page).group(1)
        rules = dict((part.split()[0], part.split()[1:]) for part in policy.split(";") if part.strip())
        self.assertEqual(rules["default-src"], ["'none'"])
        for directive in ("script-src", "connect-src", "worker-src"):
            self.assertEqual(rules[directive], ["'self'"], directive)
        self.assertEqual(rules["form-action"], ["'none'"])
        self.assertNotIn("unsafe", policy)

    def test_no_inline_script_or_handler(self):
        self.assertEqual(inline_code(self.page), [])
        # The check itself: HTML is read without regard to case, so <SCRIPT>, onClick= and STYLE= count too.
        for sample in ("<SCRIPT>x()</SCRIPT>", '<Script type="module">x()</Script >', '<a onClick="x()">',
                       '<p STYLE = "color:red">', "<script\n>x()</script>"):
            self.assertTrue(inline_code(sample), sample)
        self.assertEqual(inline_code('<script src="app.js"></script><SCRIPT SRC="i18n.js"></SCRIPT>'), [])

    def test_no_address_outside_the_site_but_the_code(self):
        links = re.findall(r'(?:src|href)="(https?://[^"]+)"', self.page)
        self.assertEqual(links, ["https://github.com/D0M3N1C0X/job-search-agent"])

    def test_the_worker_locks_its_requests_down_before_loading_anything(self):
        worker = (APP / "worker.js").read_text(encoding="utf-8")
        guard = worker.index("self.fetch = ")
        self.assertLess(guard, worker.index("import("), "the guard must come before the engine is imported")
        for name in ("XMLHttpRequest", "'WebSocket', 'EventSource', 'WebTransport'"):
            self.assertIn(name, worker[:worker.index("const loadedEsco")])

    def test_posting_text_is_never_read_as_html(self):
        # A posting's title, company and description come from strangers' job boards: they reach the page
        # as text nodes (el() sets textContent) and its link only when it is http(s).
        for name in ("app.js", "worker.js"):
            source = (APP / name).read_text(encoding="utf-8")
            for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "DOMParser", "eval(",
                         "new Function"):
                self.assertNotIn(sink, source, f"{name} uses {sink}")
        script = (APP / "app.js").read_text(encoding="utf-8")
        self.assertIn("const safeUrl = (u) => (/^https?:\\/\\//i.test(u || '') ? u : '');", script)
        self.assertEqual(re.findall(r"(?<!safeUrl\()\b[a-z]\.url\b", script), [])

    def test_every_view_has_one_heading(self):
        for view in ("view-start", "view-review", "view-results"):
            section = re.search(rf'<section id="{view}".*?</section>', self.page, re.S).group(0)
            self.assertEqual(len(re.findall(r"<h1\b", section)), 1, view)


if __name__ == "__main__":
    unittest.main()
