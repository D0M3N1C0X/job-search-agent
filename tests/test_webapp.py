"""The dashboard payload, the page it renders, and the write-back API."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from jsa.dashboard import charts_for, collect, funnel_stats
from jsa.models import Job, Score
from jsa.serve import apply_update
from jsa.store import Store
from jsa.webapp import render_page


def job(**kw):
    base = dict(source="greenhouse", company="Acme", title="HR Advisor",
                url="https://example.com/1", location="Kraków, Poland", country="PL",
                description="Employee relations and HR policy work across EMEA.")
    base.update(kw)
    return Job(**base)


class WebCase(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.store = Store(Path(self._tmp.name) / "jobs.db")
        self.job = job()
        self.store.upsert_job(self.job)
        self.store.save_score(Score(self.job.id, "hr_advisory", 82, "pass",
                                    {"title": {"points": 30, "max": 30, "strong": ["hr advisor"],
                                               "good": [], "weak": []}}))

    def tearDown(self):
        self.store.close()
        self._tmp.cleanup()


class TestPayload(WebCase):
    def test_collect_includes_the_fields_the_page_renders(self):
        data = collect(self.store, interactive=True)
        self.assertEqual(len(data["jobs"]), 1)
        entry = data["jobs"][0]
        for key in ("id", "company", "title", "score", "verdict", "track",
                    "breakdown", "status", "notes", "description"):
            self.assertIn(key, entry)
        self.assertTrue(data["interactive"])

    def test_notes_reach_the_payload(self):
        self.store.set_notes(self.job.id, "Ask about the Italian desk.")
        self.assertEqual(collect(self.store, interactive=False)["jobs"][0]["notes"],
                         "Ask about the Italian desk.")

    def test_payload_is_json_serialisable(self):
        json.dumps(collect(self.store, interactive=False))  # must not raise

    def test_description_is_truncated(self):
        long_job = job(title="Long Role", description="x" * 5000)
        self.store.upsert_job(long_job)
        self.store.save_score(Score(long_job.id, "hr_advisory", 70, "pass", {}))
        lengths = [len(j["description"]) for j in collect(self.store, interactive=False)["jobs"]]
        self.assertTrue(all(n <= 1400 for n in lengths), lengths)


class TestPage(WebCase):
    def page(self, interactive):
        data = collect(self.store, interactive=interactive)
        return render_page(data, charts_for(funnel_stats(self.store)))

    def test_page_is_self_contained(self):
        html = self.page(False)
        self.assertNotIn("<script src=", html)
        self.assertNotIn('<link rel="stylesheet"', html)
        self.assertNotIn("cdn.", html)

    def test_page_embeds_its_data_and_the_job(self):
        html = self.page(False)
        self.assertIn("window.__JSA__", html)
        self.assertIn("HR Advisor", html)

    def test_static_export_declares_itself_read_only(self):
        self.assertIn("static export", self.page(False))
        self.assertIn('"interactive": false', self.page(False))

    def test_served_page_declares_itself_writable(self):
        self.assertIn('"interactive": true', self.page(True))

    def test_no_function_shadows_a_browser_global(self):
        # `open` and `close` are window methods; a handler bound to the wrong
        # one fails silently in the browser.
        html = self.page(False)
        self.assertNotIn("function open(", html)
        self.assertNotIn("function close(", html)

    def test_theme_is_defined_for_light_and_dark(self):
        html = self.page(False)
        self.assertIn("prefers-color-scheme:dark", html)
        self.assertIn('[data-theme="dark"]', html)


class TestWriteBack(WebCase):
    def test_status_and_note_are_saved(self):
        result = apply_update(self.store, self.job.id,
                              {"status": "shortlisted", "notes": "Worth a call."})
        self.assertEqual(result, {"status": "shortlisted", "notes": "Worth a call.", "feedback": ""})
        self.assertEqual(self.store.application(self.job.id)["notes"], "Worth a call.")

    def test_unknown_status_is_refused(self):
        with self.assertRaises(ValueError):
            apply_update(self.store, self.job.id, {"status": "promoted"})

    def test_a_note_alone_starts_tracking_the_job(self):
        apply_update(self.store, self.job.id, {"notes": "Interesting."})
        self.assertEqual(self.store.application(self.job.id)["status"], "shortlisted")

    def test_saving_a_note_does_not_reset_the_status(self):
        self.store.set_status(self.job.id, "submitted")
        apply_update(self.store, self.job.id, {"notes": "Followed up."})
        self.assertEqual(self.store.application(self.job.id)["status"], "submitted")

    def test_changes_are_recorded_in_the_event_log(self):
        apply_update(self.store, self.job.id, {"status": "ready", "notes": "Done."})
        kinds = [e["kind"] for e in self.store.events(self.job.id)]
        self.assertIn("status:ready", kinds)


if __name__ == "__main__":
    unittest.main()


class AssetsCase(unittest.TestCase):
    """The stylesheet and script ship as package data and end up inlined in the page."""

    def test_assets_are_packaged_and_inlined(self):
        from importlib import resources

        from jsa import webapp
        for name, block in (("dashboard.css", webapp.CSS), ("dashboard.js", webapp.JS)):
            text = (resources.files("jsa") / "assets" / name).read_text(encoding="utf-8")
            self.assertTrue(text.strip(), name)
            self.assertEqual(block, "\n" + text)
        self.assertIn("assets/*.css", Path("pyproject.toml").read_text())
        self.assertIn("assets/*.js", Path("pyproject.toml").read_text())


class TestLook(WebCase):
    """The dashboard and the demo built from it wear the site's look: Archivo inside the page, and every word the
    page can name present in both languages."""

    def test_the_typeface_travels_inside_the_page(self):
        from jsa.webapp import font_css
        css = font_css()
        self.assertEqual(css.count("font-family:Archivo"), 2)
        self.assertIn("font-stretch:62% 125%", css)
        self.assertTrue(Path("jsa/assets/OFL-Archivo.txt").exists())
        self.assertIn("assets/OFL-Archivo.txt", Path("pyproject.toml").read_text())

    def test_every_word_the_page_names_exists_in_every_language(self):
        import re

        from jsa.i18n import bundle
        data = collect(self.store, interactive=False)
        page = render_page(data, charts_for(funnel_stats(self.store)))
        script = (Path("jsa") / "assets" / "dashboard.js").read_text(encoding="utf-8")
        named = set(re.findall(r'data-i18n(?:-html|-ph|-title|-aria)?="([a-z0-9_]+)"', page))
        named |= set(re.findall(r"\bT\.([a-z][a-z0-9_]*)", script))
        named |= {f"v_{v}" for v in ("pass", "review", "reject")}
        self.assertIn("s_shortlisted", named)
        for lang, table in bundle().items():
            self.assertEqual(sorted(named - set(table)), [], lang)


class DashboardColours(unittest.TestCase):
    """Light and dark, the dashboard's colours keep WCAG 2.2 AA contrast, also on its glass."""

    TEXT = [("ink", "bg"), ("ink-2", "bg"), ("ink-3", "bg"), ("ink", "panel"), ("ink-2", "panel"), ("ink-3", "panel"),
            ("ink-2", "panel-2"), ("ink-3", "panel-2"), ("ink", "chosen"), ("bg", "ink"), ("review", "panel"),
            ("accent-ink", "bg"), ("accent-ink", "panel"), ("accent-ink", "accent-soft"), ("on-accent", "accent"),
            ("pass", "pass-bg"), ("review", "review-bg"), ("reject", "reject-bg"), ("ink-2", "reject-bg"),
            # The board: the count, the figures, the detail's head, a status.
            ("flap-ink", "board"), ("flap-ink", "flap"), ("flap-ink", "flap-lo"), ("flap-ink", "board-2"),
            ("board-ink", "board"), ("board-muted", "board"), ("board-muted", "board-2"), ("board-link", "board"),
            ("board", "flap-ink")]
    # Field borders, bars on their track and in the charts: 3:1.
    UI = [("field", "panel"), ("field", "bg"), ("bar", "line-2"), ("bar", "panel"), ("accent-ink", "line-2")]
    GLASS = [("glass", ("ink", "ink-2")), ("glass-board", ("flap-ink",))]

    @classmethod
    def setUpClass(cls):
        import re
        css = (Path("jsa") / "assets" / "dashboard.css").read_text(encoding="utf-8")
        block = lambda pattern: dict(re.findall(r"--([a-z0-9-]+)\s*:\s*([^;]+?)\s*(?:;|$)",  # noqa: E731
                                                re.search(pattern, css, re.S | re.M).group(1)))
        cls.light = block(r"^:root\{(.*?)\}")
        cls.system_dark = block(r"@media \(prefers-color-scheme:dark\)\{\s*:root:not\(\[data-theme=\"light\"\]\)\{(.*?)\}")
        cls.chosen_dark = block(r"^:root\[data-theme=\"dark\"\]\{(.*?)\}")
        cls.css = css

    def themes(self):
        return {"light": self.light, "dark": dict(self.light, **self.chosen_dark)}

    def test_the_dark_theme_is_the_same_chosen_or_from_the_system(self):
        self.assertEqual(self.system_dark, self.chosen_dark)

    def test_text_and_borders(self):
        from tests.test_web_app import colour, contrast
        for theme, tokens in self.themes().items():
            for pairs, least in ((self.TEXT, 4.5), (self.UI, 3.0)):
                for fg, bg in pairs:
                    ratio = contrast(colour(tokens[fg]), colour(tokens[bg]))
                    self.assertGreaterEqual(ratio, least, f"{theme}: --{fg} on --{bg} is {ratio:.2f}:1")

    def test_glass_holds_with_black_or_white_underneath(self):
        from tests.test_web_app import BLACK, WHITE, colour, contrast, over
        for theme, tokens in self.themes().items():
            for glass, inks in self.GLASS:
                for under in (BLACK, WHITE):
                    surface = over(colour(tokens[glass]), under)
                    for fg in inks:
                        ratio = contrast(colour(tokens[fg]), surface)
                        self.assertGreaterEqual(ratio, 4.5, f"{theme}: --{fg} on --{glass} is {ratio:.2f}:1")

    def test_what_is_read_sits_on_solid_surfaces(self):
        from tests.test_web_app import colour
        for theme, tokens in self.themes().items():
            for name in ("bg", "panel", "panel-2", "board", "board-2", "accent-soft"):
                self.assertEqual(colour(tokens[name])[3], 1.0, f"{theme}: --{name} is see-through")

    def test_glass_turns_solid_when_asked_or_unsupported(self):
        flat = self.css.replace(" ", "")
        for query in ("@supportsnot((backdrop-filter:blur(1px))or(-webkit-backdrop-filter:blur(1px)))",
                      "@media(prefers-reduced-transparency:reduce)", "@media(prefers-contrast:more)",
                      "@media(forced-colors:active)", "@media(prefers-reduced-motion:reduce)"):
            self.assertIn(query, flat)
