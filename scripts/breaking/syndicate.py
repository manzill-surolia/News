"""RSS feed, Google News sitemap, and discovery of the published days.

`scan_archive` reads the day pages (breaking/YYYYMMDD/) off disk rather than from
state, so the archive index and the feeds cover every page that exists —
including the ones published before this generator was written and that state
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
_SLUG_RE = re.compile(r"^20\d{6}$")
_NOINDEX_RE = re.compile(r'<meta name="robots" content="[^"]*noindex')
_PUBLISHED_RE = re.compile(r'<meta property="article:published_time" content="([^"]*)">')
_MODIFIED_RE = re.compile(r'<meta property="article:modified_time" content="([^"]*)">')

# Until 6 Dec 2026 a day's page was a snapshot taken at 12:00 IST, so that is the
# honest publication time for a page that carries nothing more precise.
SNAPSHOT_HOUR = time(12, 0)


@dataclass
class ArchiveDay:
    slug: str                      # "20260802", the page's folder
    headline: str
    description: str
    date: datetime                 # when the day's story began, else 12:00 IST
    modified: datetime | None = None

    @property
    def url(self) -> str:
        return f"{config.SITE}/breaking/{self.slug}/"

    def as_dict(self) -> dict:
        return {"slug": self.slug, "headline": self.headline,
                "description": self.description, "date": self.date,
                "url": self.url}


def snapshot_date(slug: str) -> datetime | None:
    """12:00 IST on the day a "YYYYMMDD" slug names, or None if it names none."""
    if not _SLUG_RE.match(slug or ""):
        return None
    try:
        return datetime.combine(datetime.strptime(slug, "%Y%m%d"), SNAPSHOT_HOUR,
                                tzinfo=config.IST)
    except ValueError:
        return None


def scan_archive(root=None) -> list[ArchiveDay]:
    """Every day's page on disk, breaking/YYYYMMDD/index.html, newest first.

    What the archive, the header dropdown, the footer, the feeds, the news sitemap
    and संबंधित खबरें all list. The old URLs' noindex redirects
    (breaking/YYYY/MM/DD/, breaking/<code>/) are not pages and never appear."""
    root = root or config.BREAKING_DIR
    days: list[ArchiveDay] = []
    if not root.exists():
        return days
    for path in sorted(root.glob("*/index.html")):
        slug = path.parent.name
        noon = snapshot_date(slug)
        if noon is None:
            continue                       # archive/, an old code, a year folder
        # errors="replace": one of the oldest pages contains a stray control
        # byte, and a decode error there must not take down the archive index for
        # every other day.
        # The <h1> and the meta description are HTML-escaped on the page
        # ("'" is &#x27;). They are decoded here, once, so an ArchiveDay holds
        # plain text like every other headline: each consumer escapes for its
        # own output, and reading the escaped form escaped it twice — the
        # archive card showed &#x27;सूर्या&#x27;.
        html = path.read_text(encoding="utf-8", errors="replace")
        if _NOINDEX_RE.search(html):
            continue
        match = _H1_RE.search(html)
        desc = _DESC_RE.search(html)
        published = _PUBLISHED_RE.search(html)
        modified = _MODIFIED_RE.search(html)
        # A snapshot of a story that had led for days says when that story began,
        # which is not this day: such a page is dated by its own day's noon.
        began = parse_iso(published.group(1)) if published else None
        if began is None or began.astimezone(config.IST).strftime("%Y%m%d") != slug:
            began = noon
        days.append(ArchiveDay(
            slug=slug,
            headline=(unescape(strip_tags(match.group(1))) if match
                      else f"{slug} की ब्रेकिंग खबर").strip(),
            description=unescape(strip_tags(desc.group(1))) if desc else "",
            date=began,
            modified=parse_iso(modified.group(1)) if modified else None))
    days.sort(key=lambda d: d.date, reverse=True)
    return days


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
    if lead.get("headline") and story_id not in listed:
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
        lines += [
            "    <item>",
            f"      <title>{xml_esc(day.headline)}</title>",
            f"      <link>{day.url}</link>",
            f'      <guid isPermaLink="true">{day.url}</guid>',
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
    # Today's and yesterday's pages (IST). A plain 48 hours would drop the oldest
    # one mid-day, and a rebuild of the listings would then never be a no-op.
    cutoff = (now.astimezone(config.IST) - timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0)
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
        if day.date >= cutoff:
            lines += entry(day.url, day.date, day.headline, day.modified)
    lines += ["</urlset>", ""]
    return "\n".join(lines)
