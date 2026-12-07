"""Render /editor (news.manzill.com/editor) from its Markdown sources.

Pure standard library. Every page is rebuilt from scripts/editor/_editorials/
and scripts/editor/pages/ on each run and written only when it changed, so a
re-run is a no-op (see build()).

URLs (trailing slash, like the News daily pages):
    /editor/                 latest editorial
    /editor/YYYYMMDD/        one editorial (e.g. /editor/20261205/)
    /editor/archive/         every editorial, newest first
    /editor/about|contact|privacy|terms/
    /editor/rss.xml  /editor/feed.xml (Atom)  /editor/news-sitemap.xml
    /editor/editions.json    the header's "पुरानी संपादकीयें" picker list

Moved from editor.manzill.com (manzill-surolia/Editorial, a Jekyll site) in Dec 2026;
the page markup follows its old _layouts/default.html, plus the News site's shared
pieces: /site-links.css footer, the header ब्रेकिंग tab and the page-scale script.
"""
from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path

from . import paths

SITE = "https://news.manzill.com"
BASE = "/editor/"
# The section's name everywhere a reader sees it (header breadcrumb, page titles,
# dateline, feed titles): it is part of the News site (owner, 6 Dec 2026).
TITLE = "जयपुर न्यूज़ / संपादकीय"
# One publication for Google News / og:site_name, as on News and /breaking.
SITE_NAME = "जयपुर न्यूज़"
PUBLICATION = "जयपुर न्यूज़ | Jaipur News"
DESCRIPTION = "प्रतिदिन सुबह 7 बजे की जयपुर संपादकीय"
HOME_DESCRIPTION = ("जयपुर संपादकीय — गुलाबी नगर की हर सुबह की बेबाक राय; शहर की राजनीति, "
                    "व्यवस्था, समाज और भ्रष्टाचार पर प्रतिदिन प्रकाशित एक तीखा संपादकीय।")
TITLE_MAX = 60                    # code points, the whole site's title cap (Ahrefs "too long")
DESC_MIN, DESC_MAX = 110, 160     # Ahrefs' "too short / too long" bounds
DESC_TAIL = ("जयपुर न्यूज़ / संपादकीय — गुलाबी नगर की राजनीति, व्यवस्था और समाज पर "
             "हर सुबह 7 बजे एक बेबाक राय।")
AUTHOR = "मंज़िल सुरोलिया"
# The editor as one schema.org Person across the whole site: the same @id as the
# News homepage's JSON-LD (index.html) and www.manzill.com, so search engines tie
# every editorial to one known author. Profile page: /editor/about/.
PERSON_ID = "https://www.manzill.com/#person"
AUTHOR_EN = "Manzill Surolia"
AUTHOR_SAME_AS = ["https://www.manzill.com/", "https://x.com/Manzill",
                  "https://in.linkedin.com/in/manzill", "https://github.com/manzill-surolia"]
ABOUT_PATH = "/editor/about/"
CORRECTIONS_URL = "https://x.com/manzill"
DISCLAIMER = ("यह संपादकीय संपादक की राय है, सार्वजनिक समाचार स्रोतों पर आधारित। "
              "महत्वपूर्ण जानकारी की पुष्टि आधिकारिक स्रोतों से करें।")
FEED_ITEMS = 20
DAY_LINKS_MAX = 7          # footer: the month's 7 newest days (as the News + /breaking footers)
IST = timezone(timedelta(hours=5, minutes=30))
PUBLISH_HOUR = 7           # the daily run publishes at 07:00 IST
EN_MONTHS = ["January", "February", "March", "April", "May", "June", "July",
             "August", "September", "October", "November", "December"]
HI_MONTHS = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई",
             "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]

# Same tags as the rest of news.manzill.com (gen-daily.js FONT_TAGS).
FONT_TAGS = (
    '<link rel="preconnect" href="https://fonts.googleapis.com">\n'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
    '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+Devanagari:'
    'wght@400;500;600;700;800;900&display=swap">')


def _breaking_render():
    """The /breaking renderer, single source of the page-scale script and the
    header section nav shared by the whole site."""
    try:
        from breaking import render as breaking_render  # scripts/ is on sys.path
        return breaking_render
    except ImportError:  # pragma: no cover — run without scripts/ on the path
        from importlib import import_module
        return import_module("scripts.breaking.render")


def section_nav() -> str:
    """The site-wide header row of this section (scripts/breaking/render.py section_nav)."""
    return _breaking_render().section_nav("editor")


def _page_scale_html() -> str:
    """The owner's page-scale script (80% look), from its /breaking single source."""
    return _breaking_render().PAGE_SCALE_HTML


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def abs_url(path: str) -> str:
    return SITE + path


def en_date(d: date) -> str:
    """'5 December 2026' — the old Jekyll `%-d %B %Y` format, kept for titles."""
    return f"{d.day} {EN_MONTHS[d.month - 1]} {d.year}"


def hi_date(d: date) -> str:
    return f"{d.day} {HI_MONTHS[d.month - 1]} {d.year}"


def published(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, PUBLISH_HOUR, 0, tzinfo=IST)


# ---------------------------------------------------------------- Markdown --

_INLINE_CODE = re.compile(r"`([^`]+)`")
_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ITALIC = re.compile(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])")


def smart(text: str) -> str:
    """Typographic quotes/dashes/ellipsis, as kramdown (the old Jekyll site) printed them."""
    text = text.replace("---", "—").replace("--", "–").replace("...", "…")
    text = re.sub(r"(?<![^\s(\[{—–-])'", "‘", text)    # opening: at start / after space or bracket
    text = text.replace("'", "’")
    text = re.sub(r'(?<![^\s(\[{—–-])"', "“", text)
    return text.replace('"', "”")


def inline(text: str) -> str:
    """Escape, then apply the inline Markdown the editorials use."""
    parts = re.split(r"(`[^`]+`|\]\([^)\s]+\))", text)     # leave code spans and link URLs alone
    text = "".join(p if i % 2 else smart(p) for i, p in enumerate(parts))
    out = esc(text)
    out = _INLINE_CODE.sub(lambda m: f"<code>{m.group(1)}</code>", out)
    out = _LINK.sub(lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>', out)
    out = _BOLD.sub(r"<strong>\1</strong>", out)
    out = _ITALIC.sub(r"<em>\1</em>", out)
    return out


_LIST_ITEM = re.compile(r"^\s*[*\-+]\s+(.*)$")
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")


def md_to_html(md: str) -> str:
    """Block Markdown: ATX headings, paragraphs, '*'/'-' lists, '---' rules."""
    blocks: list[str] = []
    para: list[str] = []
    items: list[str] = []

    def flush() -> None:
        if para:
            blocks.append(f"<p>{inline(' '.join(para))}</p>")
            para.clear()
        if items:
            blocks.append("<ul>\n" + "\n".join(f"  <li>{inline(i)}</li>" for i in items) + "\n</ul>")
            items.clear()

    for raw in md.splitlines():
        line = raw.strip()
        if not line:
            flush()
            continue
        if re.fullmatch(r"(-\s*){3,}|(\*\s*){3,}", line):
            flush()
            blocks.append("<hr>")
            continue
        h = _HEADING.match(line)
        if h:
            flush()
            n = len(h.group(1))
            blocks.append(f"<h{n}>{inline(h.group(2))}</h{n}>")
            continue
        li = _LIST_ITEM.match(raw)
        if li:
            if para:
                flush()
            items.append(li.group(1).strip())
            continue
        if items:               # lazy continuation of the last list item
            items[-1] += " " + line
        else:
            para.append(line)
    flush()
    return "\n\n".join(blocks)


def plain(md_text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", md_text)
    return " ".join(text.replace("**", "").replace("*", "").replace("`", "").split())


def first_paragraph(body: str, limit: int = 160) -> str:
    """~160-char plain summary from the first prose paragraph (as the generator does)."""
    for para in body.split("\n\n"):
        text = para.strip()
        if not text or text.startswith("#") or _LIST_ITEM.match(text):
            continue
        text = plain(text)
        if len(text) > limit:
            text = text[:limit].rsplit(" ", 1)[0].rstrip() + "…"
        return text
    return ""


# ------------------------------------------------------------------ Sources --

def parse_front_matter(text: str) -> tuple[dict, str]:
    """`---` YAML front matter with flat `key: value` lines (quoted or bare)."""
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    meta: dict[str, str] = {}
    for line in text[3:end].splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] == '"':
            value = re.sub(r'\\(.)', r"\1", value[1:-1])
        elif len(value) >= 2 and value[0] == value[-1] == "'":
            value = value[1:-1].replace("''", "'")
        meta[key.strip()] = value
    body = text[end + 4:]
    return meta, body.lstrip("\n")


@dataclass
class Editorial:
    date: date
    title: str
    description: str
    body_md: str
    body_html: str = field(repr=False)

    @property
    def date_str(self) -> str:
        return self.date.isoformat()

    @property
    def slug(self) -> str:
        return paths.slug(self.date_str)

    @property
    def url(self) -> str:
        return f"{BASE}{self.slug}/"


def load_editorials(src: Path | None = None) -> list[Editorial]:
    """Every editorial source, newest first. The filename's date is the URL."""
    src = src or paths.EDITORIALS_DIR
    eds = []
    for f in sorted(src.glob("*/*/*.md")):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}\.md", f.name):
            continue
        meta, body = parse_front_matter(f.read_text(encoding="utf-8"))
        d = date.fromisoformat(f.stem)
        title = meta.get("title") or f"{TITLE} — {en_date(d)}"
        desc = meta.get("description") or first_paragraph(body) or DESCRIPTION
        eds.append(Editorial(d, title, desc, body, md_to_html(body)))
    eds.sort(key=lambda e: e.date, reverse=True)
    return eds


@dataclass
class StaticPage:
    name: str           # about | contact | privacy | terms
    title: str
    description: str
    body_html: str

    @property
    def url(self) -> str:
        return f"{BASE}{self.name}/"


PAGE_ORDER = [("about", "हमारे बारे में"), ("contact", "संपर्क"),
              ("privacy", "गोपनीयता नीति"), ("terms", "उपयोग की शर्तें")]


def load_pages(src: Path | None = None) -> list[StaticPage]:
    src = src or paths.PAGES_DIR
    out = []
    for name, _label in PAGE_ORDER:
        f = src / f"{name}.md"
        if f.exists():
            meta, body = parse_front_matter(f.read_text(encoding="utf-8"))
            out.append(StaticPage(name, meta.get("title", TITLE), meta.get("description", DESCRIPTION),
                                  md_to_html(body)))
    return out


# -------------------------------------------------------------------- Pages --

def clip_words(text: str, limit: int) -> str:
    """`text` cut at a word boundary to at most `limit` code points, "…" included,
    never ending on a dangling word — the /breaking renderer's clip_words."""
    return _breaking_render().clip_words(text, limit)


def seo_description(text: str) -> str:
    """110–160 code points: clipped at a word, the section tail added if short."""
    text = clip_words(text, DESC_MAX)
    if len(text) < DESC_MIN:
        sep = " " if text.endswith(("।", "…", ".", "?", "!")) else "। "
        text = clip_words(f"{text}{sep}{DESC_TAIL}" if text else DESC_TAIL, DESC_MAX)
    return text


def json_ld(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2).replace("</", "<\\/")


def author_ld() -> dict:
    """The editor as a schema.org Person (see PERSON_ID)."""
    return {"@type": "Person", "@id": PERSON_ID, "name": AUTHOR,
            "alternateName": AUTHOR_EN, "url": abs_url(ABOUT_PATH),
            "jobTitle": "संपादक, जयपुर न्यूज़", "sameAs": AUTHOR_SAME_AS}


def profile_ld() -> dict:
    """/editor/about/ as the editor's profile page."""
    return {"@context": "https://schema.org", "@type": "ProfilePage",
            "url": abs_url(ABOUT_PATH), "inLanguage": "hi", "mainEntity": author_ld()}


def head(*, title: str, description: str, path: str, ed: Editorial | None = None,
         jsonld: dict | None = None) -> str:
    url = abs_url(path)
    og_image = abs_url(f"{BASE}assets/icons/og-image.png")
    t, d = esc(title), esc(seo_description(description))
    og_title = esc(ed.title if ed else title)
    if ed:
        iso = published(ed.date).isoformat()
        og = (f'<meta property="og:type" content="article">\n'
              f'<meta property="article:published_time" content="{iso}">\n'
              f'<meta property="article:modified_time" content="{iso}">\n'
              f'<meta property="article:author" content="{esc(AUTHOR)}">\n'
              f'<meta property="article:section" content="संपादकीय">')
        ld = json_ld({
            "@context": "https://schema.org",
            "@type": "NewsArticle",
            "mainEntityOfPage": {"@type": "WebPage", "@id": url},
            "headline": ed.title,
            "datePublished": iso,
            "dateModified": iso,
            "inLanguage": "hi",
            "author": {"@type": "Person", "@id": PERSON_ID, "name": AUTHOR,
                       "url": abs_url(ABOUT_PATH)},
            "publisher": {"@type": "Organization", "name": SITE_NAME,
                          "logo": {"@type": "ImageObject", "url": og_image}},
            "image": [og_image],
            "description": ed.description,
        })
        ld = f'\n<script type="application/ld+json">\n{ld}\n</script>'
    else:
        og = '<meta property="og:type" content="website">'
        ld = (f'\n<script type="application/ld+json">\n{json_ld(jsonld)}\n</script>'
              if jsonld else "")
    return f"""<!doctype html>
<html lang="hi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{t}</title>
<meta name="description" content="{d}">
<link rel="canonical" href="{esc(url)}">
<meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1">
<meta name="author" content="{esc(AUTHOR)}">
<link rel="icon" href="{BASE}assets/icons/favicon.ico" sizes="any">
<link rel="icon" type="image/svg+xml" href="{BASE}assets/icons/favicon.svg">
<link rel="apple-touch-icon" href="{BASE}assets/icons/icon-180.png">
<link rel="manifest" href="{BASE}site.webmanifest">
<meta name="theme-color" content="#b71c1c">
{og}
<meta property="og:site_name" content="{esc(SITE_NAME)}">
<meta property="og:title" content="{og_title}">
<meta property="og:description" content="{d}">
<meta property="og:url" content="{esc(url)}">
<meta property="og:locale" content="hi_IN">
<meta property="og:image" content="{og_image}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{esc(TITLE)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{og_title}">
<meta name="twitter:description" content="{d}">
<meta name="twitter:image" content="{og_image}">
{FONT_TAGS}
<link rel="stylesheet" href="{BASE}assets/style.css">
<link rel="stylesheet" href="/site-links.css">
<link rel="alternate" type="application/rss+xml" title="{esc(TITLE)} (RSS)" href="{BASE}rss.xml">
<link rel="alternate" type="application/atom+xml" title="{esc(TITLE)} (Atom)" href="{BASE}feed.xml">{ld}
<!-- Google Reader Revenue Manager (Subscribe with Google). -->
<script async type="application/javascript" src="https://news.google.com/swg/js/v1/swg-basic.js"></script>
<script>
  (self.SWG_BASIC = self.SWG_BASIC || []).push( basicSubscriptions => {{
    basicSubscriptions.init({{
      type: "NewsArticle",
      isPartOfType: ["Product"],
      isPartOfProductId: "CAowx4jHDA:openaccess",
      clientOptions: {{ theme: "light", lang: "hi" }},
    }});
  }});
</script>
{_page_scale_html()}
</head>"""


# The picker's options come from /editor/editions.json, so a new editorial does not
# rewrite every older page just to add one <option>.
def header() -> str:
    """Brand — the "ज" logo (to /editor/) and the breadcrumb जयपुर न्यूज़ / संपादकीय —
    then the site-wide row: "पुरानी संपादकीयें" dropdown · जयपुर न्यूज़ · ब्रेकिंग."""
    return f"""<header class="site">
  <div class="bar">
    <div class="brand">
      <a class="logo" href="{BASE}" aria-label="संपादकीय — होम">ज</a>
      <span class="crumbs"><a href="/">जयपुर न्यूज़</a> / <a href="{BASE}">संपादकीय</a></span>
    </div>
    {section_nav()}
  </div>
</header>"""


def footer(eds: list[Editorial], focus: Editorial | None) -> str:
    """The site-wide साइट मैप footer, same markup + /site-links.css as News and /breaking."""
    def link(href: str, text: str, attrs: str = "") -> str:
        return f'<a href="{esc(href)}"{attrs}>{esc(text)}</a>'
    dot = "&nbsp;&middot; "
    sep = '&nbsp;<span class="sl-sep" aria-hidden="true">│</span>\n      '
    f = focus or (eds[0] if eds else None)
    copy_year = eds[0].date.year if eds else 2026
    # Three blocks under small headings, as on News and /breaking: the site's pages and
    # feeds, then the archive (the month's days), then disclaimer & contact.
    archive: list[str] = []
    if f:
        days = [e for e in eds if (e.date.year, e.date.month) == (f.date.year, f.date.month)][:DAY_LINKS_MAX]
        label = f"{HI_MONTHS[f.date.month - 1]} {f.date.year}"
        archive.append(f"<strong>{esc(label)}</strong>&nbsp;&mdash;&nbsp;" + dot.join(
            link(e.url, str(e.date.day),
                 f' aria-label="{esc(hi_date(e.date))}" title="{esc(hi_date(e.date) + " — " + e.title)}"')
            for e in days))
    blocks = [
        ("साइट मैप", [
            dot.join([link("/", "होम — ताज़ा खबरें"), link("/breaking/", "ब्रेकिंग न्यूज़"),
                      link(BASE, "संपादकीय"), link(f"{BASE}archive/", "सभी संपादकीयें"),
                      link("/sitemap/", "पूरा साइटमैप")]),
            "<strong>फ़ीड:</strong>&nbsp;" + dot.join([link(f"{BASE}rss.xml", "संपादकीय फ़ीड"),
                                                      link(f"{BASE}feed.xml", "एटम फ़ीड")]),
        ]),
        ("पुरानी संपादकीयें", archive),
        ("अस्वीकरण व संपर्क", [
            DISCLAIMER,
            dot.join(link(f"{BASE}{name}/", label) for name, label in PAGE_ORDER),
            f"&copy; {copy_year} जयपुर न्यूज़{dot}{link(BASE, 'संपादक')}: {link(CORRECTIONS_URL, 'X.com/Manzill')}",
        ]),
    ]
    body = "\n".join(f"""    <div class="section-head"><h2>{head}</h2></div>
    <p class="sl-flow">
      {sep.join(groups)}
    </p>""" for head, groups in blocks if groups)
    return f"""<footer class="site-links">
  <nav class="sitemap" aria-label="साइट मैप">
{body}
  </nav>
</footer>"""


def page(head_html: str, main_html: str, foot: str) -> str:
    return f"""{head_html}
<body>
{header()}
<main>
{main_html}
</main>
{foot}
</body>
</html>
"""


def article(ed: Editorial) -> str:
    return (f'<article class="editorial-card fade-in">\n'
            f'<p class="dateline">{TITLE} — {en_date(ed.date)}</p>\n{ed.body_html}\n</article>')


def editorial_page(ed: Editorial, eds: list[Editorial]) -> str:
    suffix = f" | {TITLE}"
    title = clip_words(ed.title, TITLE_MAX - len(suffix)) + suffix
    return page(head(title=title, description=ed.description, path=ed.url, ed=ed),
                article(ed), footer(eds, ed))


def home_page(eds: list[Editorial]) -> str:
    main = article(eds[0]) if eds else '<article class="editorial-card"><p>अभी कोई संपादकीय उपलब्ध नहीं है।</p></article>'
    return page(head(title=f"आज का संपादकीय | {TITLE}", description=HOME_DESCRIPTION, path=BASE),
                main, footer(eds, None))


def archive_page(eds: list[Editorial]) -> str:
    items = "\n".join(f'  <li><a href="{e.url}">{esc(e.title)}</a></li>' for e in eds)
    main = (f'<article class="editorial-card">\n<h1>सभी संपादकीयें</h1>\n'
            f'<p>प्रतिदिन सुबह 7 बजे प्रकाशित जयपुर संपादकीय का पूरा संग्रह।</p>\n'
            f'<ul class="archive-list">\n{items}\n</ul>\n</article>')
    return page(head(title=f"सभी संपादकीयें | {TITLE}",
                     description="जयपुर संपादकीय का पूरा संग्रह — प्रतिदिन सुबह 7 बजे प्रकाशित हर "
                                 "संपादकीय एक जगह: शहर की राजनीति, व्यवस्था, समाज और भ्रष्टाचार पर "
                                 "बेबाक राय।",
                     path=f"{BASE}archive/"), main, footer(eds, None))


def static_page(p: StaticPage, eds: list[Editorial]) -> str:
    return page(head(title=p.title, description=p.description, path=p.url,
                     jsonld=profile_ld() if p.url == ABOUT_PATH else None),
                f'<article class="editorial-card">\n{p.body_html}\n</article>', footer(eds, None))


# -------------------------------------------------------------------- Feeds --

def xml(s: str) -> str:
    return html.escape(s, quote=False)


def rss_feed(eds: list[Editorial]) -> str:
    last = format_datetime(published(eds[0].date)) if eds else ""
    items = []
    for e in eds[:FEED_ITEMS]:
        items.append(f"""    <item>
      <title>{xml(e.title)}</title>
      <link>{abs_url(e.url)}</link>
      <guid isPermaLink="true">{abs_url(e.url)}</guid>
      <pubDate>{format_datetime(published(e.date))}</pubDate>
      <dc:creator>{xml(AUTHOR)}</dc:creator>
      <description>{xml(e.description)}</description>
      <content:encoded><![CDATA[{e.body_html.replace("]]>", "]]]]><![CDATA[>")}]]></content:encoded>
    </item>""")
    return f"""<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0"
     xmlns:atom="http://www.w3.org/2005/Atom"
     xmlns:content="http://purl.org/rss/1.0/modules/content/"
     xmlns:dc="http://purl.org/dc/elements/1.1/">
  <channel>
    <title>{xml(TITLE)}</title>
    <link>{abs_url(BASE)}</link>
    <description>{xml(DESCRIPTION)}</description>
    <language>hi</language>
    <lastBuildDate>{last}</lastBuildDate>
    <atom:link href="{abs_url(BASE + 'rss.xml')}" rel="self" type="application/rss+xml"/>
{chr(10).join(items)}
  </channel>
</rss>
"""


def atom_feed(eds: list[Editorial]) -> str:
    updated = published(eds[0].date).isoformat() if eds else ""
    entries = []
    for e in eds[:FEED_ITEMS]:
        iso = published(e.date).isoformat()
        entries.append(f"""  <entry>
    <title>{xml(e.title)}</title>
    <link href="{abs_url(e.url)}" rel="alternate" type="text/html"/>
    <id>{abs_url(e.url)}</id>
    <published>{iso}</published>
    <updated>{iso}</updated>
    <author><name>{xml(AUTHOR)}</name></author>
    <summary>{xml(e.description)}</summary>
    <content type="html">{xml(e.body_html)}</content>
  </entry>""")
    return f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>{xml(TITLE)}</title>
  <subtitle>{xml(DESCRIPTION)}</subtitle>
  <link href="{abs_url(BASE + 'feed.xml')}" rel="self" type="application/atom+xml"/>
  <link href="{abs_url(BASE)}" rel="alternate" type="text/html"/>
  <id>{abs_url(BASE)}</id>
  <updated>{updated}</updated>
  <author><name>{xml(AUTHOR)}</name></author>
{chr(10).join(entries)}
</feed>
"""


def news_sitemap(eds: list[Editorial], today: date) -> str:
    """Google News sitemap: editorials dated today or yesterday (IST) — ≤ 48 h."""
    recent = [e for e in eds if e.date >= today - timedelta(days=1)]
    urls = "".join(f"""
  <url>
    <loc>{abs_url(e.url)}</loc>
    <news:news>
      <news:publication>
        <news:name>{xml(PUBLICATION)}</news:name>
        <news:language>hi</news:language>
      </news:publication>
      <news:publication_date>{published(e.date).isoformat()}</news:publication_date>
      <news:title>{xml(e.title)}</news:title>
    </news:news>
  </url>""" for e in recent)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
        xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">{urls}
</urlset>
"""


def editions_json(eds: list[Editorial]) -> str:
    """The header's "पुरानी संपादकीयें" dropdown list (filled by /sec-nav.js), newest first."""
    return json.dumps([{"url": e.url, "label": hi_date(e.date)} for e in eds],
                      ensure_ascii=False, indent=0) + "\n"


# -------------------------------------------------------------------- Build --

def _write(path: Path, text: str, changed: list[Path]) -> None:
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    changed.append(path)


def build(out: Path | None = None, today: date | None = None) -> list[Path]:
    """Render every /editor page + feed. Returns the files that changed."""
    out = out or paths.OUT_DIR
    today = today or datetime.now(IST).date()
    eds = load_editorials()
    changed: list[Path] = []
    for e in eds:
        _write(out / e.slug / "index.html", editorial_page(e, eds), changed)
    _write(out / "index.html", home_page(eds), changed)
    _write(out / "archive" / "index.html", archive_page(eds), changed)
    for p in load_pages():
        _write(out / p.name / "index.html", static_page(p, eds), changed)
    _write(out / "rss.xml", rss_feed(eds), changed)
    _write(out / "feed.xml", atom_feed(eds), changed)
    _write(out / "news-sitemap.xml", news_sitemap(eds, today), changed)
    _write(out / "editions.json", editions_json(eds), changed)
    return changed
