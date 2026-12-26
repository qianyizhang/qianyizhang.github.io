# Project index

[Open the index](https://qianyizhang.github.io/) or open [index.html](index.html) locally. No build or package installation is needed.

## Add a project

1. Copy one `<li>` from the matching group in [index.html](index.html). The list is curated by hand.
2. Update both languages, the published and repository URLs, and the source link’s accessible label. For original projects, include a direct example link and a short expandable explanation. Use a 3:2 SVG for the illustration.
3. Open the file in a browser. Tab through the page and check the links in both languages.
4. When ready to publish, push to `main`. The [Pages workflow](.github/workflows/pages.yml) stages public files in `_site`. Check the [deployment](https://github.com/qianyizhang/qianyizhang.github.io/actions) and the live index.

## Check and scaffold

Verify the index, local sibling repositories, and GitHub "About" metadata:

```sh
python3 -m unittest discover -s tests
python3 tools/check_portfolio.py --repos-dir .. --github
```

Generate starter snippets (`<li>` card, 3:2 SVG, `<head>` metadata + favicon, quiet portfolio links, and `gh repo edit` command) for a new project:

```sh
python3 tools/scaffold.py --repo my-project --title "My Project" --category "Systems" --summary "One-sentence summary."
```

## Simplex

See [DESIGN.md](DESIGN.md) for the [logo files](design/logos/), [CSS tokens](design/tokens.css), and light and dark appearance rules.
