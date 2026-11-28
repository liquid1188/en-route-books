# En Route Books and Media

The website for En Route Books and Media. A static site built with Eleventy. While `setupMode` is on
in `src/_data/site.json` it is a design proposal: a line at the bottom of every page says so, and search engines are asked
not to list it.

Preview: https://en-route-books.vercel.app (redeploys on every push to `main`).

## Build

```
npm install
npx @11ty/eleventy            # writes _site/
npx @11ty/eleventy --serve    # local preview
node scripts/check-build.mjs  # every internal link and page, no browser needed (about a second)
node scripts/check-site.mjs   # behaviour checks against _site/ (needs Google Chrome)
```

Eleventy does not clear `_site/` between builds. Delete the folder first when a check has to see
exactly what a fresh deploy would.

## Where things live

| What | Where |
| --- | --- |
| Catalog data (books, people, subjects, search index) | `src/_data/books.json`, `people.json`, `categories.json`, `catalog.json`, `src/search.json` |
| Editorial choices (homepage, reading lists, series, page text) | the other files in `src/_data/`, editable at `/admin/` |
| Page templates | `src/*.njk`, shared pieces in `src/_includes/` |
| Styles and behaviour | `src/css/style.css`, `src/js/site.js` |
| Old addresses that redirect | `src/_data/redirects.js`, fed by `moved` in `scripts/catalog-sync/overrides.json` |
| Old WordPress pages rebuilt here (AI policy, courses, workshops) | `src/_data/pages.json`, listed under `pages` in `overrides.json` |
| Catalog sync from the current WordPress site | `scripts/catalog-sync/` (see its README) |
| The editor, its help page and the restore page | `src/admin/` (`/admin/`, `/admin/guide/`, `/admin/history/`) |

The catalog files are written by the sync. Do not edit them by hand. Corrections go in
`scripts/catalog-sync/overrides.json` so the next sync keeps them.

## WordPress stays the place books are edited

Books, authors and the standing pages are still edited in WordPress. The workflow in
`.github/workflows/catalog-sync.yml` copies them here every hour (at 23 minutes past), checks the result,
and saves it to `main`, which rebuilds the preview. A book published in WordPress is on this site
within about an hour. To run it sooner, open the Actions tab on GitHub,
choose Catalog sync, and press Run workflow.

A run saves nothing when the download looks wrong (the catalog shrank, covers or prices went missing,
a page links nowhere). GitHub emails the repository owner, and the site stays as it was.

GitHub switches off scheduled workflows in a repository that has had no commits for 60 days. If the
hourly copy has stopped, open the Actions tab and switch it back on.

## Pages

- `/` homepage, `/books/` searchable catalog, `/books/<slug>/` one page per title
- `/authors/` directory, `/authors/<slug>/` one page per author, editor, translator or illustrator
- `/category/<slug>/` subjects, `/collections/` reading lists, `/series/` multi-volume works
- `/new/`, `/awards/`, `/free/`, `/media/`, `/radio/`
- `/about/`, `/submissions/` (for authors, with the manuscript form), `/institutions/` (wholesale and the Seminary Partnership), `/contact/`
- `/ai-policy/`, `/privacy/`, `/divine-mercy-chaplet/`, and the courses, workshops and audio pages rebuilt from WordPress
- `/academic/` the academic titles list. `/en-route-academic/` is the same list shown as an imprint, a proposal
  that stays unlisted until `enabled` is turned on in `src/_data/imprints.json`
- `/list/` a reader's saved books, kept in their own browser

## Before launch

- Turn off `setupMode` in Settings.
- Put En Route's own Web3Forms key in Settings so the contact form and the manuscript form post to
  En Route's inbox. Until then both open the visitor's email app. Manuscript uploads need a paid
  Web3Forms plan (attachments are a Pro feature, one file up to 5 MB with the standard uploader).
  Send one test manuscript with the real key before launch.
- Give WordPress its own address before the domain moves (for example wp.enroutebooksandmedia.com,
  set as the WordPress and Site Address in WordPress settings), then set `WP_ORIGIN` in
  `.github/workflows/catalog-sync.yml` to it. The sync downloads from that address and points every
  cover and photo at it, so the publisher keeps signing in and publishing in WordPress as before.
  Covers are linked from WordPress, so it has to stay online.
- Point the old domain at the new site. Every current book, author, subject and collection address
  already has a redirect page here.
