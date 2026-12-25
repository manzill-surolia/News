#!/usr/bin/env python3
"""One-off (25 Dec 2026): /breaking story pages move from breaking/<12-hex id>/ to
breaking/YYYYMMDD/, one page per day.

From 7 to 25 Dec 2026 every story that led /breaking had its own page, up to five a
day. The owner asked for one breaking story a day at a date URL. For each IST day
this keeps one page:
  * the running lead's, if its page began that day;
  * else the story a noon snapshot carries (its canonical names that page, so
    keeping another would leave two stories for the day);
  * else one picked at random (fixed seed, so a re-run picks the same).
The rest are removed (git history has them). Every old URL, breaking/story/<id>/
included, becomes a noindex stub that sends readers to its day's page: GitHub Pages
has no server redirects. Links in the published pages and the ids in state.json
follow. Safe to re-run: with no code page left it changes nothing.

Without --write it only prints what it would keep. Afterwards run
build_breaking_archive.py --refresh-pages, then --index-only, then gen-daily.js's
rebuildSitePages.
"""

from __future__ import annotations

import argparse
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from breaking import config, store  # noqa: E402
from breaking.util import parse_iso  # noqa: E402

CODE_RE = re.compile(r"^[0-9a-f]{12}$")
PUBLISHED_RE = re.compile(rb'<meta property="article:published_time" content="([^"]*)">')
CANONICAL_RE = re.compile(rb'<link rel="canonical" href="[^"]*/breaking/([0-9a-f]{12})/">')
LINK_RE = re.compile(rb"(/breaking/(?:og\.png\?v=)?)([0-9a-f]{12})(?![0-9a-f])")

STUB = """<!DOCTYPE html>
<html lang="hi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>यह पन्ना नए पते पर है — जयपुर ब्रेकिंग न्यूज़</title>
<meta name="robots" content="noindex, follow">
<link rel="canonical" href="{site}/breaking/{day}/">
<meta http-equiv="refresh" content="0; url=/breaking/{day}/">
</head>
<body>
<!-- /breaking has one story a day at /breaking/YYYYMMDD/ since 25 Dec 2026. Kept so
     shared and indexed links to the old address still land on that day's page. -->
<p>इस दिन की ब्रेकिंग खबर अब यहाँ है: <a href="/breaking/{day}/">news.manzill.com/breaking/{day}/</a></p>
</body>
</html>
"""


def plan(root: Path, lead: dict) -> tuple[dict[str, str], dict[str, str]]:
    """({code: day} for every code page, {code: day} for the kept ones)."""
    days: dict[str, list[str]] = defaultdict(list)
    for path in sorted(root.glob("*/index.html")):
        if not CODE_RE.match(path.parent.name):
            continue
        published = PUBLISHED_RE.search(path.read_bytes())
        if published:                                  # a stub has none
            began = parse_iso(published.group(1).decode())
            days[store.story_id_for(began)].append(path.parent.name)

    noon = {m.group(1).decode() for p in root.glob("*/*/*/index.html")
            if (m := CANONICAL_RE.search(p.read_bytes()))}
    day_of: dict[str, str] = {}
    kept: dict[str, str] = {}
    for day, ids in sorted(days.items()):
        at_noon = [i for i in ids if i in noon]
        if lead.get("story_id") in ids:
            keep, why = lead["story_id"], "running lead"
        elif at_noon:
            keep, why = at_noon[0], "noon story"
        else:
            keep, why = random.Random(day).choice(ids), "random"
        # A noon snapshot must never end up naming another story as its original.
        if set(at_noon) - {keep} or (root / day).exists():
            raise SystemExit(f"{day}: a second noon story, or the date page exists")
        kept[keep] = day
        day_of.update(dict.fromkeys(ids, day))
        print(f"  {day}: keep {keep} ({why}), remove {len(ids) - 1}")
    return day_of, kept


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="apply the plan")
    args = parser.parse_args(argv[1:])

    root = config.BREAKING_DIR
    state = store.load()
    lead = state.get("lead") or {}
    day_of, kept = plan(root, lead)
    print(f"{len(day_of)} code page(s): {len(kept)} kept, {len(day_of) - len(kept)} removed")
    if not day_of or not args.write:
        return 0

    for code, day in day_of.items():
        source = root / code / "index.html"
        if code in kept:
            (root / day).mkdir()
            (root / day / "index.html").write_bytes(source.read_bytes())
        stub = STUB.format(site=config.SITE, day=day)
        source.write_text(stub, encoding="utf-8")
        first_url = root / "story" / code / "index.html"
        if first_url.exists():
            first_url.write_text(stub, encoding="utf-8")

    def relink(match: re.Match) -> bytes:
        day = day_of.get(match.group(2).decode())
        return match.group(1) + day.encode() if day else match.group(0)

    changed = 0
    for path in [*root.rglob("*.html"), *root.glob("*.xml")]:
        raw = path.read_bytes()                        # one old page has a stray byte
        new = LINK_RE.sub(relink, raw)
        if new != raw:
            path.write_bytes(new)
            changed += 1

    # A removed story has no page of its own any more.
    for entry in [lead, *(state.get("story_log") or [])]:
        if CODE_RE.match(str(entry.get("story_id") or "")):
            entry["story_id"] = kept.get(entry["story_id"], "")
    store.save(state)
    print(f"{changed} file(s) relinked")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
