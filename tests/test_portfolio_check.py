"""Unit tests for the GitHub Pages portfolio checker and scaffolds."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import check_portfolio as cp  # noqa: E402
import scaffold  # noqa: E402


GOOD_SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 144 96"></svg>'
BAD_SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"></svg>'

GOOD_CHILD_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="Explore interactive shader studies and 3D assets in WebGL 2.">
  <title>Demo Project</title>
  <link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Ccircle cx='16' cy='16' r='8'/%3E%3C/svg%3E">
</head>
<body>
  <header>
    <a href="https://qianyizhang.github.io/">← Projects</a>
    <a href="https://github.com/qianyizhang/demo">GitHub ↗</a>
    <button type="button" class="lang-btn" id="lang-toggle">中文</button>
  </header>
</body>
</html>
"""


class PortfolioCheckTests(unittest.TestCase):
    def test_parses_real_index_cards(self) -> None:
        index_html = (ROOT / "index.html").read_text(encoding="utf-8")
        cards = cp.parse_index_cards(index_html)
        self.assertGreaterEqual(len(cards), 6)
        repos = [c.repo_name for c in cards]
        self.assertEqual(repos[:3], ["Saul", "tb3", "med-assets"])
        self.assertTrue(
            {"bio-os", "3d-game-shaders-for-beginners", "tb3", "Saul", "med-assets", "game"}
            <= set(repos)
        )
        issues = cp.check_index_cards(ROOT, cards)
        self.assertEqual(issues, [])

    def test_parses_both_h2_and_h3_card_headings(self) -> None:
        html_doc = """
        <section>
          <h2>Original</h2>
          <ul>
            <li>
              <img src="context.svg" width="144" height="96" alt="">
              <div class="caption"><span>Personal AI</span><a class="source" href="https://github.com/qianyizhang/Saul" aria-label="Source for Saul">Source</a></div>
              <h3><a href="https://qianyizhang.github.io/Saul/">Saul</a></h3>
              <p>Collect reading notes and prompts locally.</p>
            </li>
          </ul>
        </section>
        <ul>
          <li>
            <img src="life.svg" width="144" height="96" alt="">
            <div class="caption"><span>Biology</span><a class="source" href="https://github.com/qianyizhang/bio-os" aria-label="Source for Life">Source</a></div>
            <h2><a href="https://qianyizhang.github.io/bio-os/">Life</a></h2>
            <p>Explore biology through interactive journeys.</p>
          </li>
        </ul>
        """
        cards = cp.parse_index_cards(html_doc)
        self.assertEqual([c.repo_name for c in cards], ["Saul", "bio-os"])
        self.assertEqual([c.title for c in cards], ["Saul", "Life"])

    def test_flags_missing_backlink_github_favicon_and_description(self) -> None:
        broken_html = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Broken</title>
  <link rel="icon" href="data:,">
</head>
<body><h1>Hello</h1></body>
</html>
"""
        issues = cp.check_html_document(
            cp.parse_html_document(broken_html),
            target="local:demo",
            repo_name="demo",
        )
        rules = {i.rule for i in issues}
        self.assertEqual(
            rules,
            {
                "html-meta-description",
                "html-favicon",
                "portfolio-back-link",
                "github-source-link",
                "i18n-zh-toggle",
            },
        )

    def test_accepts_compliant_child_page(self) -> None:
        issues = cp.check_html_document(
            cp.parse_html_document(GOOD_CHILD_HTML),
            target="local:demo",
            repo_name="demo",
        )
        self.assertEqual(issues, [])

    def test_detects_missing_local_favicon_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            html_text = GOOD_CHILD_HTML.replace(
                "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Ccircle cx='16' cy='16' r='8'/%3E%3C/svg%3E",
                "favicon.svg",
            )
            issues = cp.check_html_document(
                cp.parse_html_document(html_text),
                target="local:demo",
                repo_name="demo",
                base_dir=Path(tmp),
            )
            self.assertEqual([i.rule for i in issues], ["html-favicon"])

    def test_detects_bad_svg_aspect_ratio_and_mismatched_aria(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "bad.svg").write_text(BAD_SVG, encoding="utf-8")
            card = cp.ProjectCard(
                title="TB3 Medical Showcase",
                category="AI evaluation",
                summary="Follow the search for a medical imaging benchmark task.",
                live_url="https://qianyizhang.github.io/tb3/",
                repo_url="https://github.com/qianyizhang/tb3",
                repo_name="tb3",
                svg_src="bad.svg",
                source_aria_label="Source for TB3 research",
            )
            issues = cp.check_index_cards(root, [card])
            self.assertEqual({i.rule for i in issues}, {"index-card-metadata", "index-card-svg"})

    def test_github_about_validation(self) -> None:
        empty_issues = cp.check_github_about(
            "game",
            "https://qianyizhang.github.io/game/",
            metadata={"description": "", "homepageUrl": ""},
        )
        self.assertEqual(len(empty_issues), 2)

        fork_issues = cp.check_github_about(
            "3d-game-shaders-for-beginners",
            "https://qianyizhang.github.io/3d-game-shaders-for-beginners/",
            metadata={
                "description": "🎮 A step-by-step guide to implementing SSAO, depth of field...",
                "homepageUrl": "https://qianyizhang.github.io/3d-game-shaders-for-beginners/",
            },
        )
        self.assertEqual([i.rule for i in fork_issues], ["github-about"])

        good_issues = cp.check_github_about(
            "Saul",
            "https://qianyizhang.github.io/Saul/",
            metadata={
                "description": "A local personal context layer across Chrome (Saul) and macOS (EZ).",
                "homepageUrl": "https://qianyizhang.github.io/Saul/",
            },
        )
        self.assertEqual(good_issues, [])

    def test_scaffold_output_passes_all_checks(self) -> None:
        out = scaffold.build_scaffold(
            repo="alpha",
            title="Alpha Lab",
            category="Systems",
            summary="Inspect and replay interactive systems traces in the browser.",
            svg="alpha.svg",
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "alpha.svg").write_text(out["card_svg"], encoding="utf-8")
            index_html = f"<ul>{out['index_card']}</ul>"
            cards = cp.parse_index_cards(index_html)
            self.assertEqual(len(cards), 1)
            self.assertEqual(cp.check_index_cards(root, cards), [])

            page_html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Alpha Lab</title>
  {out['head_meta']}
</head>
<body>
  <header>{out['portfolio_links']}</header>
</body>
</html>
"""
            self.assertEqual(
                cp.check_html_document(
                    cp.parse_html_document(page_html),
                    target="local:alpha",
                    repo_name="alpha",
                ),
                [],
            )

    def test_extracts_embedded_html_from_python_template(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            py_file = Path(tmp) / "showcase.py"
            py_file.write_text(
                'def write(output, css_tag):\n'
                '    (output / "index.html").write_text(\n'
                '        "<!doctype html>\\n"\n'
                '        \'<meta name="viewport" content="width=device-width, initial-scale=1" />\\n\'\n'
                '        f"    {css_tag}\\n"\n'
                '        "    <title>Showcase</title>\\n"\n'
                '    )\n',
                encoding="utf-8",
            )
            extracted = cp._extract_embedded_html(py_file)
            doc = cp.parse_html_document(extracted)
            self.assertEqual(doc.title, "Showcase")
            self.assertEqual(doc.viewport, "width=device-width, initial-scale=1")

    def test_pages_workflow_check_flags_missing_and_validates_scaffold(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self.assertEqual(
                [i.rule for i in cp.check_pages_workflow(repo, "local:demo")],
                ["pages-workflow"],
            )
            wf = repo / ".github" / "workflows" / "pages.yml"
            wf.parent.mkdir(parents=True)
            wf.write_text((ROOT / "scaffolds" / "pages.yml").read_text(encoding="utf-8"), encoding="utf-8")
            self.assertEqual(cp.check_pages_workflow(repo, "local:demo"), [])

            # Manual-only workflow (no push trigger) should be flagged.
            wf.write_text(
                "name: Deploy\non: workflow_dispatch\nconcurrency:\n  group: github-pages\n"
                "jobs:\n  deploy:\n    steps:\n      - uses: actions/deploy-pages@abc\n",
                encoding="utf-8",
            )
            issues = cp.check_pages_workflow(repo, "local:demo")
            self.assertEqual([i.rule for i in issues], ["pages-workflow"])
            self.assertIn("no push trigger", issues[0].message)


if __name__ == "__main__":
    unittest.main()
