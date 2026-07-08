// One-off backfill: bring already-frozen daily snapshot pages' <head> metadata up to
// the current headline-led format (title, description, OG/Twitter, and the NewsArticle
// JSON-LD headline/description).
//
// Frozen YYYY/MM/DD/ pages are never regenerated from data (there is no historical
// news.json — each day's news is baked into its HTML), so we recover each day's
// headlines from the page's own card markup and feed them through the SAME
// gen-daily.js dailyMeta()/newsArticleJsonLd() the live generator uses. That keeps old
// and new pages byte-for-byte consistent. Only the <head> is rewritten; the frozen
// news body is untouched. Idempotent: re-running rewrites nothing once pages match.
//
//   node scripts/backfill-daily-meta.js

const fs = require('fs');
const path = require('path');
const { dailyMeta, newsArticleJsonLd, editionPath, scanEditions, escapeHtml, SITE } = require('./gen-daily.js');

const ROOT = path.resolve(__dirname, '..');

// Reverse escapeHtml() to recover raw card titles (order matters: &amp; last).
function decodeHtml(s) {
  return String(s)
    .replace(/&#39;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&gt;/g, '>')
    .replace(/&lt;/g, '<')
    .replace(/&amp;/g, '&');
}

// Rebuild a news.json-shaped { sections } from a frozen page's rendered panels, in
// document order (jaipur first), so dailyMeta's "jaipur, else first non-empty" holds.
// Card titles are the <h3> in each <section class="feed" id="panel-…"> block.
function sectionsFromHtml(html) {
  const sections = [];
  const secRe = /<section class="feed" id="panel-([^"]+)"[\s\S]*?<\/section>/g;
  let sec;
  while ((sec = secRe.exec(html))) {
    const id = sec[1];
    const items = [];
    const h3Re = /<h3>([\s\S]*?)<\/h3>/g;
    let h;
    while ((h = h3Re.exec(sec[0]))) items.push({ title: decodeHtml(h[1].trim()) });
    sections.push({ id, items });
  }
  return sections;
}

// Rewrite only the <head> metadata tags; function replacements avoid $-substitution.
function patchHead(html, { title, description, jsonLd }) {
  const T = escapeHtml(title);
  const D = escapeHtml(description);
  const subs = [
    [/<title>[\s\S]*?<\/title>/, `<title>${T}</title>`],
    [/(<meta name="description" content=")[^"]*(">)/, (_, a, b) => a + D + b],
    [/(<meta property="og:title" content=")[^"]*(">)/, (_, a, b) => a + T + b],
    [/(<meta property="og:description" content=")[^"]*(">)/, (_, a, b) => a + D + b],
    [/(<meta name="twitter:title" content=")[^"]*(">)/, (_, a, b) => a + T + b],
    [/(<meta name="twitter:description" content=")[^"]*(">)/, (_, a, b) => a + D + b],
    [/<script type="application\/ld\+json">\n[\s\S]*?\n<\/script>/, `<script type="application/ld+json">\n${jsonLd}\n</script>`],
  ];
  return subs.reduce((acc, [re, rep]) => acc.replace(re, typeof rep === 'function' ? rep : () => rep), html);
}

function main() {
  const editions = scanEditions();
  let changed = 0;
  for (const e of editions) {
    const file = path.join(ROOT, editionPath(e), 'index.html');
    const html = fs.readFileSync(file, 'utf8');
    const data = { sections: sectionsFromHtml(html) };
    if (!data.sections.some((s) => (s.items || []).length)) {
      console.log(`skip   ${editionPath(e)} (no headlines found in page)`);
      continue;
    }
    const canonical = `${SITE}/${editionPath(e)}/`;
    const { title, description } = dailyMeta(e, data);
    const jsonLd = newsArticleJsonLd(e, { title, description, canonical });
    const out = patchHead(html, { title, description, jsonLd });
    if (out !== html) {
      fs.writeFileSync(file, out);
      changed++;
      console.log(`patch  ${editionPath(e)} → ${title}`);
    } else {
      console.log(`ok     ${editionPath(e)} (already current)`);
    }
  }
  console.log(`\nBackfill complete: ${changed}/${editions.length} page(s) updated.`);
}

main();
