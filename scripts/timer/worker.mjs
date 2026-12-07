// Cloudflare Worker "news-timer": starts this repository's GitHub Actions jobs on
// time (decisions in plan.mjs; why and how in CLAUDE.md, "On-time timer").
// Cron trigger: */10 * * * *. Secret GH_TOKEN: a fine-grained GitHub token for
// manzill-surolia/News with Actions read and write. No fetch handler and no
// workers.dev route: it only runs on its schedule.
// Deploy: bash scripts/timer/deploy.sh
import { tick } from './plan.mjs';

const API = 'https://api.github.com';

export default {
  async scheduled(controller, env, ctx) {
    if (!env.GH_TOKEN) {
      console.log('news-timer: secret GH_TOKEN is not set, so nothing was started.');
      return;
    }
    const gh = async (path, opts = {}) => {
      const res = await fetch(API + path, {
        method: opts.method || 'GET',
        headers: {
          Accept: 'application/vnd.github+json',
          Authorization: `Bearer ${env.GH_TOKEN}`,
          'User-Agent': 'news-timer',
          'X-GitHub-Api-Version': '2022-11-28',
          ...(opts.body ? { 'Content-Type': 'application/json' } : {}),
        },
        body: opts.body ? JSON.stringify(opts.body) : undefined,
      });
      let json = {};
      if (res.status !== 204) {
        try { json = await res.json(); } catch { /* not JSON */ }
      }
      return { status: res.status, json };
    };
    const log = (msg) => console.log(`news-timer: ${msg}`);
    ctx.waitUntil(tick(new Date(controller.scheduledTime), gh, log)
      .then((started) => { if (!started.length) log('nothing due'); }));
  },
};
