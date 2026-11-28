# Catalog sync

These scripts read the live WordPress site (enroutebooksandmedia.com) and write the data files the
new site is built from. Nothing here runs when the site is deployed. Run it by hand when the catalog
has changed, review the diff, and commit.

## Run it

```
pip install beautifulsoup4 lxml pillow numpy "opencv-python-headless<5"
./sync.sh
npx @11ty/eleventy        # from the repo root, to build the site
```

`./sync.sh --offline` rebuilds from the last download. `./sync.sh --refetch` also downloads again
the handful of pages that are fetched as full HTML.

## What each step does

| Step | Script | What it does |
| --- | --- | --- |
| 1 | `fetch.py` | Posts, pages, categories and tags from the WordPress REST API. Books are WordPress posts. |
| 2 | `fetch_media.py` | The public page for posts the API returns unrendered, and the size table for every image. |
| 3 | `parse.py` | Each post into a record: title, byline, cover, purchase buttons, endorsements, bios, media. |
| 4 | `build_books.py` | Book records with contributors and roles, formats and prices, status, and sections. |
| 5 | `build_people.py` | One record per person: display name, roles, bio, links, books. Merges spellings of a name. |
| 6 | `photos.py` | New author photos, cropped square around the face. |
| 7 | `write_site_data.py` | Writes the files listed below, cover tints, author thumbnails and the search index. |

## What it writes

- `src/_data/books.json`, `people.json`, `categories.json`, `catalog.json`, `legacy.json`
- `src/search.json`
- `src/images/authors/` and `src/images/authors/thumbs/`

It does not touch the editorial files, which are edited by hand or in the editor at `/admin/`:
`home.json`, `featured.json`, `readinglists.json`, `series.json`, `showcase.json`, `authorsets.json`,
`about.json`, `submissions.json`, `institutions.json`, `free.json`, `videos.json`, `wcat.json`, `site.json`.

## Corrections

`overrides.json` holds every hand correction, so a sync never loses one:

- `skip`: WordPress posts that are not books.
- `books`: per-book fixes (title, byline, subtitle, language, subjects, format labels, and
  `"cover": false` where the page's first image is not a cover).
- `subjectMoves`: WordPress categories folded into a subject.
- `people`: name spellings that are the same person, display names, organizations.
- `photoSkip`: people whose photo on the live site is not a headshot.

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
