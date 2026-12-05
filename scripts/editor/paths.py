"""Filesystem layout for /editor (news.manzill.com/editor).

Kept free of third-party imports so it stays trivially importable by tests
(unlike generate_editorial.py, which pulls in openai/feedparser/dateutil).

- Markdown sources: scripts/editor/_editorials/YYYY/MM/YYYY-MM-DD.md. The
  leading underscore matters: GitHub Pages runs Jekyll over this repo, and
  Jekyll skips "_" folders, so the sources are never published as pages.
- Published HTML: editor/ at the repo root (editor/YYYYMMDD/index.html etc.).
"""
from __future__ import annotations

from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent
REPO_ROOT = PKG_DIR.parent.parent
EDITORIALS_DIR = PKG_DIR / "_editorials"
PAGES_DIR = PKG_DIR / "pages"
OUT_DIR = REPO_ROOT / "editor"


def output_path(date_str: str) -> Path:
    """Markdown source path for a YYYY-MM-DD editorial, grouped by YYYY/MM/."""
    return EDITORIALS_DIR / date_str[:4] / date_str[5:7] / f"{date_str}.md"


def slug(date_str: str) -> str:
    """URL slug of an editorial: 2026-12-05 -> 20261205 (/editor/20261205/)."""
    return date_str.replace("-", "")


def page_path(date_str: str) -> Path:
    """Published HTML for a YYYY-MM-DD editorial: editor/YYYYMMDD/index.html."""
    return OUT_DIR / slug(date_str) / "index.html"
