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

    def test_no_description_starts_with_a_label(self):
        """The prompt's "**शीर्षक:**" line once leaked into 13 descriptions."""
        for e in self.eds:
            self.assertFalse(e.description.startswith("शीर्षक"), e.url)

    def test_url_shape(self):
        e = self.eds[0]
        self.assertRegex(e.url, r"^/editor/\d{8}/$")
        html = render.editorial_page(e, self.eds)
        self.assertIn(f'<link rel="canonical" href="https://news.manzill.com{e.url}">', html)
        self.assertIn('"@type": "NewsArticle"', html)
        self.assertIn("<!--PAGESCALE-->", html)
        self.assertIn('href="/site-links.css"', html)

    def test_header_section_nav(self):
        """Same red-header row as News and /breaking: the "पुरानी संपादकीयें" dropdown,
        then ब्रेकिंग; no जयपुर न्यूज़ tab (the breadcrumb links home), no ← होम,
        no old picker."""
        for html in (render.editorial_page(self.eds[0], self.eds), render.home_page(self.eds)):
            self.assertEqual(html.count('class="sec-nav"'), 1)
            self.assertIn('<select class="sec-pick" data-src="/editor/editions.json"', html)
            nav = html[html.index('class="sec-nav"'):html.index("</nav>", html.index('class="sec-nav"'))]
            self.assertLess(nav.index("sec-pick"), nav.index('href="/breaking/"'))
            self.assertNotIn('href="/"', nav)
            self.assertIn('<a href="/">जयपुर न्यूज़</a>', html)
            self.assertNotIn('href="/editor/">', nav)
            for gone in ("← होम", "edition-picker", "aria-current"):
                self.assertNotIn(gone, html)

    def test_editions_json_has_hindi_dates(self):
        import json
        first = json.loads(render.editions_json(self.eds))[0]
        self.assertEqual(first["url"], self.eds[0].url)
        self.assertEqual(first["label"], render.hi_date(self.eds[0].date))

    def test_news_sitemap_window(self):
        xml = render.news_sitemap(self.eds, self.eds[0].date)
        self.assertIn(self.eds[0].url, xml)
        old = [e for e in self.eds if e.date < self.eds[0].date.replace(day=1)]
        if old:
            self.assertNotIn(f"{old[0].url}<", xml)

    def test_author_is_the_one_person_of_www_manzill_com(self):
        """Every post names the editor as the Person of www.manzill.com (same @id,
        url = its one profile page); no /editor page is a second ProfilePage."""
        import json
        import re
        ld = re.compile(r'<script type="application/ld\+json">\n(.*?)\n</script>', re.S)
        post = json.loads(ld.search(render.editorial_page(self.eds[0], self.eds)).group(1))
        self.assertEqual(post["author"]["@id"], "https://www.manzill.com/#person")
        self.assertEqual(post["author"]["url"], "https://www.manzill.com/manzill-surolia")
        pages = [render.static_page(p, self.eds) for p in render.load_pages()]
        for html in pages + [render.home_page(self.eds)]:
            self.assertNotIn("ProfilePage", html)
        about = next(h for p, h in zip(render.load_pages(), pages) if p.name == "about")
        self.assertIn('href="https://www.manzill.com/manzill-surolia"', about)

    def test_build_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            first = render.build(out, date(2026, 12, 5))
            self.assertTrue(first)
            self.assertEqual(render.build(out, date(2026, 12, 5)), [])


if __name__ == "__main__":
    unittest.main()
