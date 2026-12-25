#!/usr/bin/env python3
"""One-off (25 Dec 2026): /breaking's noon copies move from breaking/YYYY/MM/DD/ to
breaking/YYYYMMDD/, so /breaking has one address format and one page per day.

  * A day without a page at the date URL (21 Jul - 6 Dec): its page moves there,
    share image included. Only its own addresses change, not its text.
  * A day that has one (8 - 25 Dec, scripts/migrate_story_urls.py): the noon copy is
    removed (git history has it).
Every old address becomes a noindex redirect to its day's page. Links in the
published pages and the hand labels in data/topics.json follow. Safe to re-run: with
only redirects left it changes nothing.

Without --write it only prints what it would do. Afterwards run
build_breaking_archive.py, then gen-daily.js's rebuildSitePages.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from breaking import config, topics  # noqa: E402
from check_breaking_page import is_stub  # noqa: E402
from migrate_story_urls import STUB  # noqa: E402

DAY_RE = re.compile(r"^20\d\d/\d\d/\d\d$")
LINK_RE = re.compile(rb"(/breaking/)(20\d\d)/(\d\d)/(\d\d)(?!\d)")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="apply it")
    args = parser.parse_args(argv[1:])
    root = config.BREAKING_DIR

    move, remove = [], []
    for page in sorted(root.glob("*/*/*/index.html")):
        slug = page.parent.relative_to(root).as_posix()
        if not DAY_RE.match(slug) or is_stub(page):
            continue
        day = slug.replace("/", "")
        (remove if (root / day / "index.html").exists() else move).append((page, day))
    for name, pages in (("move", move), ("remove", remove)):
        if pages:
            print(f"  {name}: {len(pages)} page(s), {pages[0][1]} to {pages[-1][1]}")
    print(f"{len(move)} to move, {len(remove)} to remove")
    if not args.write:
        return 0

    for page, day in move + remove:
        card = page.with_name("og.png")
        if (page, day) in move:
            (root / day).mkdir()
            page.rename(root / day / "index.html")
            if card.exists():
                card.rename(root / day / "og.png")
        else:
            card.unlink(missing_ok=True)
        page.write_text(STUB.format(site=config.SITE, day=day), encoding="utf-8")

    # As bytes: one of the oldest pages holds a stray control byte.
    relinked = 0
    for path in sorted([*root.rglob("*.html"), *root.rglob("*.xml"),
                        *root.rglob("*.json"), topics.TOPICS_PATH]):
        old = path.read_bytes()
        new = LINK_RE.sub(rb"\1\2\3\4", old)
        if path == topics.TOPICS_PATH:
            new = re.sub(rb'"(20\d\d)/(\d\d)/(\d\d)"', rb'"\1\2\3"', new)
        if new != old:
            path.write_bytes(new)
            relinked += 1
    print(f"{relinked} file(s) relinked")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
