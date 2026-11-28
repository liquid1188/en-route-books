#!/bin/bash
# Refresh the catalog data from the live En Route site. See README.md.
#   ./sync.sh            fetch, then rebuild
#   ./sync.sh --offline  rebuild from what was fetched last time
#   ./sync.sh --refetch  also download again the pages fetched as full HTML
set -euo pipefail
cd "$(dirname "$0")"
MODE="${1:-}"
mkdir -p work
LOG=work/sync.log
: > "$LOG"
run() {
  echo "== $*"
  python3 "$@" >> "$LOG" 2>&1 || { echo "Step failed. Last lines of $LOG:"; tail -n 25 "$LOG"; exit 1; }
}
if [ "$MODE" != "--offline" ]; then
  run fetch.py
  if [ "$MODE" = "--refetch" ]; then run fetch_media.py --refetch; else run fetch_media.py; fi
fi
run parse.py
run build_books.py
run build_people.py
run photos.py
run write_site_data.py
run tidy_people.py ../../src/_data/people.json
if [ "$MODE" = "--offline" ]; then run pages.py --offline; else run pages.py; fi
if [ "$MODE" = "--offline" ]; then run yt_meta.py --offline; else run yt_meta.py; fi
run retain.py
echo "Done. Summary:"
grep -E "^(cleanup|pages|yt_meta|retain|books.json|people.json|search.json)" "$LOG" | cut -c1-240
echo "Full log: scripts/catalog-sync/$LOG"
