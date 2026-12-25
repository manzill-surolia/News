#!/usr/bin/env python3
"""Rebuild everything that lists /breaking's day pages (breaking/YYYYMMDD/): the
archive index and its dropdown, the RSS feed, the Google News sitemap, and the
संबंधित खबरें and footer of every page.

The daily run (build_breaking.py) does this itself after it publishes. This is the
12:00 IST re-check (.github/workflows/breaking-archive.yml) and the command to run
after changing a listing or the footer. It writes no story and changes nothing when
everything is up to date. (Until 25 Dec 2026 it also froze a noon copy of the live
page at breaking/YYYY/MM/DD/.)

    python scripts/build_breaking_archive.py                  # everything
    python scripts/build_breaking_archive.py --index-only     # archive index and feeds
    python scripts/build_breaking_archive.py --refresh-pages  # related + footer on every page
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from breaking import pipeline  # noqa: E402


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="",
                        help="work in this directory instead of the repo root")
    only = parser.add_mutually_exclusive_group()
    only.add_argument("--index-only", action="store_true",
                      help="rebuild the archive index and feeds")
    only.add_argument("--refresh-pages", action="store_true",
                      help="update संबंधित खबरें and the footer on every day page "
                           "and the live page")
    args = parser.parse_args(argv[1:])

    runner = pipeline.Runner(out_root=args.out or None)
    wrote: list[str] = []
    if not args.refresh_pages:
        runner.emit_feeds(wrote)
        runner.build_archive_index(wrote)
    if not args.index_only:
        listings = len(wrote)
        runner.refresh_dated_pages(wrote)
        runner.refresh_live_sitemap(wrote)
        print(f"  {len(wrote) - listings} page(s) updated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
