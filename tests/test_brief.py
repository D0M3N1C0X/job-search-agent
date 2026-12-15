"""The one-page brief: rendered from the HTML in the repository, one page, and its scoring figure still true."""

import hashlib
import io
import json
import re
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DELIVERABLES = ROOT / "deliverables"


class Brief(unittest.TestCase):

    def test_pdf_was_rendered_from_the_current_brief(self):
        recorded = (DELIVERABLES / "brief.pdf.sha256").read_text().split()[0]
        self.assertEqual(recorded, hashlib.sha256((DELIVERABLES / "brief.html").read_bytes()).hexdigest(),
                         "deliverables/brief.html changed: run python3 tools/render_brief.py")

    def test_pdf_is_one_page(self):
        pdf = (DELIVERABLES / "brief.pdf").read_bytes()
        self.assertEqual(len(re.findall(rb"/Type\s*/Page(?!s)", pdf)), 1)

    def test_the_held_out_figure_is_what_evaluate_prints(self):
        from jsa.cli import main
        out = io.StringIO()
        with redirect_stdout(out):
            main(["evaluate", "--json", "--quiet"])
        result = json.loads(out.getvalue())
        figure = f"{result['right']} of {result['postings']}"
        for page in (DELIVERABLES / "brief.html", ROOT / "README.md"):
            self.assertIn(figure, page.read_text(encoding="utf-8"), page.name)
        self.assertEqual(result["missed"], [], "the brief says no posting worth applying to is rejected")


if __name__ == "__main__":
    unittest.main()
