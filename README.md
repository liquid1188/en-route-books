# En Route Books and Media

The website for En Route Books and Media. A static site built with Eleventy. While `setupMode` is on
in `src/_data/site.json` it is a design proposal: it shows a banner saying so and asks search engines
not to list it.

Preview: https://en-route-books.vercel.app (redeploys on every push to `main`).

## Build

```
npm install
npx @11ty/eleventy            # writes _site/
npx @11ty/eleventy --serve    # local preview
node scripts/check-site.mjs   # behaviour checks against _site/ (needs Google Chrome)
```

## Where things live

| What | Where |
| --- | --- |
| Catalog data (books, people, subjects, search index) | `src/_data/books.json`, `people.json`, `categories.json`, `catalog.json`, `src/search.json` |
| Editorial choices (homepage, reading lists, series, page text) | the other files in `src/_data/`, editable at `/admin/` |
| Page templates | `src/*.njk`, shared pieces in `src/_includes/` |
| Styles and behaviour | `src/css/style.css`, `src/js/site.js` |
| Old addresses that redirect | `src/_data/redirects.js` |
| Catalog sync from the current WordPress site | `scripts/catalog-sync/` (see its README) |

The catalog files are written by the sync. Do not edit them by hand. Corrections go in
`scripts/catalog-sync/overrides.json` so the next sync keeps them.

## Pages

- `/` homepage, `/books/` searchable catalog, `/books/<slug>/` one page per title
- `/authors/` directory, `/authors/<slug>/` one page per author, editor, translator or illustrator
- `/category/<slug>/` subjects, `/collections/` reading lists, `/series/` multi-volume works
- `/new/`, `/awards/`, `/free/`, `/media/`, `/radio/`
- `/about/`, `/submissions/` (for authors), `/institutions/` (wholesale and the Seminary Partnership), `/contact/`
- `/list/` a reader's saved books, kept in their own browser

## Before launch

- Turn off `setupMode` in Settings.
- Put En Route's own Web3Forms key in Settings so the contact form posts to En Route's inbox.
  Until then the form opens the visitor's email app.
- Move cover and media files off the WordPress server, or keep that server reachable. Covers are
  linked from it today.
- Point the old domain at the new site. Every current book, author, subject and collection address
  already has a redirect page here.
