"""RSS feed, Google News sitemap, and discovery of the published archive days.

`scan_archive` reads the dated pages off disk rather than from state, so the
archive index and the feeds cover every snapshot that exists — including the
thirteen that were published before this generator was written and that state
knows nothing about.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from html import unescape

from . import config
from .util import iso, now_utc, parse_iso, rfc822, strip_tags, truncate, xml_esc

_H1_RE = re.compile(r"<h1>(.*?)</h1>", re.S)
_DESC_RE = re.compile(r'<meta name="description" content="(.*?)"')
_SLUG_RE = re.compile(r"^\d{4}/\d{2}/\d{2}$")
_CANONICAL_RE = re.compile(r'<link rel="canonical" href="([^"]*)">')
_PUBLISHED_RE = re.compile(r'<meta property="article:published_time" content="([^"]*)">')
_MODIFIED_RE = re.compile(r'<meta property="article:modified_time" content="([^"]*)">')

# Snapshots are taken at 12:00 IST, so that is the honest publication time for a
# dated page when we have nothing more precise.
SNAPSHOT_HOUR = time(12, 0)


@dataclass
class ArchiveDay:
    slug: str                      # "2026/08/02", or "story/<story_id>"
    headline: str
    description: str
    date: datetime                 # 12:00 IST of that day (a story: when it began)
    canonical: str = ""            # the page's own rel=canonical, as published
    modified: datetime | None = None

    @property
    def url(self) -> str:
        return f"{config.SITE}/breaking/{self.slug}/"

    @property
    def is_story(self) -> bool:
        return self.slug.startswith(f"{config.STORY_DIR}/")

    @property
    def self_canonical(self) -> bool:
        """False for a dated page that points its canonical at its story's page
        (from 7 Dec 2026): Google indexes the story page, so feeds, sitemaps and
        the archive list that instead."""
        return not self.canonical or self.canonical == self.url

    @property
    def link(self) -> str:
        """The URL to link and list: the page's canonical."""
        return self.canonical or self.url

    def as_dict(self) -> dict:
        return {"slug": self.slug, "headline": self.headline,
                "description": self.description, "date": self.date,
                "url": self.link}


def snapshot_date(slug: str) -> datetime | None:
    """12:00 IST on the day a "YYYY/MM/DD" slug names, or None if it names none."""
    if not _SLUG_RE.match(slug or ""):
        return None
    try:
        year, month, day = (int(p) for p in slug.split("/"))
        return datetime.combine(datetime(year, month, day), SNAPSHOT_HOUR,
                                tzinfo=config.IST)
    except ValueError:
        return None


def scan_archive(root=None) -> list[ArchiveDay]:
    """Every breaking/YYYY/MM/DD/index.html on disk, newest first."""
    root = root or config.BREAKING_DIR
    days: list[ArchiveDay] = []
    if not root.exists():
        return days

    for path in sorted(root.glob("*/*/*/index.html")):
        slug = "/".join(path.parent.relative_to(root).parts)
        stamp = snapshot_date(slug)
        if stamp is None:
            continue

        # errors="replace": one of the pre-existing frozen pages contains a
        # stray control byte, and a decode error there must not take down the
        # archive index for every other day.
        # The <h1> and the meta description are HTML-escaped on the page
        # ("'" is &#x27;). They are decoded here, once, so an ArchiveDay holds
        # plain text like every other headline: each consumer escapes for its
        # own output, and reading the escaped form escaped it twice — the
        # archive card showed &#x27;सूर्या&#x27;.
        html = path.read_text(encoding="utf-8", errors="replace")
        match = _H1_RE.search(html)
        headline = (unescape(strip_tags(match.group(1))) if match
                    else f"{slug} की ब्रेकिंग खबर")
        desc = _DESC_RE.search(html)
        canonical = _CANONICAL_RE.search(html)
        days.append(ArchiveDay(slug=slug, headline=headline.strip(),
                               description=unescape(strip_tags(desc.group(1)))
                               if desc else "",
                               date=stamp,
                               canonical=canonical.group(1) if canonical else ""))

    days.sort(key=lambda d: d.date, reverse=True)
    return days


def scan_stories(root=None) -> list[ArchiveDay]:
    """Every breaking/story/<story_id>/index.html on disk, newest first.

    A story's date is when it began leading (article:published_time); its
    `modified` is its last render (article:modified_time)."""
    root = root or config.BREAKING_DIR
    stories: list[ArchiveDay] = []
    base = root / config.STORY_DIR
    if not base.exists():
        return stories
    for path in sorted(base.glob("*/index.html")):
        story_id = path.parent.name
        if not config.STORY_ID_RE.match(story_id):
            continue
        html = path.read_text(encoding="utf-8", errors="replace")
        match = _H1_RE.search(html)
        published = _PUBLISHED_RE.search(html)
        date = parse_iso(published.group(1)) if published else None
        if not match or date is None:
            continue
        modified = _MODIFIED_RE.search(html)
        desc = _DESC_RE.search(html)
        canonical = _CANONICAL_RE.search(html)
        stories.append(ArchiveDay(
            slug=f"{config.STORY_DIR}/{story_id}",
            headline=unescape(strip_tags(match.group(1))).strip(),
            description=unescape(strip_tags(desc.group(1))) if desc else "",
            date=date,
            canonical=canonical.group(1) if canonical else "",
            modified=parse_iso(modified.group(1)) if modified else None))
    stories.sort(key=lambda d: d.date, reverse=True)
    return stories


def scan_entries(root=None) -> list[ArchiveDay]:
    """What the archive, the feeds, the news sitemap and संबंधित खबरें list:
    every story page, plus every dated page that is its own canonical (the
    dated pages from before story pages existed). Newest first."""
    entries = scan_stories(root) + [d for d in scan_archive(root) if d.self_canonical]
    entries.sort(key=lambda d: d.date, reverse=True)
    return entries


# --------------------------------------------------------------------------- #
# RSS
# --------------------------------------------------------------------------- #
def render_rss(state: dict, days: list[ArchiveDay], *, limit: int = 30) -> str:
    """RSS 2.0. One item for the live lead, then one per archived day.

    Every item gets its own link and a stable guid — a feed whose items all
    point at the same URL collapses into a single entry in most readers.
    """
    lead = state.get("lead") or {}
    generated = parse_iso(state.get("generated_at")) or now_utc()
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
        "  <channel>",
        "    <title>जयपुर न्यूज़ — ब्रेकिंग</title>",
        f"    <link>{config.BREAKING_URL}</link>",
        f'    <atom:link href="{config.SITE}/breaking/rss.xml" rel="self" '
        'type="application/rss+xml"/>',
        "    <description>जयपुर और राजस्थान की जवाबदेही से जुड़ी ताज़ा ब्रेकिंग "
        "खबरें हिंदी में।</description>",
        "    <language>hi-IN</language>",
        "    <ttl>60</ttl>",
        f"    <lastBuildDate>{rfc822(generated)}</lastBuildDate>",
    ]

    story_id = str(lead.get("story_id") or "")
    listed = {day.slug for day in days[:limit]}
    if lead.get("headline") and f"{config.STORY_DIR}/{story_id}" not in listed:
        started = parse_iso(lead.get("started_at")) or generated
        lines += [
            "    <item>",
            f"      <title>{xml_esc(lead['headline'])}</title>",
            f"      <link>{config.BREAKING_URL}</link>",
            f'      <guid isPermaLink="false">breaking-{xml_esc(lead.get("id", "live"))}</guid>',
            f"      <pubDate>{rfc822(started)}</pubDate>",
            f"      <description>{xml_esc(truncate(lead.get('analysis', ''), 400))}"
            "</description>",
            "    </item>",
        ]

    for day in days[:limit]:
        if not day.self_canonical:
            continue
        lines += [
            "    <item>",
            f"      <title>{xml_esc(day.headline)}</title>",
            f"      <link>{day.link}</link>",
            f'      <guid isPermaLink="true">{day.link}</guid>',
            f"      <pubDate>{rfc822(day.date)}</pubDate>",
            f"      <description>{xml_esc(day.description or day.headline)}"
            "</description>",
            "    </item>",
        ]

    lines += ["  </channel>", "</rss>", ""]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Google News sitemap
# --------------------------------------------------------------------------- #
def render_news_sitemap(state: dict, days: list[ArchiveDay], *,
                        now: datetime | None = None) -> str:
    """A Google News sitemap covers only the last two days.

    Everything older is already discoverable through the root sitemap.xml, and
    including it here is what gets a news sitemap ignored.
    """
    now = now or now_utc()
    cutoff = now - timedelta(hours=48)
    lead = state.get("lead") or {}
    generated = parse_iso(state.get("generated_at")) or now

    def entry(loc: str, published: datetime, title: str,
              modified: datetime | None = None) -> list[str]:
        return [
            "  <url>",
            f"    <loc>{xml_esc(loc)}</loc>",
            f"    <lastmod>{(modified or published).astimezone(config.IST).isoformat()}</lastmod>",
            "    <news:news>",
            "      <news:publication>",
            f"        <news:name>{xml_esc(config.PUBLICATION_SHORT)}</news:name>",
            f"        <news:language>{config.PUBLICATION_LANG}</news:language>",
            "      </news:publication>",
            f"      <news:publication_date>{iso(published)}</news:publication_date>",
            f"      <news:title>{xml_esc(title)}</news:title>",
            "    </news:news>",
            "  </url>",
        ]

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"',
        '        xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">',
    ]
    if lead.get("headline"):
        lines += entry(config.BREAKING_URL, generated, lead["headline"])
    for day in days:
        if day.date >= cutoff and day.self_canonical:
            lines += entry(day.link, day.date, day.headline, day.modified)
    lines += ["</urlset>", ""]
    return "\n".join(lines)
