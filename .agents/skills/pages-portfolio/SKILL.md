---
name: pages-portfolio
description: Audit, scaffold, or onboard GitHub Pages sites in the qianyizhang.github.io portfolio. Use when checking or fixing portfolio index consistency, back-links, GitHub source links, favicons, meta descriptions, bilingual zh/en i18n, GitHub repo About metadata, deployment workflows, mobile overflow, or adding a new project page.
---

# Pages portfolio

Treat [index.html](../../../index.html) as the portfolio roster, [DESIGN.md](../../../DESIGN.md) as the visual contract, and [PREFERENCES.md](../../../PREFERENCES.md) as the editorial and copy guide. Run the checker first; fix failures in each owning repo.

## Audit

Run from `qianyizhang.github.io`:

```sh
python3 tools/check_portfolio.py --repos-dir .. --github
python3 tools/check_portfolio.py --live --github --browser
```

Enforced rules:

| Rule | Scope | Requirement |
| --- | --- | --- |
| `index-card-svg` | `index.html` | Each card SVG exists, parses cleanly, and has a 3:2 `viewBox`. |
| `index-card-metadata` | `index.html` | Category, title, summary (>=20 chars), Pages URL, GitHub URL, `aria-label="Source for <Title>"`. |
| `html-title`, `html-viewport`, `html-meta-description` | All sites | Non-empty `<title>`, zoomable viewport, description >= 20 chars. |
| `html-favicon` | All sites | Real `<link rel="icon">` (never `data:,`); inline SVG data URI preferred to avoid 404s. |
| `portfolio-back-link`, `github-source-link` | Child sites | Quiet `← Projects` (`https://qianyizhang.github.io/`) and `GitHub ↗` links. |
| `i18n-zh-toggle` | All sites | Quiet `中文` / `EN` `<button type="button">` toggling copy, `<title>`, description, and `html[lang]` (supports `?lang=zh`, `localStorage`, EN default). |
| `pages-workflow` | All repos | GitHub Actions `deploy-pages` workflow with `workflow_dispatch` (not blocked by `event_name == 'push'`), `concurrency`, and path-filtered default-branch push. |
| `github-about` | All repos (`--github`) | Non-empty description (no fork boilerplate) and `homepageUrl` matching `index.html`. |
| `browser-health` | Live (`--browser`) | Zero 4xx/5xx, zero page errors, `scrollWidth <= innerWidth` at `1280x900` and `390x844`. |

## Publishing strategy

Always use **`build_type: workflow`** with a dedicated `.github/workflows/pages.yml` based on [scaffolds/pages.yml](../../../scaffolds/pages.yml):

- **Trigger:** Path-filtered `push` on the default branch (`main`/`master`) covering only site inputs + `workflow_dispatch` for manual redeploys. Keep research/native CI decoupled from Pages edits.
- **Stage public files only:** Upload a built/staged output directory (`_site`, `.output/site`, `dist`, `pages`) — never publish repo root via legacy Pages, so `.agents/`, `tools/`, and `tests/` stay off the live site.
- **Heavy builds:** Choose prebuilt committed `site/` verified in CI (like `bio-os`, ~30 s) when assets require local rendering, or path-filtered CI build + Playwright smoke (like `tb3`, `game`, `Saul`) so unrelated commits skip heavy builds while site edits never go stale.
- **Safety:** Pin action SHAs, keep `permissions: {}` at top level, grant `pages: write` + `id-token: write` only to `deploy`, and set `concurrency: { group: github-pages, cancel-in-progress: false }`.

## Scaffold a new project

```sh
python3 tools/scaffold.py \
  --repo my-project --title "My Project" --category "Systems" \
  --summary "One-sentence summary of what visitors can do." --write-svg
```

Templates live in [scaffolds/](../../../scaffolds/) (`index-card.html`, `card-art.svg`, `head-meta.html`, `portfolio-links.html`, `pages.yml`).

### UX conventions

- Match the index card title to the site's visible heading/`<title>`.
- Use a quiet `中文` / `EN` `<button>` (not `<select>`).
- Keep internal/prototype links out of primary top nav on landing pages (tuck into footer or in-app tools).

## Done criteria

1. `python3 -m unittest discover -s tests` passes.
2. `python3 tools/check_portfolio.py --repos-dir .. --github` reports 0 errors.
3. Each modified repo's build/test gate passes, and after deploy `python3 tools/check_portfolio.py --live --github --browser` reports 0 errors.
