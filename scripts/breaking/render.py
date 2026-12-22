"""HTML rendering.

Templates carry `{{SLOT}}` tokens and are filled with `str.replace`. That choice
is deliberate: the stylesheet the page structure was written against survives as
*literal text in a file* (`templates/style.css`) rather than as a Python string
that a reformat could perturb, and the templates stay openable in a browser.

`templates/page.html` is the shared shell of the live page, every story page and
every dated snapshot; `templates/archive_index.html` is the archive's. Their
STYLE slot is filled from `templates/style.css`, the stylesheet the section
structure was written against (a unit test asserts the two never drift).

A token is replaced wherever it appears, comments included, so a template names
a slot only at the one place its value belongs, and keeps its notes here rather
than in a comment of its own: nothing sits between the doctype and `<html>` (see
`drop_preamble`).

Every value that came from a feed or from a model goes through `esc()`.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from html import unescape

from . import config, related, store, syndicate, topics
from .hindi import HINDI_MONTHS, hindi_date, hindi_datetime, hindi_day_label
from .util import (esc, iso, ld_json, now_utc, parse_iso, safe_url, to_ist,
                   truncate)

_TOKEN_RE = re.compile(r"\{\{[A-Z_]+\}\}")


def _template(name: str) -> str:
    return (config.TEMPLATES / name).read_text(encoding="utf-8")


def _style() -> str:
    # rstrip: the file keeps a trailing newline, the template supplies its own.
    return _template("style.css").rstrip("\n")


def fill(template: str, slots: dict) -> str:
    for key, value in slots.items():
        template = template.replace("{{" + key + "}}", value)
    return template


def unfilled(html: str) -> list[str]:
    return sorted(set(_TOKEN_RE.findall(html)))


# --------------------------------------------------------------------------- #
# Page scale
# --------------------------------------------------------------------------- #
# On desktop (>= 1024px with a mouse) the page is drawn at the window's width /
# 1600, between .8 and 1, so it always lays out 1600px wide: a 1920px screen at
# 150% scaling looks the same at 100%, 90% and 80% browser zoom (1280, 1422 and
# 1600px wide: zoom .8, .89 and 1), the way the page looked at 80% before. From
# 1600px it is full size, as before; below 1280px the zoom stays at .8, so
# zooming in still enlarges the text; touch screens and no-JS visitors get no
# zoom. Set on <html> by script, before first paint and on every resize (a
# browser zoom change fires one), because style.css is frozen and CSS can't
# divide a width by a width in every browser. The rest of the site carries the
# same script (PAGE_SCALE_TAG in gen-daily.js). This is the third anchored block a dated page carries.
PAGE_SCALE_WIDTH, PAGE_SCALE_MIN = 1600, .8
PAGE_SCALE_MQ = "(min-width: 1024px) and (hover: hover) and (pointer: fine)"
PAGE_SCALE_HTML = (
    "<!--PAGESCALE--><script>(function(){var r=document.documentElement,"
    f"q=matchMedia('{PAGE_SCALE_MQ}');function f(){{r.style.zoom=q.matches?"
    f"String(Math.min(1,Math.max({PAGE_SCALE_MIN},innerWidth/{PAGE_SCALE_WIDTH}))):''}}"
    "f();addEventListener('resize',f)})();</script><!--/PAGESCALE-->")
PAGE_SCALE_RE = re.compile(r"<!--PAGESCALE-->.*?<!--/PAGESCALE-->", re.S)


# --------------------------------------------------------------------------- #
# Header section nav
# --------------------------------------------------------------------------- #
# Every red header on the site (News, /breaking, /editor) ends with the same row:
# the section's own "पुराने …" dropdown of past editions, then links to the OTHER
# two sections in the fixed site order जयपुर न्यूज़ → ब्रेकिंग → संपादकीय (the
# section you are in is named by the header's brand/label, so it has no tab). The
# dropdown is filled in the browser by /sec-nav.js from the section's
# editions.json, so a new day never rewrites old pages. Styled by the site's
# /site-links.css (.sec-nav), which every /breaking page links (SITE_CSS_HTML)
# because templates/style.css is frozen. The same markup is gen-daily.js
# sectionNav (News pages); the editor imports section_nav from here. On a
# /breaking page it sits, between <!--SECNAV--> anchors, last in the banner and
# is refreshed on every published page like PAGESCALE (ensure_header).
# Only News shows both other sections; /breaking and /editor show the third one
# alone, because their breadcrumb title already links जयपुर न्यूज़.
SECTIONS = (
    # id, home, tab label, tab class, dropdown label, "all" option, archive, editions list
    ("news", "/", "जयपुर न्यूज़", "", "पुराने अंक", "सभी अंक →",
     "/archive/", "/archive/editions.json"),
    ("breaking", "/breaking/", "ब्रेकिंग", " sec-brk", "पुरानी ब्रेकिंग", "सभी ब्रेकिंग →",
     "/breaking/archive/", "/breaking/archive/editions.json"),
    ("editor", "/editor/", "संपादकीय", "", "पुरानी संपादकीयें", "सभी संपादकीयें →",
     "/editor/archive/", "/editor/editions.json"),
)
SITE_CSS_HTML = '<link rel="stylesheet" href="/site-links.css">'
SECNAV_RE = re.compile(r"<!--SECNAV-->.*?<!--/SECNAV-->", re.S)
_BANNER_END_RE = re.compile(r'(<header class="breaking-banner">.*?)(\s*</div>\s*</header>)', re.S)
# Banner pills the row replaced (the archive link, and RENDER_VERSION 8's संपादकीय).
_OLD_BANNER_PILLS_RE = re.compile(
    r'\s*<a class="archive-link" href="/breaking/archive">पुरालेख</a>'
    r'|\s*<a class="archive-link" href="/editor/" aria-label="जयपुर संपादकीय">संपादकीय</a>')


def section_nav(current: str) -> str:
    """The header row of section `current` ("news", "breaking" or "editor")."""
    items = []
    for sid, home, label, cls, pick, every, archive, src in SECTIONS:
        if sid == current:
            items.insert(0, f'<select class="sec-pick" data-src="{src}" aria-label="{pick}">'
                            f'<option value="">{pick}</option>'
                            f'<option value="{archive}">{every}</option></select>')
        elif sid == "news":
            # No "जयपुर न्यूज़" tab on /breaking and /editor (owner, 19 Dec
            # 2026): their title is the breadcrumb "जयपुर न्यूज़ / …", whose
            # first half already links home.
            continue
        else:
            items.append(f'<a class="sec-tab{cls}" href="{home}">{label}</a>')
    return (f'<nav class="sec-nav" aria-label="साइट नेविगेशन">{"".join(items)}</nav>'
            '<script src="/sec-nav.js" defer></script>')


def section_nav_html() -> str:
    """The /breaking banner's anchored section-nav block."""
    return f"<!--SECNAV-->{section_nav('breaking')}<!--/SECNAV-->"


def editions_json(days) -> str:
    """breaking/archive/editions.json: the dated pages for the header dropdown,
    newest first (`days` as syndicate.scan_archive gives them)."""
    return json.dumps([{"url": f"/breaking/{d.slug}/", "label": hindi_date(d.date)}
                       for d in days], ensure_ascii=False, indent=0) + "\n"


def ensure_header(html: str) -> str:
    """Bring a published page's section nav and its /site-links.css link up to
    date, adding them to a page from before they existed: the stylesheet just
    before </head>, the nav last in the red banner (after the date strip, or
    after the label on the oldest pages, which have none). The banner pills the
    row replaced (पुरालेख, संपादकीय) are dropped."""
    block = section_nav_html()
    html = _OLD_BANNER_PILLS_RE.sub("", html)
    if SECNAV_RE.search(html):
        html = SECNAV_RE.sub(lambda _m: block, html, count=1)
    else:
        html = _BANNER_END_RE.sub(lambda m: f"{m.group(1)}\n        {block}{m.group(2)}",
                                  html, count=1)
    if 'href="/site-links.css"' not in html and "</head>" in html:
        html = html.replace("</head>", f"    {SITE_CSS_HTML}\n</head>", 1)
    return html


def ensure_shared_blocks(html: str) -> str:
    """The blocks every published page carries apart from its story: the page
    scale and the header section nav (with its stylesheet), the page's identity
    (title, description, breadcrumb) and slash-terminated /breaking URLs. A
    page also starts at <html>, with no comment ahead of it."""
    return normalize_breaking_urls(
        ensure_identity(ensure_header(ensure_page_scale(drop_preamble(html)))))


# Until RENDER_VERSION 16 the page template opened with a maintainer comment, ahead
# of <html>, that named the STYLE slot in a sentence; fill() replaced that mention
# too, so every published page carried the whole stylesheet twice (22 Dec 2026):
# 14.5 KB of comment ahead of <meta charset>, which HTML wants within the first
# 1024 bytes, and ahead of the title and og: tags. Readers never saw it and search
# engines skip comments, but each page was a quarter larger than its content.
_PREAMBLE_RE = re.compile(
    r"\A(<!DOCTYPE html>\n)(?:<!--(?:(?!-->).)*-->\s*)+(?=<html\b)", re.S | re.I)


def drop_preamble(html: str) -> str:
    """`html` with nothing between its doctype and <html>: a published page from
    before RENDER_VERSION 16 loses the comment it carried there. Comments inside
    the page are left alone."""
    return _PREAMBLE_RE.sub(r"\1", html, count=1)


# Every /breaking URL ends in "/" (config.BREAKING_URL): GitHub Pages answers the
# slash-less form with a 301, and Google does not index a page whose canonical,
# sitemap entry or links redirect (Search Console "Page with redirect", Ahrefs
# "Canonical points to redirect", 6-7 Dec 2026). Pages published before the fix
# carry the slash-less form outside the anchored blocks too (canonical, og:url,
# JSON-LD, rel=prev, the archive button), so every refresh adds the slash wherever
# a quoted value or a text node ends in a bare /breaking, /breaking/archive or
# /breaking/YYYY/MM/DD. A file below them (rss.xml, og.png) never matches: the URL
# must end right at the quote or "<". Run last, after the old-markup cleanups
# (which match the old slash-less links), and idempotent.
_SLASHLESS_BREAKING_RE = re.compile(
    r"""(?<=["'>])((?:https://news\.manzill\.com)?/breaking"""
    r"""(?:/archive|/\d{4}/\d{2}/\d{2}|/[0-9a-f]{6,40})?)(?=["'<])""")


# A story page's first URL, breaking/story/<id>/ (7 Dec 2026, for a day), is now
# breaking/<id>/ (config.story_url). Any link still carrying the old form is
# rewritten; the old folders hold only noindex stubs that send readers on.
_OLD_STORY_URL_RE = re.compile(
    r"""(?<=["'>])((?:https://news\.manzill\.com)?/breaking)/story/([0-9a-f]{6,40})/?(?=["'<])""")


def normalize_breaking_urls(html: str) -> str:
    """`html` with every /breaking URL in its canonical form: a story page's old
    /breaking/story/<id>/ is /breaking/<id>/, and a slash-less URL gains its "/"."""
    html = _OLD_STORY_URL_RE.sub(r"\1/\2/", html)
    return _SLASHLESS_BREAKING_RE.sub(r"\1/", html)


def ensure_page_scale(html: str) -> str:
    """Bring a published page's page-scale block up to date, adding it (on its
    own line, just before </head>) to a page from before it existed."""
    if PAGE_SCALE_RE.search(html):
        return PAGE_SCALE_RE.sub(lambda _m: PAGE_SCALE_HTML, html, count=1)
    if "</head>" not in html:
        return html
    return html.replace("</head>", f"    {PAGE_SCALE_HTML}\n</head>", 1)


# --------------------------------------------------------------------------- #
# Head
# --------------------------------------------------------------------------- #
# Page identity: the banner's "जयपुर न्यूज़ / ब्रेकिंग" breadcrumb and the SEO
# title/description. render_page builds them with these helpers and
# ensure_identity re-derives them on every published page (frozen dated pages
# included) from the page's own <h1>, canonical URL and description, so the two
# always agree and a re-run changes nothing.
SECTION_NAME = "जयपुर न्यूज़ / ब्रेकिंग"
# Code points, the whole site's title cap (News daily pages, /editor too): Ahrefs
# flags longer titles as "too long" (135 /breaking pages at the old 75, 6 Dec
# 2026), and Google cuts them on phones anyway.
TITLE_MAX = 60
DESC_MIN, DESC_MAX = 110, 160     # Ahrefs' "too short / too long" bounds
DESC_TAIL = ("जयपुर न्यूज़ / ब्रेकिंग — जयपुर और राजस्थान में सरकार, पुलिस और प्रशासन "
             "की जवाबदेही की ताज़ा खबरें हिंदी में।")
# The live page's title and description are FIXED (owner, 7 Dec 2026). They used to
# carry the hour's headline, but Google re-crawls a page every few days, so search
# results showed a story the page had long replaced. The story itself is in the
# <h1>, the og:image card and its own dated page.
# Exactly this, nothing appended (owner, 7 Dec 2026).
LIVE_TITLE = "जयपुर ब्रेकिंग न्यूज़"
LIVE_DESCRIPTION = ("जयपुर ब्रेकिंग न्यूज़ आज: जयपुर और राजस्थान में सरकार, पुलिस और "
                    "प्रशासन की जवाबदेही की सबसे बड़ी खबर — हर घंटे अपडेट, पूरे "
                    "घटनाक्रम और स्रोतों के साथ।")
# Words a clipped title or description must not end on: a dangling postposition
# or conjunction ("… की", "… और") reads as a broken sentence.
DANGLING_WORDS = frozenset({"के", "की", "का", "को", "से", "में", "ने", "पर", "और",
                            "या", "एवं", "व", "तक", "लिए", "कि", "है", "हैं"})
_CLIP_PUNCT = " ,;:।|-—–"


def clip_words(text: str, limit: int) -> str:
    """`text` cut at a word boundary to at most `limit` code points, "…" included,
    never ending on a dangling word (DANGLING_WORDS)."""
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit - 1]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    words = cut.rstrip(_CLIP_PUNCT).split(" ")
    while len(words) > 1 and words[-1].strip(_CLIP_PUNCT) in DANGLING_WORDS:
        words.pop()
    return " ".join(words).rstrip(_CLIP_PUNCT) + "…"


STORY_TITLE_SUFFIX = " | जयपुर ब्रेकिंग"


def page_title(headline: str, day: datetime | None = None, *,
               story: bool = False) -> str:
    """Live: the fixed LIVE_TITLE. A dated page: "<headline> | ब्रेकिंग, 6 दिसंबर
    2026" (the date keeps a story that led on several days from giving those
    pages one shared title). A story's own page: the same, dated from when the
    story began — a follow-up of an earlier event is a new story with nearly the
    same headline, and once clipped to fit, the two titles were identical (7 and
    9 Dec 2026: Google sees duplicate titles). Without a date (never the case
    for a rendered story): "<headline> | जयपुर ब्रेकिंग". At most TITLE_MAX
    code points."""
    if story and day is None:
        return clip_words(headline, TITLE_MAX - len(STORY_TITLE_SUFFIX)) + STORY_TITLE_SUFFIX
    if day is None:
        return LIVE_TITLE
    suffix = f" | ब्रेकिंग, {hindi_date(day)}"
    return clip_words(headline, TITLE_MAX - len(suffix)) + suffix


def page_description(text: str, headline: str = "") -> str:
    """110–160 code points: the analysis (or the old description), led by the
    headline when it is short, and closed with the section tail if still short."""
    text = " ".join((text or "").split())
    if len(text) < DESC_MIN and headline and headline not in text:
        text = f"{headline} — {text}" if text else headline
    text = clip_words(text, DESC_MAX)
    if len(text) < DESC_MIN:
        sep = " " if text.endswith(("।", "…", ".", "?", "!")) else "। "
        text = clip_words(f"{text}{sep}{DESC_TAIL}", DESC_MAX)
    return text


def banner_label(*, live: bool) -> str:
    """The banner's breadcrumb: "जयपुर न्यूज़" goes home; "ब्रेकिंग" links to the
    live page except on the live page itself."""
    section = "ब्रेकिंग" if live else '<a href="/breaking/">ब्रेकिंग</a>'
    return f'<a href="/">जयपुर न्यूज़</a> / {section}'


BN_LABEL_RE = re.compile(r'<span class="bn-label">.*?</span>', re.S)
_CANONICAL_RE = re.compile(r'<link rel="canonical" href="([^"]*)">')
_H1_TEXT_RE = re.compile(r"<h1>(.*?)</h1>", re.S)
_TAG_RE = re.compile(r"<[^>]+>")
_TITLE_RE = re.compile(r"<title>.*?</title>", re.S)


def _meta_re(attr: str, name: str) -> re.Pattern:
    return re.compile(rf'(<meta {attr}="{re.escape(name)}" content=")([^"]*)(">)')


_DESC_META = _meta_re("name", "description")
_PUBLISHED_META = _meta_re("property", "article:published_time")
_TITLE_METAS = (_meta_re("property", "og:title"), _meta_re("property", "og:image:alt"),
                _meta_re("name", "twitter:title"))
_DESC_METAS = (_DESC_META, _meta_re("property", "og:description"),
               _meta_re("name", "twitter:description"))


def ensure_identity(html: str) -> str:
    """Bring a published page's banner breadcrumb and, on the live and dated
    pages, its <title>, description and og:/twitter: copies of them up to date.
    Nothing else on the page changes."""
    canon = _CANONICAL_RE.search(html)
    if not canon:
        return html
    tail = canon.group(1).removeprefix(config.SITE).rstrip("/")
    day = syndicate.snapshot_date(tail.removeprefix("/breaking/")) \
        if tail.startswith("/breaking/") else None
    story = day is None and config.is_story_slug(tail.removeprefix("/breaking/"))
    if story:
        # A story's page — or a dated snapshot pointing its canonical at one,
        # which carries the same identity: dated from when the story began.
        began = _PUBLISHED_META.search(html)
        day = parse_iso(unescape(began.group(2))) if began else None
    live = tail == "/breaking"
    if not (live or day or tail == "/breaking/archive"):
        return html
    label = f'<span class="bn-label">{banner_label(live=live)}</span>'
    html = BN_LABEL_RE.sub(lambda _m: label, html, count=1)
    h1 = _H1_TEXT_RE.search(html)
    if not (live or day) or not h1:
        return html
    headline = " ".join(unescape(_TAG_RE.sub("", h1.group(1))).split())
    old = _DESC_META.search(html)
    old_desc = unescape(old.group(2)) if old else ""
    title = esc(page_title(headline, day, story=story))
    desc = esc(LIVE_DESCRIPTION if live else page_description(old_desc, headline))
    html = _TITLE_RE.sub(lambda _m: f"<title>{title}</title>", html, count=1)
    for pat in _TITLE_METAS:
        html = pat.sub(lambda m: f"{m.group(1)}{title}{m.group(3)}", html, count=1)
    for pat in _DESC_METAS:
        html = pat.sub(lambda m: f"{m.group(1)}{desc}{m.group(3)}", html, count=1)
    return html


def _meta(name: str, content: str, *, prop: bool = False) -> str:
    attr = "property" if prop else "name"
    return f'    <meta {attr}="{name}" content="{esc(content)}">'


def head_meta(*, title: str, description: str, canonical: str, og_image: str,
              mode: str, published: datetime | None = None,
              modified: datetime | None = None,
              prev_url: str = "", next_url: str = "") -> str:
    lines = [
        '    <meta name="robots" content="index, follow, max-image-preview:large, '
        'max-snippet:-1">',
        '    <meta name="theme-color" content="#b71c1c">',
    ]
    if mode == "live":
        # Only the live page auto-refreshes. A frozen archive page reloading
        # forever is pointless churn for the reader and a bad signal for
        # crawlers.
        lines.append('    <meta http-equiv="refresh" '
                     f'content="{config.LIVE_REFRESH_SECONDS}">')
    lines += [
        "",
        f"    <title>{esc(title)}</title>",
        _meta("description", description),
        _meta("keywords", "जयपुर न्यूज़, ब्रेकिंग न्यूज़, जयपुर ब्रेकिंग न्यूज़, "
                          "राजस्थान न्यूज़, जयपुर आज, हिंदी न्यूज़, जयपुर जवाबदेही"),
        _meta("news_keywords", "जयपुर, जयपुर न्यूज़, राजस्थान, ब्रेकिंग न्यूज़, "
                               "प्रशासन, जवाबदेही, हिंदी न्यूज़"),
        _meta("author", "जयपुर न्यूज़"),
        "",
        f'    <link rel="canonical" href="{esc(canonical)}">',
        '    <link rel="icon" href="/favicon.svg" type="image/svg+xml">',
        '    <link rel="apple-touch-icon" href="/breaking/icon-512.png">',
        '    <link rel="alternate" type="application/rss+xml" '
        'title="जयपुर न्यूज़ — ब्रेकिंग" href="/breaking/rss.xml">',
    ]
    if prev_url:
        lines.append(f'    <link rel="prev" href="{esc(prev_url)}">')
    if next_url:
        lines.append(f'    <link rel="next" href="{esc(next_url)}">')

    lines += [
        "",
        _meta("og:type", "website" if mode == "live" else "article", prop=True),
        _meta("og:site_name", "जयपुर न्यूज़", prop=True),
        _meta("og:locale", "hi_IN", prop=True),
        _meta("og:title", title, prop=True),
        _meta("og:description", description, prop=True),
        _meta("og:url", canonical, prop=True),
        _meta("og:image", og_image, prop=True),
        _meta("og:image:width", "1200", prop=True),
        _meta("og:image:height", "630", prop=True),
        _meta("og:image:alt", title, prop=True),
    ]
    if published:
        lines.append(_meta("article:published_time", iso(published), prop=True))
    if modified:
        lines.append(_meta("article:modified_time", iso(modified), prop=True))
    lines += [
        _meta("twitter:card", "summary_large_image"),
        _meta("twitter:title", title),
        _meta("twitter:description", description),
        _meta("twitter:image", og_image),
    ]
    return "\n".join(lines)


def _organisation() -> dict:
    return {
        "@type": "NewsMediaOrganization",
        "name": config.PUBLICATION_NAME,
        "url": config.BREAKING_URL,
        "inLanguage": "hi-IN",
        "logo": {"@type": "ImageObject",
                 "url": f"{config.SITE}/breaking/icon-512.png",
                 "width": 512, "height": 512},
        "image": f"{config.SITE}/breaking/og.png",
        "description": "जयपुर और राजस्थान की जवाबदेही से जुड़ी ताज़ा खबरें हिंदी में।",
    }


def _breadcrumbs(extra: tuple[str, str] | None = None) -> dict:
    items = [
        {"@type": "ListItem", "position": 1, "name": "ब्रेकिंग जयपुर न्यूज़",
         "item": config.BREAKING_URL},
        {"@type": "ListItem", "position": 2, "name": "पुरालेख",
         "item": config.ARCHIVE_URL},
    ]
    if extra:
        items.append({"@type": "ListItem", "position": 3,
                      "name": extra[0], "item": extra[1]})
    return {"@type": "BreadcrumbList", "itemListElement": items}


def build_jsonld(lead: dict, *, mode: str, canonical: str, og_image: str,
                 timeline: list[dict], generated: datetime,
                 day_label: str = "") -> str:
    started = parse_iso(store.story_identity(lead)[1] if mode == "story"
                        else lead.get("started_at")) or generated
    headline = lead.get("headline") or "ब्रेकिंग जयपुर न्यूज़"
    description = truncate(lead.get("analysis") or "", 280)

    common = {
        "headline": headline,
        "description": description,
        "url": canonical,
        "mainEntityOfPage": {"@type": "WebPage", "@id": canonical},
        "inLanguage": "hi-IN",
        "image": [og_image],
        "isAccessibleForFree": True,
        "about": {"@type": "Place", "name": "जयपुर, राजस्थान, भारत"},
        "publisher": {"@type": "NewsMediaOrganization",
                      "name": config.PUBLICATION_NAME,
                      "url": config.BREAKING_URL},
        "author": {"@type": "Organization", "name": config.PUBLICATION_NAME,
                   "url": config.BREAKING_URL},
    }

    if mode == "story":
        # A story's own page: one article, published when the story began to
        # lead and modified at its latest render, its timeline growing while it
        # leads. A dated noon page that points its canonical here carries the
        # same markup, so the two never describe the story differently.
        article = dict(common, **{
            "@type": "NewsArticle",
            "datePublished": iso(started),
            "dateModified": iso(generated),
            "articleSection": "जयपुर",
        })
        graph = [_organisation(), article,
                 _breadcrumbs((day_label or "खबर", canonical))]
    elif mode == "archive":
        # A frozen page is an article, not a live blog. Dating it as one stops
        # it competing with the live page for the same coverage window.
        article = dict(common, **{
            "@type": "NewsArticle",
            "datePublished": iso(generated),
            "dateModified": iso(generated),
            "articleSection": "जयपुर",
        })
        graph = [_organisation(), article,
                 _breadcrumbs((day_label or "पुरालेख", canonical))]
    else:
        updates = []
        for point in timeline[:12]:
            at = parse_iso(point.get("at")) or generated
            updates.append({
                "@type": "BlogPosting",
                "headline": truncate(point.get("text", ""), 110),
                "articleBody": point.get("text", ""),
                # Each update carries its own timestamp. Stamping them all with
                # the render instant would claim a multi-day arc happened in one
                # microsecond.
                "datePublished": iso(at),
            })
        live = dict(common, **{
            "@type": "LiveBlogPosting",
            "datePublished": iso(started),
            "dateModified": iso(generated),
            "coverageStartTime": iso(started),
            "coverageEndTime": iso(generated),
            "liveBlogUpdate": updates,
        })
        graph = [_organisation(), live, _breadcrumbs()]

    return ld_json({"@context": "https://schema.org", "@graph": graph})


# --------------------------------------------------------------------------- #
# Body fragments
# --------------------------------------------------------------------------- #
def timeline_html(points: list[dict]) -> str:
    if not points:
        return '          <li class="tl-item" style="--i:0"><time>—</time>' \
               '<p>अभी इस खबर का कोई सत्यापित घटनाक्रम उपलब्ध नहीं है।</p></li>'
    rows = []
    for index, point in enumerate(points):
        label = esc(point.get("date_label") or "—")
        text = esc(point.get("text", ""))
        source = point.get("source_hi") or ""
        src_html = f'<span class="tl-src">{esc(source)}</span>' if source else ""
        rows.append(f'          <li class="tl-item" style="--i:{index}">'
                    f"<time>{label}</time><p>{text}</p>{src_html}</li>")
    return "\n".join(rows)


def facts_html(facts: list[dict] | list[str]) -> str:
    rows = []
    for fact in facts:
        text = fact["text"] if isinstance(fact, dict) else fact
        rows.append(f"          <li>{esc(text)}</li>")
    return "\n".join(rows) or "          <li>अभी सत्यापित तथ्य उपलब्ध नहीं हैं।</li>"


def questions_html(questions: list[str]) -> str:
    rows = [f"          <li>{esc(q)}</li>" for q in questions]
    return "\n".join(rows) or (
        "          <li>इस खबर पर संबंधित विभाग की आधिकारिक प्रतिक्रिया अब तक "
        "उपलब्ध क्यों नहीं है?</li>")


def _card(url: str, title: str, summary: str, outlet: str, when: str,
          *, rel: str = "nofollow noopener") -> str:
    href = safe_url(url)
    info = []
    if outlet:
        info.append(f'<span class="src">{esc(outlet)}</span>')
    if when:
        if info:
            info.append('<span class="dot"></span>')
        info.append(f"<span>{esc(when)}</span>")
    desc = f'<p class="desc">{esc(summary)}</p>' if summary else ""
    inner = (f"<h3>{esc(title)}</h3>{desc}"
             f'<div class="info">{"".join(info)}</div>')
    if not href:
        # A link we cannot vouch for renders as plain text rather than as a
        # dead or unsafe anchor.
        return f'          <div class="card-text fade-in">{inner}</div>'
    rel_attr = f' rel="{esc(rel)}"' if rel else ""
    return (f'          <div class="card-text fade-in">'
            f'<a href="{href}"{rel_attr}>{inner}</a></div>')


def cards_html(cards: list[dict], *, empty: str) -> str:
    rows = [_card(c.get("url", ""), c.get("title", ""), c.get("summary", ""),
                  c.get("outlet", ""), c.get("when", "")) for c in cards]
    if not rows:
        return f'          <p class="empty-note">{esc(empty)}</p>'
    return "\n".join(rows)


RELATED_RE = re.compile(r"<!--RELATED-->.*?<!--/RELATED-->", re.S)


def related_html(cards: list[dict], topic: str | None = None) -> str:
    """The संबंधित खबरें section, between <!--RELATED--> anchors.

    With a `topic` (topics.TOPICS key) the cards are pages on that subject, and
    its label sits beside the heading so the reader sees why they are related.
    Without one they are only the latest days (related.pick found nothing on
    the same subject), so the heading says "और खबरें" instead. The cards are
    dated pages of this site, so the links are followed. The anchors let the
    daily job rewrite just this section on every dated page.
    """
    rows = [_card(c.get("url", ""), c.get("title", ""), "", "", c.get("when", ""),
                  rel="") for c in cards]
    if topic and rows:
        head = ('<h2>संबंधित खबरें</h2>'
                f'<span class="count">{esc(topics.TOPICS.get(topic, ""))}</span>')
    elif rows:
        head = "<h2>और खबरें</h2>"
    else:
        head = "<h2>संबंधित खबरें</h2>"
        rows = ['          <p class="empty-note">इस खबर से जुड़े दूसरे पन्ने अभी नहीं '
                'मिले। सभी दिनों की खबरें <a href="/breaking/archive/">पुरालेख</a> '
                'में देखें।</p>']
    return ('<!--RELATED--><section class="feed">\n'
            f'        <div class="section-head">{head}</div>\n'
            '        <div class="grid-text">\n'
            + "\n".join(rows) + "\n"
            "        </div>\n"
            "      </section><!--/RELATED-->")


# --------------------------------------------------------------------------- #
# Sitemap: every /breaking page, in the footer
# --------------------------------------------------------------------------- #
SITEMAP_RE = re.compile(r"<!--SITEMAP-->.*?<!--/SITEMAP-->", re.S)


def sitemap_html(days, *, current: dict | None = None, month_of: str = "",
                 year: int | str | None = None) -> str:
    """The whole page footer: the live page, the archive, the feed, the
    disclaimer, the © line and one month's days.

    Only one month is listed, and only its newest `config.SITEMAP_DAYS` (7)
    days, one link each; every other day is one click away through the archive
    link, so the footer stays short instead of a wall of dates.

    On the live page that month is the month of the newest dated page, so on
    the 1st, before noon's snapshot, it still shows the month just ended rather
    than an empty line. On a dated page, `month_of` is its own slug and the
    month is its own. `current` ({slug, headline, date}) is a snapshot being
    written right now, so a dated page lists itself even though it is not on
    disk yet. `year` is the © year (default: the month's, or the current IST
    year).

    Looks the same as the rest of the site's footer (siteLinksBlock in gen-daily.js): a faint rule above,
    then three blocks under small headings (साइट मैप: pages · feed │ पुरानी
    ब्रेकिंग: the month's days │ अस्वीकरण व संपर्क: disclaimer · ©), nothing stacked
    under them. In a block, groups are split by a thin "│" that /site-links.css
    (.sl-sep) turns into a line break, so each group sits on its own line. Each
    " · " / "│" is glued to the item before it with
    &nbsp; (a label to its first link), and multi-word links and the month
    label are nowrap, so a wrapped line never starts with a separator, strands
    a label or splits a link. The © line is plain text, free to wrap, so it
    fills the end of a line instead of jumping whole to the next one.

    Lives inside <footer>, where `footer a` already styles links. style.css is a
    byte-for-byte contract with every published page, so no new rules: the
    layout rides in inline styles on this block, which the daily job rewrites
    on every dated page.
    """
    entries: dict[str, tuple] = {}
    for day in list(days or []) + ([current] if current else []):
        slug = related.day_field(day, "slug") or ""
        date = related.day_field(day, "date")
        if not slug or date is None or slug in entries:
            continue
        entries[slug] = (date, related.day_field(day, "headline") or "")

    month_label = ""
    links: list[str] = []
    for slug, (date, headline) in sorted(entries.items(),
                                         key=lambda kv: kv[0], reverse=True):
        # Slugs are YYYY/MM/DD, so the first seven characters are the month.
        if month_of and slug[:7] != month_of[:7]:
            continue
        ist = to_ist(date)
        label = f"{HINDI_MONTHS[ist.month - 1]} {ist.year}"
        if month_label and label != month_label:
            break
        month_label = label
        name = hindi_date(date)
        tip = f"{name} — {headline}" if headline else name
        links.append(f'<a href="/breaking/{esc(slug)}/" aria-label="{esc(name)}" '
                     f'title="{esc(tip)}">{ist.day}</a>')
        if len(links) >= config.SITEMAP_DAYS:
            break

    if year is None:
        year = month_of[:4] if month_of else to_ist(now_utc()).year
    # Three blocks under small headings, as on News and /editor (siteLinksBlock in
    # gen-daily.js): the site's pages and feed, then the archive (the month's days),
    # then disclaimer & contact.
    blocks = [
        ("साइट मैप", [
            # The same first line as News and /editor: home · the three sections ·
            # this section's archive · the full sitemap.
            f'<a href="/" style="{_SM_NOWRAP}">होम — ताज़ा खबरें</a>{_SM_DOT}'
            f'<a href="/breaking/" style="{_SM_NOWRAP}">ब्रेकिंग न्यूज़</a>{_SM_DOT}'
            f'<a href="/editor/" style="{_SM_NOWRAP}">संपादकीय</a>{_SM_DOT}'
            f'<a href="/breaking/archive/" style="{_SM_NOWRAP}">पुरानी ब्रेकिंग — सभी दिन</a>{_SM_DOT}'
            f'<a href="/sitemap/" style="{_SM_NOWRAP}">पूरा साइटमैप</a>',
            f'<strong>फ़ीड:</strong>&nbsp;'
            f'<a href="/breaking/rss.xml" style="{_SM_NOWRAP}">आरएसएस फ़ीड</a>',
        ]),
        ("पुरानी ब्रेकिंग", [
            f'<strong style="{_SM_NOWRAP}">{esc(month_label)}</strong>'
            f"&nbsp;&mdash;&nbsp;" + _SM_DOT.join(links)
        ] if links else []),
        ("अस्वीकरण व संपर्क", [
            _DISCLAIMER,
            f'&copy; {esc(str(year))} जयपुर न्यूज़{_SM_DOT}'
            '<a href="/editor/">संपादक</a>: <a href="https://x.com/manzill">X.com/Manzill</a>',
        ]),
    ]
    lines = [f'<!--SITEMAP--><nav class="sitemap" aria-label="साइट मैप" style="{_SM_NAV}">']
    for head, groups in blocks:
        if not groups:
            continue
        lines += [f'        <div class="section-head"><h2>{head}</h2></div>',
                  f'        <p style="{_SM_FLOW}">',
                  "          " + _SM_SEP.join(groups),
                  "        </p>"]
    lines.append("      </nav><!--/SITEMAP-->")
    return "\n".join(lines)


# The footer sitemap's look, inline (see sitemap_html): the same rules as
# site's /site-links.css, coloured by each page's own tokens.
_SM_NAV = "border-top:1px solid var(--border);padding-top:24px"
_SM_FLOW = "line-height:2;margin:0"
_SM_NOWRAP = "white-space:nowrap"
_SM_DOT = "&nbsp;&middot; "
# class="sl-sep": /site-links.css turns each "│" into a line break (one line per group).
_SM_SEP = ('&nbsp;<span aria-hidden="true" class="sl-sep" style="color:var(--muted);opacity:.45;'
           'margin:0 .55em;font-weight:400">│</span>\n          ')
_DISCLAIMER = ("जयपुर की ब्रेकिंग खबरें सार्वजनिक न्यूज़ फ़ीड से संकलित। रिपोर्टें प्रारंभिक "
               "हो सकती हैं &mdash; महत्वपूर्ण जानकारी की पुष्टि आधिकारिक स्रोतों से करें।")

# The three footer lines every page carried below the sitemap block before the
# block took over the whole footer: the disclaimer, a link line, and the © line,
# in the two exact forms published (generator pages; the 13 pre-generator
# pages). Matched exactly and only directly between <!--/SITEMAP--> and
# </footer>, so nothing else on a frozen page can be touched.
_OLD_FOOTER_TAIL_RE = re.compile(
    r"(<!--/SITEMAP-->)\s*"
    r"<p>जयपुर की ब्रेकिंग खबरें सार्वजनिक न्यूज़ फ़ीड से संकलित। रिपोर्टें प्रारंभिक हो सकती हैं "
    r"&mdash; महत्वपूर्ण जानकारी की पुष्टि आधिकारिक स्रोतों से करें।</p>\s*"
    r'<p><a href="/breaking/(?:archive">पुरालेख|rss\.xml">आरएसएस फ़ीड)</a> &middot; '
    r'<a href="https://news\.manzill\.com/?">जयपुर न्यूज़ हिंदी में</a></p>\s*'
    r"<p>&copy; \d{4} जयपुर न्यूज़(?: &middot; सुधार/आपत्ति: "
    r'<a href="https://x\.com/manzill">X\.com/Manzill</a>)?</p>\s*'
    r"(</footer>)")
# The © year a page already shows — in the block (&nbsp;) or an old tail (space).
_COPY_YEAR_RE = re.compile(r"&copy;(?:&nbsp;| )(\d{4})(?:&nbsp;| )जयपुर")


def _page_year(html: str, month_of: str = "") -> str | None:
    """Keep a refreshed page's © year: the one it shows, else its slug's year."""
    footer = html.rsplit("<footer>", 1)[-1]
    found = _COPY_YEAR_RE.search(footer)
    if found:
        return found.group(1)
    return month_of[:4] or None


def _drop_old_footer_tail(html: str) -> str:
    return _OLD_FOOTER_TAIL_RE.sub(lambda m: f"{m.group(1)}\n    {m.group(2)}", html, count=1)


def refresh_sitemap(html: str, days, *, month_of: str = "") -> str | None:
    """Rewrite only the sitemap block (the whole footer) and the page-scale
    block of a published page.

    The keep-last-page path and the daily snapshot use this so a new dated page
    is linked from the live page without re-rendering the story. The old
    footer lines below the block, if still there, are dropped (the block now
    carries them). Returns None when the anchor is missing (a page from before
    the block existed).
    """
    if not SITEMAP_RE.search(html):
        return None
    block = sitemap_html(days, month_of=month_of, year=_page_year(html, month_of))
    return ensure_shared_blocks(
        _drop_old_footer_tail(SITEMAP_RE.sub(lambda _m: block, html, count=1)))


# The footer link line every generated page carried before the sitemap block
# took over the RSS link; dropped when the block is first added, so a page never
# shows two RSS links.
_OLD_FOOTER_RSS = ' &middot; <a href="/breaking/rss.xml">आरएसएस फ़ीड</a>'


def refresh_page_blocks(html: str, *, related_cards: list[dict], days,
                        month_of: str, related_topic: str | None = None) -> str | None:
    """Bring a published dated page's संबंधित खबरें and sitemap up to date.

    These two anchored blocks, the page-scale block in <head> and the header
    section nav (ensure_shared_blocks), are the only part of a dated page that is ever
    rewritten after it is frozen (the sitemap block is the whole footer; the
    old footer lines below it are dropped once); everything else stays
    byte-for-byte as it was published. A page from before the blocks existed has them added: the
    section just before </main>, the sitemap at the top of <footer>, the page
    scale just before </head>. Returns
    None when a page has neither the anchors nor those insertion points.
    """
    section = related_html(related_cards, related_topic)
    sitemap = sitemap_html(days, month_of=month_of, year=_page_year(html, month_of))

    if RELATED_RE.search(html):
        html = RELATED_RE.sub(lambda _m: section, html, count=1)
    elif "</main>" in html:
        head, tail = html.rsplit("</main>", 1)
        html = f"{head.rstrip()}\n\n      {section}\n    </main>{tail}"
    else:
        return None

    if SITEMAP_RE.search(html):
        html = SITEMAP_RE.sub(lambda _m: sitemap, html, count=1)
    elif "<footer>" in html:
        head, tail = html.split("<footer>", 1)
        tail = tail.replace(_OLD_FOOTER_RSS, "", 1)
        html = f"{head}<footer>\n      {sitemap}{tail}"
    else:
        return None
    return ensure_shared_blocks(_drop_old_footer_tail(html))


def date_strip(*, mode: str, generated: datetime) -> str:
    # The archive link moved into the section nav's "पुरानी ब्रेकिंग" dropdown.
    return f"\n          <span>{esc(hindi_date(generated))}</span>\n        "


def livebar_actions(mode: str, story_path: str = "") -> str:
    """The live bar's buttons. `story_path` is the story's own page
    (/breaking/<id>/): the live page links it as the story's permanent
    link, and a dated page that points its canonical there links it too."""
    latest = '<a class="refresh-btn" href="/breaking/">&#8635; ताज़ा ख़बर</a>'
    if mode == "story":
        return latest
    if mode == "archive":
        if story_path:
            return (f'<a class="refresh-btn" href="{esc(story_path)}">पूरा घटनाक्रम</a> '
                    + latest)
        return latest
    button = ('<button class="refresh-btn" type="button" onclick="location.reload()" '
              'aria-label="रिफ्रेश">&#8635; रिफ्रेश</button>')
    if story_path:
        return (f'<a class="refresh-btn" href="{esc(story_path)}">स्थायी लिंक</a> '
                + button)
    return button


# --------------------------------------------------------------------------- #
# Pages
# --------------------------------------------------------------------------- #
def story_path(lead: dict | None) -> str:
    """/breaking/<story_id>/ for a lead with a usable story id, else ""."""
    story_id, _started = store.story_identity(lead)
    if not config.STORY_ID_RE.match(story_id):
        return ""
    return f"/breaking/{story_id}/"


def render_page(state: dict, *, mode: str = "live", slug: str = "",
                prev_slug: str = "", next_slug: str = "", days=None,
                entries=None, link_story: bool = False,
                replaced_at: datetime | None = None) -> str:
    """Render the live page, a story's own page or one dated snapshot from `state`.

    `days` is the published dated archive (syndicate.scan_archive), which feeds
    the footer sitemap; `entries` (syndicate.scan_entries: story pages and
    self-canonical dated pages) feeds संबंधित खबरें, and defaults to `days`.
    Without them both still render, the first as an empty note and the second
    with just the live page and the archive.

    mode="story" is the lead's own page, breaking/<story_id>/: an article
    dated from when the story began to lead. `replaced_at` renders it as a story
    that has stopped leading (its last render, at the rollover). The live page
    links the story page (link_story is implied there when it has an id); a
    dated snapshot with `link_story` points its canonical at the story page and
    links it, so Google indexes the story once, on its own page.
    """
    lead = state.get("lead") or {}
    generated = parse_iso(state.get("generated_at")) or now_utc()
    checked = parse_iso(state.get("checked_at"))
    timeline = lead.get("developments") or []
    own_path = story_path(lead)
    story_started = (parse_iso(store.story_identity(lead)[1])
                     or parse_iso(lead.get("started_at")) or generated)
    link_story = bool(own_path) and (link_story or mode == "live")
    published = parse_iso(lead.get("started_at")) or generated

    if mode == "story":
        if not own_path:
            raise ValueError("a story page needs a lead with a story id")
        canonical = f"{config.SITE}{own_path}"
        og_image = (config.DEFAULT_OG_IMAGE if replaced_at else
                    f"{config.SITE}/breaking/og.png?v={own_path.strip('/').rsplit('/', 1)[-1]}")
        banner = banner_label(live=False)
        title_day = story_started
        day_label = hindi_day_label(story_started)
        strip = date_strip(mode=mode, generated=generated)
        published = story_started
        if replaced_at:
            note = ("यह खबर " + hindi_datetime(story_started) + " से " +
                    hindi_datetime(replaced_at) + " तक जयपुर ब्रेकिंग की मुख्य खबर "
                    "रही — ताज़ा ब्रेकिंग के लिए लाइव पेज देखें।")
        else:
            note = ("यह खबर अभी जयपुर ब्रेकिंग की मुख्य खबर है — हर नए घटनाक्रम के "
                    "साथ यह पन्ना अपडेट होता है, नवीनतम सबसे ऊपर।")
    elif mode == "archive":
        canonical = f"{config.SITE}/breaking/{slug}/"
        og_image = f"{config.SITE}/breaking/{slug}/og.png"
        banner = banner_label(live=False)
        title_day = syndicate.snapshot_date(slug) or generated
        day_label = hindi_day_label(generated)
        strip = date_strip(mode=mode, generated=generated)
        note = ("यह पन्ना " + hindi_datetime(generated) +
                " की स्थिति है — बाद के अपडेट इसमें शामिल नहीं हैं।")
        if link_story:
            # The story's own page is the one Google should index; this noon
            # snapshot is a copy of it, so it says so (canonical) and links it.
            canonical = f"{config.SITE}{own_path}"
            title_day = story_started
            published = story_started
    else:
        canonical = config.BREAKING_URL
        og_image = f"{config.SITE}/breaking/og.png"
        banner = banner_label(live=True)
        title_day = None
        day_label = ""
        strip = date_strip(mode=mode, generated=generated)
        note = "इसी खबर का सिलसिला — नवीनतम अपडेट सबसे ऊपर।"

    headline = lead.get("headline") or "ब्रेकिंग जयपुर न्यूज़"
    title = page_title(headline, title_day,
                       story=mode == "story" or (mode == "archive" and link_story))
    ld_mode = "story" if (mode == "story" or (mode == "archive" and link_story)) else mode
    description = (LIVE_DESCRIPTION if mode == "live" else
                   page_description(lead.get("analysis") or
                                    "जयपुर, राजस्थान की ताज़ा ब्रेकिंग खबरें हिंदी में।",
                                    headline))

    # "अंतिम जाँच" appears only when the bot checked more recently than the story
    # changed, so a quiet hour reads as "checked, nothing new" instead of a
    # frozen page. The element is absent otherwise — an empty span would render
    # a stray middot from the .checked::before rule.
    checked_html = ""
    if mode == "live" and checked and (checked - generated).total_seconds() > 60:
        checked_html = (f'<span class="checked">अंतिम जाँच '
                        f"{esc(hindi_datetime(checked))}</span>")

    sources = [dict(c, when=c.get("when", "")) for c in lead.get("sources", [])]

    days = list(days or [])
    current = None
    if mode == "archive" and slug:
        # A snapshot lists itself in its own sitemap even before it exists on
        # disk. Its date is the slug's, not generated_at: a story that has led
        # for three days was generated three days before today's snapshot.
        current = {"slug": slug, "headline": headline,
                   "date": syndicate.snapshot_date(slug) or generated}
    own_slug = (slug if mode == "archive" else
                own_path.strip("/").removeprefix("breaking/") if mode == "story" else "")
    related_topic, related_cards = related.pick(
        lead, list(entries) if entries is not None else days, page_slug=own_slug)
    sitemap_month = (slug if mode == "archive" else
                     to_ist(story_started).strftime("%Y/%m/%d") if mode == "story" else "")

    slots = {
        "STYLE": _style(),
        "PAGE_SCALE": PAGE_SCALE_HTML,
        "HEAD_META": head_meta(
            title=title, description=description, canonical=canonical,
            og_image=og_image, mode=mode,
            published=published,
            modified=generated,
            prev_url=f"{config.SITE}/breaking/{prev_slug}/" if prev_slug else "",
            next_url=f"{config.SITE}/breaking/{next_slug}/" if next_slug else ""),
        "LDJSON": build_jsonld(lead, mode=ld_mode, canonical=canonical,
                               og_image=og_image, timeline=timeline,
                               generated=generated, day_label=day_label),
        "BANNER_LABEL": banner,
        "DATE_STRIP": strip,
        "SECNAV": section_nav_html(),
        "UPDATED": esc(f"अंतिम अपडेट {hindi_datetime(generated)}"),
        "CHECKED": checked_html,
        "LIVEBAR_ACTIONS": livebar_actions(mode, own_path if link_story else ""),
        "HEADLINE": esc(headline),
        "ANALYSIS": esc(lead.get("analysis", "")),
        "UPDATE_COUNT": esc(f"{len(timeline)} घटनाक्रम") if timeline else "",
        "TIMELINE": timeline_html(timeline),
        "TIMELINE_NOTE": esc(note),
        "KEY_FACTS": facts_html(lead.get("key_facts", [])),
        "ACCOUNTABILITY": questions_html(lead.get("accountability_questions", [])),
        "WHAT_NEXT": esc(lead.get("what_next") or
                         "इस खबर पर आधिकारिक प्रतिक्रिया और आगे की कार्रवाई का "
                         "इंतज़ार है।"),
        "SOURCES": cards_html(sources, empty="स्रोत लेख अभी उपलब्ध नहीं हैं।"),
        "OTHER_STORIES": cards_html(state.get("other_stories", []),
                                    empty="इस समय जयपुर से कोई अन्य ब्रेकिंग खबर नहीं।"),
        "RELATED": related_html(related_cards, related_topic),
        "SITEMAP": sitemap_html(days, current=current, month_of=sitemap_month,
                                year=to_ist(generated).year),
    }
    return fill(_template("page.html"), slots)


CHECKED_RE = re.compile(r"<!--CHECKED-->.*?<!--/CHECKED-->", re.S)


def refresh_checked(html: str, checked: datetime, generated: datetime) -> str | None:
    """Rewrite only the 'अंतिम जाँच' stamp on an already-published page.

    This is the keep-the-last-page path. Returns None when the anchor is missing
    (an externally-edited page), because blindly regexing someone else's HTML is
    how a good page becomes a broken one.
    """
    if not CHECKED_RE.search(html):
        return None
    inner = ""
    if (checked - generated).total_seconds() > 60:
        inner = (f'<span class="checked">अंतिम जाँच '
                 f"{esc(hindi_datetime(checked))}</span>")
    return CHECKED_RE.sub(f"<!--CHECKED-->{inner}<!--/CHECKED-->", html, count=1)


def render_archive_index(days: list[dict], *, footer_days=None) -> str:
    """`days` is [{slug, headline, date (datetime), url}], newest first: every
    story page and every self-canonical dated page (syndicate.scan_entries).
    `footer_days` (the dated pages, syndicate.scan_archive) fill the footer's
    month of days; they default to `days`."""
    months: list[str] = []
    current = None
    cards: list[str] = []

    def flush() -> None:
        if current and cards:
            months.append(
                '      <section class="feed">\n'
                f'        <div class="section-head"><h2>{esc(current)}</h2>'
                f'<span class="count">{len(cards)} खबरें</span></div>\n'
                '        <div class="grid-text">\n' + "\n".join(cards) + "\n"
                "        </div>\n      </section>\n")

    for day in days:
        label = f"{hindi_date(day['date']).split(' ', 1)[1]}"
        if label != current:
            flush()
            current, cards = label, []
        # Internal links to this site's own story and dated pages: followed (no
        # rel), as in the संबंधित खबरें cards. The archive is how Google reaches
        # every story.
        cards.append(_card(day["url"], day["headline"], "",
                           "", hindi_day_label(day["date"]), rel=""))
    flush()

    newest = days[0]["date"] if days else now_utc()
    slots = {
        "STYLE": _style(),
        "PAGE_SCALE": PAGE_SCALE_HTML,
        "SECNAV": section_nav_html(),
        "HEAD_META": head_meta(
            title=f"पुरानी ब्रेकिंग | {SECTION_NAME}",
            description="जयपुर की हर ब्रेकिंग खबर का पुरालेख — हर खबर का स्थायी "
                        "पन्ना, पूरे घटनाक्रम और स्रोतों के साथ: सरकार, पुलिस और "
                        "प्रशासन की जवाबदेही से जुड़ी खबरें, एक जगह।",
            canonical=config.ARCHIVE_URL,
            og_image=f"{config.SITE}/breaking/og.png", mode="archive",
            published=days[-1]["date"] if days else newest, modified=newest),
        "LDJSON": ld_json({
            "@context": "https://schema.org",
            "@graph": [
                _organisation(),
                {"@type": "CollectionPage",
                 "name": "ब्रेकिंग जयपुर न्यूज़ पुरालेख",
                 "url": config.ARCHIVE_URL,
                 "inLanguage": "hi-IN",
                 "mainEntity": {
                     "@type": "ItemList",
                     "numberOfItems": len(days),
                     "itemListElement": [
                         {"@type": "ListItem", "position": i + 1,
                          "url": d["url"], "name": d["headline"]}
                         for i, d in enumerate(days)],
                 }},
                _breadcrumbs(),
            ]}),
        "TOTAL": str(len(days)),
        "MONTHS": "\n".join(months) or
                  '      <p class="empty-note">अभी कोई सहेजा हुआ पन्ना नहीं है।</p>',
        "SITEMAP": sitemap_html(days if footer_days is None else footer_days,
                                year=to_ist(newest).year),
    }
    return fill(_template("archive_index.html"), slots)
