// Generates a permanent, fully-static daily snapshot of the news feed.
//
// Reads the current news.json and writes <year>/<mm>/<dd>/index.html for "today"
// in IST (e.g. 2026/07/06/index.html, served at
// https://news.manzill.com/2026/07/06/). Then rebuilds the browsable year
// (/YYYY/) and month (/YYYY/MM/) landing pages, archive/index.html and
// sitemap.xml by scanning every dated folder in the repo. Re-running on the same
// day overwrites that day's snapshot, so the daily cron is idempotent. Set
// SNAPSHOT_ONLY_IF_MISSING to make it a no-op once today's page already exists
// (used by the reliable every-20-min fetch-news job as a self-healing net).
//
// No external dependencies — pure string templating, mirroring fetch-news.js.

const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const TZ = 'Asia/Kolkata';
const SITE = 'https://news.manzill.com';
// Dated snapshots live in nested, zero-padded folders: <year>/<mm>/<dd>/,
// e.g. 2026/07/06/index.html, served at https://news.manzill.com/2026/07/06/.
const YEAR_RE = /^\d{4}$/;
const DAY_MONTH_RE = /^\d{2}$/;
const pad2 = (n) => String(n).padStart(2, '0');
// Sections rendered as text-only cards (Google News items rarely carry images).
const TEXT_ONLY = new Set(['jaipur']);

const FALLBACK_IMG = 'data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 180"><rect width="320" height="180" fill="%23b71c1c"/><text x="50%25" y="55%25" font-size="36" text-anchor="middle" fill="white" font-family="sans-serif" font-weight="bold">ज</text></svg>';

function escapeHtml(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

// Reverse of escapeHtml — turn the entities back into raw text. Used to lift a
// frozen page's already-escaped <title>/description out of its HTML. `&amp;` last.
function decodeHtml(s) {
  return String(s)
    .replace(/&#39;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&gt;/g, '>')
    .replace(/&lt;/g, '<')
    .replace(/&amp;/g, '&');
}

// An "edition" is a snapshot day: { year, month, day } as numbers (month 1-12).
// { year:2026, month:7, day:6 } -> "2026/07/06"
function editionPath(e) {
  return `${e.year}/${pad2(e.month)}/${pad2(e.day)}`;
}

// Today's edition, in IST.
function editionForDate(date) {
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: TZ, day: 'numeric', month: 'numeric', year: 'numeric',
  }).formatToParts(date);
  const get = (t) => parseInt(parts.find((p) => p.type === t)?.value, 10);
  return { year: get('year'), month: get('month'), day: get('day') };
}

// Fixed to noon UTC so the calendar date never rolls over when formatted.
function dateForEdition(e) {
  return new Date(Date.UTC(e.year, e.month - 1, e.day, 12, 0, 0));
}

// "शनिवार, 5 जुलाई 2026" (weekday) or "5 जुलाई 2026".
function hindiDateLabel(e, opts = {}) {
  return new Intl.DateTimeFormat('hi-IN', {
    timeZone: 'UTC',
    weekday: opts.weekday ? 'long' : undefined,
    day: 'numeric', month: 'long', year: 'numeric',
  }).format(dateForEdition(e));
}

// "जुलाई 2026"
function hindiMonthLabel(year, month) {
  return new Intl.DateTimeFormat('hi-IN', {
    timeZone: 'UTC', month: 'long', year: 'numeric',
  }).format(new Date(Date.UTC(year, month - 1, 1, 12, 0, 0)));
}

// "जुलाई" (month name only, for breadcrumbs / year-page rows).
function hindiMonthName(month) {
  return new Intl.DateTimeFormat('hi-IN', {
    timeZone: 'UTC', month: 'long',
  }).format(new Date(Date.UTC(2000, month - 1, 1, 12, 0, 0)));
}

function lastmod(e) {
  return `${e.year}-${pad2(e.month)}-${pad2(e.day)}`;
}

// Group editions into a Map, preserving the input order within each bucket.
function groupBy(editions, keyFn) {
  const map = new Map();
  for (const e of editions) {
    const k = keyFn(e);
    if (!map.has(k)) map.set(k, []);
    map.get(k).push(e);
  }
  return map;
}

// Absolute publish time in IST — appropriate for a frozen archive page
// (relative "2 hours ago" would become misleading once the day passes).
function formatPub(dateStr) {
  if (!dateStr) return '';
  const d = new Date(dateStr);
  if (isNaN(d)) return '';
  return new Intl.DateTimeFormat('hi-IN', {
    timeZone: TZ, day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit',
  }).format(d);
}

// RSS 2.0 <pubDate>/<lastBuildDate> must be RFC-822. news.json item pubDates
// already are; this also normalizes generated_at's ISO-8601. toUTCString() emits
// e.g. "Thu, 09 Jul 2026 08:44:00 GMT". Returns '' for missing/invalid input.
function rfc822(dateStr) {
  if (!dateStr) return '';
  const d = new Date(dateStr);
  return isNaN(d) ? '' : d.toUTCString();
}

// An edition's publish instant as RFC-822: noon IST = 06:30 UTC (the snapshot
// time, matching news-sitemap.xml's <news:publication_date> ...T12:00:00+05:30).
function editionPubDate(e) {
  return new Date(Date.UTC(e.year, e.month - 1, e.day, 6, 30, 0)).toUTCString();
}

const BASE_CSS = `
:root {
  --brand: #b71c1c; --brand-dark: #7f0000; --accent: #f5b400;
  --bg: #fafafa; --surface: #ffffff; --text: #1a1a1a; --muted: #6b6b6b;
  --border: #e5e5e5; --shadow: 0 1px 3px rgba(0,0,0,.06), 0 4px 12px rgba(0,0,0,.04);
  --radius: 12px; --maxw: 1100px;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #0f0f10; --surface: #18181b; --text: #f1f1f1; --muted: #a1a1aa;
    --border: #2a2a2e; --shadow: 0 1px 3px rgba(0,0,0,.4), 0 4px 12px rgba(0,0,0,.3);
  }
}
* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; }
body {
  margin: 0;
  font-family: 'Noto Sans Devanagari', system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
  background: var(--bg); color: var(--text); line-height: 1.55; -webkit-font-smoothing: antialiased;
}
a { color: inherit; text-decoration: none; }
img { display: block; max-width: 100%; height: auto; }
[hidden] { display: none !important; }
header.site { background: var(--brand); color: #fff; border-bottom: 3px solid var(--accent); box-shadow: var(--shadow); }
.bar { max-width: var(--maxw); margin: 0 auto; padding: 12px 16px; display: flex; align-items: center; gap: 12px; }
.brand { display: flex; align-items: center; gap: 10px; font-weight: 800; font-size: 1.4rem; }
.brand .logo { width: 34px; height: 34px; background: #fff; color: var(--brand); border-radius: 8px; display: grid; place-items: center; font-weight: 900; font-size: 1.15rem; }
.bar .home-link { margin-left: auto; font-size: .82rem; opacity: .92; background: rgba(255,255,255,.15); border: 1px solid rgba(255,255,255,.28); color: #fff; padding: 6px 12px; border-radius: 999px; }
.bar .home-link:hover { background: rgba(255,255,255,.25); }
.bar .day-nav { margin-left: auto; display: flex; align-items: center; gap: 8px; }
.bar .nav-link { font-size: .82rem; opacity: .92; background: rgba(255,255,255,.15); border: 1px solid rgba(255,255,255,.28); color: #fff; padding: 6px 12px; border-radius: 999px; white-space: nowrap; }
.bar .nav-link:hover { background: rgba(255,255,255,.25); }
main { max-width: var(--maxw); margin: 0 auto; padding: 20px 16px 60px; }
.hero { margin: 4px 0 22px; }
.hero .eyebrow { margin: 0 0 6px; font-size: .72rem; font-weight: 800; letter-spacing: .08em; text-transform: uppercase; color: var(--brand); display: inline-block; }
.hero .eyebrow:hover { text-decoration: underline; }
.hero h1 { font-size: 1.5rem; margin: 0 0 6px; font-weight: 800; }
.hero .sub { color: var(--muted); font-size: .9rem; margin: 0; }
.tabs { display: flex; gap: 6px; overflow-x: auto; -webkit-overflow-scrolling: touch; scrollbar-width: thin; background: var(--surface); border: 1px solid var(--border); border-radius: 999px; padding: 6px; margin: 4px 0 22px; position: sticky; top: 8px; z-index: 10; box-shadow: var(--shadow); }
.tabs::-webkit-scrollbar { height: 4px; }
.tab { flex: 0 0 auto; background: transparent; border: 0; color: var(--text); text-decoration: none; padding: 8px 14px; border-radius: 999px; font-family: inherit; font-size: .92rem; font-weight: 600; cursor: pointer; white-space: nowrap; display: inline-flex; align-items: center; gap: 6px; transition: background .15s ease, color .15s ease; }
.tab:hover { background: rgba(183,28,28,.08); }
.tab[aria-selected="true"] { background: var(--brand); color: #fff; }
.tab .badge { background: rgba(0,0,0,.08); font-size: .72rem; padding: 1px 7px; border-radius: 999px; font-weight: 700; }
.tab[aria-selected="true"] .badge { background: rgba(255,255,255,.22); }
.tab--cta { color: var(--brand); font-weight: 700; }
.tab--cta:hover { background: rgba(183,28,28,.12); }
.tab-ext { font-size: .78em; opacity: .85; }
@media (prefers-color-scheme: dark) {
  .tab:hover { background: rgba(255,255,255,.06); }
  .tab .badge { background: rgba(255,255,255,.10); }
}
section.feed { margin-bottom: 36px; }
.section-head { display: flex; align-items: baseline; gap: 12px; margin: 8px 0 14px; }
.section-head h2 { font-size: 1.25rem; margin: 0; padding-left: 12px; border-left: 4px solid var(--brand); font-weight: 800; }
.section-head .count { color: var(--muted); font-size: .82rem; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 18px; }
.grid-text { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 12px; }
.card-text { background: var(--surface); border: 1px solid var(--border); border-left: 4px solid var(--brand); border-radius: 10px; padding: 14px 16px; box-shadow: var(--shadow); }
.card-text a { display: block; }
.card-text h3 { font-size: 1rem; margin: 0 0 6px; line-height: 1.45; font-weight: 700; }
.card-text .desc { font-size: .88rem; color: var(--muted); margin: 0 0 8px; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
.card-text .info, .card .info { display: flex; gap: 8px; align-items: center; font-size: .76rem; color: var(--muted); flex-wrap: wrap; }
.card-text .info .src, .card .info .src { font-weight: 700; color: var(--brand); }
.card-text .info .dot, .card .info .dot { width: 3px; height: 3px; background: currentColor; border-radius: 50%; opacity: .5; }
.card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); overflow: hidden; box-shadow: var(--shadow); display: flex; flex-direction: column; }
.card .thumb { aspect-ratio: 16/9; background: linear-gradient(135deg, #2a2a2a, #555); overflow: hidden; }
.card .thumb img { width: 100%; height: 100%; object-fit: cover; }
.card .body { padding: 14px 16px 16px; display: flex; flex-direction: column; gap: 10px; flex: 1; }
.card h3 { font-size: 1.04rem; margin: 0; line-height: 1.4; font-weight: 700; }
.card .desc { font-size: .9rem; color: var(--muted); margin: 0; display: -webkit-box; -webkit-line-clamp: 4; -webkit-box-orient: vertical; overflow: hidden; }
.card .info { margin-top: auto; }
.archive-list { list-style: none; padding: 0; margin: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 12px; }
.archive-list a { display: block; background: var(--surface); border: 1px solid var(--border); border-left: 4px solid var(--brand); border-radius: 10px; padding: 14px 16px; box-shadow: var(--shadow); font-weight: 700; }
.archive-list a:hover { transform: translateY(-1px); box-shadow: 0 6px 18px rgba(0,0,0,.10); }
.archive-empty { color: var(--muted); }
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation: none !important; transition: none !important; } }
`.trim();

// News items are intentionally NOT hyperlinked — these pages are permanent
// archive snapshots, so headlines render as plain text (immune to link rot).
function cardInfo(item) {
  const info = [];
  if (item.source) info.push(`<span class="src">${escapeHtml(item.source)}</span><span class="dot"></span>`);
  const pub = formatPub(item.pubDate);
  if (pub) info.push(`<span>${escapeHtml(pub)}</span>`);
  return info.join('');
}

function imageCard(item) {
  const img = item.image || FALLBACK_IMG;
  return `
      <article class="card">
        <div class="thumb">
          <img src="${escapeHtml(img)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer"
               onerror="this.onerror=null;this.src='${FALLBACK_IMG}'">
        </div>
        <div class="body">
          <h3>${escapeHtml(item.title)}</h3>
          ${item.description ? `<p class="desc">${escapeHtml(item.description)}</p>` : ''}
          <div class="info">${cardInfo(item)}</div>
        </div>
      </article>`;
}

function textCard(item) {
  return `
      <article class="card-text">
        <h3>${escapeHtml(item.title)}</h3>
        ${item.description ? `<p class="desc">${escapeHtml(item.description)}</p>` : ''}
        <div class="info">${cardInfo(item)}</div>
      </article>`;
}

function renderSection(sec) {
  const items = sec.items || [];
  if (!items.length) return '';
  const textMode = TEXT_ONLY.has(sec.id);
  const gridClass = textMode ? 'grid-text' : 'grid';
  const cardFn = textMode ? textCard : imageCard;
  return `
    <section class="feed" id="panel-${escapeHtml(sec.id)}" role="tabpanel" aria-labelledby="tab-${escapeHtml(sec.id)}">
      <div class="section-head">
        <h2>${escapeHtml(sec.label || sec.id)}</h2>
        <span class="count">${items.length} खबरें</span>
      </div>
      <div class="${gridClass}">
        ${items.map(cardFn).join('')}
      </div>
    </section>`;
}

function pageHead({ title, description, canonical, jsonLd }) {
  return `<!DOCTYPE html>
<html lang="hi">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#b71c1c" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0f0f10" media="(prefers-color-scheme: dark)">
<title>${escapeHtml(title)}</title>
<meta name="description" content="${escapeHtml(description)}">
<meta name="author" content="जयपुर न्यूज़ | Jaipur News">
<meta name="robots" content="index, follow, max-image-preview:large">
<meta name="referrer" content="no-referrer">
<link rel="canonical" href="${escapeHtml(canonical)}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="जयपुर न्यूज़ | Jaipur News">
<meta property="og:title" content="${escapeHtml(title)}">
<meta property="og:description" content="${escapeHtml(description)}">
<meta property="og:url" content="${escapeHtml(canonical)}">
<meta property="og:image" content="${SITE}/og-image.png">
<meta property="og:locale" content="hi_IN">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="${escapeHtml(title)}">
<meta name="twitter:description" content="${escapeHtml(description)}">
<meta name="twitter:image" content="${SITE}/og-image.png">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="icon" type="image/png" sizes="32x32" href="/favicon-32.png">
<link rel="icon" type="image/png" sizes="16x16" href="/favicon-16.png">
<link rel="shortcut icon" href="/favicon.ico">
<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png">
<link rel="alternate" type="application/rss+xml" title="जयपुर न्यूज़ — ताज़ा खबरें (RSS)" href="/feed.xml">
<link rel="alternate" type="application/rss+xml" title="जयपुर न्यूज़ — दैनिक अंक (RSS)" href="/editions.xml">
${jsonLd ? `<script type="application/ld+json">\n${jsonLd}\n</script>\n` : ''}<style>
${BASE_CSS}
</style>
</head>`;
}

// NewsArticle structured data for a daily snapshot page — a freshness/eligibility
// signal for Google News. publication time is fixed to noon IST (the snapshot time).
function newsArticleJsonLd(e, { title, description, canonical }) {
  const published = `${e.year}-${pad2(e.month)}-${pad2(e.day)}T12:00:00+05:30`;
  return JSON.stringify({
    '@context': 'https://schema.org',
    '@type': 'NewsArticle',
    headline: title,
    description,
    inLanguage: 'hi-IN',
    datePublished: published,
    dateModified: published,
    url: canonical,
    mainEntityOfPage: { '@type': 'WebPage', '@id': canonical },
    image: `${SITE}/og-image.png`,
    isAccessibleForFree: true,
    publisher: {
      '@type': 'NewsMediaOrganization',
      name: 'जयपुर न्यूज़ | Jaipur News',
      url: `${SITE}/`,
      logo: { '@type': 'ImageObject', url: `${SITE}/icon-512.png`, width: 512, height: 512 },
    },
  }, null, 2);
}

// Category tab bar mirroring the homepage (index.html). Starts `hidden` and is
// revealed by TAB_SCRIPT, so without JS the tabs vanish and every section stays
// visible stacked (graceful degradation).
function tabBar(secs) {
  if (!secs.length) return '';
  const tabs = secs.map((s) => `<button class="tab" role="tab" type="button" id="tab-${escapeHtml(s.id)}" data-tab="${escapeHtml(s.id)}" aria-controls="panel-${escapeHtml(s.id)}" aria-selected="false"><span>${escapeHtml(s.label || s.id)}</span><span class="badge">${(s.items || []).length}</span></button>`).join('\n      ');
  const cta = `<a class="tab tab--cta" href="https://property.manzill.com/?utm_source=news.manzill.com&utm_medium=referral&utm_campaign=property_tab" referrerpolicy="strict-origin-when-cross-origin" aria-label="प्रॉपर्टीस — property.manzill.com"><span>प्रॉपर्टीस</span><span class="tab-ext" aria-hidden="true">↗</span></a>`;
  return `<nav class="tabs" id="tabs" role="tablist" aria-label="समाचार श्रेणियाँ" hidden>
      ${tabs}
      ${cta}
    </nav>`;
}

// Progressive enhancement: data is already inlined, so this only toggles which
// panel is visible. Defaults to jaipur and honors the URL hash, like index.html.
const TAB_SCRIPT = `<script>
(function(){
  var DEFAULT='jaipur';
  var tabs=document.getElementById('tabs');
  if(!tabs)return;
  var btns=[].slice.call(tabs.querySelectorAll('.tab[data-tab]'));
  if(!btns.length)return;
  var panels=[].slice.call(document.querySelectorAll('section.feed[id^="panel-"]'));
  var ids=btns.map(function(b){return b.getAttribute('data-tab');});
  function setActive(id){
    if(ids.indexOf(id)<0)id=ids[0];
    btns.forEach(function(b){b.setAttribute('aria-selected',b.getAttribute('data-tab')===id);});
    panels.forEach(function(p){p.hidden=(p.id!=='panel-'+id);});
    try{history.replaceState(null,'','#'+id);}catch(e){}
  }
  function fromHash(){var h=(location.hash||'').replace(/^#/,'').trim();if(ids.indexOf(h)>=0)return h;return ids.indexOf(DEFAULT)>=0?DEFAULT:ids[0];}
  btns.forEach(function(b){b.addEventListener('click',function(){setActive(b.getAttribute('data-tab'));window.scrollTo({top:0,behavior:'smooth'});});});
  window.addEventListener('hashchange',function(){setActive(fromHash());});
  tabs.hidden=false;
  setActive(fromHash());
})();
</script>`;

// Header edition nav for a daily page: "← पिछला अंक" (older edition, if any) and
// "अगला अंक →" (newer edition, or home on the latest page). Wrapped in stable
// comment markers so patchDayNav() can refresh it on a frozen page without
// touching that day's news content. Visible text is generic; the aria-label
// carries the real date (or a home hint on the latest page).
function dayNavBlock(e, prevE, nextE) {
  const prev = prevE
    ? `<a class="nav-link nav-prev" href="/${editionPath(prevE)}/" rel="prev" aria-label="पिछला अंक — ${escapeHtml(hindiDateLabel(prevE))}">← पिछला अंक</a>`
    : '';
  const nextHref = nextE ? `/${editionPath(nextE)}/` : '/';
  const nextAria = nextE ? `अगला अंक — ${hindiDateLabel(nextE)}` : 'होम — नवीनतम खबरें';
  const next = `<a class="nav-link nav-next" href="${nextHref}"${nextE ? ' rel="next"' : ''} aria-label="${escapeHtml(nextAria)}">अगला अंक →</a>`;
  return `<!-- day-nav:start --><nav class="day-nav" aria-label="अंक नेविगेशन">${prev}${next}</nav><!-- day-nav:end -->`;
}

// Refresh the marker-delimited nav strip of an already-written daily page in
// place. Only the nav is rewritten (derived from the editions list) — the day's
// news content stays frozen. No-op if the markers are absent (legacy page) or the
// nav is unchanged, so re-runs produce no git churn.
function patchDayNav(e, prevE, nextE) {
  const f = path.join(ROOT, String(e.year), pad2(e.month), pad2(e.day), 'index.html');
  const re = /<!-- day-nav:start -->[\s\S]*?<!-- day-nav:end -->/;
  const html = fs.readFileSync(f, 'utf8');
  if (!re.test(html)) return;
  const updated = html.replace(re, dayNavBlock(e, prevE, nextE));
  if (updated !== html) fs.writeFileSync(f, updated);
}

// Clip to a word boundary within max chars (+ ellipsis) so a headline fits a
// <title>/description without a mid-word cut.
function clip(s, max) {
  s = String(s || '').trim();
  if (s.length <= max) return s;
  const cut = s.slice(0, max);
  const sp = cut.lastIndexOf(' ');
  return (sp > max * 0.6 ? cut.slice(0, sp) : cut).trim() + '…';
}

// Word-boundary clip for a <title> lead: no ellipsis, and any trailing dangling
// punctuation (comma/dash/semicolon/danda) trimmed so it ends on a clean word.
function clipTitle(s, max) {
  s = String(s || '').trim();
  if (s.length > max) {
    const cut = s.slice(0, max);
    const sp = cut.lastIndexOf(' ');
    s = (sp > max * 0.6 ? cut.slice(0, sp) : cut).trim();
  }
  return s.replace(/[\s,;:।\-–—]+$/u, '');
}

// Title + meta description for a daily snapshot: lead with the day's top Jaipur
// headline (fall back to the first non-empty section, then to date-only boilerplate
// on an empty feed). Headline first for click-through; the brand keyword stays in the
// tag for SEO. Shared by buildDailyPage and the one-off head backfill so frozen and
// freshly-generated pages produce identical metadata.
function dailyMeta(e, data) {
  const shortLabel = hindiDateLabel(e);
  const jaipur = (data.sections || []).find((s) => s.id === 'jaipur' && (s.items || []).length)
    || (data.sections || []).find((s) => (s.items || []).length);
  const stripPrefix = (t) => String(t || '').replace(/^\s*(?:video|वीडियो)\s*[:：]\s*/i, '').trim();
  const leads = (jaipur?.items || []).map((it) => stripPrefix(it.title)).filter(Boolean);
  const title = leads[0]
    ? `${clipTitle(leads[0], 60)} | जयपुर न्यूज़ हिंदी में, ${shortLabel}`
    : `जयपुर न्यूज़ हिंदी में, ${shortLabel}`;
  const description = leads.length
    ? clip(`${shortLabel} की मुख्य खबरें: ${leads[0]}`, 165)
    : `${shortLabel} की जयपुर, राजस्थान, भारत और दुनिया की मुख्य खबरें — जयपुर न्यूज़ का दैनिक (दोपहर 12 बजे) समाचार स्नैपशॉट।`;
  return { title, description };
}

function buildDailyPage(e, data) {
  const label = hindiDateLabel(e, { weekday: true });
  const canonical = `${SITE}/${editionPath(e)}/`;
  const monthUrl = `/${e.year}/${pad2(e.month)}/`;
  const yearUrl = `/${e.year}/`;
  const { title, description } = dailyMeta(e, data);
  const jsonLd = newsArticleJsonLd(e, { title, description, canonical });
  const secs = (data.sections || []).filter((s) => (s.items || []).length);
  const sections = secs.map(renderSection).join('');
  const body = `
<body>
<header class="site">
  <div class="bar">
    <a class="brand" href="/" aria-label="जयपुर न्यूज़ — होम">
      <span class="logo">ज</span>
      <span>जयपुर न्यूज़</span>
    </a>
    ${dayNavBlock(e, null, null)}
  </div>
</header>
<main>
  <div class="hero">
    <h1>${escapeHtml(label)}</h1>
    <p class="sub">इस दिन दोपहर 12 बजे का समाचार स्नैपशॉट · <a href="${monthUrl}">${escapeHtml(hindiMonthName(e.month))}</a> · <a href="${yearUrl}">${e.year}</a> · <a href="/archive/">सभी अंक</a></p>
  </div>
  ${tabBar(secs)}
  ${sections || '<p class="archive-empty">इस दिन कोई खबर संग्रहीत नहीं है।</p>'}
</main>
${sections ? TAB_SCRIPT : ''}
</body>
</html>`;
  return pageHead({ title, description, canonical, jsonLd }) + body + '\n';
}

function buildArchivePage(editions) {
  const canonical = `${SITE}/archive/`;
  const title = 'पुराने अंक — जयपुर न्यूज़ आर्काइव';
  const description = 'जयपुर न्यूज़ के दैनिक समाचार स्नैपशॉट — हर दिन दोपहर 12 बजे की खबरों का स्थायी संग्रह।';
  const items = editions.length
    ? `<ul class="archive-list">
      ${editions.map((e) => `<li><a href="/${editionPath(e)}/">${escapeHtml(hindiDateLabel(e, { weekday: true }))}</a></li>`).join('\n      ')}
    </ul>`
    : '<p class="archive-empty">अभी कोई अंक संग्रहीत नहीं है।</p>';
  const body = `
<body>
<header class="site">
  <div class="bar">
    <a class="brand" href="/" aria-label="जयपुर न्यूज़ — होम">
      <span class="logo">ज</span>
      <span>जयपुर न्यूज़</span>
    </a>
    <a class="home-link" href="/">← होम</a>
  </div>
</header>
<main>
  <div class="hero">
    <span class="eyebrow">जयपुर न्यूज़ आर्काइव</span>
    <h1>पुराने अंक</h1>
    <p class="sub">हर दिन दोपहर 12 बजे की खबरों का स्थायी संग्रह (${editions.length})</p>
  </div>
  ${items}
</main>
</body>
</html>`;
  return pageHead({ title, description, canonical }) + body + '\n';
}

// Browsable month landing page (/YYYY/MM/): lists that month's day editions.
function buildMonthPage(year, month, editions) {
  const canonical = `${SITE}/${year}/${pad2(month)}/`;
  const monthLabel = hindiMonthLabel(year, month);
  const title = `${monthLabel} के अंक — जयपुर न्यूज़`;
  const description = `${monthLabel} के सभी दैनिक समाचार स्नैपशॉट — जयपुर, राजस्थान और भारत की मुख्य खबरों का स्थायी संग्रह।`;
  const items = editions.length
    ? `<ul class="archive-list">
      ${editions.map((e) => `<li><a href="/${editionPath(e)}/">${escapeHtml(hindiDateLabel(e, { weekday: true }))}</a></li>`).join('\n      ')}
    </ul>`
    : '<p class="archive-empty">इस महीने कोई अंक संग्रहीत नहीं है।</p>';
  const body = `
<body>
<header class="site">
  <div class="bar">
    <a class="brand" href="/" aria-label="जयपुर न्यूज़ — होम">
      <span class="logo">ज</span>
      <span>जयपुर न्यूज़</span>
    </a>
    <a class="home-link" href="/">← होम</a>
  </div>
</header>
<main>
  <div class="hero">
    <a class="eyebrow" href="/archive/">जयपुर न्यूज़ आर्काइव</a>
    <h1>${escapeHtml(monthLabel)}</h1>
    <p class="sub">इस महीने के दैनिक अंक (${editions.length}) · <a href="/${year}/">${year}</a> · <a href="/archive/">सभी अंक</a></p>
  </div>
  ${items}
</main>
</body>
</html>`;
  return pageHead({ title, description, canonical }) + body + '\n';
}

// Browsable year landing page (/YYYY/): lists the months that have editions.
function buildYearPage(year, editions) {
  const canonical = `${SITE}/${year}/`;
  const title = `${year} के अंक — जयपुर न्यूज़`;
  const description = `${year} के जयपुर न्यूज़ दैनिक समाचार स्नैपशॉट — महीनेवार संग्रह।`;
  const byMonth = groupBy(editions, (e) => e.month);
  const months = [...byMonth.keys()].sort((a, b) => b - a);
  const items = months.length
    ? `<ul class="archive-list">
      ${months.map((m) => `<li><a href="/${year}/${pad2(m)}/">${escapeHtml(hindiMonthName(m))} <span style="color:var(--muted);font-weight:400">(${byMonth.get(m).length})</span></a></li>`).join('\n      ')}
    </ul>`
    : '<p class="archive-empty">इस वर्ष कोई अंक संग्रहीत नहीं है।</p>';
  const body = `
<body>
<header class="site">
  <div class="bar">
    <a class="brand" href="/" aria-label="जयपुर न्यूज़ — होम">
      <span class="logo">ज</span>
      <span>जयपुर न्यूज़</span>
    </a>
    <a class="home-link" href="/">← होम</a>
  </div>
</header>
<main>
  <div class="hero">
    <a class="eyebrow" href="/archive/">जयपुर न्यूज़ आर्काइव</a>
    <h1>${year}</h1>
    <p class="sub">${year} के अंक, महीनेवार · <a href="/archive/">सभी अंक</a></p>
  </div>
  ${items}
</main>
</body>
</html>`;
  return pageHead({ title, description, canonical }) + body + '\n';
}

function buildSitemap(editions) {
  const urls = [`  <url>
    <loc>${SITE}/</loc>
    <changefreq>hourly</changefreq>
    <priority>1.0</priority>
  </url>`,
  `  <url>
    <loc>${SITE}/archive/</loc>
    <changefreq>daily</changefreq>
    <priority>0.6</priority>
  </url>`];
  // Year landing pages (editions is newest-first, so group[0] is the newest).
  for (const [year, yEds] of groupBy(editions, (e) => e.year)) {
    urls.push(`  <url>
    <loc>${SITE}/${year}/</loc>
    <lastmod>${lastmod(yEds[0])}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.5</priority>
  </url>`);
  }
  // Month landing pages.
  for (const [ym, mEds] of groupBy(editions, (e) => `${e.year}/${pad2(e.month)}`)) {
    urls.push(`  <url>
    <loc>${SITE}/${ym}/</loc>
    <lastmod>${lastmod(mEds[0])}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.5</priority>
  </url>`);
  }
  // Day snapshot pages (permanent, frozen).
  for (const e of editions) {
    urls.push(`  <url>
    <loc>${SITE}/${editionPath(e)}/</loc>
    <lastmod>${lastmod(e)}</lastmod>
    <changefreq>never</changefreq>
    <priority>0.5</priority>
  </url>`);
  }
  return `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${urls.join('\n')}
</urlset>
`;
}

// Google News sitemap: only editions from the last 2 days (today + yesterday),
// per Google News' 48-hour freshness window. Uses the news: namespace with a
// per-URL <news:news> block (publication, publication_date, title).
function buildNewsSitemap(editions, today) {
  const PUB = 'जयपुर न्यूज़ | Jaipur News';
  const recent = editions.filter((e) => {
    const days = Math.round((dateForEdition(today) - dateForEdition(e)) / 86400000);
    return days >= 0 && days <= 1;
  });
  const urls = recent.map((e) => `  <url>
    <loc>${SITE}/${editionPath(e)}/</loc>
    <news:news>
      <news:publication>
        <news:name>${escapeHtml(PUB)}</news:name>
        <news:language>hi</news:language>
      </news:publication>
      <news:publication_date>${e.year}-${pad2(e.month)}-${pad2(e.day)}T12:00:00+05:30</news:publication_date>
      <news:title>${escapeHtml(`जयपुर न्यूज़ — ${hindiDateLabel(e)}`)}</news:title>
    </news:news>
  </url>`);
  return `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
        xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">
${urls.join('\n')}
</urlset>
`;
}

// Combined live-headlines RSS 2.0 feed (feed.xml) from the current news.json —
// one <item> per article across all sections, sorted globally newest-first so
// subscribers read live news in a reader. Items link to the source article.
// Tracks news.json's 20-min refresh, so main() (re)writes it on every run.
function buildRssFeed(data) {
  const SELF = `${SITE}/feed.xml`;
  const built = rfc822(data.generated_at);
  const items = (data.sections || [])
    .flatMap((s) => (s.items || []).map((it) => ({ ...it, sectionLabel: s.label })))
    .sort((a, b) => (Date.parse(b.pubDate) || 0) - (Date.parse(a.pubDate) || 0))
    .map((it) => {
      const pub = rfc822(it.pubDate);
      return `    <item>
      <title>${escapeHtml(it.title)}</title>
      <link>${escapeHtml(it.link)}</link>
      <guid isPermaLink="false">${escapeHtml(it.link)}</guid>${pub ? `\n      <pubDate>${pub}</pubDate>` : ''}
      <category>${escapeHtml(it.sectionLabel)}</category>
      <description>${escapeHtml(it.description)}</description>
    </item>`;
    });
  return `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>जयपुर न्यूज़ | Jaipur News</title>
    <link>${SITE}/</link>
    <atom:link href="${SELF}" rel="self" type="application/rss+xml"/>
    <description>जयपुर, राजस्थान, भारत और दुनिया की ताज़ा खबरें हिंदी में — हर 20 मिनट पर अपडेट।</description>
    <language>hi</language>
    <ttl>20</ttl>${built ? `\n    <lastBuildDate>${built}</lastBuildDate>` : ''}
${items.join('\n')}
  </channel>
</rss>
`;
}

// Daily-editions RSS 2.0 feed (editions.xml) — one <item> per frozen daily
// snapshot page (/YYYY/MM/DD/), newest-first, capped so the file stays bounded
// as the archive grows. Metadata only (no per-day news history exists).
// Lift a snapshot page's already-rendered <title> and meta description straight
// from its HTML <head>, decoding entities back to raw text. This is the only
// uniform source for the editions feed: past pages are FROZEN with no historical
// news.json to recompute from, and today's page is written to disk before this
// runs, so every edition in the feed reflects exactly what its page shows.
function editionHeadMeta(e) {
  try {
    const html = fs.readFileSync(path.join(ROOT, editionPath(e), 'index.html'), 'utf8');
    const t = html.match(/<title>([\s\S]*?)<\/title>/);
    const d = html.match(/<meta name="description" content="([^"]*)">/);
    return { title: t ? decodeHtml(t[1].trim()) : '', description: d ? decodeHtml(d[1]) : '' };
  } catch {
    return { title: '', description: '' };
  }
}

function buildEditionsFeed(editions, limit = 50) {
  const SELF = `${SITE}/editions.xml`;
  const recent = editions.slice(0, limit);
  const items = recent.map((e) => {
    const url = `${SITE}/${editionPath(e)}/`;
    // Prefer the day page's real headline-led title/description; fall back to a
    // generic per-date string only if the page can't be read/parsed.
    const meta = editionHeadMeta(e);
    const title = meta.title || `जयपुर न्यूज़ — ${hindiDateLabel(e, { weekday: true })}`;
    const desc = meta.description || `${hindiDateLabel(e)} का जयपुर न्यूज़ दैनिक अंक — जयपुर, भारत, विश्व, खेल, व्यापार और मनोरंजन की मुख्य खबरें।`;
    return `    <item>
      <title>${escapeHtml(title)}</title>
      <link>${url}</link>
      <guid isPermaLink="true">${url}</guid>
      <pubDate>${editionPubDate(e)}</pubDate>
      <description>${escapeHtml(desc)}</description>
    </item>`;
  });
  return `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>जयपुर न्यूज़ — दैनिक अंक | Jaipur News Daily Editions</title>
    <link>${SITE}/archive/</link>
    <atom:link href="${SELF}" rel="self" type="application/rss+xml"/>
    <description>जयपुर न्यूज़ का रोज़ाना दोपहर 12 बजे प्रकाशित दैनिक अंक — स्थायी संग्रह।</description>
    <language>hi</language>${recent.length ? `\n    <lastBuildDate>${editionPubDate(recent[0])}</lastBuildDate>` : ''}
${items.join('\n')}
  </channel>
</rss>
`;
}

// All dated snapshot editions in the repo (<year>/<mm>/<dd>/index.html), newest first.
function scanEditions() {
  const dirs = (dir) => fs.readdirSync(dir, { withFileTypes: true }).filter((d) => d.isDirectory());
  const editions = [];
  for (const yd of dirs(ROOT)) {
    if (!YEAR_RE.test(yd.name)) continue;
    const yearDir = path.join(ROOT, yd.name);
    for (const md of dirs(yearDir)) {
      if (!DAY_MONTH_RE.test(md.name)) continue;
      const monthDir = path.join(yearDir, md.name);
      for (const dd of dirs(monthDir)) {
        if (!DAY_MONTH_RE.test(dd.name)) continue;
        if (!fs.existsSync(path.join(monthDir, dd.name, 'index.html'))) continue;
        const year = parseInt(yd.name, 10);
        const month = parseInt(md.name, 10);
        const day = parseInt(dd.name, 10);
        if (month < 1 || month > 12 || day < 1 || day > 31) continue;
        editions.push({ year, month, day });
      }
    }
  }
  return editions.sort((a, b) => dateForEdition(b) - dateForEdition(a));
}

function main() {
  const data = JSON.parse(fs.readFileSync(path.join(ROOT, 'news.json'), 'utf8'));
  const today = editionForDate(new Date());
  const dayDir = path.join(ROOT, String(today.year), pad2(today.month), pad2(today.day));
  const dayIndex = path.join(dayDir, 'index.html');

  // The combined headlines feed mirrors news.json's 20-min refresh, so write it
  // on EVERY run — before the self-heal early-return below, which otherwise skips
  // the rest once today's page exists.
  fs.writeFileSync(path.join(ROOT, 'feed.xml'), buildRssFeed(data));

  // Self-heal mode (SNAPSHOT_ONLY_IF_MISSING): the every-20-min fetch-news job
  // calls this only to guarantee today's page exists. Once it does, bail out so
  // the noon cron stays the authoritative snapshot and repeat runs are no-ops.
  if (process.env.SNAPSHOT_ONLY_IF_MISSING && fs.existsSync(dayIndex)) {
    console.log(`Snapshot ${editionPath(today)}/index.html already exists — skipping.`);
    return;
  }

  fs.mkdirSync(dayDir, { recursive: true });
  fs.writeFileSync(dayIndex, buildDailyPage(today, data));
  console.log(`Wrote ${editionPath(today)}/index.html`);

  const editions = scanEditions();

  // Rebuild browsable year (/YYYY/) and month (/YYYY/MM/) landing pages.
  const byYear = groupBy(editions, (e) => e.year);
  for (const [year, yearEditions] of byYear) {
    const yearDir = path.join(ROOT, String(year));
    fs.mkdirSync(yearDir, { recursive: true });
    fs.writeFileSync(path.join(yearDir, 'index.html'), buildYearPage(year, yearEditions));
    for (const [month, monthEditions] of groupBy(yearEditions, (e) => e.month)) {
      const monthDir = path.join(yearDir, pad2(month));
      fs.mkdirSync(monthDir, { recursive: true });
      fs.writeFileSync(path.join(monthDir, 'index.html'), buildMonthPage(year, month, monthEditions));
    }
  }

  fs.mkdirSync(path.join(ROOT, 'archive'), { recursive: true });
  fs.writeFileSync(path.join(ROOT, 'archive', 'index.html'), buildArchivePage(editions));
  fs.writeFileSync(path.join(ROOT, 'sitemap.xml'), buildSitemap(editions));
  fs.writeFileSync(path.join(ROOT, 'news-sitemap.xml'), buildNewsSitemap(editions, today));
  fs.writeFileSync(path.join(ROOT, 'editions.xml'), buildEditionsFeed(editions));

  // Refresh each daily page's prev/next edition nav from the (newest-first)
  // editions list: older neighbor is i+1, newer neighbor is i-1. This fills
  // today's "पिछला अंक" link and repoints the previously-latest page's "अगला अंक"
  // from home to the now-existing next edition. Only the nav strip changes; the
  // news content of past days stays frozen.
  for (let i = 0; i < editions.length; i++) {
    patchDayNav(editions[i], editions[i + 1], editions[i - 1]);
  }

  console.log(`Rebuilt ${byYear.size} year page(s) + month pages, archive/index.html, sitemap.xml, news-sitemap.xml, feed.xml and editions.xml (${editions.length} editions)`);
}

if (require.main === module) main();

// Exported so the one-off head backfill (scripts/backfill-daily-meta.js) can reuse
// the exact daily metadata logic instead of duplicating it.
module.exports = { dailyMeta, newsArticleJsonLd, editionPath, scanEditions, escapeHtml, decodeHtml, SITE };
