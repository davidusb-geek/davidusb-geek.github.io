# David Hernández-Torres — Personal Website

Personal academic and engineering website built with [Jekyll](https://jekyllrb.com/) using the [al-folio](https://github.com/alshedivat/al-folio) theme and automatically deployed via GitHub Actions to GitHub Pages:

**Live site:** <https://davidusb-geek.github.io/davidusb/>

## Structure

- `_config.yml` — Site configuration (`url`, `baseurl`, theme options, Jekyll Scholar settings).
- `_data/socials.yml` — Social/academic profile links and obfuscated contact email.
- `_data/cv.yml` — Curriculum Vitae data in [RenderCV](https://rendercv.com/) format (rendered both on `/cv/` and to PDF during CI builds).
- `_bibliography/papers.bib` — Journal articles, conference papers, and theses in BibTeX format.
- `_pages/` — Main navigation pages (`about.md`, `publications.md`, `projects.md`, `phd-thesis.md`, `cv.md`).
- `_projects/` — Engineering and open-source project pages (`emhass.md`).
- `assets/img/` — Responsive images processed at build time into WebP variants.

## Automated Workflows

- **Deploy site** ([`.github/workflows/deploy.yml`](.github/workflows/deploy.yml)) — Runs on every push to `main`: renders `_data/cv.yml` to PDF via RenderCV, builds the Jekyll site with responsive WebP images and PurgeCSS, and deploys directly to GitHub Pages (**Settings → Pages → Source: GitHub Actions**).
- **Sync Google Scholar Bibliography & Citations** ([`.github/workflows/update-citations.yml`](.github/workflows/update-citations.yml)) — Runs automatically every Monday (and on manual dispatch) via [`bin/update_scholar_citations.py`](bin/update_scholar_citations.py): checks Google Scholar for new publications and updated citation counts, enriches new entries via HAL and Crossref, updates `_bibliography/papers.bib` and `_data/citations.yml`, commits changes, and automatically redeploys the site.
- **Render a CV** ([`.github/workflows/render-cv.yml`](.github/workflows/render-cv.yml)) — Optional manual workflow to generate and commit the standalone RenderCV PDF artifact into the repository.
