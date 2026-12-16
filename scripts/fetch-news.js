const fs = require('fs');
const { XMLParser } = require('fast-xml-parser');

const SOURCES = [
  // Jaipur/Rajasthan local. Google News RSS occasionally returns an empty feed to
  // datacenter IPs, so we list several sources; fetchSource merges + dedups whatever
  // responds and silently skips the rest. Prune any that never return items in CI.
  { id: 'jaipur',    label: 'जयपुर',     urls: [
    'https://news.google.com/rss/search?q=जयपुर&hl=hi&gl=IN&ceid=IN:hi',
    'https://news.google.com/rss/search?q=जयपुर+OR+राजस्थान&hl=hi&gl=IN&ceid=IN:hi',
    'https://navbharattimes.indiatimes.com/state/rajasthan/jaipur/rssfeedstopstories.cms',
    'https://www.amarujala.com/rss/jaipur.xml',
  ] },
  { id: 'india',     label: 'भारत',      url: 'https://feeds.bbci.co.uk/hindi/india/rss.xml' },
  { id: 'world',     label: 'विश्व',     url: 'https://feeds.bbci.co.uk/hindi/international/rss.xml' },
  { id: 'sport',     label: 'खेल',       url: 'https://feeds.bbci.co.uk/hindi/sport/rss.xml' },
  { id: 'business',  label: 'व्यापार',   url: 'https://feeds.bbci.co.uk/hindi/business/rss.xml' },
  { id: 'ent',       label: 'मनोरंजन',   url: 'https://feeds.bbci.co.uk/hindi/entertainment/rss.xml' },
];

const parser = new XMLParser({
  ignoreAttributes: false,
  attributeNamePrefix: '@_',
  textNodeName: '#text',
  cdataPropName: '__cdata',
});

function asText(v) {
  if (v == null) return '';
  if (typeof v === 'string') return v;
  if (typeof v === 'number') return String(v);
  if (v.__cdata) return String(v.__cdata);
  if (v['#text']) return String(v['#text']);
  return '';
}

function stripHtml(s) {
  return String(s || '')
    .replace(/<[^>]+>/g, ' ')
    .replace(/&nbsp;/g, ' ')
    .replace(/&amp;/g, '&')
    .replace(/&quot;/g, '"')
    .replace(/&#039;/g, "'")
    .replace(/&apos;/g, "'")
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/\s+/g, ' ')
    .trim();
}

function pickUrl(node) {
  if (!node) return '';
  if (Array.isArray(node)) return pickUrl(node[0]);
  if (typeof node === 'string') return node;
  return node['@_url'] || node['@_href'] || '';
}

function extractImage(it) {
  let url = pickUrl(it['media:thumbnail']) || pickUrl(it['media:content']) || pickUrl(it.enclosure);
  if (url) return url;
  const html = asText(it.description) + ' ' + asText(it.content) + ' ' + asText(it['content:encoded']);
  const m = html.match(/<img[^>]+src=["']([^"']+)["']/i);
  return m ? m[1] : '';
}

function cleanTitle(t) {
  return asText(t).replace(/\s+-\s+[^-]+$/, '').trim();
}

function extractSource(it, fallback) {
  if (it.source) {
    const s = asText(it.source);
    if (s) return s;
  }
  if (it.author) {
    const a = asText(it.author);
    if (a) return a.replace(/.*?<([^>]+)>.*/, '$1').replace(/\(.*?\)/, '').trim() || a;
  }
  const m = asText(it.title).match(/\s+-\s+([^-]+)$/);
  return m ? m[1].trim() : fallback;
}

function pickLink(it) {
  if (typeof it.link === 'string') return it.link;
  if (Array.isArray(it.link)) {
    const alt = it.link.find(l => !l['@_rel'] || l['@_rel'] === 'alternate');
    return (alt && (alt['@_href'] || alt['#text'])) || pickUrl(it.link[0]);
  }
  if (it.link) return it.link['@_href'] || it.link['#text'] || '';
  return '';
}

async function fetchOne(url, fallbackLabel) {
  const res = await fetch(url, {
    headers: {
      'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
      'Accept': 'application/rss+xml, application/atom+xml, application/xml;q=0.9, text/xml;q=0.8, */*;q=0.5',
    },
  });
  if (!res.ok) throw new Error('HTTP ' + res.status);
  const xml = await res.text();
  const doc = parser.parse(xml);
  const channel = doc?.rss?.channel || doc?.feed;
  if (!channel) throw new Error('no channel');
  const raw = channel.item || channel.entry || [];
  const list = Array.isArray(raw) ? raw : [raw];
  return list
    .map(it => {
      const description = stripHtml(asText(it.description) || asText(it.summary) || asText(it['content:encoded']) || asText(it.content));
      return {
        title: cleanTitle(it.title),
        link: pickLink(it),
        pubDate: asText(it.pubDate) || asText(it.published) || asText(it.updated) || '',
        description: description.slice(0, 400),
        image: extractImage(it),
        source: extractSource(it, fallbackLabel),
      };
    })
    .filter(x => x.title && x.link);
}

// Marketplace listings that Google News' "जयपुर OR राजस्थान" search returns as if
// they were news. On 7 Dec 2026 a used-tractor ad ("गंगानगर, राजस्थान में बिक्री के
// लिए पुराना फार्मट्रैक चैंपियन 35 ट्रैक्टर, 2006 मॉडल ( टीजेएन264958)") topped the
// Jaipur section and became that day's page <title> in Google; CarDekho's used cars
// ("2021 Honda City 1498 cc कार जयपुर में ₹7.19 लाख में") came the same way. Dropped by
// source (Google News' <source>) and by the listing patterns themselves.
const LISTING_SOURCE_RE = /^(?:www\.)?(?:tractor ?junction|truck ?junction|car ?dekho|bike ?dekho|car ?wale|bike ?wale|cars ?24|spinny|droom|car ?trade|olx|quikr|99 ?acres|magic ?bricks|housing\.com|no ?broker|square ?yards)(?:\.com|\.in)?$/i;
const LISTING_TITLE_RES = [
  /बिक्री के लिए (?:पुरान|सेकंड|सेकेंड|यूज़्ड|यूज्ड)/, // "for sale: used …"
  /\bfor sale\b/i,
  /\(\s*[A-Z\u0900-\u097F]{2,12}\d{5,}\s*\)/,      // listing ids "(TJN264958)", "( टीजेएन264958)"
  /कार \S+ में ₹/,                                     // "… कार जयपुर में ₹7.19 लाख में"
];

function isListing(item) {
  if (LISTING_SOURCE_RE.test(String(item.source || '').trim())) return true;
  return LISTING_TITLE_RES.some(re => re.test(item.title));
}

function normalizeTitle(t) {
  return String(t || '')
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s]/gu, '')
    .replace(/\s+/g, ' ')
    .trim();
}

const sleep = (ms) => new Promise(r => setTimeout(r, ms));

async function fetchUrls(urls, label) {
  const results = await Promise.allSettled(urls.map(u => fetchOne(u, label)));
  const merged = [];
  const seen = new Set();
  for (let i = 0; i < results.length; i++) {
    const r = results[i];
    if (r.status !== 'fulfilled') {
      console.error(`    ✗ ${urls[i]}: ${r.reason && r.reason.message || r.reason}`);
      continue;
    }
    for (const item of r.value) {
      if (isListing(item)) {
        console.log(`    – dropped a listing: ${item.title.slice(0, 80)} (${item.source})`);
        continue;
      }
      const key = normalizeTitle(item.title);
      if (!key || seen.has(key)) continue;
      seen.add(key);
      merged.push(item);
    }
  }
  merged.sort((a, b) => (Date.parse(b.pubDate) || 0) - (Date.parse(a.pubDate) || 0));
  return merged.slice(0, 20);
}

async function fetchSource(src) {
  const urls = src.urls ?? [src.url];
  let items = await fetchUrls(urls, src.label);
  // A successful fetch can still return an empty feed (e.g. Google News soft-throttling
  // a datacenter IP). Retry once before giving up; happy-path runs never retry.
  if (!items.length) {
    await sleep(1500);
    items = await fetchUrls(urls, src.label);
  }
  return items;
}

function loadPrev() {
  try {
    const prev = JSON.parse(fs.readFileSync('news.json', 'utf8'));
    const map = {};
    for (const s of prev.sections || []) map[s.id] = s.items || [];
    return map;
  } catch {
    return {};
  }
}

/** True when every section holds the same items (link + title; order ignored) as before. */
function sameNews(prev, sections) {
  const key = (items) => (items || []).map(i => `${i.link}\n${i.title}`).sort().join('\n\n');
  return sections.length === Object.keys(prev).length
    && sections.every(s => prev[s.id] && key(prev[s.id]) === key(s.items));
}

async function main() {
  const prev = loadPrev();
  const sections = [];
  for (const src of SOURCES) {
    let items;
    try {
      console.log(`Fetching ${src.id}…`);
      items = await fetchSource(src);
      console.log(`  ✓ ${items.length} items`);
    } catch (e) {
      console.error(`  ✗ ${src.id}: ${e.message}`);
      items = [];
    }
    // Don't let a transient empty fetch wipe a previously-populated section.
    if (!items.length && prev[src.id]?.length) {
      items = prev[src.id];
      console.log(`  ↻ ${src.id}: kept ${items.length} previous items (source returned 0)`);
    }
    sections.push({ id: src.id, label: src.label, items });
  }
  const totalItems = sections.reduce((n, s) => n + s.items.length, 0);
  if (totalItems === 0) {
    throw new Error('All sources returned zero items — refusing to overwrite news.json');
  }
  // Nothing new (same headlines and links in every section): leave news.json
  // alone, so the workflow has nothing to commit and Pages does not rebuild.
  if (sameNews(prev, sections)) {
    console.log(`No new news (${totalItems} items, unchanged) — news.json left as is`);
    return;
  }
  const out = { generated_at: new Date().toISOString(), sections };
  fs.writeFileSync('news.json', JSON.stringify(out, null, 2) + '\n');
  console.log(`Wrote news.json (${totalItems} items)`);
}

if (require.main === module) {
  main().catch(e => { console.error(e); process.exit(1); });
}

module.exports = { isListing, sameNews };
