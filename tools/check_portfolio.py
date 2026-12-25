#!/usr/bin/env python3
"""Audit qianyizhang.github.io and all linked GitHub Pages portfolio sites.

Zero external Python dependencies (stdlib only). Optional `--github` uses `gh`,
and optional `--browser` uses Playwright/Chromium when available.
"""

from __future__ import annotations

import argparse
import ast
import html
from html.parser import HTMLParser
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

PORTFOLIO_URL = "https://qianyizhang.github.io/"
PORTFOLIO_HOST = "qianyizhang.github.io"
GITHUB_OWNER = "qianyizhang"
MIN_DESCRIPTION_LENGTH = 20

# Known local source / built entrypoints for sibling repositories under --repos-dir.
# Any unlisted repo automatically falls back to index.html / site/index.html / pages/index.html / dist/index.html.
DEFAULT_LOCAL_SOURCES: dict[str, dict[str, list[str]]] = {
    "bio-os": {
        "html": ["collections/what-is-life/site/index.html"],
        "extra_link_sources": ["collections/what-is-life/source/pages.mjs"],
    },
    "3d-game-shaders-for-beginners": {
        "html": ["pages/index.html"],
        "extra_link_sources": [],
    },
    "tb3": {
        "html": [
            ".artifacts/presentation-check/pages/index.html",
            "src/tb3_medical/presentation/showcase.py",
        ],
        "extra_link_sources": ["presentation/frontend/showcase.tsx"],
    },
    "Saul": {
        "html": ["site/index.html"],
        "extra_link_sources": [],
    },
    "med-assets": {
        "html": ["sites/workbench/guides/dist/index.html", "sites/workbench/guides/index.html"],
        "extra_link_sources": ["sites/workbench/guides/main.js"],
    },
    "game": {
        "html": ["dist/index.html", "index.html"],
        "extra_link_sources": [
            "src/app/GamePicker.tsx",
            "src/app/guide/GameGuide.tsx",
            "src/app/i18n.tsx",
        ],
    },
}

UPSTREAM_BOILERPLATE_MARKERS = (
    "a step-by-step guide to implementing ssao",
)


@dataclass
class Issue:
    target: str
    rule: str
    severity: str  # "error" or "warning"
    message: str
    hint: str = ""


@dataclass
class ProjectCard:
    title: str
    category: str
    summary: str
    live_url: str
    repo_url: str
    repo_name: str
    svg_src: str
    source_aria_label: str


@dataclass
class HtmlAuditData:
    title: str = ""
    lang: str = ""
    viewport: str | None = None
    description: str | None = None
    favicons: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
    raw_text: str = ""


class _HeadAndLinksParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.data = HtmlAuditData()
        self._in_title = False
        self._title_chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        tag = tag.lower()
        if tag == "html":
            self.data.lang = attr_map.get("lang", "").strip()
        elif tag == "title":
            self._in_title = True
        elif tag == "meta":
            name = attr_map.get("name", "").strip().lower()
            content = attr_map.get("content", "").strip()
            if name == "description" and self.data.description is None:
                self.data.description = content
            elif name == "viewport" and self.data.viewport is None:
                self.data.viewport = content
        elif tag == "link":
            rel_tokens = {tok.lower() for tok in attr_map.get("rel", "").split()}
            if "icon" in rel_tokens:
                self.data.favicons.append(attr_map.get("href", "").strip())
        elif tag == "a":
            href = attr_map.get("href", "").strip()
            if href:
                self.data.links.append(href)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self._in_title = False
            self.data.title = "".join(self._title_chunks).strip()

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_chunks.append(data)


class _IndexCardParser(HTMLParser):
    """Extract <li> project cards from index.html."""

    def __init__(self) -> None:
        super().__init__()
        self.cards: list[ProjectCard] = []
        self._in_ul = False
        self._in_li = False
        self._tag_stack: list[str] = []
        self._current: dict[str, str] = {}
        self._capture: str | None = None
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if tag == "ul":
            self._in_ul = True
        elif tag == "li" and self._in_ul:
            self._in_li = True
            self._current = {
                "title": "",
                "category": "",
                "summary": "",
                "live_url": "",
                "repo_url": "",
                "svg_src": "",
                "source_aria_label": "",
            }
        if not self._in_li:
            return
        self._tag_stack.append(tag)
        if tag == "img" and not self._current["svg_src"]:
            self._current["svg_src"] = attr_map.get("src", "").strip()
        elif tag == "span" and "div" in self._tag_stack and not self._current["category"]:
            self._capture = "category"
            self._chunks = []
        elif tag == "a":
            classes = set(attr_map.get("class", "").split())
            href = attr_map.get("href", "").strip()
            if "source" in classes:
                self._current["repo_url"] = href
                self._current["source_aria_label"] = attr_map.get("aria-label", "").strip()
            elif "h2" in self._tag_stack or "h3" in self._tag_stack:
                self._current["live_url"] = href
                self._capture = "title"
                self._chunks = []
        elif tag == "p" and not self._current["summary"]:
            self._capture = "summary"
            self._chunks = []

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if not self._in_li:
            if tag == "ul":
                self._in_ul = False
            return
        if self._capture == "category" and tag == "span":
            self._current["category"] = " ".join("".join(self._chunks).split())
            self._capture = None
        elif self._capture == "title" and tag == "a":
            self._current["title"] = " ".join("".join(self._chunks).split())
            self._capture = None
        elif self._capture == "summary" and tag == "p":
            self._current["summary"] = " ".join("".join(self._chunks).split())
            self._capture = None
        if self._tag_stack and self._tag_stack[-1] == tag:
            self._tag_stack.pop()
        if tag == "li":
            repo_name = _extract_repo_name(self._current["repo_url"])
            self.cards.append(
                ProjectCard(
                    title=self._current["title"],
                    category=self._current["category"],
                    summary=self._current["summary"],
                    live_url=self._current["live_url"],
                    repo_url=self._current["repo_url"],
                    repo_name=repo_name,
                    svg_src=self._current["svg_src"],
                    source_aria_label=self._current["source_aria_label"],
                )
            )
            self._in_li = False

    def handle_data(self, data: str) -> None:
        if self._capture is not None:
            self._chunks.append(data)


def _extract_repo_name(repo_url: str) -> str:
    parsed = urllib.parse.urlparse(repo_url)
    parts = [p for p in parsed.path.split("/") if p]
    return parts[1] if len(parts) >= 2 else ""


def parse_index_cards(index_html: str) -> list[ProjectCard]:
    parser = _IndexCardParser()
    parser.feed(index_html)
    return parser.cards


def parse_html_document(text: str) -> HtmlAuditData:
    parser = _HeadAndLinksParser()
    parser.feed(text)
    parser.data.raw_text = text
    return parser.data


def normalize_url(url: str) -> str:
    return url.strip().rstrip("/")


def is_portfolio_back_link(href: str) -> bool:
    normalized = normalize_url(href)
    return normalized in {
        f"https://{PORTFOLIO_HOST}",
        f"http://{PORTFOLIO_HOST}",
    }


def is_github_repo_link(href: str, repo_name: str, owner: str = GITHUB_OWNER) -> bool:
    expected = f"https://github.com/{owner}/{repo_name}".lower()
    normalized = normalize_url(href).lower()
    return normalized == expected or normalized.startswith(expected + "/")


def check_svg_3_by_2(svg_path: Path, target: str) -> list[Issue]:
    issues: list[Issue] = []
    if not svg_path.is_file():
        issues.append(
            Issue(
                target=target,
                rule="index-card-svg",
                severity="error",
                message=f"Missing card illustration: {svg_path.name}",
                hint="Add a 3:2 SVG illustration or run tools/scaffold.py --write-svg.",
            )
        )
        return issues
    try:
        root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
    except ET.ParseError as exc:
        issues.append(
            Issue(
                target=target,
                rule="index-card-svg",
                severity="error",
                message=f"Invalid SVG XML in {svg_path.name}: {exc}",
            )
        )
        return issues

    viewbox = root.attrib.get("viewBox") or root.attrib.get("viewbox")
    ratio: float | None = None
    if viewbox:
        parts = [p for p in re.split(r"[\s,]+", viewbox.strip()) if p]
        if len(parts) == 4:
            try:
                w = float(parts[2])
                h = float(parts[3])
                if h > 0:
                    ratio = w / h
            except ValueError:
                ratio = None
    if ratio is None:
        try:
            w = float(re.sub(r"[^0-9.]", "", root.attrib.get("width", "")))
            h = float(re.sub(r"[^0-9.]", "", root.attrib.get("height", "")))
            if h > 0:
                ratio = w / h
        except ValueError:
            ratio = None
    if ratio is None or abs(ratio - 1.5) > 0.05:
        issues.append(
            Issue(
                target=target,
                rule="index-card-svg",
                severity="error",
                message=f"{svg_path.name} must have a 3:2 aspect ratio (found {ratio!r})",
                hint='Use viewBox="0 0 144 96" (or any 3:2 viewBox).',
            )
        )
    return issues


def check_index_cards(index_root: Path, cards: list[ProjectCard]) -> list[Issue]:
    issues: list[Issue] = []
    if not cards:
        issues.append(
            Issue(
                target="index",
                rule="index-card-metadata",
                severity="error",
                message="No project cards found in index.html.",
            )
        )
        return issues

    seen_repos: set[str] = set()
    for card in cards:
        target = f"index:{card.repo_name or card.title or 'unknown'}"
        if not card.category:
            issues.append(Issue(target, "index-card-metadata", "error", "Card is missing a category label."))
        if not card.title:
            issues.append(Issue(target, "index-card-metadata", "error", "Card is missing a project title."))
        if len(card.summary) < MIN_DESCRIPTION_LENGTH:
            issues.append(
                Issue(
                    target,
                    "index-card-metadata",
                    "error",
                    f"Card summary is too short ({len(card.summary)} chars).",
                )
            )
        if not card.live_url.startswith(f"https://{PORTFOLIO_HOST}/"):
            issues.append(
                Issue(
                    target,
                    "index-card-metadata",
                    "error",
                    f"Card live URL does not point to {PORTFOLIO_HOST}: {card.live_url!r}",
                )
            )
        if not card.repo_url.startswith(f"https://github.com/{GITHUB_OWNER}/"):
            issues.append(
                Issue(
                    target,
                    "index-card-metadata",
                    "error",
                    f"Card source URL does not point to github.com/{GITHUB_OWNER}: {card.repo_url!r}",
                )
            )
        if card.repo_name in seen_repos:
            issues.append(
                Issue(target, "index-card-metadata", "error", f"Duplicate project entry for {card.repo_name}.")
            )
        seen_repos.add(card.repo_name)
        expected_aria = f"Source for {card.title}"
        if card.source_aria_label != expected_aria:
            issues.append(
                Issue(
                    target,
                    "index-card-metadata",
                    "error",
                    f'Source link aria-label is {card.source_aria_label!r}, expected {expected_aria!r}.',
                )
            )
        issues.extend(check_svg_3_by_2(index_root / card.svg_src, target))
    return issues


def check_html_document(
    doc: HtmlAuditData,
    *,
    target: str,
    repo_name: str | None = None,
    is_index: bool = False,
    base_dir: Path | None = None,
    live_url: str | None = None,
    extra_texts: list[str] | None = None,
    check_remote_favicon: bool = False,
    check_dom_features: bool = True,
) -> list[Issue]:
    issues: list[Issue] = []

    if not doc.title:
        issues.append(Issue(target, "html-title", "error", "Missing or empty <title>."))

    if not doc.viewport:
        issues.append(Issue(target, "html-viewport", "error", 'Missing <meta name="viewport">.'))
    elif "user-scalable=no" in doc.viewport.lower() or "maximum-scale=1" in doc.viewport.lower():
        issues.append(
            Issue(
                target,
                "html-viewport",
                "error",
                f"Viewport disables zooming: {doc.viewport!r}.",
            )
        )

    if doc.description is None or len(doc.description) < MIN_DESCRIPTION_LENGTH:
        issues.append(
            Issue(
                target,
                "html-meta-description",
                "error",
                f'Missing or too-short <meta name="description"> ({doc.description!r}).',
                hint='Add <meta name="description" content="..."> (at least 20 characters).',
            )
        )

    # Favicon validation: must exist, must not be empty or placeholder `data:,`.
    valid_favicons = [href for href in doc.favicons if href and href.lower() != "data:,"]
    if not valid_favicons:
        detail = "placeholder data:," if doc.favicons else "missing <link rel=\"icon\">"
        issues.append(
            Issue(
                target,
                "html-favicon",
                "error",
                f"No real favicon configured ({detail}).",
                hint="Add an inline data:image/svg+xml favicon or a valid local icon file.",
            )
        )
    else:
        for href in valid_favicons:
            lower = href.lower()
            if lower.startswith("data:"):
                decoded = urllib.parse.unquote(href)
                if "svg" in lower and "<svg" not in decoded.lower():
                    issues.append(
                        Issue(
                            target,
                            "html-favicon",
                            "error",
                            "SVG data URI favicon does not contain an <svg> element.",
                        )
                    )
            elif base_dir is not None and not re.match(r"^https?://", lower):
                clean = href.split("?", 1)[0].split("#", 1)[0].lstrip("/")
                if not (base_dir / clean).is_file():
                    issues.append(
                        Issue(
                            target,
                            "html-favicon",
                            "error",
                            f"Referenced favicon file does not exist locally: {href}",
                        )
                    )
            elif check_remote_favicon and live_url:
                resolved = urllib.parse.urljoin(live_url, href)
                status, err = _http_status(resolved)
                if status != 200:
                    issues.append(
                        Issue(
                            target,
                            "html-favicon",
                            "error",
                            f"Favicon URL returned {status or err}: {resolved}",
                        )
                    )

    if check_dom_features and not is_index and repo_name:
        all_links = list(doc.links)
        combined_text = "\n".join([doc.raw_text, *(extra_texts or [])])

        # Also extract href="..." / href={'...'} / source_base_url patterns from SPA sources.
        for match in re.finditer(r"""href\s*=\s*["'`](https?://[^"'`\s]+)["'`]""", combined_text):
            all_links.append(match.group(1))
        for match in re.finditer(r"""https://qianyizhang\.github\.io/?""", combined_text):
            all_links.append(match.group(0))
        for match in re.finditer(
            rf"""https://github\.com/{re.escape(GITHUB_OWNER)}/{re.escape(repo_name)}(?:/[^\s"'`<>]*)?""",
            combined_text,
            flags=re.IGNORECASE,
        ):
            all_links.append(match.group(0))

        has_back = any(is_portfolio_back_link(href) for href in all_links)
        if not has_back:
            issues.append(
                Issue(
                    target,
                    "portfolio-back-link",
                    "error",
                    f"Missing back-link to {PORTFOLIO_URL}.",
                    hint=f'Add a quiet <a href="{PORTFOLIO_URL}">← Projects</a> link in the header or footer.',
                )
            )

        has_github = any(is_github_repo_link(href, repo_name) for href in all_links)
        if not has_github:
            # Allow dynamic GitHub URL construction in SPAs (e.g., tb3 source_base_url) when GitHub ↗ is present.
            if not (extra_texts and "source_base_url" in combined_text and "GitHub" in combined_text):
                issues.append(
                    Issue(
                        target,
                        "github-source-link",
                        "error",
                        f"Missing GitHub source link to https://github.com/{GITHUB_OWNER}/{repo_name}.",
                        hint=f'Add <a href="https://github.com/{GITHUB_OWNER}/{repo_name}">GitHub ↗</a>.',
                    )
                )

    if check_dom_features:
        combined_for_i18n = "\n".join([doc.raw_text, *(extra_texts or [])])
        has_zh_toggle = bool(
            re.search(r"""中文""", combined_for_i18n)
            and re.search(
                r"""(id=["']?(?:lang-toggle|language)["']?|class(?:Name)?=["'][^"']*(?:lang-btn|sc-lang-btn|lang-toggle)[^"']*["'])""",
                combined_for_i18n,
            )
        )
        if not has_zh_toggle:
            issues.append(
                Issue(
                    target,
                    "i18n-zh-toggle",
                    "error",
                    "Missing quiet bilingual 中文/EN toggle button.",
                    hint='Add a quiet <button type="button" class="lang-btn" id="lang-toggle">中文</button> that switches copy, title, description, and html[lang].',
                )
            )

    return issues


def check_pages_workflow(repo_dir: Path, target: str) -> list[Issue]:
    workflows_dir = repo_dir / ".github" / "workflows"
    if not workflows_dir.is_dir():
        return [
            Issue(
                target,
                "pages-workflow",
                "error",
                "Missing .github/workflows/ directory with a GitHub Pages deploy workflow.",
                hint="Copy scaffolds/pages.yml to .github/workflows/pages.yml.",
            )
        ]
    deploy_wf: tuple[Path, str] | None = None
    for wf in sorted(workflows_dir.glob("*.y*ml")):
        text = wf.read_text(encoding="utf-8", errors="replace")
        if "actions/deploy-pages@" in text:
            deploy_wf = (wf, text)
            break
    if deploy_wf is None:
        return [
            Issue(
                target,
                "pages-workflow",
                "error",
                "No workflow using actions/deploy-pages found under .github/workflows/.",
                hint="Copy scaffolds/pages.yml to .github/workflows/pages.yml.",
            )
        ]

    wf_path, text = deploy_wf
    issues: list[Issue] = []
    if "workflow_dispatch" not in text:
        issues.append(
            Issue(
                target,
                "pages-workflow",
                "error",
                f"{wf_path.name} is missing workflow_dispatch for manual redeploys.",
            )
        )
    if not re.search(r"^\s*push\s*:", text, re.MULTILINE):
        issues.append(
            Issue(
                target,
                "pages-workflow",
                "error",
                f"{wf_path.name} has no push trigger (published site can go stale after commits).",
                hint="Add a path-filtered push trigger on the default branch.",
            )
        )
    if "concurrency:" not in text:
        issues.append(
            Issue(
                target,
                "pages-workflow",
                "error",
                f"{wf_path.name} is missing a concurrency group.",
            )
        )
    if (
        "workflow_dispatch" in text
        and re.search(r"if:\s*github\.event_name\s*==\s*['\"]push['\"][^\n]*$", text, re.MULTILINE)
        and "workflow_dispatch" not in "\n".join(
            line for line in text.splitlines() if "if:" in line and "event_name" in line
        )
    ):
        issues.append(
            Issue(
                target,
                "pages-workflow",
                "error",
                f"{wf_path.name} declares workflow_dispatch but guards deploy with event_name == 'push'.",
            )
        )
    return issues


def check_github_about(
    repo_name: str,
    expected_homepage: str,
    *,
    metadata: dict[str, str] | None = None,
) -> list[Issue]:
    target = f"github:{repo_name}"
    if metadata is None:
        proc = subprocess.run(
            [
                "gh",
                "repo",
                "view",
                f"{GITHUB_OWNER}/{repo_name}",
                "--json",
                "description,homepageUrl",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            return [
                Issue(
                    target,
                    "github-about",
                    "error",
                    f"Failed to query GitHub metadata via gh: {proc.stderr.strip()}",
                )
            ]
        metadata = json.loads(proc.stdout)

    issues: list[Issue] = []
    desc = (metadata.get("description") or "").strip()
    homepage = (metadata.get("homepageUrl") or "").strip()

    if len(desc) < MIN_DESCRIPTION_LENGTH:
        issues.append(
            Issue(
                target,
                "github-about",
                "error",
                f"GitHub repository description is empty or too short ({desc!r}).",
                hint=f'Run: gh repo edit {GITHUB_OWNER}/{repo_name} --description "..." --homepage "{expected_homepage}"',
            )
        )
    elif any(marker in desc.lower() for marker in UPSTREAM_BOILERPLATE_MARKERS):
        issues.append(
            Issue(
                target,
                "github-about",
                "error",
                f"GitHub repository description still uses upstream fork boilerplate: {desc!r}.",
                hint=f'Run: gh repo edit {GITHUB_OWNER}/{repo_name} --description "..."',
            )
        )

    if normalize_url(homepage) != normalize_url(expected_homepage):
        issues.append(
            Issue(
                target,
                "github-about",
                "error",
                f"GitHub homepageUrl is {homepage!r}, expected {expected_homepage!r}.",
                hint=f'Run: gh repo edit {GITHUB_OWNER}/{repo_name} --homepage "{expected_homepage}"',
            )
        )
    return issues


def _http_get(url: str) -> tuple[int | None, str, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "qianyizhang-portfolio-check/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            return resp.status, body, ""
    except urllib.error.HTTPError as exc:
        return exc.code, "", str(exc)
    except Exception as exc:  # noqa: BLE001
        return None, "", str(exc)


def _http_status(url: str) -> tuple[int | None, str]:
    req = urllib.request.Request(
        url,
        method="HEAD",
        headers={"User-Agent": "qianyizhang-portfolio-check/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, ""
    except urllib.error.HTTPError as exc:
        if exc.code == 405:
            status, _, err = _http_get(url)
            return status, err
        return exc.code, str(exc)
    except Exception as exc:  # noqa: BLE001
        return None, str(exc)


def _extract_embedded_html(source_path: Path) -> str:
    text = source_path.read_text(encoding="utf-8")
    if source_path.suffix != ".py":
        return text
    # Extract string literals passed to (output / "index.html").write_text(...) via AST.
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return text
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "write_text"
            and node.args
        ):
            parts: list[str] = []

            def collect(expr: ast.AST) -> None:
                if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
                    parts.append(expr.value)
                elif isinstance(expr, ast.JoinedStr):
                    for value in expr.values:
                        if isinstance(value, ast.Constant) and isinstance(value.value, str):
                            parts.append(value.value)
                elif isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add):
                    collect(expr.left)
                    collect(expr.right)

            collect(node.args[0])
            candidate = "".join(parts)
            if "<!doctype html>" in candidate.lower() or "<html" in candidate.lower():
                return candidate
    return text


def resolve_local_repo_files(repo_dir: Path, repo_name: str) -> tuple[Path | None, list[Path]]:
    spec = DEFAULT_LOCAL_SOURCES.get(repo_name)
    html_candidates = (
        spec["html"]
        if spec
        else ["dist/index.html", "site/index.html", "pages/index.html", "index.html"]
    )
    extra_candidates = spec["extra_link_sources"] if spec else []
    html_path = next((repo_dir / rel for rel in html_candidates if (repo_dir / rel).is_file()), None)
    extras = [repo_dir / rel for rel in extra_candidates if (repo_dir / rel).is_file()]
    return html_path, extras


def run_browser_audit(urls: list[tuple[str, str, str | None]], repos_dir: Path | None) -> list[Issue]:
    """Run headless Chromium check via Playwright (if installed in a sibling repo) for 404s, pageerrors, and overflow."""
    playwright_node_modules: Path | None = None
    search_roots = [repos_dir / r for r in ("bio-os/journeys/source", "tb3", "game", "3d-game-shaders-for-beginners")] if repos_dir else []
    for root in search_roots:
        if (root / "node_modules/playwright").exists() or (root / "node_modules/playwright-core").exists():
            playwright_node_modules = root / "node_modules"
            break
    if playwright_node_modules is None:
        return [
            Issue(
                "browser",
                "browser-health",
                "warning",
                "Playwright not found in sibling repos; skipping headless browser audit.",
            )
        ]

    pkg = "playwright" if (playwright_node_modules / "playwright").exists() else "playwright-core"
    script = f"""
import {{ createRequire }} from 'node:module';
const require = createRequire({json.dumps(str(playwright_node_modules / 'package.json'))});
const {{ chromium }} = require({json.dumps(pkg)});
const targets = {json.dumps(urls)};
const issues = [];
const browser = await chromium.launch({{ channel: 'chrome', headless: true }});
try {{
  for (const [label, url, repoName] of targets) {{
    const page = await browser.newPage({{ viewport: {{ width: 1280, height: 900 }} }});
    const failed = [];
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    page.on('response', (res) => {{
      if (res.status() >= 400) failed.push(res.status() + ' ' + res.url());
    }});
    await page.goto(url, {{ waitUntil: 'networkidle', timeout: 30000 }});
    await page.waitForTimeout(500);
    if (failed.length) issues.push({{ target: label, rule: 'browser-health', severity: 'error', message: 'HTTP errors: ' + failed.join(', ') }});
    if (errors.length) issues.push({{ target: label, rule: 'browser-health', severity: 'error', message: 'Page errors: ' + errors.join('; ') }});
    const hrefs = await page.locator('a[href]').evaluateAll((as) => as.map((a) => a.href));
    if (repoName) {{
      if (!hrefs.some((h) => h.replace(/\\/+$/, '') === 'https://qianyizhang.github.io')) {{
        issues.push({{ target: label, rule: 'portfolio-back-link', severity: 'error', message: 'Rendered DOM missing back-link to https://qianyizhang.github.io/' }});
      }}
      const expectedRepo = ('https://github.com/{GITHUB_OWNER}/' + repoName).toLowerCase();
      if (!hrefs.some((h) => h.toLowerCase().replace(/\\/+$/, '') === expectedRepo || h.toLowerCase().startsWith(expectedRepo + '/'))) {{
        issues.push({{ target: label, rule: 'github-source-link', severity: 'error', message: 'Rendered DOM missing GitHub link to ' + expectedRepo }});
      }}
    }}
    for (const [w, h] of [[1280, 900], [390, 844]]) {{
      await page.setViewportSize({{ width: w, height: h }});
      await page.waitForTimeout(150);
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      if (overflow > 1) {{
        issues.push({{ target: label, rule: 'browser-health', severity: 'error', message: `Horizontal overflow (${{overflow}}px) at ${{w}}x${{h}}` }});
      }}
    }}
    const toggle = page.locator('#lang-toggle, #language, .sc-lang-btn, .lang-toggle, .lang-btn').first();
    if (await toggle.count() === 0) {{
      issues.push({{ target: label, rule: 'i18n-zh-toggle', severity: 'error', message: 'Rendered DOM missing quiet 中文/EN toggle button' }});
    }} else {{
      await toggle.click();
      await page.waitForTimeout(200);
      const htmlLang = await page.evaluate(() => document.documentElement.lang);
      if (!/^zh/i.test(htmlLang)) {{
        issues.push({{ target: label, rule: 'i18n-zh-toggle', severity: 'error', message: `Clicking language toggle did not switch html[lang] to zh (got ${{htmlLang}})` }});
      }}
      for (const [w, h] of [[1280, 900], [390, 844]]) {{
        await page.setViewportSize({{ width: w, height: h }});
        await page.waitForTimeout(150);
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        if (overflow > 1) {{
          issues.push({{ target: label, rule: 'browser-health', severity: 'error', message: `Horizontal overflow in zh (${{overflow}}px) at ${{w}}x${{h}}` }});
        }}
      }}
    }}
    await page.close();
  }}
}} finally {{
  await browser.close();
}}
console.log(JSON.stringify(issues));
"""
    proc = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return [
            Issue(
                "browser",
                "browser-health",
                "error",
                f"Browser audit failed: {proc.stderr.strip() or proc.stdout.strip()}",
            )
        ]
    raw_issues = json.loads(proc.stdout.strip() or "[]")
    return [Issue(**item) for item in raw_issues]


def audit_portfolio(
    index_root: Path,
    *,
    repos_dir: Path | None = None,
    live: bool = False,
    github: bool = False,
    browser: bool = False,
) -> list[Issue]:
    index_file = index_root / "index.html"
    if not index_file.is_file():
        return [Issue("index", "index-file", "error", f"Missing {index_file}")]

    index_html = index_file.read_text(encoding="utf-8")
    cards = parse_index_cards(index_html)
    issues: list[Issue] = []

    issues.extend(check_index_cards(index_root, cards))
    issues.extend(
        check_html_document(
            parse_html_document(index_html),
            target="index",
            is_index=True,
            base_dir=index_root,
        )
    )
    issues.extend(check_pages_workflow(index_root, "index"))

    if repos_dir is not None:
        for card in cards:
            repo_dir = repos_dir / card.repo_name
            target = f"local:{card.repo_name}"
            if not repo_dir.is_dir():
                issues.append(
                    Issue(
                        target,
                        "local-repo",
                        "warning",
                        f"Local checkout not found at {repo_dir}; skipping local file checks.",
                    )
                )
                continue
            issues.extend(check_pages_workflow(repo_dir, target))
            html_path, extras = resolve_local_repo_files(repo_dir, card.repo_name)
            if html_path is None:
                issues.append(
                    Issue(
                        target,
                        "local-repo",
                        "error",
                        f"Could not locate Pages HTML entrypoint inside {repo_dir}.",
                    )
                )
                continue
            raw_html = _extract_embedded_html(html_path)
            extra_texts = [p.read_text(encoding="utf-8", errors="replace") for p in extras]
            issues.extend(
                check_html_document(
                    parse_html_document(raw_html),
                    target=target,
                    repo_name=card.repo_name,
                    base_dir=html_path.parent if html_path.suffix == ".html" else None,
                    extra_texts=extra_texts,
                )
            )

    if live:
        status, body, err = _http_get(PORTFOLIO_URL)
        if status != 200:
            issues.append(
                Issue("live:index", "live-http-200", "error", f"GET {PORTFOLIO_URL} failed: {status or err}")
            )
        else:
            issues.extend(
                check_html_document(
                    parse_html_document(body),
                    target="live:index",
                    is_index=True,
                    live_url=PORTFOLIO_URL,
                    check_remote_favicon=True,
                )
            )
        for card in cards:
            target = f"live:{card.repo_name}"
            status, body, err = _http_get(card.live_url)
            if status != 200:
                issues.append(
                    Issue(target, "live-http-200", "error", f"GET {card.live_url} failed: {status or err}")
                )
                continue
            # If local SPA sources exist alongside --live, pass them only when --browser isn't inspecting DOM.
            extra_texts: list[str] = []
            if repos_dir is not None and not browser:
                repo_dir = repos_dir / card.repo_name
                if repo_dir.is_dir():
                    _, extras = resolve_local_repo_files(repo_dir, card.repo_name)
                    extra_texts = [p.read_text(encoding="utf-8", errors="replace") for p in extras]
            issues.extend(
                check_html_document(
                    parse_html_document(body),
                    target=target,
                    repo_name=card.repo_name,
                    live_url=card.live_url,
                    extra_texts=extra_texts,
                    check_remote_favicon=True,
                    check_dom_features=not browser,
                )
            )

    if github:
        issues.extend(check_github_about(f"{GITHUB_OWNER}.github.io", PORTFOLIO_URL))
        for card in cards:
            issues.extend(check_github_about(card.repo_name, card.live_url))

    if browser and live:
        targets: list[tuple[str, str, str | None]] = [("browser:index", PORTFOLIO_URL, None)]
        for card in cards:
            targets.append((f"browser:{card.repo_name}", card.live_url, card.repo_name))
        issues.extend(run_browser_audit(targets, repos_dir))

    return issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit GitHub Pages portfolio consistency.")
    parser.add_argument(
        "--index-root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Path to the qianyizhang.github.io repo root.",
    )
    parser.add_argument(
        "--repos-dir",
        type=Path,
        default=None,
        help="Directory containing sibling project checkouts (e.g. ..).",
    )
    parser.add_argument("--live", action="store_true", help="Fetch and check published HTTPS URLs.")
    parser.add_argument("--github", action="store_true", help='Check GitHub repo "About" metadata via gh.')
    parser.add_argument(
        "--browser",
        action="store_true",
        help="Run headless Chromium audit (requires --live and Playwright in a sibling repo).",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args(argv)

    issues = audit_portfolio(
        args.index_root.resolve(),
        repos_dir=args.repos_dir.resolve() if args.repos_dir else None,
        live=args.live,
        github=args.github,
        browser=args.browser,
    )

    errors = [i for i in issues if i.severity == "error"]
    warnings = [i for i in issues if i.severity == "warning"]

    if args.json:
        print(
            json.dumps(
                {
                    "ok": not errors,
                    "errors": len(errors),
                    "warnings": len(warnings),
                    "issues": [asdict(i) for i in issues],
                },
                indent=2,
            )
        )
    else:
        if not issues:
            print("OK: all portfolio checks passed (0 errors, 0 warnings).")
        else:
            for item in issues:
                tag = "ERROR" if item.severity == "error" else "WARN "
                print(f"[{tag}] {item.target} ({item.rule}): {item.message}")
                if item.hint:
                    print(f"        hint: {item.hint}")
            print(f"\nSummary: {len(errors)} error(s), {len(warnings)} warning(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
