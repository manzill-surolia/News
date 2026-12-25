"""Story pages: the day's one breaking story gets its own permanent page,
breaking/YYYYMMDD/, when it first leads (one a day since 25 Dec 2026; until then
every story that led had a page at breaking/<12-hex id>/).

Before, a story got a lasting URL only at the noon snapshot, and a story that led
between two noons never got one, so Google had nothing fresh to rank.
"""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from breaking import config, contract, pipeline, render, store, syndicate
from breaking.util import iso, now_utc

from . import support
from .test_pipeline import item, story

BEGAN = now_utc() - timedelta(hours=30)
SID = store.story_id_for(BEGAN)
CODE = "a1b2c3d4e5f6"          # a page's id between 7 and 25 Dec 2026
TITLE_RE = re.compile(r"<title>(.*?)</title>")
CANON_RE = re.compile(r'<link rel="canonical" href="([^"]*)">')


def story_state(**lead) -> dict:
    state = support.sample_state(hours_ago=2)
    state["lead"].update({"id": "0f0f0f0f0f0f", "story_id": SID,
                          "story_started_at": iso(BEGAN)})
    state["lead"].update(lead)
    return state


class StoryIdentityTest(unittest.TestCase):
    def setUp(self):
        self.runner = pipeline.Runner(offline_dir=str(support.FEEDS), log=lambda *_: None)
        self.runner.state = store.empty_state()
        self.evidence = [item("जेडीए अधिकारियों पर रिश्वत का आरोप", "राजस्थान पत्रिका", 2)]

    def build(self, cluster_id: str, *, rolled: bool, words=("acb", "jda", "rishwat")):
        return self.runner.build_lead(
            story(developments=[{"text": "एसीबी ने दोनों को हिरासत में लिया",
                                 "evidence_ids": [0]}]),
            self.evidence, [], cluster_id=cluster_id, beat="corruption",
            severity=6, rolled=rolled, words=set(words))

    def test_a_new_story_is_the_story_of_its_day(self):
        lead = self.build("aaaaaaaaaaaa", rolled=True)
        self.assertEqual(lead["story_id"], store.story_id_for(self.runner.now))
        self.assertEqual(lead["story_started_at"], lead["started_at"])

    def yesterdays(self, **extra) -> dict:
        first = self.build("aaaaaaaaaaaa", rolled=True)
        first.update({"story_id": SID, "story_started_at": iso(BEGAN),
                      "started_at": iso(BEGAN), **extra})
        self.runner.state["lead"] = first
        return first

    def test_the_same_story_the_next_day_gets_that_days_url(self):
        first = self.yesterdays()
        later = self.build("bbbbbbbbbbbb", rolled=False)
        self.assertEqual(later["story_id"], store.story_id_for(self.runner.now))
        self.assertEqual(later["story_started_at"], iso(self.runner.now))
        # It is still the same story: its age and its timeline go on.
        self.assertEqual(later["started_at"], first["started_at"])
        self.assertTrue({d["key"] for d in first["developments"]}
                        <= {d["key"] for d in later["developments"]})

    def test_a_story_developing_within_its_day_keeps_its_url(self):
        for story_id in (store.story_id_for(self.runner.now), CODE):
            began = iso(self.runner.now)
            self.yesterdays(story_id=story_id, story_started_at=began)
            later = self.build("bbbbbbbbbbbb", rolled=False)
            self.assertEqual(later["story_id"], story_id)
            self.assertEqual(later["story_started_at"], began)

    def test_a_story_that_comes_back_does_so_at_the_days_url(self):
        first = self.yesterdays()
        store.retire_lead(self.runner.state, now_utc())
        self.assertEqual(self.runner.state["story_log"][0]["story_id"], SID)
        back = self.build("cccccccccccc", rolled=True)
        self.assertEqual(back["story_id"], store.story_id_for(self.runner.now))
        self.assertTrue({d["key"] for d in first["developments"]}
                        <= {d["key"] for d in back["developments"]})

    def test_a_lead_without_an_id_is_the_story_of_the_day_it_began(self):
        lead = {"id": "ad32f7ca8927", "headline": "x", "started_at": "2026-12-07T08:00:04+00:00"}
        store.ensure_story_identity(lead)
        self.assertEqual(lead["story_id"], "20261207")
        self.assertEqual(lead["story_started_at"], "2026-12-07T08:00:04+00:00")


class OneStoryADayTest(unittest.TestCase):
    """Owner, 25 Dec 2026: one breaking story a day; it may keep developing."""

    NOON = render.parse_iso("2026-12-26T06:30:00+00:00")

    def taken(self, lead=None, log=()):
        return store.day_taken({"lead": lead, "story_log": list(log)}, self.NOON)

    def test_the_day_is_the_ist_date(self):
        self.assertEqual(store.story_id_for(render.parse_iso("2026-12-25T18:29:59+00:00")), "20261225")
        self.assertEqual(store.story_id_for(render.parse_iso("2026-12-25T18:30:00+00:00")), "20261226")
        self.assertEqual(store.story_id_for(None), "")

    def test_a_story_that_began_today_takes_the_day(self):
        for story_id in ("20261226", CODE):
            entry = {"headline": "x", "story_id": story_id,
                     "story_started_at": "2026-12-26T06:01:00+00:00"}
            self.assertTrue(self.taken(entry), story_id)
            self.assertTrue(self.taken(None, [entry]), story_id)

    def test_yesterdays_story_leaves_the_day_free(self):
        entry = {"headline": "x", "story_id": "20261225",
                 "story_started_at": "2026-12-25T06:01:00+00:00"}
        self.assertFalse(self.taken(entry, [entry]))
        self.assertFalse(self.taken())


class StoryPageRenderTest(unittest.TestCase):
    def test_a_story_page_is_an_article_on_its_own_url(self):
        html = render.render_page(story_state(), mode="story")
        self.assertEqual(CANON_RE.search(html).group(1), config.story_url(SID))
        self.assertEqual(contract.check(html, mode="story"), [])
        self.assertNotIn('http-equiv="refresh"', html)
        self.assertIn('"@type": "NewsArticle"', html)
        title = TITLE_RE.search(html).group(1)
        began = render.parse_iso(story_state()["lead"]["story_started_at"])
        self.assertTrue(title.endswith(f" | ब्रेकिंग, {render.hindi_date(began)}"), title)
        self.assertLessEqual(len(title), render.TITLE_MAX)

    def test_two_stories_with_the_same_clipped_headline_get_different_titles(self):
        base = "जोधपुर डिस्कॉम के तकनीकी सहायक पर 20 हजार रुपये की रिश्वत लेने का मामला"
        first = render.page_title(base + " एसीबी ने दर्ज किया",
                                  render.parse_iso("2026-12-07T10:35:35+00:00"), story=True)
        second = render.page_title(base + ", एसीबी की बड़ी कार्रवाई",
                                   render.parse_iso("2026-12-09T18:11:03+00:00"), story=True)
        self.assertNotEqual(first, second)
        self.assertLessEqual(max(len(first), len(second)), render.TITLE_MAX)

    def test_it_is_dated_from_when_the_story_began(self):
        state = story_state()
        html = render.render_page(state, mode="story")
        began = state["lead"]["story_started_at"]
        self.assertIn(f'"datePublished": "{began}"', html)
        self.assertIn(f'"dateModified": "{state["generated_at"]}"', html)

    def test_its_card_follows_the_live_card_only_while_it_leads(self):
        live = render.render_page(story_state(), mode="story")
        self.assertIn(f"/breaking/og.png?v={SID}", live)
        done = render.render_page(story_state(), mode="story", replaced_at=now_utc())
        self.assertIn(f'<meta property="og:image" content="{config.DEFAULT_OG_IMAGE}">', done)
        self.assertNotIn("/breaking/og.png?v=", done)
        self.assertIn("तक जयपुर ब्रेकिंग की मुख्य खबर रही", done)

    def test_the_live_page_links_the_story_page(self):
        html = render.render_page(story_state(), mode="live")
        self.assertIn(f'href="/breaking/{SID}/">स्थायी लिंक</a>', html)

    def test_a_noon_snapshot_points_its_canonical_at_the_story(self):
        state = story_state()
        dated = render.render_page(state, mode="archive", slug="2026/12/08",
                                   link_story=True)
        own = render.render_page(state, mode="story")
        self.assertEqual(CANON_RE.search(dated).group(1), config.story_url(SID))
        self.assertIn(f'<meta property="og:url" content="{config.story_url(SID)}">', dated)
        self.assertIn(f'href="/breaking/{SID}/">पूरा घटनाक्रम</a>', dated)
        self.assertEqual(TITLE_RE.search(dated).group(1), TITLE_RE.search(own).group(1))
        self.assertEqual(contract.check(dated, mode="archive"), [])

    def test_without_link_story_a_snapshot_stays_its_own_canonical(self):
        html = render.render_page(story_state(), mode="archive", slug="2026/12/08")
        self.assertEqual(CANON_RE.search(html).group(1),
                         f"{config.SITE}/breaking/2026/12/08/")

    def test_fresh_renders_are_fixed_points_of_the_refresh(self):
        state = story_state()
        for html in (render.render_page(state, mode="story"),
                     render.render_page(state, mode="story", replaced_at=now_utc()),
                     render.render_page(state, mode="archive", slug="2026/12/08",
                                        link_story=True)):
            self.assertEqual(render.ensure_shared_blocks(html), html)

    def test_the_normaliser_adds_the_slash_to_a_story_url(self):
        self.assertEqual(
            render.normalize_breaking_urls(f'<a href="/breaking/{SID}">x</a>'),
            f'<a href="/breaking/{SID}/">x</a>')

    def test_the_normaliser_leaves_a_card_url_alone(self):
        # og:image keeps its query; a file below /breaking is never touched.
        img = f'<meta property="og:image" content="/breaking/og.png?v={SID}">'
        self.assertEqual(render.normalize_breaking_urls(img), img)

    def test_story_urls_sit_right_under_breaking(self):
        self.assertEqual(config.story_url(SID), f"https://news.manzill.com/breaking/{SID}/")
        self.assertEqual(render.story_path(story_state()["lead"]), f"/breaking/{SID}/")
        self.assertTrue(config.is_story_slug(SID))
        self.assertTrue(config.is_story_slug(CODE))
        for not_a_story in ("archive", "story", "2026", "2026/12/08", "2026120", ""):
            self.assertFalse(config.is_story_slug(not_a_story), not_a_story)

    def test_a_lead_without_a_usable_id_has_no_story_page(self):
        state = story_state(story_id="../../etc", id="../../etc",
                            story_started_at="", started_at="")
        self.assertEqual(render.story_path(state["lead"]), "")
        with self.assertRaises(ValueError):
            render.render_page(state, mode="story")


class StoryDiscoveryTest(unittest.TestCase):
    """The feeds, the news sitemap and the archive list story pages, and leave
    out a dated page that points its canonical at one."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "breaking"
        state = story_state()
        state["lead"]["story_started_at"] = iso(now_utc() - timedelta(hours=3))
        self.state = state
        self._write(SID, render.render_page(state, mode="story"))
        # The old URL's stub (noindex) is not a story page.
        self._write(f"story/{SID}", '<meta name="robots" content="noindex">')
        self._write("2026/12/08", render.render_page(state, mode="archive",
                                                     slug="2026/12/08", link_story=True))
        self._write("2026/12/01", render.render_page(state, mode="archive",
                                                     slug="2026/12/01"))

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, slug: str, html: str) -> None:
        path = self.root.joinpath(*slug.split("/"), "index.html")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(html, encoding="utf-8")

    def test_scan_entries_has_the_story_and_the_self_canonical_day(self):
        slugs = [e.slug for e in syndicate.scan_entries(self.root)]
        self.assertIn(SID, slugs)
        self.assertNotIn(f"story/{SID}", slugs)
        self.assertIn("2026/12/01", slugs)
        self.assertNotIn("2026/12/08", slugs)
        # The footer and the dropdown still have every dated page.
        self.assertEqual({d.slug for d in syndicate.scan_archive(self.root)},
                         {"2026/12/08", "2026/12/01"})

    def test_feeds_and_news_sitemap_list_the_story_page(self):
        entries = syndicate.scan_entries(self.root)
        rss = syndicate.render_rss(self.state, entries)
        sitemap = syndicate.render_news_sitemap(self.state, entries)
        for text in (rss, sitemap):
            self.assertIn(config.story_url(SID), text)
            self.assertNotIn("/breaking/2026/12/08/", text)
        # The live item is the story's own page, not a second copy of it.
        self.assertEqual(rss.count("<item>"), 2)

    def test_the_archive_index_links_the_story_page(self):
        entries = syndicate.scan_entries(self.root)
        html = render.render_archive_index([e.as_dict() for e in entries],
                                           footer_days=syndicate.scan_archive(self.root))
        self.assertIn(f'href="{config.story_url(SID)}"', html)
        self.assertNotIn('href="https://news.manzill.com/breaking/2026/12/08/"', html)


class StoryPipelineTest(unittest.TestCase):
    def test_every_day_has_a_page_even_with_nothing_new(self):
        """The same story goes on at the new day's URL (owner, 25 Dec 2026)."""
        with tempfile.TemporaryDirectory() as tmp:
            runner = pipeline.Runner(out_root=Path(tmp) / "out",
                                     offline_dir=str(support.FEEDS),
                                     log=lambda *_: None)
            runner.state = story_state()
            headline = runner.state["lead"]["headline"]
            timeline = runner.state["lead"]["developments"]
            runner._run_live = lambda: runner.keep_last_page("nothing new")
            today = store.story_id_for(runner.now)
            self.assertTrue(runner.run_live().published)
            lead = runner.state["lead"]
            self.assertEqual((lead["story_id"], lead["headline"]), (today, headline))
            self.assertEqual(lead["developments"], timeline)
            out = Path(tmp) / "out" / "breaking"
            new = (out / today / "index.html").read_text(encoding="utf-8")
            old = (out / SID / "index.html").read_text(encoding="utf-8")
            for html, slug in ((new, today), (old, SID)):
                self.assertEqual(contract.check(html, mode="story"), [])
                self.assertEqual(CANON_RE.search(html).group(1), config.story_url(slug))
            self.assertNotEqual(TITLE_RE.search(new).group(1), TITLE_RE.search(old).group(1))
            self.assertIn("आगे के अपडेट नए दिन के पन्ने पर हैं", old)
            self.assertIn(f'href="/breaking/{today}/"',
                          (out / "index.html").read_text(encoding="utf-8"))
            # A second run the same day leaves the day's page where it is.
            self.assertFalse(runner.run_live().published)
            self.assertEqual(runner.state["lead"]["story_id"], today)

    def test_an_out_of_state_story_is_not_carried_to_a_new_day(self):
        with tempfile.TemporaryDirectory() as tmp:
            runner = pipeline.Runner(out_root=Path(tmp) / "out",
                                     offline_dir=str(support.FEEDS),
                                     log=lambda *_: None)
            runner.state = story_state(general=True)
            runner._run_live = lambda: runner.keep_last_page("nothing new")
            self.assertFalse(runner.run_live().published)
            self.assertEqual(runner.state["lead"]["story_id"], SID)

    def test_a_second_story_never_takes_a_day_that_has_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            runner = pipeline.Runner(out_root=Path(tmp) / "out",
                                     offline_dir=str(support.FEEDS),
                                     groq_fixtures=str(support.GROQ),
                                     log=lambda *_: None)
            today = store.story_id_for(runner.now)
            runner.state = story_state(story_id=today, story_started_at=iso(runner.now))
            runner.state["lead"]["headline"] = "बिल्कुल अलग पुरानी खबर का शीर्षक यहाँ"
            runner.run_live()
            self.assertEqual(runner.state["lead"]["story_id"], today)
            self.assertEqual(runner.state.get("story_log") or [], [])

    def test_a_publish_writes_the_story_page_and_a_rollover_freezes_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            runner = pipeline.Runner(out_root=Path(tmp) / "out",
                                     offline_dir=str(support.FEEDS),
                                     groq_fixtures=str(support.GROQ),
                                     log=lambda *_: None)
            runner.state = story_state()
            runner.state["lead"]["headline"] = "बिल्कुल अलग पुरानी खबर का शीर्षक यहाँ"
            outcome = runner.run_live()
            self.assertTrue(outcome.published, outcome)
            out = Path(tmp) / "out" / "breaking"
            old = (out / SID / "index.html").read_text(encoding="utf-8")
            self.assertIn("तक जयपुर ब्रेकिंग की मुख्य खबर रही", old)
            self.assertIn(config.DEFAULT_OG_IMAGE, old)
            new_id = runner.state["lead"]["story_id"]
            self.assertNotEqual(new_id, SID)
            new = (out / new_id / "index.html").read_text(encoding="utf-8")
            self.assertEqual(contract.check(new, mode="story"), [])
            live = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn(f'href="/breaking/{new_id}/"', live)
            self.assertIn(config.story_url(new_id),
                          (out / "news-sitemap.xml").read_text(encoding="utf-8"))
            saved = json.loads((Path(tmp) / "out" / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["story_log"][0]["story_id"], SID)


if __name__ == "__main__":
    unittest.main()


class PageCheckerTest(unittest.TestCase):
    def test_a_story_page_is_checked_as_a_story(self):
        import check_breaking_page as checker
        b = Path("breaking")
        self.assertEqual(checker.mode_for(b / SID / "index.html"), "story")
        self.assertEqual(checker.mode_for(b / "2026" / "12" / "08" / "index.html"), "archive")
        self.assertEqual(checker.mode_for(b / "index.html"), "live")
        self.assertEqual(checker.mode_for(b / "archive" / "index.html"), "live")
