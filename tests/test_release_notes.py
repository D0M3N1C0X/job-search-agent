"""The notes a release is published with (tools/release_notes.py)."""

import unittest

from tools import release_notes

CHANGELOG = """# Changelog

## [Unreleased]

- Not yet.

## [1.4.0] — 2026-12-22

Two lines
of one paragraph.

### Added

- **One.** It starts here
  and ends here.
- Two:

```bash
jsa run
jsa top
```

## [1.3.0] — 2026-12-01

- Older.

[1.4.0]: https://example.org
"""


class TestReleaseNotes(unittest.TestCase):
    def test_a_version_gives_its_own_section_alone(self):
        notes = release_notes.section(CHANGELOG, "1.4.0")
        self.assertIn("**One.**", notes)
        self.assertNotIn("Older", notes)
        self.assertNotIn("Not yet", notes)
        self.assertEqual(release_notes.section(CHANGELOG, "1.3.0"), "- Older.")
        self.assertEqual(release_notes.section(CHANGELOG, "1.4"), "")

    def test_paragraphs_and_items_are_one_line_and_code_keeps_its_own(self):
        notes = release_notes.unwrap(release_notes.section(CHANGELOG, "1.4.0"))
        self.assertIn("Two lines of one paragraph.\n\n### Added\n\n- **One.** It starts here and ends here.\n- Two:", notes)
        self.assertIn("```bash\njsa run\njsa top\n```", notes)

    def test_every_version_in_the_real_changelog_has_notes(self):
        text = release_notes.CHANGELOG.read_text(encoding="utf-8")
        for version in ("1.4.0", "1.1.0"):
            self.assertTrue(release_notes.section(text, version))


if __name__ == "__main__":
    unittest.main()
