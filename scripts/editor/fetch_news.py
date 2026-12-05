"""Fetch today's Jaipur news from public RSS feeds."""

from __future__ import annotations

import json
import re
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone

import feedparser
from dateutil import parser as dateparser

IST = timezone(timedelta(hours=5, minutes=30))

FEEDS = [
    ("Google News (Jaipur)",
     "https://news.google.com/rss/search?q=Jaipur+when:1d&hl=en-IN&gl=IN&ceid=IN:en"),
    ("Times of India — Jaipur",
     "https://timesofindia.indiatimes.com/rssfeeds/-2128816011.cms"),
    ("Times of India — Rajasthan",
     "https://timesofindia.indiatimes.com/rssfeeds/3012544.cms"),
    ("The Hindu — Jaipur",
     "https://www.thehindu.com/news/cities/Jaipur/feeder/default.rss"),
]

MAX_ITEMS = 25
JAIPUR_HINTS = ("jaipur", "rajasthan", "pink city")


@dataclass
class Article:
    title: str
    link: str
    source: str
    published: str
    summary: str


def _normalize(title: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", title.lower()).strip()[:60]


def _parse_date(entry) -> datetime | None:
    for key in ("published", "updated", "created"):
        value = entry.get(key)
        if not value:
            continue
        try:
            dt = dateparser.parse(value)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(IST)
        except (ValueError, TypeError):
            continue
    return None


def fetch(now_ist: datetime | None = None) -> list[Article]:
    now_ist = now_ist or datetime.now(IST)
    cutoff = now_ist - timedelta(hours=30)  # small grace window

    seen: set[str] = set()
    articles: list[Article] = []

    for source_name, url in FEEDS:
        try:
            parsed = feedparser.parse(url)
        except Exception as exc:  # noqa: BLE001
            print(f"[warn] {source_name}: {exc}", file=sys.stderr)
            continue

        if parsed.bozo and not parsed.entries:
            print(f"[warn] {source_name}: empty or invalid feed", file=sys.stderr)
            continue

        for entry in parsed.entries:
            title = (entry.get("title") or "").strip()
            link = (entry.get("link") or "").strip()
            if not title or not link:
                continue

            key = _normalize(title)
            if not key or key in seen:
                continue

            published_dt = _parse_date(entry)
            if published_dt and published_dt < cutoff:
                continue

            # Google News is broad — keep only items clearly about Jaipur/Rajasthan.
            if "google.com" in url:
                blob = f"{title} {entry.get('summary', '')}".lower()
                if not any(h in blob for h in JAIPUR_HINTS):
                    continue

            seen.add(key)
            summary = re.sub(r"<[^>]+>", "", entry.get("summary", "")).strip()
            articles.append(Article(
                title=title,
                link=link,
                source=source_name,
                published=published_dt.isoformat() if published_dt else "",
                summary=summary[:500],
            ))

    articles.sort(key=lambda a: a.published, reverse=True)
    return articles[:MAX_ITEMS]


def main() -> None:
    items = fetch()
    json.dump([asdict(a) for a in items], sys.stdout, indent=2, ensure_ascii=False)
    print(f"\n# {len(items)} articles", file=sys.stderr)


if __name__ == "__main__":
    main()
