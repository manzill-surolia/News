"""Rendering, the stylesheet contract, escaping, and the keep-last-page path."""

from __future__ import annotations

import difflib
import json
import re
import unittest
from datetime import timedelta
from pathlib import Path

from breaking import config, contract, feeds, render
from breaking.util import esc, iso, now_utc, parse_iso

from . import support

STYLE_RE = re.compile(r"<style>\n(.*?)\n(?:    )?</style>", re.S)


class StyleContractTest(unittest.TestCase):
    """The stylesheet the section structure was written against must not drift."""

    def test_template_style_matches_the_frozen_archive_page(self):
        frozen = config.BREAKING_DIR / "2026" / "08" / "02" / "index.html"
        self.assertTrue(frozen.exists(), "the frozen reference page is missing")
        published = STYLE_RE.search(
            frozen.read_text(encoding="utf-8")).group(1)
        ours = (config.TEMPLATES / "style.css").read_text(
            encoding="utf-8").rstrip("\n")
        self.assertEqual(ours, published,
                         "templates/style.css no longer matches the published page")

    def test_rendered_page_carries_the_style_block_verbatim(self):
        html = render.render_page(support.sample_state(), mode="live")
        rendered = STYLE_RE.search(html).group(1)
        expected = (config.TEMPLATES / "style.css").read_text(
            encoding="utf-8").rstrip("\n")
        self.assertEqual(rendered, expected)


class PageScaleTest(unittest.TestCase):
    """Every page draws itself at window / 1600 on desktop, set in <head>."""

    HEAD_RE = re.compile(r"<head>(.*?)</head>", re.S)

    def assert_in_head_once(self, html: str) -> None:
        self.assertEqual(html.count("<!--PAGESCALE-->"), 1)
        self.assertIn(render.PAGE_SCALE_HTML, self.HEAD_RE.search(html).group(1))

    def test_live_and_archive_pages_carry_it(self):
        for mode, slug in (("live", ""), ("archive", "2026/10/08")):
            with self.subTest(mode=mode):
                self.assert_in_head_once(
                    render.render_page(support.sample_state(), mode=mode, slug=slug))

    def test_the_archive_index_carries_it(self):
        self.assert_in_head_once(render.render_archive_index([]))

    def test_the_script_scales_desktop_only_between_point_eight_and_one(self):
        js = render.PAGE_SCALE_HTML
        self.assertIn("(min-width: 1024px) and (hover: hover) and (pointer: fine)", js)
        self.assertIn("Math.min(1,Math.max(0.8,innerWidth/1600))", js)
        self.assertIn("addEventListener('resize',f)", js)

    def test_the_live_sitemap_refresh_adds_it_to_an_older_live_page(self):
        html = render.render_page(support.sample_state(), mode="live")
        older = html.replace(f"    {render.PAGE_SCALE_HTML}\n", "")
        self.assertNotIn("<!--PAGESCALE-->", older)
        refreshed = render.refresh_sitemap(older, [])
        self.assert_in_head_once(refreshed)


class SectionNavTest(unittest.TestCase):
    """The site-wide red-header row: the section's "पुराने …" dropdown, then the
    other sections in the fixed order जयपुर न्यूज़ → ब्रेकिंग → संपादकीय. Only News
    shows two: /breaking and /editor drop the जयपुर न्यूज़ tab, which their
    breadcrumb title already links (owner, 19 Dec 2026)."""

    ITEM_RE = re.compile(r'<select class="sec-pick" data-src="([^"]+)"[^>]*>|<a class="sec-tab[^"]*" href="([^"]+)">')

    def items(self, html: str) -> list[str]:
        nav = re.search(r'<nav class="sec-nav".*?</nav>', html, re.S).group(0)
        return [m.group(1) or m.group(2) for m in self.ITEM_RE.finditer(nav)]

    def assert_breaking_row(self, html: str) -> None:
        self.assertEqual(html.count('class="sec-nav"'), 1)
        self.assertEqual(html.count('href="/site-links.css"'), 1)
        self.assertEqual(html.count('src="/sec-nav.js"'), 1)
        self.assertEqual(self.items(html), ["/breaking/archive/editions.json", "/editor/"])
        self.assertNotIn("aria-current", render.SECNAV_RE.search(html).group(0))

    def test_rows_of_all_three_sections(self):
        rows = {sid: self.items(render.section_nav(sid)) for sid in ("news", "breaking", "editor")}
        self.assertEqual(rows, {
            "news": ["/archive/editions.json", "/breaking/", "/editor/"],
            "breaking": ["/breaking/archive/editions.json", "/editor/"],
            "editor": ["/editor/editions.json", "/breaking/"],
        })

    def test_dropdown_offers_the_archive_without_javascript(self):
        nav = render.section_nav("breaking")
        self.assertIn('<option value="">पुरानी ब्रेकिंग</option>'
                      '<option value="/breaking/archive/">सभी ब्रेकिंग →</option>', nav)

    def test_every_page_kind_carries_the_row(self):
        for html in (render.render_page(support.sample_state(), mode="live"),
                     render.render_page(support.sample_state(), mode="archive", slug="2026/10/08"),
                     render.render_archive_index([])):
            self.assert_breaking_row(html)

    def test_the_banner_drops_the_pills_the_row_replaced(self):
        html = render.render_page(support.sample_state(), mode="archive", slug="2026/10/08")
        banner = re.search(r'<header class="breaking-banner">.*?</header>', html, re.S).group(0)
        self.assertNotIn('class="archive-link"', banner)
        older = html.replace("</span>\n        </span>",
                             '</span>\n          <a class="archive-link" href="/breaking/archive">पुरालेख</a>'
                             '\n          <a class="archive-link" href="/editor/" aria-label="जयपुर संपादकीय">'
                             'संपादकीय</a>\n        </span>', 1)
        self.assertNotEqual(older, html)
        self.assertEqual(render.ensure_header(older), html)

    def test_fresh_render_is_a_fixed_point_of_ensure_header(self):
        for mode in ("live", "archive"):
            html = render.render_page(support.sample_state(), mode=mode, slug="2026/10/08")
            self.assertEqual(render.ensure_shared_blocks(html), html)

    def test_older_page_with_a_date_strip_gets_it_last_in_the_banner(self):
        html = render.render_page(support.sample_state(), mode="archive", slug="2026/10/08")
        older = (render.SECNAV_RE.sub("", html).replace("\n        \n", "\n")
                 .replace('    <link rel="stylesheet" href="/site-links.css">\n', ""))
        self.assertNotIn("sec-nav", older)
        added = render.ensure_header(older)
        self.assert_breaking_row(added)
        banner = re.search(r'<header class="breaking-banner">.*?</header>', added, re.S).group(0)
        self.assertLess(banner.index('class="date-strip"'), banner.index("<!--SECNAV-->"))
        self.assertEqual(render.ensure_header(added), added)

    def test_legacy_page_without_a_date_strip_gets_it_after_the_label(self):
        legacy = ('<html><head>\n<style>\nx\n</style>\n</head><body>\n'
                  '    <header class="breaking-banner">\n      <div class="bn-inner">\n'
                  '        <span class="live-chip"><span class="ping"></span>लाइव</span>\n'
                  '        <span class="bn-label">लाइव ब्रेकिंग न्यूज़</span>\n'
                  '      </div>\n    </header>\n</body></html>')
        added = render.ensure_header(legacy)
        self.assert_breaking_row(added)
        self.assertIn('ब्रेकिंग न्यूज़</span>\n        <!--SECNAV-->', added)
        self.assertEqual(render.ensure_header(added), added)

    def test_the_dated_page_refresh_adds_it(self):
        html = render.render_page(support.sample_state(), mode="archive", slug="2026/10/08")
        older = render.SECNAV_RE.sub("", html)
        refreshed = render.refresh_page_blocks(older, related_cards=[], days=[],
                                               month_of="2026-10")
        self.assertEqual(refreshed.count('class="sec-nav"'), 1)

    def test_editions_json_lists_dated_pages_newest_first(self):
        from breaking import syndicate
        days = [syndicate.ArchiveDay(slug=s, headline="h", description="d",
                                     date=syndicate.snapshot_date(s))
                for s in ("2026/12/05", "2026/12/04")]
        self.assertEqual(json.loads(render.editions_json(days)), [
            {"url": "/breaking/2026/12/05/", "label": "5 दिसंबर 2026"},
            {"url": "/breaking/2026/12/04/", "label": "4 दिसंबर 2026"}])


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.state = support.sample_state()

    def test_live_page_passes_the_contract(self):
        html = render.render_page(self.state, mode="live")
        fails = [str(f) for f in contract.check(html, mode="live")
                 if f.level == "FAIL"]
        self.assertEqual(fails, [])

    def test_archive_page_passes_the_contract(self):
        html = render.render_page(self.state, mode="archive", slug="2026/08/04")
        fails = [str(f) for f in contract.check(html, mode="archive")
                 if f.level == "FAIL"]
        self.assertEqual(fails, [])

    def test_no_template_slots_survive(self):
        for mode, slug in (("live", ""), ("archive", "2026/08/04")):
            with self.subTest(mode=mode):
                html = render.render_page(self.state, mode=mode, slug=slug)
                self.assertEqual(render.unfilled(html), [])

    def test_archive_page_is_self_referential_and_static(self):
        html = render.render_page(self.state, mode="archive", slug="2026/08/04")
        url = f"{config.SITE}/breaking/2026/08/04/"
        self.assertIn(f'<link rel="canonical" href="{url}">', html)
        self.assertIn(f'content="{url}"', html)
        # A frozen page that reloads forever is churn for the reader and a bad
        # signal for crawlers.
        self.assertNotIn("http-equiv=\"refresh\"", html)
        self.assertIn("NewsArticle", html)
        self.assertNotIn("LiveBlogPosting", html)

    def test_live_page_is_a_live_blog_with_per_update_timestamps(self):
        html = render.render_page(self.state, mode="live")
        payload = json.loads(
            re.search(r'application/ld\+json">\n(.*?)\n    </script>', html, re.S)
            .group(1).replace("<\\/", "</"))
        live = next(n for n in payload["@graph"]
                    if n["@type"] == "LiveBlogPosting")
        stamps = {u["datePublished"] for u in live["liveBlogUpdate"]}
        self.assertGreater(len(stamps), 1,
                           "every update carries the render instant instead of its own time")
        self.assertLess(live["coverageStartTime"], live["coverageEndTime"])

    def test_timeline_indices_are_sequential(self):
        html = render.render_page(self.state, mode="live")
        found = [int(i) for i in re.findall(
            r'<li class="tl-item" style="--i:(\d+)"', html)]
        self.assertEqual(found, list(range(len(found))))
        self.assertEqual(len(found), len(self.state["lead"]["developments"]))


class EscapingTest(unittest.TestCase):
    def setUp(self):
        blob = (support.FIXTURES / "hostile.xml").read_bytes()
        self.items = feeds.parse_rss(blob, feed_id="hostile")
        self.state = support.sample_state()
        self.state["other_stories"] = [
            {"url": i.url, "title": i.title, "summary": i.summary,
             "outlet": i.outlet, "when": ""} for i in self.items]

    def test_hostile_feed_titles_are_escaped(self):
        html = render.render_page(self.state, mode="live")
        self.assertNotIn("<img src=x", html)
        self.assertNotIn("onerror=alert", html)
        # Exactly one real script element pair plus the JSON-LD block, the
        # page-scale script and the header's /sec-nav.js; a title that closes
        # <script> would add more.
        self.assertEqual(html.count("</script>"), 4)

    def test_javascript_urls_never_reach_an_href(self):
        html = render.render_page(self.state, mode="live")
        self.assertNotIn("javascript:", html)
        self.assertNotIn('href="javascript', html)

    def test_jsonld_cannot_break_out_of_its_script_element(self):
        self.state["lead"]["headline"] = "</script><script>alert(1)</script> जांच"
        html = render.render_page(self.state, mode="live")
        block = re.search(r'application/ld\+json">\n(.*?)\n    </script>',
                          html, re.S).group(1)
        self.assertNotIn("</script", block)
        json.loads(block.replace("<\\/", "</"))     # still valid JSON

    def test_contract_rejects_an_unescaped_script_in_jsonld(self):
        html = render.render_page(support.sample_state(), mode="live")
        broken = html.replace('"@context": "https://schema.org"',
                              '"@context": "</script>"', 1)
        messages = [f.message for f in contract.check(broken, mode="live")]
        self.assertTrue(any("</script>" in m for m in messages), messages)


class FallbackTest(unittest.TestCase):
    """Keep-the-last-page must touch exactly one line."""

    def test_refresh_checked_changes_only_the_checked_stamp(self):
        state = support.sample_state(hours_ago=3)
        html = render.render_page(state, mode="live")
        generated = parse_iso(state["generated_at"])
        updated = render.refresh_checked(html, now_utc() + timedelta(hours=2),
                                         generated)
        changed = [line for line in difflib.unified_diff(
            html.splitlines(), updated.splitlines(), lineterm="", n=0)
            if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))]
        self.assertEqual(len(changed), 2, f"expected one changed line, got {changed}")
        self.assertTrue(all("CHECKED" in line for line in changed))

    def test_refreshed_page_still_passes_the_contract(self):
        state = support.sample_state(hours_ago=3)
        html = render.render_page(state, mode="live")
        updated = render.refresh_checked(
            html, now_utc() + timedelta(hours=2), parse_iso(state["generated_at"]))
        fails = [str(f) for f in contract.check(updated, mode="live")
                 if f.level == "FAIL"]
        self.assertEqual(fails, [])

    def test_a_page_without_the_anchor_is_left_alone(self):
        self.assertIsNone(render.refresh_checked(
            "<html><body>hand-edited</body></html>", now_utc(), now_utc()))

    def test_checked_element_is_absent_when_there_is_nothing_to_say(self):
        # An empty span would render a stray middot from .checked::before.
        state = support.sample_state(hours_ago=0.5, checked_hours_ago=0.5)
        html = render.render_page(state, mode="live")
        self.assertIn("<!--CHECKED--><!--/CHECKED-->", html)
        self.assertNotIn('class="checked"', html)


class ContractTest(unittest.TestCase):
    def test_missing_section_is_a_failure(self):
        html = render.render_page(support.sample_state(), mode="live")
        broken = html.replace('<section class="accountability fade-in">',
                              '<section class="gone">', 1)
        fails = [f.message for f in contract.check(broken, mode="live")
                 if f.level == "FAIL"]
        self.assertTrue(any("जवाबदेही" in m for m in fails), fails)

    def test_leftover_template_slot_is_a_failure(self):
        html = render.render_page(support.sample_state(), mode="live")
        broken = html.replace("<h1>", "<h1>{{HEADLINE}}", 1)
        fails = [f.message for f in contract.check(broken, mode="live")
                 if f.level == "FAIL"]
        self.assertTrue(any("unfilled" in m for m in fails), fails)

    def test_skeleton_placeholder_text_is_a_failure(self):
        html = render.render_page(support.sample_state(), mode="live")
        broken = html.replace("</h1>", " यहाँ दिन की प्रमुख खबर आएगा</h1>", 1)
        fails = [f.message for f in contract.check(broken, mode="live")
                 if f.level == "FAIL"]
        self.assertTrue(any("placeholder" in m for m in fails), fails)

    def test_a_clean_page_has_no_latin_leaks(self):
        html = render.render_page(support.sample_state(), mode="live")
        self.assertEqual(contract.latin_leaks(html), [])

    def test_latin_in_a_card_title_is_detected_and_warned(self):
        html = render.render_page(support.sample_state(), mode="live")
        broken = html.replace("<h3>", "<h3>Breaking ", 1)
        self.assertTrue(contract.latin_leaks(broken))
        # A WARN (not a FAIL) in the shared checker, so a page published before
        # the harness landed does not hard-fail CI; generation enforces the
        # hard stop.
        warns = [f.message for f in contract.check(broken, mode="live")
                 if f.level == "WARN"]
        self.assertTrue(any("Latin" in m for m in warns), warns)

    def test_the_footer_and_links_are_not_treated_as_leaks(self):
        # X.com/Manzill and news.manzill.com are Latin by design and live in the
        # footer, not in a Hindi-only slot.
        html = render.render_page(support.sample_state(), mode="live")
        self.assertIn("X.com/Manzill", html)
        self.assertEqual(contract.latin_leaks(html), [])

    def test_an_escaped_ampersand_is_not_a_leak(self):
        # esc() renders & " ' as &amp; &quot; &#x27;. Those entity names are
        # Latin letters no reader ever sees, and counting them as English froze
        # the hourly run (issue #99).
        card = "<h3>" + esc("जयपुर में बारिश & जलभराव से मुश्किलें") + "</h3>"
        self.assertEqual(contract.latin_leaks(card), [])

    def test_an_escaped_quote_is_not_a_leak(self):
        quoted = esc("अधिकारी ने कहा " + chr(34) + "जाँच जारी है" + chr(34))
        self.assertEqual(contract.latin_leaks("<h3>" + quoted + "</h3>"), [])

    def test_an_escaped_apostrophe_is_not_a_leak(self):
        card = '<p class="desc">' + esc("जयपुर'स सड़कें") + "</p>"
        self.assertEqual(contract.latin_leaks(card), [])

    def test_real_latin_beside_an_entity_is_still_caught(self):
        card = "<h3>" + esc("Jaipur roads & drains") + "</h3>"
        self.assertTrue(contract.latin_leaks(card))

    # The frozen pages predate this generator and do not satisfy today's full
    # contract — verified by inspecting all thirteen:
    #   * none has a <!--CHECKED--> anchor, all carry the old live auto-refresh,
    #     and all use LiveBlogPosting rather than NewsArticle;
    #   * their stylesheets are earlier revisions (13,559 and 13,786 chars
    #     against today's 14,116) — only 08/01 and 08/02 match, which is exactly
    #     what the placeholder preserved;
    #   * 07/21-07/28 have no जवाबदेही card and an empty <ul class="timeline">:
    #     both the accountability section and populated timeline steps were
    #     introduced on 07/29;
    #   * 07/29 is missing यह भी ब्रेकिंग — a generation that ran out of room and
    #     dropped its last field, which is the failure the writer schema's field
    #     ordering and the tail pass now exist to prevent.
    # So what we assert about them is that their skeleton is still intact.
    LEGACY_SKELETON = [
        '<header class="breaking-banner">', '<div class="livebar">',
        '<section class="hero">', "<h1>", '<ul class="timeline">',
        "<footer>", "IntersectionObserver", "<style>", "application/ld+json",
    ]

    def test_frozen_snapshots_are_structurally_intact(self):
        """The 13 published snapshots are load-bearing history; keep them valid."""
        pages = sorted(config.BREAKING_DIR.glob("*/*/*/index.html"))
        self.assertGreaterEqual(len(pages), 13)
        for page in pages:
            with self.subTest(page=str(page)):
                html = page.read_text(encoding="utf-8", errors="replace")
                missing = [f for f in self.LEGACY_SKELETON if f not in html]
                self.assertEqual(missing, [], f"{page.name}: {missing}")

    def test_the_two_newest_frozen_pages_match_the_preserved_stylesheet(self):
        """style.css is the stylesheet as last emitted, so these must match."""
        for slug in ("2026/08/01", "2026/08/02"):
            with self.subTest(slug=slug):
                page = config.BREAKING_DIR / slug / "index.html"
                published = STYLE_RE.search(
                    page.read_text(encoding="utf-8", errors="replace")).group(1)
                expected = (config.TEMPLATES / "style.css").read_text(
                    encoding="utf-8").rstrip("\n")
                self.assertEqual(published, expected)


class ArchiveIndexTest(unittest.TestCase):
    def test_index_lists_every_snapshot_on_disk(self):
        # What the pipeline lists (pipeline.build_archive_index): story pages and
        # self-canonical dated pages. A noon snapshot whose canonical is its story
        # page is reached through that story page instead.
        from breaking import syndicate
        days = syndicate.scan_entries(config.BREAKING_DIR)
        html = render.render_archive_index([d.as_dict() for d in days])
        self.assertEqual(render.unfilled(html), [])
        for day in days:
            self.assertIn(day.url, html, f"{day.slug} missing from the index")

    def test_index_survives_an_empty_archive(self):
        html = render.render_archive_index([])
        self.assertEqual(render.unfilled(html), [])
        self.assertIn("empty-note", html)

    def test_day_links_are_followed(self):
        """The archive is how Google reaches every dated page: its day links
        must not be nofollow (Ahrefs: 135 pages with one followed link)."""
        from breaking import syndicate
        days = syndicate.scan_entries(config.BREAKING_DIR)
        html = render.render_archive_index([d.as_dict() for d in days])
        for day in days[:5]:
            self.assertIn(f'<a href="{day.url}">', html)
        self.assertNotIn("nofollow", html)


class TitleTest(unittest.TestCase):
    """One title rule for the site: at most 60 code points, no dangling last
    word; the live page's title and description are fixed (Google shows a
    page's title for days, so an hourly headline went stale in search)."""

    def test_the_live_title_and_description_are_fixed(self):
        state = support.sample_state()
        html = render.render_page(state, mode="live")
        # Exactly the owner's words, nothing appended (7 Dec 2026).
        self.assertEqual(render.LIVE_TITLE, "जयपुर ब्रेकिंग न्यूज़")
        self.assertIn(f"<title>{esc(render.LIVE_TITLE)}</title>", html)
        self.assertIn(f'content="{esc(render.LIVE_DESCRIPTION)}"', html)
        self.assertNotIn(state["lead"]["headline"], render.LIVE_TITLE)
        self.assertLessEqual(len(render.LIVE_TITLE), render.TITLE_MAX)
        self.assertTrue(render.DESC_MIN <= len(render.LIVE_DESCRIPTION) <= render.DESC_MAX)

    def test_a_dated_title_fits_and_ends_on_a_whole_word(self):
        long = ("राजस्थान हाईकोर्ट ने सनी देओल की फिल्म सूर्या पर रोक लगाने की याचिका "
                "पर सुनवाई की और सरकार से जवाब मांगा")
        day = parse_iso("2026-11-17T06:30:00+00:00")
        title = render.page_title(long, day)
        self.assertLessEqual(len(title), render.TITLE_MAX)
        self.assertTrue(title.endswith(" | ब्रेकिंग, 17 नवंबर 2026"), title)
        lead = title.split(" | ")[0].rstrip("…").split()
        self.assertNotIn(lead[-1], render.DANGLING_WORDS)

    def test_clip_words_drops_a_dangling_word(self):
        self.assertEqual(render.clip_words("जयपुर में पुलिस की लापरवाही पर सवाल उठे", 22),
                         "जयपुर में पुलिस…")
        self.assertEqual(render.clip_words("छोटा शीर्षक", 60), "छोटा शीर्षक")


class BreakingUrlTest(unittest.TestCase):
    """Every /breaking URL ends in "/": the slash-less form is a 301 on GitHub
    Pages, and Google does not index a page whose canonical redirects."""

    SLASHLESS = re.compile(
        r'(?:news\.manzill\.com)?/breaking(?:/archive|/\d{4}/\d{2}/\d{2})?["\'<]')

    def test_rendered_pages_carry_no_slashless_url(self):
        state = support.sample_state()
        for mode, slug in (("live", ""), ("archive", "2026/08/04")):
            with self.subTest(mode=mode):
                html = render.render_page(state, mode=mode, slug=slug,
                                          prev_slug="2026/08/03")
                self.assertEqual(self.SLASHLESS.findall(html), [])

    def test_the_normaliser_adds_the_slash_once(self):
        old = ('<link rel="canonical" href="https://news.manzill.com/breaking/2026/08/04">'
               '<a href="/breaking">x</a><a href="/breaking/archive">y</a>'
               '"url": "https://news.manzill.com/breaking"')
        new = render.normalize_breaking_urls(old)
        self.assertEqual(self.SLASHLESS.findall(new), [])
        self.assertIn('href="https://news.manzill.com/breaking/2026/08/04/"', new)
        self.assertIn('href="/breaking/"', new)
        self.assertIn('href="/breaking/archive/"', new)
        self.assertEqual(render.normalize_breaking_urls(new), new)

    def test_the_normaliser_leaves_files_and_other_sites_alone(self):
        keep = ('<a href="/breaking/rss.xml">r</a>'
                '<meta content="https://news.manzill.com/breaking/2026/08/04/og.png">'
                '<link href="/breaking/icon-512.png">'
                '<a href="https://example.com/news/breaking-story">e</a>'
                '<p>ब्रेकिंग /breakingnews</p>')
        self.assertEqual(render.normalize_breaking_urls(keep), keep)


if __name__ == "__main__":
    unittest.main()
