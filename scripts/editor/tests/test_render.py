"""Renderer tests: Markdown subset, front matter, URLs, feeds, idempotency."""
from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path

from editor import paths, render


class MarkdownTest(unittest.TestCase):
    def test_blocks(self):
        out = render.md_to_html("# शीर्षक\n\n## संपादक की राय\n\npara one\nline two\n\n* **a**: x\n* b")
        self.assertIn("<h1>शीर्षक</h1>", out)
        self.assertIn("<h2>संपादक की राय</h2>", out)
        self.assertIn("<p>para one line two</p>", out)
        self.assertIn("<li><strong>a</strong>: x</li>", out)

    def test_escapes_html(self):
        self.assertIn("&lt;script&gt;", render.md_to_html("<script>x</script>"))

    def test_links_italic_and_smart_quotes(self):
        out = render.inline("*अंतिम* [fb](https://fb.com/manzill) 'विकास' court's \"x\"")
        self.assertIn("<em>अंतिम</em>", out)
        self.assertIn('<a href="https://fb.com/manzill">fb</a>', out)
        self.assertIn("‘विकास’", out)
        self.assertIn("court’s", out)
        self.assertIn("“x”", out)


class FrontMatterTest(unittest.TestCase):
    def test_quoted_values(self):
        meta, body = render.parse_front_matter('---\ndate: 2026-12-05\ntitle: "a: \\"b\\""\n---\n\n# h\n')
        self.assertEqual(meta["title"], 'a: "b"')
        self.assertEqual(body, "# h\n")


class SiteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.eds = render.load_editorials()

    def test_every_source_loads_newest_first(self):
        n = len(list(paths.EDITORIALS_DIR.glob("*/*/*.md")))
        self.assertEqual(len(self.eds), n)
        self.assertEqual(self.eds, sorted(self.eds, key=lambda e: e.date, reverse=True))

    def test_url_shape(self):
        e = self.eds[0]
        self.assertRegex(e.url, r"^/editor/\d{8}/$")
        html = render.editorial_page(e, self.eds)
        self.assertIn(f'<link rel="canonical" href="https://news.manzill.com{e.url}">', html)
        self.assertIn('"@type": "NewsArticle"', html)
        self.assertIn("<!--PAGESCALE-->", html)
        self.assertIn('href="/site-links.css"', html)

    def test_header_section_nav(self):
        """Same red-header tabs as News and /breaking, संपादकीय current; no ← होम."""
        post = render.editorial_page(self.eds[0], self.eds)
        home = render.home_page(self.eds)
        for html, tab in ((post, '<a class="sec-tab" href="/editor/" aria-current="true">संपादकीय</a>'),
                          (home, '<span class="sec-tab" aria-current="page">संपादकीय</span>')):
            self.assertEqual(html.count('class="sec-nav"'), 1)
            self.assertIn(tab, html)
            self.assertIn('<a class="sec-tab" href="/">जयपुर न्यूज़</a>', html)
            self.assertEqual(html.count("aria-current="), 1)
            self.assertNotIn("← होम", html)

    def test_news_sitemap_window(self):
        xml = render.news_sitemap(self.eds, self.eds[0].date)
        self.assertIn(self.eds[0].url, xml)
        old = [e for e in self.eds if e.date < self.eds[0].date.replace(day=1)]
        if old:
            self.assertNotIn(f"{old[0].url}<", xml)

    def test_build_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            first = render.build(out, date(2026, 12, 5))
            self.assertTrue(first)
            self.assertEqual(render.build(out, date(2026, 12, 5)), [])


if __name__ == "__main__":
    unittest.main()
