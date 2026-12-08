# AGENTS.md — notes for software agents working with this repository

This file is for AI agents and other programs that read, reuse or extend this project. People should start at
https://myceliation.github.io/vap/ instead. The site also has a short pointer at `/vap/llms.txt`.

**Keep this file current.** Any agent that changes the structure, the data format, the build order or the
publishing steps updates the matching section here in the same change, and adds a line to the change log at the
end. Last updated: 2026-12-07.

## What this is

**Decay Atlas**: a map of abandoned, closed, ruined, demolished and contaminated places from Maryland to Maine and
Quebec to Nova Scotia (about 150,000 places), with a theoretical "refuge rating" for each place. The rating is
analysis only, never permission to enter. The map is one static HTML page (Leaflet plus a custom canvas dot layer)
on GitHub Pages; the data is served from separate repositories so each stays under GitHub Pages' 1 GB limit.

It began as the **NJ VAP Archive** (municipal vacant and abandoned property lists obtained by OPRA requests); that
older page is kept in `archive/`, and its records appear on the map's "VAP records" tab.

## Rules that come with the project

- Do not publish private owners' names, and do not build anything that targets a private person.
- Do not map active weapons storage (police or military armories in use).
- Refuge ratings stay labelled as analysis only. Every place card says to verify before entering.
- Keys and secrets live in `data/raw/_keys/` (git-ignored). Never commit them.
- Harvested Reddit, news, search and crawl material stays local (git-ignored); only titles and links are kept,
  never usernames.
- Search-engine and site scraping happens only in the user-run tools in `atlas/scripts/` (they obey robots.txt,
  back off and stop when refused; no CAPTCHA solving, no proxy rotation).
- Writing: plain English, Wikipedia Manual of Style and federal plain-language style. The page design is a simple,
  early-web style: strong type, whitespace, no clutter.
- Automation runs on GitHub Actions or the owner's PC, not through an AI service.
- License: code, design and original writing are under the Viral Public License (`LICENSE`); third-party map data keeps its own license (`NOTICE.md`: OpenStreetMap ODbL, Overture CDLA, Foursquare Apache 2.0, Wikipedia CC BY-SA). New work by the owner goes out under the VPL.

## Repository layout (github.com/myceliation/vap)

| Path | What it is |
|---|---|
| `index.html` | The whole map page: HTML, CSS and JavaScript in one file. Published as the site root. |
| `guide.html` | How to check a place before going (satellite, Street View, records). |
| `spores.html` | Downloads page: offline copies, checksums, PGP signature, build records, source links. |
| `lifecycle.html` | Interactive life cycle of a property (use, abandonment, decay stages, outcomes, back to ground). |
| `sw.js`, `manifest.webmanifest`, `icon-*.png` | Installable web app and "Save for offline use". |
| `release-key.asc` | Public PGP key that signs `SHA256SUMS` of the downloads. Fingerprint 4CF6 2265 67B3 824A 73E9 CDB2 CC59 874B 1061 98ED. |
| `archive/` | The earlier NJ VAP Archive page. |
| `data/` | VAP archive data (`data/raw/` is local only and git-ignored). |
| `atlas/scripts/` | Build scripts for the map data (Python) and the user-run harvest tools. |
| `atlas/inputs/` | Hand-made inputs, e.g. `checked_places.json` (places checked by hand against news or listings). |
| `atlas/publish/` | Workflow files and launchers. `push_to_github.bat` copies the `.yml` files into `.github/`. |
| `atlas/android/` | The Android app: one Java file (a WebView that serves the bundled site), manifest, `build_apk.sh` (no Gradle). |
| `push_to_github.bat` | The owner's publish script (Windows): commits, publishes map data repos, pushes, starts the builds. |

## Data repositories and file format

Map data is published as separate repositories with their own Pages sites:
`myceliation/atlas-data` (New Jersey and nearby counties, the "core") and `myceliation/atlas-data-<id>` for each
region listed in `regions.json` of the core (for example `ne`, `ny`, `pa`, `md`, `ca`). On github.io the page reads
`/atlas-data/`; anywhere else (offline copies) it reads `data/`, with regions in `data/regions/<id>/`.

Each data folder holds:

- `meta.json` — `meta` with category list `cats` ([key, label]), `states`, `cond` (conditions), `tiers` (rating
  names), `lp` (location precision), `size`, `tt` (town trend), `counties` ([{n, st, ...}]), `bounds`, `built`;
  plus the cell index and the column layout of `pts.bin`.
- `pts.bin.gz` (and `pts.bin`) — every place as fixed-width little-endian columns, in this order: `lat` i4 and
  `lon` i4 (degrees × 1e5), `c` u1 category, `s` u1 recorded state, `cd` u1 condition, `lp` u1 precision, `r` u1
  rating tier, `rs` u1 rating score 0–100, `sz` u1 size, `tt` u1 town trend, `k` u2 county index, `li` u2 label
  index, `j` u4 index in the county detail file. Rows are sorted by 1-degree cell.
- `n/<lat>_<lon>.json` — names and short descriptions per 1-degree cell, `[[name, description], ...]` in row order.
- `d/<county>.json` — full details per county: id `i`, details `x` (free-form key/value), source `src`, Wikipedia
  `w`, Wikidata `q`, rating factors `rf`, and more.
- `files.json` — every data file and its size (used by "Save for offline use" and the offline builds).
- `base*.json`, `lines*.json`, `b/`, `l/` — the drawn base map and abandoned lines. Every list of [lat, lon] pairs is stored as an encoded polyline string `"~<decimals><code>"` (Google's Encoded Polyline Algorithm); the page's `unpoly()` decodes them. `st/` (streets) stores delta-encoded integers.

Place ids (`i`) are stable across rebuilds where the source has ids: `n123`/`w123`/`r123` OpenStreetMap,
`ov…` Overture, `fsq…` Foursquare, `nces…` NCES schools, `cur…` hand-checked, `news…` news or search hits,
`lst…` shared explorer lists, `wk…` wrecks and yards, `rd…` Reddit town-level reports.

## Building the data

Run from the folder that holds `scripts/`, `raw/` and `site/` (on the owner's PC: `atlas/`). Core first, rated,
then the regions, then shared steps:

1. Core: `add_extra → add_layers → add_lists → add_tocks → add_15c → add_status → name_unnamed`, then `rate.py`.
2. Regions: `ne_regions.py`, then `name_unnamed.py` on each region file.
3. All files: `add_reddit.py`, `add_writeups.py`, `fetch_lost_collections.py apply`, `fetch_reports.py apply`, `tidy.py` (clear camp categories, merge duplicate records), then `rate.py` / `ne_rate.py`.
4. `town_trends.py apply`, `split_data.py`, `make_lod.py` and `tile_base.py` for regions, `polyencode.py` on each data folder, `files_index.py`.

`build_all.sh` is the monthly GitHub Action version for the core. Fetchers (`fetch_*.py`, `ne_*.py`, `osm_*.py`,
`overture_*.py`) write to `raw/` and are rerun as needed. Each script has a docstring with its sources.

Main sources: OpenStreetMap (Overpass mirror `maps.mail.ru/osm/tools/overpass/api/interpreter`), Overture Maps
places (`operating_status = permanently_closed`), Foursquare OS Places (`date_closed`, needs a free Hugging Face
token), Wikipedia and Wikidata, EPA (Superfund, brownfields, water systems), USGS mineral sites, NCES closed
schools, CMS closed hospitals, FDIC closed bank branches, NJ DEP land use, Census population estimates, state
tax-sale and demolition lists, and the harvest tools below.

## User-run harvest tools (`atlas/scripts/`, run on the owner's PC)

`urbex_harvest.py` is one window that runs these steps with status lights:
`reddit_archive.py` (Arctic Shift and PullPush archives, no account), `news_scan.py` (WordPress search on ~600
regional outlets), `search_sweep.py` (every class in `search_classes.txt` × every county through search engines),
`link_crawl.py` (follows result pages out to small blogs and collections, layer by layer, until relevance dies
out). Outputs go to `reddit/`, `news/`, `search/` and `crawl/` beside the scripts and are copied to `raw/` for the
builders. `search_classes.txt` is `tier|label|synonyms`; the label is the progress key.

## Collections, backtest and leads

- `fetch_lost_collections.py`: museums (IMLS 2018 list), historical societies, libraries, archives, galleries and other
  collection-holding organisations whose IRS exemption was revoked or that dropped off the IRS exempt list. These are
  leads, not map places (the IRS address is often a volunteer's home): names go to `collection_leads.txt` for the
  sweep, and `apply` adds an "Organisation" detail to matching map places.
- `backtest.py`: ground truth is the owner's explorer-list pins (checked by satellite, on site and in person). It
  reports how many the automatic sources find (26% on 2026-11-28; 60% of misses are spots with no business listed,
  i.e. houses and land), by kind and county, keeps `raw/backtest_history.csv`, and writes `backtest_boost.txt`
  (kinds and counties the sweep runs first) and `backtest_leads.txt` (missed pins searched by name).

## Corrections from users

The map keeps each person's notes in their browser (`localStorage`, key `decay.notes`), which survives app and
download updates. A note has a status, free text and tags (`TAGS` in index.html: barriers, visibility, hazards,
activity, land, what I did — descriptive only). Notes export as JSON, GPX, KML or browser bookmarks; other people's
exported files can be subscribed to by URL (`SUBS`, cached in `decay.subsCache`, refreshed daily) and show on cards. "Send as a correction" opens the GitHub issue form `.github/ISSUE_TEMPLATE/correction.yml`
(fields `place_id`, `place_name`, `coordinates`, `status`, `evidence`, `how`). The workflow `reports.yml` posts
checks for the reviewer (account age, report volume, other reports on the place, links). Only the owner's
`approved` label counts; `fetch_reports.py` reads approved issues at the next rebuild and changes the place's
condition and adds a "Reported" line. Nothing is ever deleted by a report.

## Publishing and offline copies

- `pages.yml` publishes the site on every push to `main` (separate build and deploy jobs, deploy retried once).
- `offline.yml` builds the Android APK, Windows zip, Mac DMG and Linux tar.gz from the published data, writes
  `SHA256SUMS`, signs it (`SHA256SUMS.asc`), records GitHub artifact attestations, moves the `offline` tag to the
  build commit and uploads everything to the `offline` release. Secrets: `ANDROID_KEYSTORE_B64`,
  `ANDROID_KEYSTORE_PASS`, `RELEASE_GPG_KEY`, `RELEASE_GPG_PASS`.
- The Mac and Linux copies use `atlas/publish/serve/` (a small Go static server on localhost:8765–8790); Windows
  uses `serve.ps1`. The Android app serves the site from `https://appassets.androidplatform.net/`.

## Page internals worth knowing

`index.html` keeps state in `F` (filters; arrays per chip group), draws all places in one canvas pass
(`drawDots`, colour from `fillOf` by `F.mode`: cat, tier, cd, sz, tt, lp, st), loads names per cell and details
per county on demand, and saves settings under `decay.*` in localStorage. Skins live in `SKINS` (CSS variable values) plus `:root[data-skin=…]` CSS rules for type and furniture; documented traditions: NPS Unigrid, USGS topographic, Sanborn fire insurance, swisstopo, Ordnance Survey, astronomy red, lamplight. `LOWP` (low-power) turns off high-density canvas and halos; it is on by default for TV browsers. `window.__da()` returns the internal
state for checking from the console. Links of the form `#lat,lon,zoom` open the map there.

## Change log

- 2026-11-28: Downloads page (spores.html) with Mac and Linux builds, checksums, PGP signature and attestations;
  phone fixes (safe areas, card above map controls, list kept while looking at places); colour dots by any field,
  solo-tap filter chips, skins; notes and correction reports; route tool; life-cycle page; camps, lodges, clubs
  and field-station classes; Foursquare closed places; link crawler and write-up matching; this file.
- 2026-11-28: License changed from MIT to the Viral Public License; NOTICE.md lists the data licenses.
- 2026-11-28: Map-tradition skins (Unigrid, USGS, Sanborn, Swiss, OS), lamplight and astronomy-red low-light skins, true-black dark, Okabe–Ito colour-blind option, low-power mode auto-on for TVs.
- 2026-11-28: Base-map and line files written as encoded polylines (polyencode.py); about 4x smaller raw, 40% smaller compressed.
- 2026-11-28: Collections category (museums, libraries, archives); lost-collections leads; religious-building classes; backtest against explorer lists; note tags, GPX/KML/bookmark export and list subscriptions; Boyd's maps and NJ Pine Barrens forum seeds for the crawler.
- 2026-11-28: Seasonal skin and hidden "found" skins (Spore print, Mycelium, Saprotroph; unlock rules in FOUND/unlocked()); crawler reads GPS-forum coordinates (N39 51.400 W74 20.260) with the place name before them, scores forum URLs, seeds include the NJ Pine Barrens forum, UER, Forgotten NJ, Opacity, Abandoned Rails and Boyd's GPS File Depot maps; sweep adds an "old forums" search per county.
- 2026-11-28: tidy.py (youth / campground / resort categories clarified, ~2,500 duplicate records merged in the core); closed nursing homes from CMS iQIES (provider type 20); sports grounds, unfinished buildings and disused towers classes; Reddit posts and comments give a dated "state mentioned" line; relief (USGS and NRCan hillshade, USGS contours) per skin; Python readers of base-map files use polyencode.load().

### 2026-11-29
- New category `nightlife` (index 38, colour `--c38`): closed bars, lounges, nightclubs, dance clubs, strip clubs and adult venues. Sources: Overture closed listings (add_layers.py marks them `_night`, add_status.py moves them once the category exists, so older category indexes do not shift), OSM lifecycle tags (`disused:`/`abandoned:`/`was:` amenity=bar|pub|nightclub|stripclub|biergarten|casino|swingerclub|love_hotel|brothel|music_venue, shop=erotic) in fetch_more_classes.py, and NY State Liquor Authority surrendered licenses with no active license at the same address (fetch_liquor.py, data.ny.gov 6dg3-2z7i and 9s3h-dpkz). Only trade names are kept, never licensee names. Not yet checked whether NJ ABC, PA PLCB or the New England states publish closed-license open data.
- Region files now carry the same category list as the core (they lacked `collection`); category indexes match everywhere.
- Harvest app: two new steps, "Website checks" (site_check.py: one home-page request per site, robots.txt obeyed, 1 s per host, Wayback last-capture date; cache in atlas/scripts/sitecheck/results.json, targets.json written by each build) and "Documents" (fetch_docs.py: downloads docs_wanted.txt entries, keeps them only if they really are PDFs). build_all.sh applies the website results before tidy.py.
- API keys: all of the owner's keys are in the shared private file %USERPROFILE%\Documents\Claude\api-keys.json (never commit). Scripts read them with atlas/scripts/keys.py: key("DPLA_KEY"), key("DATA_GOV_KEY") (api.data.gov: NPS, Smithsonian, GovInfo, Congress.gov, College Scorecard, FBI Crime Data, openFDA, EIA), key("CORE_KEY"), key("MINDAT_KEY"), key("NATIVE_LAND_KEY"), key("HF_TOKEN") (Foursquare via Hugging Face; slot empty). data/raw/_keys keeps only the release-signing and Android keystore secrets.
- Gmail OPRA replies: thread list is built by date windows (no page token); progress in data/raw/vap_mail_2026/pending.json. Code-violation and unsafe-structure lists go on the VAP layer labelled as such, not as VAP listings.
- 2026-11-29 (later): new sources. fetch_public_extra.py (no key): USGS GNIS "(historical)" features (former settlements, forts and batteries, reservoirs, canals, ferries; 1,119) and FHWA National Bridge Inventory bridges closed to all traffic (535). fetch_keyed.py (PC only, keys from api-keys.json): Mindat mines, quarries and prospects (2,871) and Native Land territory outlines (131). patch_extra.py adds them (one region file per row, duplicates within 60-300 m become an "Also recorded as" line) and puts a "Traditional territory" line on every card. The project folder moved to Documents\Claude\Projects\vap-pipeline (junction left at Documents\vap).
- 2026-11-30: "Is it still what the map says" check. reuse_check.py (build step before rate.py) compares every place with Overture open listings and building outlines (fetch_near_buildings.py -> data/raw/overture/near_buildings.parquet): same name open within 150 m (single shared word: 60 m and same kind of place), a building-type business open within 35 m (70 m for big sites), or no building outline within 30 m. Results go on the card ("Now at this spot", "Building check"); unverified places get one of three new conditions, which show as filters. Hand-checked conditions are never changed. rate.py/ne_rate.py treat the new conditions like "Active" or "Partly demolished".
- Life-cycle page: tree diagram of every stage and path, and "on the Decay Atlas now" counts and examples per stage from lifecycle_places.json (lifecycle_places.py, build step).
- Town lists: read_lists.py (harvest step "Town lists") reads data/raw/vap_mail_2026, uses <file>.ocr.txt sidecars or Docling for scans, labels list type (VAP, foreclosure registry, code violation, unsafe structure, water shut-off, state code notice), fills NJ municipal codes (nj_munis.json), geocodes with the Census batch geocoder and appends to data/properties.csv with a list_type column. The map's VAP pane has a toggle per list type.
- Historic records: history_links.py (harvest step) looks up DPLA and Smithsonian records for named places (targets from history_targets.py, best-rated first), keys from api-keys.json; build applies them as a "Historic records" card line. Web addresses on cards are now links.
- 2026-11-30 (later): all 234 OPRA reply threads are downloaded (vap_mail_2026, 233 files incl. .ocr.txt sidecars); VAP layer 10,820 records, 10,160 mapped. Hidden looks: see PRIVATE_NOTES.md on Guy's PC (not published).
- 2026-12-05: map page controls are now tabs (Find and list, Filters, Layers, Saved/route/notes, Map style, Offline) built by the second script in index.html; the main script is a { } block and exposes window.ATLAS (F, META, SITES, NOTES, SAVED, HIDP, PK, applyFilter, select, detail, names, SKINS ...) for it. "What it was" chips are grouped (tap a group heading to turn the group on or off); press-and-hold or right-click a chip shows only that kind. Skins have a swatch grid. Press-and-hold (or right-click) a place in any list opens an action sheet: save, show, note, quick "still abandoned / gone / in use", hide from map, copy coordinates, directions. Saved places and hidden places are kept per device in localStorage (decay.savedP, decay.hidP) keyed by "lat,lon" to 5 decimals; saved places export as text or GPX.
- 2026-12-05: new categories shop (bookstores, video, game, record and collector shops, flea markets), theatre (theaters, cinemas, drive-ins) and daycare; adult stores go to nightlife. Sorting lives in atlas/scripts/kinds.py (used by add_layers.py, ne_regions.py, fetch_more_classes.py; add_status.py adds the categories). New harvest step "Closed theaters" (cinema_treasures.py: Cinema Treasures state lists, closed and demolished, robots.txt allows, 3 s between pages) writes atlas/scripts/theaters/cinema_treasures.json (git-ignored); build_all.sh copies it to raw/theaters and add_status.py / ne_regions.py add it as theatre places. MapUrbex was checked and not used: its places are sold behind a paywall and the public pages carry no locations.
- 2026-12-05: lifecycle.html shows the chosen stage's phase, next stages with their odds, the stage it came from, a coloured path ribbon, and a "see one on the map" button.
- 2026-12-07: atlas/scripts/retag.py re-sorts places in the built data (atlas/data and atlas/regions/*) by label and name through kinds.recat(): rewrites the category byte in pts.bin(.gz), adds categories to meta.json, reruns files_index.py. Idempotent; last step of build_all.sh. New categories cafe, warehouse, lab; collection and nightlife now gather their kinds from business, closedbiz, building, civic, recreation, institution and amuse (industry gives up only warehouses and labs). fetch_more_classes.py also asks OSM for disused warehouses, research institutes and observatories. First run moved 3,008 places. Backup of the files it changed: data/raw/retag_backup_2026-12-07 (git-ignored).
