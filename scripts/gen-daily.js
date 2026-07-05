// Generates a permanent, fully-static daily snapshot of the news feed.
//
// Reads the current news.json and writes <slug>/index.html for "today" in IST
// (e.g. 5-july-2026/index.html, served at https://news.manzill.com/5-july-2026/).
// Then rebuilds archive/index.html and sitemap.xml by scanning every dated
// folder that already exists in the repo. Re-running on the same day simply
// overwrites that day's snapshot, so the daily cron is idempotent.
//
// No external dependencies — pure string templating, mirroring fetch-news.js.

const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const TZ = 'Asia/Kolkata';
const SITE = 'https://news.manzill.com';
const MONTHS = [
  'january', 'february', 'march', 'april', 'may', 'june',
  'july', 'august', 'september', 'october', 'november', 'december',
];
const SLUG_RE = /^\d{1,2}-[a-z]+-\d{4}$/;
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

// "5-july-2026" for a given Date, in IST.
function slugForDate(date) {
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: TZ, day: 'numeric', month: 'long', year: 'numeric',
  }).formatToParts(date);
  const get = (t) => parts.find((p) => p.type === t)?.value || '';
  return `${get('day')}-${get('month').toLowerCase()}-${get('year')}`;
}

// "5-july-2026" -> { year, monthIdx, day } or null when it isn't a valid date.
function parseSlug(slug) {
  const m = /^(\d{1,2})-([a-z]+)-(\d{4})$/.exec(slug);
  if (!m) return null;
  const day = parseInt(m[1], 10);
  const monthIdx = MONTHS.indexOf(m[2]);
  const year = parseInt(m[3], 10);
  if (monthIdx < 0 || day < 1 || day > 31) return null;
  return { year, monthIdx, day };
}

function dateForSlug(slug) {
  const p = parseSlug(slug);
  if (!p) return null;
  // Fixed to noon UTC so the calendar date never rolls over when formatted.
  return new Date(Date.UTC(p.year, p.monthIdx, p.day, 12, 0, 0));
}

function hindiDateLabel(slug, opts = {}) {
  const d = dateForSlug(slug);
  if (!d) return slug;
  return new Intl.DateTimeFormat('hi-IN', {
    timeZone: 'UTC',
    weekday: opts.weekday ? 'long' : undefined,
    day: 'numeric', month: 'long', year: 'numeric',
  }).format(d);
}

function lastmod(slug) {
  const p = parseSlug(slug);
  if (!p) return '';
  const mm = String(p.monthIdx + 1).padStart(2, '0');
  const dd = String(p.day).padStart(2, '0');
  return `${p.year}-${mm}-${dd}`;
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
main { max-width: var(--maxw); margin: 0 auto; padding: 20px 16px 60px; }
.hero { margin: 4px 0 22px; }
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
.editorial-card { background: var(--surface); border: 1px solid var(--border); border-left: 4px solid var(--accent); border-radius: var(--radius); padding: 18px 20px; margin-bottom: 18px; box-shadow: var(--shadow); }
.editorial-card h2 { margin: 0 0 10px; font-size: 1.1rem; font-weight: 800; color: var(--brand); }
.editorial-card .byline { font-size: .85rem; color: var(--muted); }
.editorial-card .byline strong { color: var(--text); }
.archive-list { list-style: none; padding: 0; margin: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 12px; }
.archive-list a { display: block; background: var(--surface); border: 1px solid var(--border); border-left: 4px solid var(--brand); border-radius: 10px; padding: 14px 16px; box-shadow: var(--shadow); font-weight: 700; }
.archive-list a:hover { transform: translateY(-1px); box-shadow: 0 6px 18px rgba(0,0,0,.10); }
.archive-empty { color: var(--muted); }
footer { border-top: 1px solid var(--border); padding: 22px 16px; text-align: center; color: var(--muted); font-size: .85rem; background: var(--surface); }
footer a { color: var(--brand); font-weight: 600; }
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation: none !important; transition: none !important; } }
`.trim();

const EDITORIAL_HTML = `
    <aside class="editorial-card" aria-label="संपादकीय">
      <h2><a href="https://editor.manzill.com">संपादक की कलम से</a></h2>
      <div class="byline">— <strong>मंज़िल सुरोलिया</strong>, संपादक<br>प्लॉट 20, नवदुर्गा कॉलोनी, मालवीय नगर, जयपुर</div>
    </aside>`;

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
  const editorial = sec.id === 'jaipur' ? EDITORIAL_HTML : '';
  return `
    <section class="feed" id="panel-${escapeHtml(sec.id)}" role="tabpanel" aria-labelledby="tab-${escapeHtml(sec.id)}">
      <div class="section-head">
        <h2>${escapeHtml(sec.label || sec.id)}</h2>
        <span class="count">${items.length} खबरें</span>
      </div>
      ${editorial}
      <div class="${gridClass}">
        ${items.map(cardFn).join('')}
      </div>
    </section>`;
}

function pageHead({ title, description, canonical }) {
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
<style>
${BASE_CSS}
</style>
</head>`;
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

function buildDailyPage(slug, data) {
  const label = hindiDateLabel(slug, { weekday: true });
  const shortLabel = hindiDateLabel(slug);
  const canonical = `${SITE}/${slug}/`;
  const title = `जयपुर न्यूज़ — ${shortLabel} | Jaipur News`;
  const description = `${shortLabel} की जयपुर, राजस्थान, भारत और दुनिया की मुख्य खबरें — जयपुर न्यूज़ का दैनिक (दोपहर 12 बजे) समाचार स्नैपशॉट।`;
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
    <a class="home-link" href="/">← होम</a>
  </div>
</header>
<main>
  <div class="hero">
    <h1>${escapeHtml(label)}</h1>
    <p class="sub">इस दिन दोपहर 12 बजे का समाचार स्नैपशॉट · <a href="/archive/">पुराने अंक</a></p>
  </div>
  ${tabBar(secs)}
  ${sections || '<p class="archive-empty">इस दिन कोई खबर संग्रहीत नहीं है।</p>'}
</main>
<footer>
  <p>© ${new Date().getUTCFullYear()} जयपुर न्यूज़ · <a href="/">आज की ताज़ा खबरें</a> · <a href="/archive/">पुराने अंक</a></p>
</footer>
${sections ? TAB_SCRIPT : ''}
</body>
</html>`;
  return pageHead({ title, description, canonical }) + body + '\n';
}

function buildArchivePage(slugs) {
  const canonical = `${SITE}/archive/`;
  const title = 'पुराने अंक — जयपुर न्यूज़ आर्काइव | Jaipur News Archive';
  const description = 'जयपुर न्यूज़ के दैनिक समाचार स्नैपशॉट — हर दिन दोपहर 12 बजे की खबरों का स्थायी संग्रह।';
  const items = slugs.length
    ? `<ul class="archive-list">
      ${slugs.map((s) => `<li><a href="/${escapeHtml(s)}/">${escapeHtml(hindiDateLabel(s, { weekday: true }))}</a></li>`).join('\n      ')}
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
    <h1>पुराने अंक</h1>
    <p class="sub">हर दिन दोपहर 12 बजे की खबरों का स्थायी संग्रह (${slugs.length})</p>
  </div>
  ${items}
</main>
<footer>
  <p>© ${new Date().getUTCFullYear()} जयपुर न्यूज़ · <a href="/">आज की ताज़ा खबरें</a></p>
</footer>
</body>
</html>`;
  return pageHead({ title, description, canonical }) + body + '\n';
}

function buildSitemap(slugs) {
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
  for (const s of slugs) {
    urls.push(`  <url>
    <loc>${SITE}/${s}/</loc>
    <lastmod>${lastmod(s)}</lastmod>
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

// All dated snapshot folders in the repo, newest first.
function scanSlugs() {
  return fs.readdirSync(ROOT, { withFileTypes: true })
    .filter((d) => d.isDirectory() && SLUG_RE.test(d.name) && parseSlug(d.name)
      && fs.existsSync(path.join(ROOT, d.name, 'index.html')))
    .map((d) => d.name)
    .sort((a, b) => dateForSlug(b) - dateForSlug(a));
}

function main() {
  const data = JSON.parse(fs.readFileSync(path.join(ROOT, 'news.json'), 'utf8'));
  const slug = slugForDate(new Date());

  const dir = path.join(ROOT, slug);
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, 'index.html'), buildDailyPage(slug, data));
  console.log(`Wrote ${slug}/index.html`);

  const slugs = scanSlugs();
  fs.mkdirSync(path.join(ROOT, 'archive'), { recursive: true });
  fs.writeFileSync(path.join(ROOT, 'archive', 'index.html'), buildArchivePage(slugs));
  fs.writeFileSync(path.join(ROOT, 'sitemap.xml'), buildSitemap(slugs));
  console.log(`Rebuilt archive/index.html and sitemap.xml (${slugs.length} editions)`);
}

main();
