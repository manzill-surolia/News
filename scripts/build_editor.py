#!/usr/bin/env python3
"""Build news.manzill.com/editor — the daily Jaipur editorial.

    python scripts/build_editor.py                 # write today's editorial (AI), then render all pages
    python scripts/build_editor.py --render-only   # re-render editor/ from the Markdown sources only
    python scripts/build_editor.py --date 2026-12-05 --force
    python scripts/build_editor.py --dry-run       # print today's generated post; write nothing

AI keys (env): GEMINI_API_KEY, GEMINI_API_KEY_2, GROQ_API_KEY (tried in that order);
optional GEMINI_MODEL / GROQ_MODEL. Generation needs scripts/editor/requirements.txt;
--render-only needs nothing outside the standard library.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from editor import paths, render  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--render-only", action="store_true", help="skip the AI step; only re-render editor/")
    ap.add_argument("--date", help="YYYY-MM-DD (IST) to generate; default today")
    ap.add_argument("--force", action="store_true", help="overwrite an existing post for that date")
    ap.add_argument("--dry-run", action="store_true", help="print the generated post; write nothing")
    args = ap.parse_args(argv)

    if not args.render_only:
        from editor import generate_editorial  # needs openai/feedparser/dateutil
        gen_args = []
        if args.date:
            gen_args += ["--date", args.date]
        if args.force:
            gen_args.append("--force")
        if args.dry_run:
            gen_args.append("--dry-run")
        rc = generate_editorial.main(gen_args)
        if rc != 0 or args.dry_run:
            return rc

    changed = render.build()
    root = paths.REPO_ROOT
    for p in changed:
        print(f"[write] {p.relative_to(root)}", file=sys.stderr)
    print(f"[done] {len(changed)} file(s) changed under editor/", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
