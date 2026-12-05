"""Pin the /editor folder + URL scheme (stdlib only).

    cd scripts && python -m unittest discover -s editor/tests -t .
"""
from __future__ import annotations

import unittest

from editor.paths import EDITORIALS_DIR, OUT_DIR, REPO_ROOT, output_path, page_path, slug


class OutputPathTest(unittest.TestCase):
    def test_groups_by_year_and_month(self):
        self.assertEqual(output_path("2026-06-20"), EDITORIALS_DIR / "2026" / "06" / "2026-06-20.md")

    def test_month_and_year_rollover(self):
        self.assertEqual(output_path("2026-08-01").parent, EDITORIALS_DIR / "2026" / "08")
        self.assertEqual(output_path("2027-01-01").parent, EDITORIALS_DIR / "2027" / "01")

    def test_leap_day(self):
        self.assertEqual(output_path("2028-02-29"), EDITORIALS_DIR / "2028" / "02" / "2028-02-29.md")

    def test_sources_hidden_from_jekyll(self):
        # GitHub Pages runs Jekyll over this repo; "_" folders are never published.
        self.assertTrue(EDITORIALS_DIR.name.startswith("_"))


class UrlTest(unittest.TestCase):
    def test_slug_is_compact_date(self):
        self.assertEqual(slug("2026-12-05"), "20261205")

    def test_page_path(self):
        self.assertEqual(page_path("2026-12-05"), OUT_DIR / "20261205" / "index.html")
        self.assertEqual(OUT_DIR, REPO_ROOT / "editor")


if __name__ == "__main__":
    unittest.main()
