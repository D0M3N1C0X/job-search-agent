"""The web app's page (docs/app/), read as text: its words, and the rules its markup keeps.

What it does in a browser, and that nothing of a CV leaves it, is tests/web/e2e.mjs's job; these checks
need no browser and catch what is easy to break by hand: a key missing in one language, a word the page
asks for that no language has, an inline script the page's policy would block.
"""

import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from jsa.cvimport import READABLE, REASONS
from jsa.score import SENIORITY_ORDER

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from build_plan import DATES, TOPICS, WHEN  # noqa: E402

APP = ROOT / "docs" / "app"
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
        cls.plan = (APP / "plan.js").read_text(encoding="utf-8")
        cls.interview = (APP / "interview.js").read_text(encoding="utf-8")
        cls.resume = (APP / "resume.js").read_text(encoding="utf-8")
        cls.money = (APP / "money.js").read_text(encoding="utf-8")
        cls.phone = (APP / "phone.js").read_text(encoding="utf-8")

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
        named |= set(re.findall(r"'(plan_[a-z_]*[a-z])'", self.plan)) | set(re.findall(r"\bT\('([a-z0-9_]+)'", self.plan))
        named |= set(re.findall(r"'((?:prep|try)_[a-z_]*[a-z])'", self.interview)) | set(re.findall(r"\bT\('([a-z0-9_]+)'", self.interview))
        named |= set(re.findall(r"'(resume_[a-z_]*[a-z])'", self.resume)) | set(re.findall(r"\bT\('([a-z0-9_]+)'", self.resume))
        named |= {f"resume_{part}_h" for part in re.findall(r"\bpart\('(\w+)'", self.resume)}
        named |= {f"resume_{key}" for key in re.findall(r"\bfield\('(\w+)'", self.resume)}
        named |= set(re.findall(r"'(money_[a-z_]*[a-z])'", self.money)) | set(re.findall(r"\bT\('([a-z0-9_]+)'", self.money))
        named |= set(re.findall(r"'(phone_[a-z_]*[a-z])'", self.phone)) | set(re.findall(r"\bT\('([a-z0-9_]+)'", self.phone))
        named |= {f"money_{part}_h" for part in re.findall(r"\bpart\('(\w+)'", self.money)} | {f"money_first_{n}" for n in (1, 2, 3)}
        named |= {f"plan_{phase}" for phase in (*WHEN, "own")} | {f"plan_topic_{topic}" for topic in TOPICS}
        named |= {f"plan_{kind}_{date}" for kind in ("date", "within") for date in DATES}
        named |= {f"lvl_{level}" for level in SENIORITY_ORDER}
        named |= {f"flag_{flag}" for flag in ("reposted", "evergreen", "agency")}       # jsa/freshness.py
        named |= {f"letter_{part}" for part in ("why_h", "lines_h", "gaps_h", "end_h", "sign_h", "name", "contact",
                                              "gap_language", "gap_years", "end_move", "end_talk")}
        # The words asked for by a stage of an application (STAGES in app.js), or by "saved, not sent yet".
        stages = re.findall(r"'(\w+)'", re.search(r"const STAGES = \[(.*?)\];", self.script).group(1))
        self.assertEqual(stages, ["sent", "reply", "interview", "offer", "closed"])
        named |= {f"{kind}_{stage}" for kind in ("st", "on", "many") for stage in stages} | {"many_save"}
        self.assertGreater(len(named), 100)
        self.assertEqual(sorted(named - set(self.words["it"])), [])

    def test_every_refusal_of_a_cv_has_its_own_sentence(self):
        # The engine says why it refused a CV in one word; the page turns it into a whole sentence in its own
        # language, never the engine's English message.
        refused = dict(re.findall(r"(\w+): '(cv_\w+)'", re.search(r"const CV_REFUSED = \{(.*?)\};", self.script, re.S).group(1)))
        self.assertEqual(set(refused), set(REASONS))
        for lang, table in self.words.items():
            self.assertEqual([k for k in refused.values() if k not in table], [], lang)
        self.assertIn("fail(orTitle(T(CV_REFUSED[out.reason] || 'cv_failed')))", self.script)
        # What the page refuses by name, before the engine is asked, is what the engine would refuse.
        listed = re.search(r"const CV_FILES = \[(.*?)\]", self.script).group(1)
        files = {f".{ext}" for ext in re.findall(r"'(\w+)'", listed)}
        self.assertEqual(files, set(READABLE) - {".text"})
        accept = re.search(r'id="cv"[^>]*accept="([^"]*)"', self.page).group(1).split(",")
        self.assertEqual({kind for kind in accept if kind.startswith(".")}, files)
        self.assertNotIn("cv_failed', {msg", self.script)

    def test_every_platform_has_its_name(self):
        ats = (APP.parent.parent / "jsa" / "sources" / "ats.py").read_text(encoding="utf-8")
        providers = set(re.findall(r'^@provider\("(\w+)"\)', ats, re.M))
        named = dict(re.findall(r"(\w+): '([^']+)'", re.search(r"const PLATFORMS = \{(.*?)\};", self.script, re.S).group(1)))
        self.assertGreater(len(providers), 5)
        self.assertEqual(set(named), providers)
        for key, name in named.items():
            self.assertEqual(name.lower(), key)

    def test_language_names_for_the_switcher(self):
        self.assertEqual(self.words["it"]["lang_name"], "Italiano")
        self.assertEqual(self.words["en"]["lang_name"], "English")


_ROOT = re.compile(r"(?<![\w-]):root\s*\{([^}]*)\}")
_DARK = re.compile(r"@media\s*\(prefers-color-scheme:\s*dark\)\s*\{\s*:root\s*\{([^}]*)\}")
_HEX = re.compile(r"#([0-9a-fA-F]{6})\b")
_RGBA = re.compile(r"rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*([\d.]+)\s*\)")


def themes(css: str) -> dict[str, dict[str, str]]:
    """A stylesheet's colour tokens: the first :root block, and the same with what the dark theme replaces."""
    light = dict(re.findall(r"--([a-z0-9-]+)\s*:\s*([^;]+?)\s*(?:;|$)", _ROOT.search(css).group(1)))
    dark = dict(light, **dict(re.findall(r"--([a-z0-9-]+)\s*:\s*([^;]+?)\s*(?:;|$)", _DARK.search(css).group(1))))
    return {"light": light, "dark": dark}


def colour(value: str) -> tuple[float, float, float, float]:
    if m := _HEX.fullmatch(value.strip()):
        h = m.group(1)
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 1.0
    if m := _RGBA.fullmatch(value.strip()):
        return float(m.group(1)), float(m.group(2)), float(m.group(3)), float(m.group(4))
    raise ValueError(f"not a colour: {value!r}")


def over(top: tuple[float, float, float, float], under: tuple[float, ...]) -> tuple[float, float, float, float]:
    a = top[3]
    return a * top[0] + (1 - a) * under[0], a * top[1] + (1 - a) * under[1], a * top[2] + (1 - a) * under[2], 1.0


def contrast(fg: tuple[float, ...], bg: tuple[float, ...]) -> float:
    """WCAG 2.2 contrast ratio of two opaque colours."""
    def luminance(c: tuple[float, ...]) -> float:
        ch = [v / 255 for v in c[:3]]
        r, g, b = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in ch)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    hi, lo = sorted((luminance(fg), luminance(bg)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


BLACK, WHITE = (0.0, 0.0, 0.0, 1.0), (255.0, 255.0, 255.0, 1.0)
# Text at 4.5:1 or more on what it sits on; field borders and the focus ring at 3:1 (WCAG 1.4.3, 1.4.11).
TEXT = [("ink", "bg"), ("body", "bg"), ("muted", "bg"), ("ink", "card"), ("body", "card"), ("muted", "card"),
        ("link", "bg"), ("link", "card"), ("on-accent", "accent")]
APP_TEXT = [("pass", "pass-bg"), ("review", "review-bg"), ("reject", "reject-bg"), ("error", "error-bg"), ("ok", "ok-bg"),
            ("on-night", "night"), ("ink", "chosen"), ("body", "chosen"), ("ink", "card-2"), ("body", "card-2"), ("muted", "card-2"),
            ("link", "drop"), ("error", "card"), ("error", "bg"),
            # The board: the summary and the action bar, graphite in both themes.
            ("flap-ink", "board"), ("flap-ink", "flap"), ("route", "flap"), ("night-text", "board"), ("night-text", "board-2"),
            ("board", "flap-ink"), ("night-ink", "board"), ("night-ink", "board-2"), ("flap-ink", "board-2")]
# The app's own shapes at 3:1: the fill of a score bar on its track, a field on the board, and on the map a route over
# every land it crosses and the outline of the country chosen.
APP_UI = [("link", "card-2"), ("board-field", "board"), ("route", "land"), ("route", "has"), ("route", "board"), ("flap-ink", "accent")]
SITE_TEXT = [("night-ink", "night"), ("night-muted", "night"), ("night-text", "night"), ("flap-ink", "night"),
             ("flap-ink", "flap"), ("flap-dim", "flap"), ("night-text", "night3"), ("night-muted", "night2"),
             ("warn", "warn-bg")]
UI = [("field", "card"), ("field", "bg"), ("link", "bg"), ("link", "card")]
# The bars of a guide: the country's, what its pay is worth, and Italy's.
GUIDE_UI = [("bar", "bg"), ("accent", "bg"), ("bar-home", "bg")]
# What sits on each glass: the top bar's text, and the board's on the action bar or on a photo.
GLASS = {"app": [("glass", ("ink", "body")), ("glass-board", ("flap-ink",))],
         "home": [("glass", ("ink", "body"))],
         "guide": [("glass", ("ink", "body"))]}


def site_css(path: Path) -> str:
    return re.search(r"<style>(.*?)</style>", path.read_text(encoding="utf-8"), re.S).group(1)


class Colours(unittest.TestCase):
    """Light and dark, the colours keep their contrast: also on glass, whatever passes under it."""

    pages = {
        "app": ((APP / "app.css").read_text(encoding="utf-8"), TEXT + APP_TEXT),
        "home": (site_css(APP.parent / "index.html"), TEXT + SITE_TEXT),
        "guide": (site_css(APP.parent / "paesi" / "germania.html"), TEXT + SITE_TEXT),
    }

    def test_text_and_borders(self):
        for page, (css, text) in self.pages.items():
            for theme, tokens in themes(css).items():
                for pairs, least in ((text, 4.5), (UI, 3.0)):
                    for fg, bg in pairs:
                        ratio = contrast(colour(tokens[fg]), colour(tokens[bg]))
                        self.assertGreaterEqual(ratio, least, f"{page}, {theme}: --{fg} on --{bg} is {ratio:.2f}:1")

    def test_the_app_shapes(self):
        for theme, tokens in themes(self.pages["app"][0]).items():
            for fg, bg in APP_UI:
                ratio = contrast(colour(tokens[fg]), colour(tokens[bg]))
                self.assertGreaterEqual(ratio, 3.0, f"app, {theme}: --{fg} on --{bg} is {ratio:.2f}:1")

    def test_the_bars_of_a_guide(self):
        for theme, tokens in themes(self.pages["guide"][0]).items():
            for fg, bg in GUIDE_UI:
                ratio = contrast(colour(tokens[fg]), colour(tokens[bg]))
                self.assertGreaterEqual(ratio, 3.0, f"guide, {theme}: --{fg} on --{bg} is {ratio:.2f}:1")

    def test_what_is_read_sits_on_solid_surfaces(self):
        for page, (css, _) in self.pages.items():
            for theme, tokens in themes(css).items():
                for name in ("bg", "card", "card-2", "night"):
                    if name in tokens:
                        self.assertEqual(colour(tokens[name])[3], 1.0, f"{page}, {theme}: --{name} is see-through")

    def test_glass_holds_with_black_or_white_underneath(self):
        # The glass floats over whatever scrolls by: its text has to read over the darkest and the lightest.
        for page, (css, _) in self.pages.items():
            for theme, tokens in themes(css).items():
                for glass, inks in GLASS[page]:
                    for under in (BLACK, WHITE):
                        surface = over(colour(tokens[glass]), under)
                        for fg in inks:
                            ratio = contrast(colour(tokens[fg]), surface)
                            self.assertGreaterEqual(ratio, 4.5, f"{page}, {theme}: --{fg} on --{glass} is {ratio:.2f}:1")

    def test_the_dark_theme_follows_the_system(self):
        for page, (css, _) in self.pages.items():
            self.assertTrue("color-scheme:light dark" in css.replace(": ", ":"), page)
            self.assertNotEqual(themes(css)["dark"]["bg"], themes(css)["light"]["bg"], page)

    def test_glass_turns_solid_when_asked_or_unsupported(self):
        for page, (css, _) in self.pages.items():
            flat = css.replace(" ", "")
            for query in ("@supportsnot((backdrop-filter:blur(1px))or(-webkit-backdrop-filter:blur(1px)))",
                          "@media(prefers-reduced-transparency:reduce)", "@media(prefers-contrast:more)",
                          "@media(forced-colors:active)", "@media(prefers-reduced-motion:reduce)"):
                self.assertTrue(query in flat, f"{page}: {query}")

    def test_the_contrast_check_itself(self):
        self.assertAlmostEqual(contrast(BLACK, WHITE), 21.0, places=2)
        self.assertAlmostEqual(contrast(colour("#767676"), WHITE), 4.54, places=2)
        self.assertEqual(over(colour("rgba(255,255,255,0.5)"), BLACK)[:3], (127.5, 127.5, 127.5))
        self.assertEqual(themes(":root{--a:#000000;--b:#111111}\n@media (prefers-color-scheme:dark){:root{--a:#FFFFFF}}"),
                         {"light": {"a": "#000000", "b": "#111111"}, "dark": {"a": "#FFFFFF", "b": "#111111"}})


class CountryPanel(unittest.TestCase):
    """The home page's country panel: every tile opens figures of its own, and every link in them lands."""

    def test_every_tile_has_its_figures_and_its_guide(self):
        for name in ("index.html", "index.en.html"):
            page = (APP.parent / name).read_text(encoding="utf-8")
            data = json.loads(re.search(r"const DATA = (\{.*?\}), L = ", page, re.S).group(1).replace("<\\/", "</"))
            tiles = re.findall(r'class="tile[^"]*" data-code="([A-Z]{2})" aria-expanded="false" aria-controls="cpanel"', page)
            self.assertEqual(len(tiles), 21, name)
            self.assertEqual(page.count('id="cpanel"'), 1, name)
            for code in tiles:
                d = data[code]["d"]
                for key in ("title", "src", "net", "net_it", "gross", "gross_it", "share", "share_it", "prices",
                            "housing", "unemp", "unemp_it", "jobs"):
                    self.assertTrue(d[key].strip(), f"{name} {code}: {key}")
                self.assertTrue(0 < d["share_it_w"] < 100 and 0 < d["share_w"] < 100, f"{name} {code}")
                self.assertTrue((APP.parent / d["guide"]).is_file(), f"{name} {code}: {d['guide']}")


class MovingGuides(unittest.TestCase):
    """The app sends whoever looks at a country's jobs to the site's guide for moving there."""

    def test_every_guide_is_linked_and_every_link_lands(self):
        source = (APP / "app.js").read_text(encoding="utf-8")
        linked = dict(re.findall(r"([A-Z]{2}): '([a-z-]+)'", re.search(r"const GUIDES = \{(.*?)\};", source, re.S).group(1)))
        written = {p.stem.upper() for p in (APP.parent.parent / "relocation" / "guides").glob("??.json")}
        self.assertEqual(set(linked), written)
        for code, slug in linked.items():
            self.assertTrue((APP.parent / "paesi" / f"{slug}.html").is_file(), code)


class FrontDoor(unittest.TestCase):
    """The Italian home page is the site's front door: a browser that reads no Italian is shown the English
    one, hidden until the script sees the browser's languages, and never redirected."""

    def test_the_italian_page_offers_english_and_the_english_page_does_not(self):
        italian = (APP.parent / "index.html").read_text(encoding="utf-8")
        english = (APP.parent / "index.en.html").read_text(encoding="utf-8")
        hint = re.search(r'<p class="wrap langhint" id="langhint" lang="en" hidden>.*?href="index.en.html".*?</p>', italian)
        self.assertIsNotNone(hint)
        self.assertNotIn('id="langhint"', english)
        self.assertIn(r"/^it\b/i.test(l)", italian, "whoever reads Italian is not told the page is in Italian")
        self.assertNotIn("location.replace", italian)
        self.assertIn("navigator.languages", italian)


class Markup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = (APP / "index.html").read_text(encoding="utf-8")

    def test_the_policy_allows_this_site_only(self):
        policy = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', self.page).group(1)
        rules = dict((part.split()[0], part.split()[1:]) for part in policy.split(";") if part.strip())
        self.assertEqual(rules["default-src"], ["'none'"])
        for directive in ("script-src", "connect-src", "worker-src", "manifest-src"):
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

    def test_what_opens_with_no_network_is_everything_the_page_asks_for(self):
        kept = re.findall(r"'([^']+)'", re.search(r"const SHELL = \[(.*?)\];", (APP / "sw.js").read_text(encoding="utf-8"), re.S).group(1))
        self.assertEqual(len(kept), len(set(kept)))
        for name in set(kept) - {"plan.json"}:       # plan.json is written by the build, from relocation/
            self.assertTrue((APP / name).is_file(), name)
        asked = set(re.findall(r'<script[^>]* src="([^"]+)"', self.page)) | set(re.findall(r'<link[^>]*rel="(?:stylesheet|icon|manifest|preload)"[^>]*href="([^"]+)"', self.page))
        asked |= set(re.findall(r'<link[^>]*href="([^"]+)"[^>]*rel="(?:stylesheet|icon|manifest|preload)"', self.page))
        asked |= set(re.findall(r'url\("?([^")]+\.woff2)"?\)', (APP / "app.css").read_text(encoding="utf-8")))
        for source in ((APP / name).read_text(encoding="utf-8") for name in ("plan.js", "interview.js")):
            asked |= set(re.findall(r"fetch\(`([^?`]+)", source))
        self.assertGreater(len(asked), 12)
        self.assertEqual(sorted({name.split("?")[0] for name in asked} - set(kept)), [])

    def test_the_app_on_a_home_screen(self):
        manifest = json.loads((APP / "app.webmanifest").read_text(encoding="utf-8"))
        self.assertEqual((manifest["name"], manifest["display"], manifest["start_url"], manifest["scope"]), ("Abroadway", "standalone", "./", "./"))
        sizes = {}
        for icon in manifest["icons"]:
            data = (APP / icon["src"]).read_bytes()
            sizes[icon.get("purpose", "any")] = sizes.get(icon.get("purpose", "any"), []) + [icon["sizes"]]
            if icon["type"] == "image/png":
                self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n", icon["src"])
                wide, high = (int.from_bytes(data[at:at + 4], "big") for at in (16, 20))
                self.assertEqual(icon["sizes"], f"{wide}x{high}", icon["src"])
        self.assertIn("192x192", sizes["any"])
        self.assertIn("512x512", sizes["any"])
        self.assertIn("512x512", sizes["maskable"])
        self.assertIn("linked().get('open') === 'apps'", (APP / "app.js").read_text(encoding="utf-8"))
        self.assertEqual([s["url"] for s in manifest["shortcuts"]], ["./#open=apps"])

    def test_a_change_to_a_page_is_a_new_copy_and_a_new_night_is_not(self):
        import build_web
        with tempfile.TemporaryDirectory() as folder:
            def stamped(change: str = "", night: str = "") -> str:
                site = Path(tempfile.mkdtemp(dir=folder))
                for part in ("app", "fonts", "brand"):
                    shutil.copytree(APP.parent / part, site / part)
                (site / "app" / "plan.json").write_text("{}", encoding="utf-8")
                (site / "app" / "board.json").write_text(night, encoding="utf-8")
                with (site / "app" / "money.js").open("a", encoding="utf-8") as script:
                    script.write(change)
                stamp = build_web.stamp_shell(site / "app")
                self.assertIn(f"const BUILD = '{stamp}';", (site / "app" / "sw.js").read_text(encoding="utf-8"))
                return stamp
            first = stamped()
            self.assertRegex(first, r"^[0-9a-f]{12}$")
            self.assertEqual(stamped(night="{}"), first)
            self.assertNotEqual(stamped(change="// changed"), first)

    def test_the_worker_locks_its_requests_down_before_loading_anything(self):
        worker = (APP / "worker.js").read_text(encoding="utf-8")
        guard = worker.index("self.fetch = ")
        self.assertLess(guard, worker.index("import("), "the guard must come before the engine is imported")
        for name in ("XMLHttpRequest", "'WebSocket', 'EventSource', 'WebTransport'"):
            self.assertIn(name, worker[:worker.index("const coming")])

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
