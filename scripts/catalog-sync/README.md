# Catalog sync

These scripts read the live WordPress site (enroutebooksandmedia.com) and write the data files the
new site is built from. WordPress stays the place books, authors and standing pages are edited.

## It runs by itself every hour

`.github/workflows/catalog-sync.yml` runs the sync at 23 minutes past each hour (its last step, `retain.py`, keeps a book's last good description, cover, links, praise or credits when WordPress sends one back empty), then `guard.py`, then a build and
`scripts/check-build.mjs`, and saves the result to `main` only when all of that passes and something
changed. To run it sooner, use Run workflow on the Actions tab. The two boxes there:

- **Save even if many books changed** passes `--allow` to the guard. Tick it only after a large
  change made on purpose, such as a batch of titles taken down.
- **Download the hand-built pages again** passes `--refetch`.

The guard stops a run when more than a handful of books disappear, when covers, descriptions, prices
or endorsements drop sharply, when a rebuilt page comes through empty, or when a third of the catalog
changes at once. Nothing is saved, and GitHub emails the repository owner.

Commits made by the workflow start with "Catalog sync". They are authored as the repository owner so
Vercel rebuilds for them; the committer is the Actions bot.

## Run it by hand

```
pip install -r requirements.txt
./sync.sh
python3 guard.py              # optional: the same safety check the hourly run uses
npx @11ty/eleventy            # from the repo root, to build the site
node scripts/check-build.mjs  # from the repo root
```

`./sync.sh --offline` rebuilds from the last download. `./sync.sh --refetch` also downloads again
the handful of pages that are fetched as full HTML. OpenCV 5 no longer ships the face detection
files; with it, point `HAAR_DIR` at a folder holding the two `haarcascade_frontalface_*.xml` files.

## What each step does

| Step | Script | What it does |
| --- | --- | --- |
| 1 | `fetch.py` | Posts, pages, categories and tags from the WordPress REST API. Books are WordPress posts. |
| 2 | `fetch_media.py` | The public page for posts the API returns unrendered, and the size table for every image. |
| 3 | `parse.py` | Each post into a record: title, byline, cover, purchase buttons, endorsements, bios, media. |
| 4 | `build_books.py` | Book records with contributors and roles, formats and prices, status, and sections. |
| 5 | `build_people.py` | One record per person: display name, roles, bio, links, books. Merges spellings of a name. |
| 6 | `photos.py` | New author photos, cropped square around the face. |
| 7 | `write_site_data.py` | Runs `cleanup.py`, then writes the files listed below, cover tints, author thumbnails and the search index. |
| 8 | `pages.py` | Rebuilds the old WordPress pages listed under `pages` in `overrides.json` (AI policy, courses, workshops, audio). |
| | `cleanup.py` | Called by step 7. Drops placeholder text, stale order notes and captured menus, and points every link to the old site at its new address. |
| | `guard.py` | Not part of `sync.sh`. Compares the new files with the last commit and stops an unattended run that looks wrong. |

A page fetched as full HTML is downloaded again only when WordPress reports the post was modified.
A download that comes back short stops the run before anything is written.

## What it writes

- `src/_data/books.json`, `people.json`, `categories.json`, `catalog.json`, `legacy.json`
- `src/_data/pages.json` (the rebuilt WordPress pages) and `picker.json` (the lists the editor's search boxes read)
- `src/search.json`
- `src/images/authors/` and `src/images/authors/thumbs/`

It does not touch the editorial files, which are edited by hand or in the editor at `/admin/`:
`home.json`, `featured.json`, `readinglists.json`, `series.json`, `showcase.json`, `authorsets.json`,
`about.json`, `submissions.json`, `institutions.json`, `free.json`, `videos.json`, `wcat.json`, `chaplet.json`,
`imprints.json`, `site.json`.

## Corrections

`overrides.json` holds every hand correction, so a sync never loses one:

- `skip`: WordPress posts that are not books.
- `books`: per-book fixes (title, byline, subtitle, language, subjects, format labels, and
  `"cover": false` where the page's first image is not a cover).
- `subjectMoves`: WordPress categories folded into a subject.
- `people`: name spellings that are the same person, display names, organizations.
- `photoSkip`: people whose photo on the live site is not a headshot.
- `moved`: old addresses and where each one goes on this site. Feeds the redirects and the link clean-up.
- `pages`: old WordPress pages to rebuild here, with the new address and title for each.

`first-draft-authors.json` is the author list from the first draft of this site. It keeps those
photos and links, and lets old author addresses redirect to the new ones.

## Rules the scripts follow

- A price, format or edition is shown only when the live page states it. Nothing is guessed.
- A file link is a free book only when its button says free. Press kits, posters and samples go to
  the book's links instead.
- The cover is the first image on the page that is named as a cover or is upright. A "coming soon"
  image is not a cover.
- Fundraising and payment links (GoFundMe, PayPal and the like) are left out until the publisher
  confirms them for the new site. Books sold through a PayPal form link to their page on the current
  site instead.
- Covers stay on the WordPress server for now and are linked from there, with the sizes WordPress
  already makes. Moving them is a launch task.

`work/` holds downloads and caches. It is not committed.
