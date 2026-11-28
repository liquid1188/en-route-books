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

## Moving the domain, and moving it back

The switch is a DNS change, so it can be undone the same way.

1. A week before: lower the TTL on the `enroutebooksandmedia.com` and `www` records to 5 minutes, and
   write down the current records (screenshot the DNS page). Those are the way back.
2. Give WordPress its own address and set `WP_ORIGIN` (above). Let one hourly copy run and check that
   covers and photos load from the new address.
3. Add the domain to the new host (Cloudflare Pages) and point the two records at it. Leave
   WordPress, its hosting and its plugins exactly as they are.
4. Check, in this order: the homepage, five book pages from the old site's address (`/tohisface/`
   style), the contact form, a manuscript test, the editor sign-in at `/admin/`, and the next hourly
   copy.
5. To go back: restore the records from step 1 and set WordPress's address back to the domain. With
   the short TTL most visitors see the old site again within minutes. Nothing on the WordPress side
   was removed, so it works as it did the day before.

Keep WordPress hosting paid for at least three months after the move, and raise the TTL back to an
hour once the new site has run cleanly for a week.

## When WordPress sends something wrong

- If a book that was already on the site comes back with its description, cover, purchase links,
  praise or credits emptied, the copy keeps the last good version (`retain.py`) and lists it once in
  the "Books missing details" issue.
- If many books change or disappear at once, nothing is saved (`guard.py`) and GitHub emails the
  owner. Run the workflow by hand with "Save even if many books changed" only for a change made on
  purpose.
- To undo a bad copy that did get saved: in GitHub, open the commit named "Catalog sync: ..." and
  choose Revert. The site rebuilds from the earlier data within a few minutes.
- After 50 days with no change in WordPress the workflow makes an empty commit, because GitHub stops
  hourly workflows in a repository with no commits for 60 days.
