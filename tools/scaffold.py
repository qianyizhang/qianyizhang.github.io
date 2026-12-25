#!/usr/bin/env python3
"""Generate Simplex portfolio snippets and starter assets for a GitHub Pages project."""

from __future__ import annotations

import argparse
import html
from pathlib import Path
import shlex
import sys

ROOT = Path(__file__).resolve().parent.parent
SCAFFOLDS = ROOT / "scaffolds"
OWNER = "qianyizhang"


def render_template(name: str, values: dict[str, str]) -> str:
    text = (SCAFFOLDS / name).read_text(encoding="utf-8")
    for key, val in values.items():
        text = text.replace("{{" + key + "}}", val)
    return text


def build_scaffold(
    *,
    repo: str,
    title: str,
    category: str,
    summary: str,
    svg: str,
) -> dict[str, str]:
    values = {
        "REPO": html.escape(repo, quote=True),
        "TITLE": html.escape(title, quote=True),
        "CATEGORY": html.escape(category, quote=True),
        "SUMMARY": html.escape(summary, quote=True),
        "DESCRIPTION": html.escape(summary, quote=True),
        "SVG": html.escape(svg, quote=True),
    }
    homepage = f"https://{OWNER}.github.io/{repo}/"
    gh_cmd = (
        f"gh repo edit {OWNER}/{repo} "
        f"--description {shlex.quote(summary)} "
        f"--homepage {shlex.quote(homepage)}"
    )
    return {
        "index_card": render_template("index-card.html", values),
        "head_meta": render_template("head-meta.html", values),
        "portfolio_links": render_template("portfolio-links.html", values),
        "card_svg": (SCAFFOLDS / "card-art.svg").read_text(encoding="utf-8"),
        "gh_command": gh_cmd,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scaffold a GitHub Pages portfolio project.")
    parser.add_argument("--repo", required=True, help="GitHub repository name (e.g. my-project).")
    parser.add_argument("--title", required=True, help="Display title matching the site heading.")
    parser.add_argument("--category", required=True, help="Short category label (e.g. Graphics).")
    parser.add_argument("--summary", required=True, help="One-sentence summary (>= 20 chars).")
    parser.add_argument("--svg", default=None, help="SVG filename (defaults to <repo>.svg).")
    parser.add_argument(
        "--write-svg",
        action="store_true",
        help="Write the starter 3:2 SVG to the index root if it does not already exist.",
    )
    args = parser.parse_args(argv)
    svg_name = args.svg or f"{args.repo}.svg"
    if not svg_name.endswith(".svg"):
        svg_name += ".svg"

    out = build_scaffold(
        repo=args.repo,
        title=args.title,
        category=args.category,
        summary=args.summary,
        svg=svg_name,
    )

    if args.write_svg:
        dest = ROOT / svg_name
        if dest.exists():
            print(f"Skipping --write-svg: {dest} already exists.", file=sys.stderr)
        else:
            dest.write_text(out["card_svg"], encoding="utf-8")
            print(f"Wrote starter 3:2 SVG to {dest}")

    print("=== 1. Paste into index.html (<ul>) ===")
    print(out["index_card"])
    print("=== 2. Add inside the project's <head> ===")
    print(out["head_meta"])
    print("=== 3. Add to the project's header or footer ===")
    print(out["portfolio_links"])
    print("=== 4. Copy starter deploy workflow ===")
    print(f"cp {SCAFFOLDS / 'pages.yml'} <repo>/.github/workflows/pages.yml  # then adjust paths & build step")
    print("=== 5. Sync GitHub repository About fields ===")
    print(out["gh_command"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
