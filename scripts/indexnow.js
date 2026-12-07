#!/usr/bin/env node
// IndexNow — tell Bing (and Yandex, Seznam, Naver: they share submissions) the
// moment a page is published, instead of waiting for their next crawl. Google
// does not take IndexNow; it learns from the sitemaps (+ Search Console).
//
// Warn-only by design: a failed submission is logged and the script exits 0, so
// it can never fail a publishing workflow. The key is public by protocol — it is
// served at https://news.manzill.com/<KEY>.txt so the engines can verify us.
//
// Usage (paths are site paths; each must be a published page in this checkout):
//   node scripts/indexnow.js / /archive/            submit these pages
//   node scripts/indexnow.js --added-in HEAD /editor/   + pages the HEAD commit added
//   node scripts/indexnow.js --require-new --added-in HEAD /breaking/archive/
//        (submit nothing at all unless HEAD added a page)
//   node scripts/indexnow.js --dry-run /           print the request, send nothing
'use strict';

const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const ROOT = path.resolve(__dirname, '..');
const SITE = 'https://news.manzill.com';
const HOST = 'news.manzill.com';
const KEY = '20d26c6a62ff694f3f8c1104756928f2';
const ENDPOINT = 'https://api.indexnow.org/indexnow';
const MAX_URLS = 10000; // the protocol's per-request limit

// A site path ("/breaking/", "breaking/index.html") → its canonical URL, or null
// when no published, indexable page lives there.
function pageUrl(p) {
  let rel = p.replace(/^https:\/\/news\.manzill\.com/, '').replace(/^\/+/, '');
  rel = rel.replace(/(^|\/)index\.html$/, '$1');
  if (rel && !rel.endsWith('/')) rel += '/';
  const file = path.join(ROOT, rel, 'index.html');
  if (!fs.existsSync(file)) return null;
  const head = fs.readFileSync(file, 'utf8').slice(0, 20000);
  if (/<meta[^>]+name=["']robots["'][^>]+noindex/i.test(head)) return null;
  return `${SITE}/${rel}`;
}

function addedIn(rev) {
  try {
    const out = execFileSync('git', ['diff', '--name-only', '--diff-filter=A',
      `${rev}~1`, rev], { cwd: ROOT, encoding: 'utf8' });
    return out.split('\n').filter(f => /(^|\/)index\.html$/.test(f)
      && !/^(backup|scripts)\//.test(f));
  } catch (err) {
    console.log(`::warning::IndexNow: could not list pages added in ${rev}: ${err.message}`);
    return [];
  }
}

async function main(argv) {
  const paths = [];
  let added = [];
  let dryRun = false;
  let requireNew = false;
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--dry-run') dryRun = true;
    else if (a === '--require-new') requireNew = true;
    else if (a === '--added-in') added = added.concat(addedIn(argv[++i]));
    else paths.push(a);
  }
  if (requireNew && !added.length) {
    console.log('IndexNow: no new page in this commit — nothing submitted.');
    return;
  }
  const urls = [];
  for (const p of added.concat(paths)) {
    const url = pageUrl(p);
    if (!url) console.log(`IndexNow: skipped ${p} (no indexable page there)`);
    else if (!urls.includes(url)) urls.push(url);
  }
  if (!urls.length) {
    console.log('IndexNow: nothing to submit.');
    return;
  }
  if (!fs.existsSync(path.join(ROOT, `${KEY}.txt`))) {
    console.log(`::warning::IndexNow: key file ${KEY}.txt is missing from the site root.`);
    return;
  }
  const body = {
    host: HOST,
    key: KEY,
    keyLocation: `${SITE}/${KEY}.txt`,
    urlList: urls.slice(0, MAX_URLS),
  };
  console.log(`IndexNow: ${body.urlList.length} URL(s)\n  ${body.urlList.join('\n  ')}`);
  if (dryRun) {
    console.log(JSON.stringify(body, null, 2));
    return;
  }
  try {
    const res = await fetch(ENDPOINT, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json; charset=utf-8' },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(20000),
    });
    // 200 = accepted; 202 = accepted, key still being verified (first use).
    if (res.status === 200 || res.status === 202) {
      console.log(`IndexNow: accepted (HTTP ${res.status}).`);
    } else {
      const text = (await res.text()).slice(0, 300);
      console.log(`::warning::IndexNow: HTTP ${res.status} ${text}`);
    }
  } catch (err) {
    console.log(`::warning::IndexNow: request failed: ${err.message}`);
  }
}

if (require.main === module) {
  main(process.argv.slice(2)).catch(err => {
    console.log(`::warning::IndexNow: ${err.message}`);
  });
}

module.exports = { pageUrl, KEY };
