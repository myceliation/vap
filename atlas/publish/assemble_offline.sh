#!/usr/bin/env bash
# Puts the whole site and all published map data in one folder, laid out the way the page expects when it is not
# on github.io: index.html next to data/, regions in data/regions/<id>/. Used for every offline copy.
# Usage: assemble_offline.sh <output folder>   (run from the root of the vap repository)
set -euo pipefail
OUT="$1"; OWNER="${OWNER:-myceliation}"; T="$(mktemp -d)"
mkdir -p "$OUT/data/regions"
cp index.html guide.html spores.html leaflet.min.js manifest.webmanifest icon-*.png release-key.asc "$OUT/"
for f in lifecycle.html llms.txt; do [ -f "$f" ] && cp "$f" "$OUT/"; done
git clone -q --depth 1 "https://github.com/$OWNER/atlas-data.git" "$T/core"
rsync -a --exclude .git --exclude .github --exclude README.md --exclude .nojekyll "$T/core/" "$OUT/data/"
for id in $(python3 -c "import json,sys;print(' '.join(json.load(open(sys.argv[1]))['regions']))" "$OUT/data/regions.json"); do
  git clone -q --depth 1 "https://github.com/$OWNER/atlas-data-$id.git" "$T/$id"
  rsync -a --exclude .git --exclude .github --exclude README.md --exclude .nojekyll "$T/$id/" "$OUT/data/regions/$id/"
done
rm -rf "$T"; du -sh "$OUT"
