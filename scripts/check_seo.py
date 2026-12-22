#!/usr/bin/env python3
"""SEO guard for news.manzill.com — News, /breaking and /editor in one pass.

Why it exists (7 Dec 2026): for months every /breaking URL lacked its trailing
slash, so GitHub Pages answered each one with a 301 and Google indexed none of
them (0 impressions), the archive linked its days with rel=nofollow, and
titles ran past 60 code points. Ahrefs' health score fell from 100 to 58. Each
of those was invisible on the page itself. This script makes them a red check.

It reads only files on disk (stdlib only, no network) and fails when:
  * a page's <title> is over TITLE_MAX code points, or two self-canonical
    pages share a title;
  * a meta description is outside DESC_MIN..DESC_MAX;
  * a canonical is missing, off-site, not in the trailing-slash form, or does
    not resolve to a page on disk whose own canonical is itself (no chains);
  * og:url differs from the canonical;
  * a JSON-LD block does not parse;
  * <meta charset> is not within the page's first 1024 bytes (the HTML rule;
    a late one means something sits ahead of <html> — until 22 Dec 2026 every
    /breaking page carried a 14 KB comment there, a second copy of its CSS);
  * an internal link is in the form GitHub Pages redirects (a folder without
    its "/"), points at nothing on disk, or carries rel=nofollow;
  * a sitemap <loc> or a feed <link> on this site redirects, is missing, or
    is not the canonical URL of the page it names;
  * robots.txt names a sitemap that does not exist.

Usage:
  python scripts/check_seo.py              # whole repo; exit 1 on any problem
  python scripts/check_seo.py --examples 20
Pages marked noindex (redirect stubs) are skipped. `backup/` is not published.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://news.manzill.com"
TITLE_MAX = 60
DESC_MIN, DESC_MAX = 110, 160
CHARSET_WITHIN = 1024
SKIP_DIRS = {".git", ".github", "backup", "scripts", "node_modules"}
SITEMAPS = ("sitemap.xml", "news-sitemap.xml", "breaking/news-sitemap.xml",
            "editor/news-sitemap.xml")
FEEDS = ("feed.xml", "editions.xml", "breaking/rss.xml", "editor/rss.xml",
         "editor/feed.xml")

_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.S | re.I)
_META_RE = re.compile(r"<meta\b[^>]*>", re.I)
_LINK_RE = re.compile(r"<link\b[^>]*>", re.I)
_A_RE = re.compile(r"<a\b[^>]*>", re.I)
_ATTR_RE = re.compile(r"""([\w:-]+)\s*=\s*("([^"]*)"|'([^']*)')""")
_LDJSON_RE = re.compile(
    r"""<script\b[^>]*type\s*=\s*["']application/ld\+json["'][^>]*>(.*?)</script>""",
    re.S | re.I)
_SCRIPT_RE = re.compile(r"<script\b[^>]*>.*?</script>", re.S | re.I)
_CHARSET_RE = re.compile(rb"<meta\s+charset\b", re.I)
_LOC_RE = re.compile(r"<loc>\s*(.*?)\s*</loc>", re.S)
_FEED_LINK_RE = re.compile(r"<link>\s*(.*?)\s*</link>|<link\b[^>]*href=\"([^\"]+)\"", re.S)


def attrs(tag: str) -> dict[str, str]:
    return {m.group(1).lower(): html.unescape(m.group(3) if m.group(3) is not None
                                              else m.group(4))
            for m in _ATTR_RE.finditer(tag)}


class Page:
    def __init__(self, path: Path):
        self.path = path
        rel = path.parent.relative_to(ROOT).as_posix()
        self.url = f"{SITE}/" if rel == "." else f"{SITE}/{rel}/"
        raw = path.read_bytes()
        self.html = raw.decode("utf-8", errors="replace")
        self.charset_early = bool(_CHARSET_RE.search(raw[:CHARSET_WITHIN]))
        m = _TITLE_RE.search(self.html)
        self.title = html.unescape(m.group(1)).strip() if m else None
        self.meta = {}
        for tag in _META_RE.findall(self.html):
            a = attrs(tag)
            key = (a.get("name") or a.get("property") or "").lower()
            if key and "content" in a:
                self.meta.setdefault(key, a["content"])
        self.canonical = None
        for tag in _LINK_RE.findall(self.html):
            a = attrs(tag)
            if a.get("rel", "").lower() == "canonical":
                self.canonical = a.get("href")
                break

    @property
    def noindex(self) -> bool:
        return "noindex" in self.meta.get("robots", "").lower()

    @property
    def name(self) -> str:
        return self.path.relative_to(ROOT).as_posix()


def local_path(url: str) -> str | None:
    """The site path of an internal URL ("/breaking/"), or None if external."""
    if url.startswith("//"):
        return None
    if url.startswith(SITE):
        url = url[len(SITE):] or "/"
    if not url.startswith("/"):
        return None
    return urlsplit(url).path or "/"


def resolve(path: str) -> tuple[str, Path | None]:
    """Classify a site path: ("ok", file) | ("redirect", file) | ("missing", None)."""
    target = ROOT / path.lstrip("/")
    last = path.rstrip("/").rsplit("/", 1)[-1]
    if path.endswith("/"):
        page = target / "index.html"
        return ("ok", page) if page.is_file() else ("missing", None)
    if "." in last:
        return ("ok", target) if target.is_file() else ("missing", None)
    page = target / "index.html"
    return ("redirect", page) if page.is_file() else ("missing", None)


def discover() -> list[Page]:
    pages = []
    for path in sorted(ROOT.rglob("index.html")):
        parts = path.relative_to(ROOT).parts
        if parts and parts[0] in SKIP_DIRS:
            continue
        pages.append(Page(path))
    return pages


def check(pages: list[Page]) -> dict[str, list[str]]:
    problems: dict[str, list[str]] = defaultdict(list)
    by_file = {p.path: p for p in pages}
    live = [p for p in pages if not p.noindex]
    titles: dict[str, list[str]] = defaultdict(list)

    for p in live:
        if not p.charset_early:
            problems[f"<meta charset> not within the first {CHARSET_WITHIN} bytes"
                     ].append(p.name)

        # Title and description.
        if not p.title:
            problems["missing <title>"].append(p.name)
        else:
            # A page that points its canonical at another (a /breaking noon
            # snapshot → its story's page) shares that page's title on purpose.
            if not p.canonical or p.canonical == p.url:
                titles[p.title].append(p.name)
            if len(p.title) > TITLE_MAX:
                problems[f"title over {TITLE_MAX} code points"].append(
                    f"{p.name} ({len(p.title)}): {p.title}")
        desc = p.meta.get("description")
        if desc is None:
            problems["missing meta description"].append(p.name)
        elif not DESC_MIN <= len(desc) <= DESC_MAX:
            problems[f"description outside {DESC_MIN}–{DESC_MAX}"].append(
                f"{p.name} ({len(desc)})")

        # Canonical: present, on-site, slash form, a self-canonical page on disk.
        c = p.canonical
        if not c:
            problems["missing canonical"].append(p.name)
        else:
            path = local_path(c)
            if path is None or not c.startswith(SITE + "/"):
                problems["canonical off-site"].append(f"{p.name}: {c}")
            else:
                kind, target = resolve(path)
                if kind == "redirect":
                    problems["canonical points to a redirect (no trailing /)"].append(
                        f"{p.name}: {c}")
                elif kind == "missing" or target not in by_file:
                    problems["canonical points to no page"].append(f"{p.name}: {c}")
                elif target != p.path and by_file[target].canonical != c:
                    problems["canonical chain (target is not self-canonical)"].append(
                        f"{p.name}: {c}")
            og = p.meta.get("og:url")
            if og is not None and og != c:
                problems["og:url differs from canonical"].append(
                    f"{p.name}: {og} ≠ {c}")

        # JSON-LD.
        for block in _LDJSON_RE.findall(p.html):
            try:
                json.loads(block)
            except ValueError as exc:
                problems["JSON-LD does not parse"].append(f"{p.name}: {exc}")

        # Internal links (static markup only — script bodies are skipped).
        body = _SCRIPT_RE.sub("", p.html)
        for tag in _A_RE.findall(body):
            a = attrs(tag)
            href = a.get("href")
            if not href:
                continue
            path = local_path(href)
            if path is None:
                continue
            kind, _ = resolve(path)
            if kind == "redirect":
                problems["internal link redirects (no trailing /)"].append(
                    f"{p.name}: {href}")
            elif kind == "missing":
                problems["internal link points to nothing"].append(f"{p.name}: {href}")
            if "nofollow" in a.get("rel", "").lower():
                problems["internal link is nofollow"].append(f"{p.name}: {href}")

    for title, names in titles.items():
        if len(names) > 1:
            problems["duplicate title"].append(f"{title} — {', '.join(names)}")

    # Sitemaps: every <loc> is the canonical URL of a live page.
    for rel in SITEMAPS:
        f = ROOT / rel
        if not f.is_file():
            problems["sitemap missing"].append(rel)
            continue
        for loc in _LOC_RE.findall(f.read_text(encoding="utf-8")):
            loc = html.unescape(loc)
            path = local_path(loc)
            if path is None:
                problems["sitemap <loc> off-site"].append(f"{rel}: {loc}")
                continue
            kind, target = resolve(path)
            if kind == "redirect":
                problems["sitemap <loc> redirects (no trailing /)"].append(f"{rel}: {loc}")
            elif kind == "missing":
                problems["sitemap <loc> points to nothing"].append(f"{rel}: {loc}")
            elif target in by_file:
                page = by_file[target]
                if page.noindex:
                    problems["sitemap lists a noindex page"].append(f"{rel}: {loc}")
                elif page.canonical != loc:
                    problems["sitemap <loc> is not the page's canonical"].append(
                        f"{rel}: {loc} (canonical {page.canonical})")

    # Feeds: links back to this site must be final URLs.
    for rel in FEEDS:
        f = ROOT / rel
        if not f.is_file():
            continue
        for m in _FEED_LINK_RE.finditer(f.read_text(encoding="utf-8")):
            url = html.unescape(m.group(1) or m.group(2) or "")
            path = local_path(url) if url.startswith(SITE) else None
            if path is None:
                continue
            kind, _ = resolve(path)
            if kind != "ok":
                problems[f"feed link {'redirects' if kind == 'redirect' else 'points to nothing'}"
                         ].append(f"{rel}: {url}")

    # robots.txt names only sitemaps that exist.
    robots = ROOT / "robots.txt"
    if robots.is_file():
        for line in robots.read_text(encoding="utf-8").splitlines():
            if line.lower().startswith("sitemap:"):
                url = line.split(":", 1)[1].strip()
                path = local_path(url)
                if path is None or resolve(path)[0] != "ok":
                    problems["robots.txt sitemap missing"].append(url)
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--examples", type=int, default=10,
                    help="examples to print per problem (default 10)")
    args = ap.parse_args(argv)

    pages = discover()
    problems = check(pages)
    live = sum(1 for p in pages if not p.noindex)
    if not problems:
        print(f"SEO check passed: {live} page(s), {len(SITEMAPS)} sitemap(s), "
              f"{len(FEEDS)} feed(s).")
        return 0
    total = sum(len(v) for v in problems.values())
    print(f"SEO check FAILED: {total} problem(s) across {live} page(s).\n")
    for what, items in sorted(problems.items(), key=lambda kv: -len(kv[1])):
        print(f"- {what}: {len(items)}")
        for item in items[:args.examples]:
            print(f"    {item}")
        if len(items) > args.examples:
            print(f"    … and {len(items) - args.examples} more")
    print("\nFix the generator, not the page: see CLAUDE.md (\"SEO guard\").")
    return 1


if __name__ == "__main__":
    sys.exit(main())
