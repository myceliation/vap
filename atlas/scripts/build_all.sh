#!/usr/bin/env bash
# Rebuild the Decay Atlas data from scratch. Run from the repo root; work happens in atlas_work/.
set -euo pipefail
ROOT=$(pwd); W="$ROOT/atlas_work"; mkdir -p "$W/site/data" "$W/scripts"
cp atlas/scripts/*.py atlas/scripts/*.txt "$W/scripts/"; mkdir -p "$W/tools"; cp atlas/scripts/site_check.py "$W/tools/"; cd "$W"
python scripts/fetch.py             # OSM decay features in 0.5° tiles (fetch2.py logic)  -> raw/w
python scripts/region.py            # needs raw/counties_wide.json and raw/base_adminrel.json
python scripts/fetch_base2.py       # basemap layers -> raw/b
python scripts/fetch_ref.py         # towns, springs, streams -> raw/r
python scripts/wiki.py cats scripts/cats.txt || true
python scripts/fetch_campgrounds.py # campgrounds -> raw/cg
python scripts/fetch_sources.py     # EPA, NJDEP, FUDS, ZIP centroids
python scripts/osm_names.py         # every camp/resort-named OSM feature (for exact pins)
python scripts/geocode_pws.py       # Nominatim name+town lookup of closed EPA camp/resort water systems (cached)
python scripts/overture_closed.py   # Overture Maps places marked permanently closed
python scripts/overture_open.py     # all Overture places, for the open/closed cross-check
python scripts/wikidata_decay.py    # Wikidata demolished / closed / ruined places
python scripts/osm_graves.py        # burial grounds
python scripts/osm_military.py      # military relics and Nike sites
python scripts/osm_classes.py       # mills, kilns, mines, dams, gardens, arboretums, landfills, ski areas, lookouts, drive-ins, more
python scripts/nj_dev_change.py     # NJDEP land use: developed land that went back to field, brush or forest
python scripts/njdep_layers.py      # NJ demolished historic properties, landfill extents, Brownfield Development Areas
# streets.py (bundled street tiles) is only for offline previews; the published site uses OpenStreetMap tiles at street zoom
python scripts/fetch_15c.py         # NJ public parcels with buildings (MOD-IV class 15C)
python scripts/fetch_ny_public.py || true   # NY public parcels with buildings (NYS tax parcels; public owners only)
python scripts/fetch_lists.py       # shared explorer lists (Google Maps lists; Earth export kept in atlas/inputs)
python scripts/retired_plants.py    # EIA-860 retired and partly retired plants via PUDL
python scripts/fetch_status.py      # city vacancy, condemnation and demolition records (Philadelphia, New York, Pittsburgh, Baltimore)
python scripts/warn_nj.py           # NJ WARN closing notices, matched to places
python scripts/news_scan.py --out raw/news || true  # local news reports (WordPress search APIs), Census geocoder
python scripts/fetch_more_classes.py || true  # caves, castles, closed rinks, play centers, water parks, gyms, rec centers (OSM, Wikidata)
python scripts/fetch_bunkers.py || true       # bunkers (OSM) and a slow Wikidata retry
python scripts/fetch_civic.py || true         # FDIC closed bank branches, former civic buildings, lodges, abandoned tunnels
python scripts/town_trends.py fetch || true
python scripts/fetch_reports.py fetch || true   # owner-approved corrections sent from the map
python scripts/fetch_lost_collections.py || true   # museums, societies, libraries whose organisation ended (leads)
python scripts/fetch_closed_facilities.py || true  # NCES closed public schools, CMS closed hospitals
python scripts/fetch_liquor.py || true
python scripts/fetch_public_extra.py || true   # USGS GNIS historical features, FHWA closed bridges
mkdir -p raw/mindat raw/nativeland raw/overture raw/theaters; cp "$ROOT/atlas/scripts/theaters/cinema_treasures.json" raw/theaters/ 2>/dev/null || true; cp "$ROOT/data/raw/overture/near_buildings.parquet" raw/overture/ 2>/dev/null || python scripts/fetch_near_buildings.py || true; cp "$ROOT/data/raw/mindat/localities.json" raw/mindat/ 2>/dev/null; cp "$ROOT/data/raw/nativeland/territories.json" raw/nativeland/ 2>/dev/null   # from atlas/scripts/fetch_keyed.py (run on the PC; keys stay there)     # New York surrendered bar, club, cabaret and hotel liquor licenses (data.ny.gov)
python scripts/fetch_wrecks.py || true  # ship wrecks and hulks, railcars, junkyards, drive-ins, airfields, piers, canals, dams, ski lifts, towers   # Census town populations 2000-2023 for the shrinking-town filter
python scripts/parse_lists.py       # Carnegie libraries, NELSAP ski areas, former NJ malls
python scripts/overture_bigbuildings.py  # building footprints over ~1,000 m2 for the size rating
python scripts/osm_orchards.py      # orchards (abandoned tags; others kept only on protected land)
python scripts/nj_orchard_change.py # NJDEP land use: orchard land that went back to field, brush or forest
python scripts/build.py && python scripts/build_base.py
cp site/data/sites.json raw/sites_unrated.json
python scripts/geocode_curated.py && python scripts/add_extra.py && python scripts/add_layers.py && python scripts/add_lists.py && python scripts/add_tocks.py && python scripts/add_15c.py && python scripts/add_status.py && python scripts/town_trends.py apply site/data/sites.json && { [ -f raw/reddit/reddit_posts.csv ] && python scripts/add_reddit.py site/data/sites.json || true; } && python scripts/add_writeups.py site/data/sites.json && python scripts/fetch_lost_collections.py apply site/data/sites.json && python scripts/fetch_reports.py apply site/data/sites.json && python scripts/patch_extra.py site/data/sites.json && { mkdir -p raw/history; cp "$ROOT/atlas/scripts/history/results.json" raw/history/ 2>/dev/null; cp "$ROOT/atlas/scripts/history_links.py" "$ROOT/atlas/scripts/keys.py" scripts/ 2>/dev/null; python scripts/history_links.py apply site/data/sites.json || true; } && { mkdir -p raw/sitecheck; cp "$ROOT/atlas/scripts/sitecheck/results.json" raw/sitecheck/ 2>/dev/null; python tools/site_check.py targets site/data/sites.json --overture raw/overture/all.parquet && python tools/site_check.py apply site/data/sites.json || true; } && python scripts/tidy.py site/data/sites.json && python scripts/reuse_check.py site/data/sites.json && python scripts/rate.py && python scripts/name_unnamed.py site/data/sites.json && python scripts/split_data.py && python scripts/lifecycle_places.py site/data/sites.json && cp site/lifecycle_places.json "$ROOT/" && python scripts/history_targets.py site/data/sites.json "$ROOT"/atlas/regions_work/*/sites.json 2>/dev/null; mkdir -p "$ROOT/atlas/scripts/history"; cp raw/history/targets.json "$ROOT/atlas/scripts/history/" 2>/dev/null; true 
python scripts/make_lod.py          # coarse basemap for the region view; pre-simplified full basemap
python scripts/tile_base.py         # full-detail basemap cut into 1-degree cells, loaded only when zoomed in
python scripts/polyencode.py site/data   # coordinates as encoded polylines: base map files about 4x smaller
python scripts/backtest.py site/data/sites.json || true   # how many explorer-list places the sources find; writes raw/backtest.md
export VAP_CSV="$ROOT/data/properties.csv"; python scripts/vap_parcels.py && python scripts/vap_addr_parcels.py && VAP_CSV="$ROOT/data/properties.csv" python scripts/build_vap.py
cp -r site/data/. "$ROOT/atlas/data/"   # meta, pts.bin(.gz), n/ (names), d/ (details), b/ and l/ (basemap cells)
rm -f "$ROOT/atlas/data/sites.json"     # old single-file format, no longer used
mkdir -p "$ROOT/atlas/scripts/sitecheck"; cp raw/sitecheck/targets.json "$ROOT/atlas/scripts/sitecheck/" 2>/dev/null || true   # for the harvest app's website checks
python "$ROOT/atlas/scripts/retag.py"   # sort museums, cafes, warehouses, labs, shops, theaters and daycares under their own chips (core and regions)
python scripts/files_index.py "$ROOT/atlas/data"   # file list for "Save for offline use" and the offline builds
