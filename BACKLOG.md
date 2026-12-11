# Decay Atlas + VAP backlog

Everything requested in the Decay Atlas chat (26 Nov 2026), with status. "Done" means built and on the map or in this repo.

## Done

- Decay Atlas map: NJ plus two rings of counties (58 counties), drawn basemap, filters, search, random place, place cards with satellite / Street View / Mapillary / OSM links.
- Refuge rating (water, cover and isolation, supply distance, shelter, hazards) for every non-residential atlas site; colour-by-rating mode; rating-sorted list.
- Researched sites (about 75) with condition, notes and sources; research-report corrections applied (Buck Hill, BASF, Roche ON3, Merck Kenilworth, Sanofi HQ, Merck Whitehouse, Topanemus, Kittatinny, Pines, Powerhouse, Pahaquarra, Clementon, Atlantic Club, Burlington County College Pemberton, Woodbridge DC).
- Former youth camps: researched camps; NJ Scout Museum Boy Scout and Girl Scout camp lists (town-level); EPA deactivated camp water systems.
- Campgrounds layer (OpenStreetMap, active, private and former) with EPA public-water-system matches.
- Land trust preserves (OpenStreetMap operators).
- Hazards from official data: NJDEP Known Contaminated Sites, Army Corps FUDS.
- Location-precision filter (exact / town / ZIP) and condition filter.
- Legal flags (utility property, critical infrastructure) shown as NO ENTRY warnings without hiding the site.
- Urbex Harvest app (atlas/scripts/urbex_harvest.py): Reddit API + Brave Search API + YouTube Data API (channel uploads, coordinates from descriptions), CSV output. Ready to run.
- Closed business listings from Overture Maps (8,125) as their own category; Wikidata demolished/closed/ruined places (728 added, 67 merged).
- Former Wyeth/Pfizer lab (865 Ridge Road) and former Central NJ Council office (4315 US-1), pinned to tax parcels.
- VAP OPRA property records as a documentation-only layer with an on/off switch.
- Name-based pinning of town- and ZIP-level camps to Nominatim and OSM named features.
- VAP: Decay Atlas tab; refuge block in Northeast popups (reads data/ne/refuge.json); Northeast rater using full-geometry inputs (scripts/fetch_ne.py, prep_ne.py, rate_northeast.py).

- Finer categories (25): brownfields; mines and quarries; power and utilities; hospitals and asylums; schools; churches; prisons and civic buildings; amusement parks, zoos and venues; farms; houses and mansions; burial grounds (1,855); military relics (985, 72 Nike-related).
- VAP records as their own tab in the atlas. All 2,392 parsed records checked against the request tracker; 2,305 mapped (69 newly placed from NJGIN tax parcels). Tax details on each card; 93 flagged as larger houses. Owner names left out.
- Conditions folded: operating, reopened, reused and listed open all count as "Active". User status reports applied with dates (Camp Lou Henry Hoover, Camp Deeny Riback, Harbor Hills Day Camp; YMCA Camp Carr folded into Camp Buck).
- Mansions and estates as their own category, separate from houses and from campuses.
- Northeast refuge ratings from full-geometry inputs: 54,583 places rated, 0 tiles missing (data/ne/refuge.json).

- Abandoned and possibly abandoned orchards: 792 NJ parcels of former orchard, vineyard or nursery land now old field, brush or forest (NJDEP land-use change 1995–2012); OSM orchards tagged abandoned or on protected land; closed fruit-farm listings.
- Closed businesses: a closed listing becomes Active only when exactly one open business of the same kind is listed at the same full address (1,249); looser matches are card notes. Temporarily closed listings dropped (mostly off-season).
- EPA water-system records: Active when pinned to a current OSM feature, or when a same-name open listing is within 8 km of a ZIP-only club or hotel (moved to the listing).

- More classes (26 Nov, afternoon): NJDEP Known Contaminated Sites (12,613) and EPA Superfund NPL (300) as their own category; EPA ACRES brownfields (1,540) and NJDEP Brownfield Development Area parcels (976); NJDEP landfills with acreage (412); dams in poor or unsatisfactory condition, not operating normally, or built before 1900 (443, National Inventory of Dams); NJ historic properties recorded as demolished (8,059); developed land that went back to field, brush or forest (4,540, NJDEP land-use change 1995–2012); about 6,000 OSM features: mills, mill races, dams and weirs, kilns and furnaces, charcoal hearths, adits, manors, historic houses and farms, gardens and arboretums, landfills, ski areas, fire lookouts, drive-ins, water towers, silos, barns, wrecks.
- Size rating (Small, Medium, Large, Huge, unknown) from the largest Overture building footprint at the spot and site acreage; Size filter and card line.
- Data split for speed: core.json (1.3 MB compressed) loads first; one detail file per county loads when a card opens.

- Found by searching (27 Nov): retired power plants from EIA-860 via PUDL's open Parquet copy (69 over 5 MW); former and demolished Carnegie libraries (15, Wikipedia lists); lost ski areas (15, NELSAP NJ and NY pages); former NJ malls (25, Wikipedia). BOMARC accident site and Iona Island relabelled with history and cleanup status.
- Area tool: draw a box, circle or freeform shape; lists every place inside grouped by type, condition, refuge tier, size, county or precision, ranked by rating; CSV download and plain-text copy; works on the VAP tab too.

- Navigation (27 Nov): scale bar in metres and feet; coordinate readout with nearest street name; my-location button; street-level layer (roads, tracks, trails) loading in 0.25-degree tiles at zoom 14 and closer. Street tiles are 72 MB uncompressed (22 MB compressed): commit them separately or let the monthly workflow build them.

- 27 Nov: faster map. Places are drawn in one canvas pass; coarse basemap at region scale (base_lo.json, lines_lo.json); rotation removed. Panning the whole region went from about 2.4 s of freezing per drag to about 0.45 s on a slow phone.
- 27 Nov: shared explorer lists. Three shared Google Maps lists and the "bandos but forever" Google Earth project (563 pins, 551 spots): 129 matched existing places, 362 added as "Explorer list finds (unverified)", 60 outside the region kept for the Northeast build. fetch_lists.py re-downloads the Maps lists monthly; the Earth export is atlas/inputs/earth_list3.tsv (re-export from Earth with File, Export as KML file when the project changes).
- 27 Nov: Tocks Island takings. Every house symbol on the last pre-takings USGS 1:24,000 maps (1944-1965 editions of Flatbrookville, Culvers Gap, Lake Maskenozha, Bushkill, Milford, Portland, Stroudsburg, Edgemere) inside the Delaware Water Gap boundary: 1,464 buildings, 1,273 now gone (no footprint within 35 m), 133 still standing, 58 matched existing places. Scripts topo_buildings.py and add_tocks.py; input atlas/inputs/tocks_topo.json.
- 27 Nov: Class 15C public property with buildings (NJ). 16,935 parcels fetched; 3,378 mapped whose facility name points to an idle building (594 tax foreclosures, 259 listed vacant, 83 renewal or buyout, 1,156 public houses, 401 farm or open-space parcels with buildings, 225 commercial, 150 old or historic, 510 with no stated use); 353 matched existing places. Scripts fetch_15c.py and add_15c.py.

- 27 Nov: hosting structure for the Northeast. Places are packed columns (pts.bin.gz, 0.58 MB for 65,218 places; unpacked in the browser), names load per 1-degree cell (n/), details per county (d/), the full basemap per 1-degree cell (b/, l/) only when zoomed in. Street detail on the live site comes from OpenStreetMap tiles at zoom 14+, so the 69 MB of bundled street tiles is no longer published (kept only for the Claude preview). Map data is no longer in main's history: push_to_github.bat and the monthly workflow put it on the atlas-data branch as a single replaced commit, and the Publish site workflow (pages.yml) deploys main plus that branch to Pages. Published size went from about 120 MB to about 59 MB.

- 28 Nov: hosting fixed and the Northeast added. myceliation.github.io/vap/ is now the Decay Atlas; the old VAP page is at /vap/archive/. Map data lives in separate repositories, each its own Pages site with its own 1 GB allowance: atlas-data (core region) and atlas-data-ny, -pa, -md, -ne (New England), -ca (Quebec and the Maritimes). push_to_github.bat publishes each as a single replaced commit. The Northeast regions add 56,861 places: the OpenStreetMap, Wikidata, USGS MRDS, MSHA, FCC and provincial mine layer with refuge ratings (40,013 outside the core), Overture closed places (9,165), EPA brownfields (5,011) and Superfund sites (278), dams (1,700), formerly used defense sites (948), retired power plants (127), and 11 explorer-list pins. Built by ne_regions.py.

- 28 Nov (later): status classes and new building classes, whole map.
  - New conditions: "Slated for demolition", "Seized or forfeited", "Unsold at tax or sheriff sale". City records: Philadelphia condemned and demolition permits, New York demolition permits (core); Baltimore vacant-building notices and in-rem tax foreclosures, Pittsburgh condemned buildings (regions). Owner names are not kept.
  - NJ WARN closing notices 2021-2026 matched to places (hotels, stores, hospitals, schools and similar only).
  - Hand-checked places in atlas/inputs/checked_places.json (18): DoubleTree Somerset (closing 2026), 100 and 200 Kimball Drive, 4 Gatehall Drive, 5 Wood Hollow Road (to be demolished 2027), 2 Hilton Court, 6 Sylvan Way, 7 Campus Drive, 20-30 Lanidex Plaza West, 169 Lackawanna Avenue, Mountain Lakes Club, Old Orchard, Royce Brook East, Apple Ridge, High Mountain, Oak Ridge, Jersey Journal Building, Imperial Tower. Not added: 399 Jefferson Road (re-occupied by Wonder and others).
  - Power plants with some retired units now included (EIA-860 via PUDL): Gilbert, Sayreville, Kearny, Portland (PA), Sewaren, Linden, Burlington, Martins Creek and 19 more, labelled "newer units still run".
  - News scan (atlas/scripts/news_scan.py): searches the WordPress search API of 91 local, regional and statewide news sites (list in news_sites.txt) for status words and for "abandoned"/"closed" plus each building class; keeps sentences pairing a street address with a status word; geocodes with the Census geocoder; stores headline, date and link only. Runs in the harvest app (News step), in the monthly build, or by hand: python news_scan.py --out raw/news. Sites that refuse the API are skipped (NJBIZ, TAPinto, Insider NJ, Universal Hub and others).
  - Harvest app: News step, extra news sites box, and an "Open pages to save by hand" button for files the cloud cannot fetch (DTIC Walpack survey, US Marshals and Treasury forfeiture sales, NELSAP, Parsippany redevelopment resolutions).
  - New classes (fetch_more_classes.py, fetch_bunkers.py, fetch_civic.py; OSM, Wikidata, Wikipedia categories, FDIC): caves and rock shelters (new category), castles, bunkers, closed roller and ice rinks, play centers, trampoline parks, water parks, arcades, bowling alleys, gyms and rec centers; closed bank branches since 2019 that no bank reuses (FDIC, about 3,700); former police and fire stations, town halls, courthouses, post offices, libraries; closed lodges and clubs and historic Masonic, Odd Fellows, Grange and Elks halls (use not checked); abandoned railroad and road tunnels; arsenals, ammunition plants and FUSRAP nuclear sites where Wikipedia lists them. Active police or military weapons storage is not mapped.
  - Shrinking towns: every US town and township gets its 2000, 2020 and 2023 population (Census bulk files; the Census API now needs a key). A town is "shrinking" if it lost 10% or more from 2000 to 2020, or 5% or more and is still losing people. Shown on place cards and as a Town trend filter.
  - Page: Area filter (whole map, Mid-Atlantic, New England, eastern Canada, or one state or province); the county list follows it; "Whole map" clears it.
  - Search sweep (atlas/scripts/search_sweep.py, harvest app step 8): clustered boolean searches, ("abandoned" OR "permanently closed" OR "shuttered" OR "vacant" OR "demolished") "<class>" "<county>" <state>, for 66 classes in 250 counties (16,500 searches). Free: the ddgs library or your own SearXNG server. Resumable; backs off and stops when an engine refuses. Reads result pages (respecting robots.txt, skipping social sites), keeps addresses next to status words, geocodes them and keeps only those inside the searched county. Output search/sweep_hits.json; add_status.py and ne_regions.py read it from raw/search/.
- Closed public schools (NCES school directory via the Urban Institute Education Data API, 1998-2023; 4,076 closed or inactive schools not reused as a school) and closed hospitals (CMS Provider of Services file; 487 addresses whose certification ended with no hospital there now, including psychiatric, long-term care and children's hospitals). Script fetch_closed_facilities.py.
- Search sweep widened to the whole map by default (about 20,000 searches): every class in every county, plus per-county searches for sheriff and tax sales, condemned buildings, seized or forfeited property, buildings slated for demolition, stalled construction, buildings vacant for years, ghost and dying towns, Reddit, Patch, urbex sites, NJ redevelopment areas, French searches for Quebec and New Brunswick, and a site: search of every outlet in news_outlets.json (579 outlets: Wikipedia newspaper categories plus a hand list). The news scan also tries every outlet's WordPress API. The harvest app's Reddit step lists 32 Northeast and general urbex subreddits and skips any that do not exist; "Update news outlet list" adds more outlets from Wikipedia (rate-limited from the cloud, works from a home connection).
- Coverage table by class and region: raw/coverage.md from scripts/coverage.py; use it to pick the next gaps.

## Not reached yet from the big class list
- Still to find: CCC camps (ccclegacy.org camp lists load only in a browser; NPS appendix tables list camp numbers and towns), towns flooded by reservoirs, Blue Acres buyouts (parcel owner names are blank for public land in the NJGIN composite; ask NJDEP or use county tax lists), PA and NY former malls, Cinema Treasures closed theaters (no export).
- OSM class tile 39,-74 (Atlantic/Ocean shore) still times out on the Overpass mirror; rerun scripts/osm_classes.py.

## Public property with buildings (Class 15 and related), requested 27 Nov

DONE for 15C on 27 Nov (see Done). Still to do: 15A/15B/15D/15E/15F, owner names, and an imagery check of each candidate.

Build a layer of publicly owned parcels that carry a building, from the NJGIN statewide parcel composite (MOD-IV):
- Class 15C (other public property: municipal, county, state such as NJDEP / Green Acres, federal) with any non-zero improvement value, including buildings assessed under $100,000 (old farmhouses, caretaker cottages, barns and outbuildings are often assessed low).
- Related classes to include: 15A (public school property), 15B (other school), 15D (church and charitable), 15E (cemeteries and graveyards), 15F (other exempt), and Class 1 vacant land that still shows an improvement value.
- Flag likely empty buildings: no facility name or a generic one ("PRESERVD FARM", "OPEN SPACE", "GREEN ACRES"), large lots, inside protected land or military buffer areas, building value low relative to the town.
- Note: owner names are blank for many public parcels in the composite; get owners from county tax board lists or OPRA requests to assessors.
- Cross-check each candidate with satellite and Street View before mapping as vacant; occupied caretaker and leased farm houses are common (for example North Hanover Block 904 Lot 6, a preserved farm with a house showing recent use).
- Also from the user's notes: federal unutilized/underutilized and surplus property lists (GSA disposal listings, HUD Title V surplus property notices), mothballed or caretaker-status buildings, and military buffer acquisitions around Joint Base McGuire-Dix-Lakehurst; OSM abandoned:building / disused:building inside protected areas.

## Eminent domain and buyout takings (requested 27 Nov)

No single national register exists; records are kept by whoever did the taking. Plan, starting with Tocks Island / Delaware Water Gap (NJ: Walpack, Pahaquarry, Sandyston, Montague, Hardwick; PA: Lehman, Delaware, Middle Smithfield, Smithfield, Upper Mount Bethel):
- NPS Land Resources Division tract data. The national tract service has Appalachian Trail tracts but not DEWA; the Upper Delaware tract file is on the NPS DataStore, so the DEWA tract file probably exists. Ask NPS Northeast Region Land Resources Program Center, or FOIA (tract IDs, estate, convey dates).
- Army Corps Philadelphia District real estate records and segment maps; older files at the National Archives (Record Group 77).
- County deed books (Sussex, Warren, Monroe, Pike): condemnation and sale deeds to the United States of America, 1960s–70s.
- Current parcels owned by the United States in those townships (NJGIN class 15C; PA county parcel layers) give the footprint of everything taken.
- House positions: DONE 27 Nov (see Done).
- Property list with tract numbers and owners: the Army Corps' 1970s "Historical Architectural Survey of Delaware Water Gap" (DTIC ADA144721) copied tract number, owner, road and township from the Corps segment maps for every surveyed building. DTIC refuses automated downloads; open https://apps.dtic.mil/sti/tr/pdf/ADA144721.pdf in a browser, save it to data/raw/walpack/, and it can be matched to the topo house points by road and tract. Look for the New Jersey volume too.
- NPS tract data: the national tract service lacks DEWA and landsnet.nps.gov did not load; still needs a request to NPS Northeast Region Land Resources.
- NPS DEWA List of Classified Structures and the 2021 Historic Buildings Strategy (NPS took over 1,000 buildings from the Army Corps).
- Elsewhere: FEMA buyouts (OpenFEMA Hazard Mitigation mitigated properties, ZIP-level only by design), NJ Blue Acres, highway and reservoir projects never built (NJDOT right-of-way maps, county condemnation filings in Superior Court Law Division).

## Top priority next: Northeast at the same fidelity

The new layers cover only the 58-county NJ region. To match it for MD→ME, QC and the Maritimes: widen region.py to the Northeast states and provinces; run Overture closed/open, Wikidata, OSM camps/names/military/graves/orchards per 1-degree tile (about 200 tiles); EPA SDWIS for all Northeast states (Canada has no equivalent); state land-use change where it exists (most states lack NJ's series; use NLCD 2001–2021 change instead); then rate. Expect several hours of fetching; best run in GitHub Actions or on the PC. The data format and Pages deploy are ready for it (27 Nov); first pass done 28 Nov (see Done). Still to reach NJ-region detail in the rest of the Northeast: the Overpass-based layers (osm_classes, graves, military relics, campgrounds, camp and resort names), Wikidata decay items, Overture building sizes, state contamination lists (NY DEC, PA DEP, MassDEP and others), state land-use change, and refuge ratings for the 17,365 places that are not yet rated.

## In progress at the end of the session

- OSM military features for central NJ and NYC (tiles 40,-74 and 41,-74) and the Poconos tile (41,-76): the Overpass mirror timed out; rerun scripts/osm_military.py.

- Map owner's status reports applied with dates (see USER in add_layers.py). Systemic lesson: an EPA water system closing does not mean the place closed.
- Name lookup of 1,577 deactivated EPA camp/resort water systems done; 1,254 are still ZIP-level only. Next pass: NJGIN parcel owner search, county histories, historical topo maps.

- 28 Nov: site publishing fixed. GitHub Pages was still set to publish through a GitHub Actions workflow that the push script had deleted, so nothing after 27 Nov 19:12 UTC went live and /vap/ kept showing the old NJ VAP page. The push script now installs .github/workflows/pages.yml (kept in atlas/publish/) and sets Pages to use it before pushing, then waits for the publish run and says whether it worked. The workflow publishes only index.html (the atlas), guide.html, archive/ (the old NJ VAP page, linked from the atlas footer) and data/ (the VAP files that page reads). The /vap/atlas/ copy is gone: atlas/index.html and atlas/guide.html moved to data/raw/_retired/. Build scripts and inputs stay in the repository but are not published.
- 28 Nov: Reddit without the Reddit API. reddit_archive.py reads the Arctic Shift and PullPush archives (no account), which keep posts later deleted or removed; small urbex subreddits are read whole, large general ones by title keyword year by year. Stores title, date, flair, score and link only (no user names or post text). add_reddit.py links posts to places whose full name appears in the title. The harvest app runs it as "Reddit archives". The search sweep also finds Reddit posts through search engines.

## Requested 28 Nov, still to do
- Full class-by-class news scan (132 extra searches per site) is too slow for one sitting; it runs in the monthly build and in the harvest app. The quick pass (status words only) is on the map.
- Wikidata query service was rate-limiting during an outage (one request a minute); the Wikidata part of the new classes and the Wikidata list of news outlets need a rerun.
- Vacancy rates for the town trend need a free Census API key (ACS table B25004). Canada town trends: Statistics Canada census subdivisions.
- Stalled high-rises: SkyscraperPage "on hold" lists; CMBS delinquency reports are paid.
- Cancelled FCC antenna registrations (towers), ISED (Canada) and Teleglobe earth stations.
- Golf courses: compare current OSM/Overture golf courses with older ones to find closed courses systematically.
- Overpass layers for the Northeast still missing: osm_classes, graves, military relics, campgrounds.
- Declined: finding private homes through amateur radio licence addresses; mapping active police or military weapons storage.

## Not done yet

1. Re-verify the ~60 researched sites the research report could not check (state hospitals, prisons, Borscht Belt, military, mansions). Each needs a dated source.
2. Place the sites still without coordinates: Treasure Island Scout Reservation, Camp Grove Point, Camp PAWE, Camp Aquila/Mauwehu, North Jersey Developmental Center, Sanofi R&D campus; pin town-level Scout Museum camps to exact sites (parcel data, historical topo maps, county histories).
3. More categories across the whole area: closed schools (NCES), closed hospitals (CMS), closed prisons, government buildings, research labs, telecom relics (AT&T Long Lines, Bell hardened sites), museums, zoos, aquariums, water parks, amusement parks, abandoned state parks, abandoned and active private campgrounds, partly finished developments, bought-out neighbourhoods (NJ Blue Acres, Staten Island), churches, office parks, abandoned mansions, ephemera such as demolished roadside attractions.
4. "Limbo" detection from NJ MOD-IV parcels (large parcels with collapsing improvement value, owner changes, tax appeals).
5. YMCA camp history source equal to the NJ Scout Museum lists (none found yet); 4-H, CYO, church and union camps.
6. Green Acres ROSI layer; PAD-US / Canadian protected areas for Northeast cover.
7. Other hazard layers: EPA Superfund NPL, ACRES brownfields, PA DEP abandoned mine land, other states' contaminated-site lists, Canada FCSI.
8. Extra infrastructure layers: EIA-860 retired power plants, orphaned oil and gas wells, dam removals, closed airports, radar and missile sites (SAGE, Nike, Atlas/Titan/Minuteman, DEW/Pinetree/Mid-Canada), retired FCC towers.
9. Continent-scale build (US, Canada, Mexico) with PMTiles split by region/category and a GitHub Actions matrix.
10. VAP NJ records: rebuild check of the OPRA property data (already mapped on the NJ records tab) and show it as a documentation-only layer in the atlas (no refuge rating).
11. GitHub Actions workflow file for monthly rebuilds (scripts are in place; workflow file to add and test).
12. Verify out-of-state trespass statute citations (NY, PA, DE, MD, CT) before publishing them.
13. Satellite and street tile layers go live once the atlas is served from GitHub Pages (blocked inside Claude artifacts).
14. User-supplied inputs pending: urbex_posts.csv from the harvest app; any of the user's own urbexology entries or group posts pasted in.

## Sources and methods to use later (from the user, 26 Nov 2026)

Saved for when the PC is set up again.

- **Google Maps lists**: DONE 27 Nov (see Done).
  - His friend's list (still viewable): https://maps.app.goo.gl/eAUamCzpUjNTMFY29
  - User list 1: https://maps.app.goo.gl/FetPjEwQf9iMkCDh8
  - User list 2: https://maps.app.goo.gl/MVELCLWw7kXREEme6
  - The user's own lists can also be exported through Google Takeout ("Saved" gives a CSV per list).
- **Google Earth project, list 3** (DONE 27 Nov) (heavy VAP overlap plus many genuine abandoned places): https://earth.google.com/earth/d/1Gkk9zSgydFHRGx6zn-VGbod1KELaagWB. In Earth: project menu → Export as KML file, then attach it.
- **YouTube**:
  - Walking Cam (@walkingcam1), who uses LiDAR, satellite cross-checks and site visits; her thumbnails show real locations, so they can be cross-referenced.
  - Abandoned NJ YouTube, and full-time abandonment channels with hundreds of videos.
  - Use the harvest app's YouTube step (official YouTube Data API; free key).
- **Walpack Township** (Delaware Water Gap, NPS land bought for the Tocks Island dam): thousands of farmsteads, foundations and houses. Scenes from the Trail write-up: https://scenesfromthetrail.com/2016/09/10/walpack-township-abandoned-in-new-jersey/. Candidate data:
  - NPS List of Classified Structures.
  - NRHP Old Mine Road Historic District.
  - USGS historical topo maps (buildings shown before the 1960s–70s buyouts).
- **LiDAR ruin detection**:
  - NJ and PA statewide LiDAR from USGS 3DEP. Build hillshade and local-relief rasters for wooded land.
  - Train a small classifier on confirmed ruins and foundations (OSM historic=ruins, researched sites, Walking Cam finds).
  - Score candidate cellar holes, foundations and old roads with a confidence value, then cross-check against historical topo maps and satellite imagery.
  - Large job: run it on the PC or in GitHub Actions, tile by tile.
- **Sites the user named**:
  - Atlas Obscura, Weird NJ, Abandoned NJ (site, Facebook page, Instagram), r/urbexnj and its Discord.
  - NJ Outdoor Adventures, vacantnewjersey.com (Locations page; would not load from the sandbox), the Omnious app, UrbexVault, uer.ca.
  - Use official APIs or exports, or the user's own pasted entries. No scraping of sites whose terms forbid it.
- **Google "permanently closed"**: the Places API flag can't be stored under Google's terms. Overture Maps' operating_status (Meta, Foursquare and Microsoft listings) is used instead, giving 8,125 closed businesses on the map.
- **NJ parcels service** (NJGIN Parcels_Composite_NJ_WM, PAMS_PIN = muni_block_lot): works from the sandbox and gives exact lots. Use it for MOD-IV "limbo" detection and for pinning addresses.

## Declined (with reasons given in chat)

- Routing around Reddit's block through archives or mirrors. (Search-engine sweeps are now a user-run tool: see search_sweep.py, 28 Nov.)
- Scraping Facebook groups, Discord or urbexology.com.

## Publishing

This session could read but not push to myceliation/vap. Copy the changed files into Documents\vap and run "Publish VAP map" (push_to_github.bat).

## 28 Nov 2026 (later)
Done: spores.html downloads page (Android, Windows, Mac .dmg, Linux .tar.gz; SHA256SUMS, PGP signature, GitHub attestations, APK certificate fingerprint, in-page checksum check); home-screen steps; phone fixes (notch/status bar, card above map controls, list kept while looking, fly to place above the card); colour dots by any field; solo-tap chips with "All"; skins and dot size; notes on places (kept through updates, export/import) and correction reports (GitHub issue form, review workflow, owner-approved only, fetch_reports.py); route tool (tap points, Google Maps directions link, GPX/KML/GeoJSON); lifecycle.html; camps/lodges/clubs/field-station classes (search_classes.txt 141 classes; Overpass rules); Foursquare closed places fetcher (needs free HF token in data/raw/_keys/hf_token.txt); link_crawl.py + add_writeups.py; Walpack center, Denbo-Crichton, Puff Puff Paws, Camp Turrell fixed; AGENTS.md + llms.txt.
Open: VAP lists — 193 towns answered with attachments that were never saved/parsed (~270 Gmail threads). Run Google Takeout (Mail, MBOX) then atlas/scripts/vap_mail_extract.py, then parse into data/properties.csv and rebuild. Rerun fetch_more_classes.py for camps/lodges. Confirm license wording (VPL). Run the link crawl.

## Open items as of 30 Nov 2026 (Claude's summary)

Still to build or run (Claude):
- Rebuild regions with tidy.py and the new classes (fetch_more_classes for camps, lodges, collections, worship, sports, towers, unfinished, nightlife); rerun Wikidata steps that were rate-limited.
- FCC antenna registrations: cancelled or dismantled towers.
- Wikipedia "unfinished buildings" categories; HABS/HAER drawings via loc.gov as a harvest step (blocked from Claude's server, works from the PC).
- Satellite imagery offline: "save this area" button using USGS/NAIP tiles.
- MapLibre / vector tiles so the map runs smoothly on TVs; 14 KB first paint and a text-only version.
- Garmin parser once the Boyd's maps .mp/.img export arrives.
- Re-verify the ~60 researched sites without dated sources; place unlocated camps by OSINT.
- MOD-IV "limbo" detection (owned, vacant, no recent sale) across NJ.
- Verify the unverified Wikipedia example links on lifecycle.html.
- Reddit rerun with the "as of" state lines once the harvest app finishes it.

## Claude's recommendations (30 Nov 2026)

1. Weekly GitHub Action that reruns the keyless sources (Overture, OSM lifecycle tags, GNIS, bridges, NY liquor, CMS, NCES) and rebuilds data, so the map stays current without Claude. Keyed sources stay on the PC.
2. "Last checked" date on every card, from the newest source date, and a filter to hide places not checked in 5+ years.
3. Confidence score per place (how many independent sources agree, plus reuse/building-check results) shown as 1-3 dots; sort and filter by it.
4. Use the reuse check to suggest corrections automatically: same-name-open places go to a review list (data/raw/review.csv) instead of staying marked abandoned.
5. LiDAR pass for Walpack and other buyout areas: NJ and PA have free statewide LiDAR; detect foundations and cellar holes, score against known ruins.
6. Historic aerial comparison (USGS EarthExplorer single frames, 1930s-1970s) for places flagged "no building outline", to date demolitions.
7. Town "decay index" page: per municipality, count of VAP records, violations, unsafe structures, closed businesses and population trend, as a ranked table.
8. OPRA template kit in the repo (the request text that worked, list of clerks who replied, response rates) for anyone extending to other states.
9. Split very large regions into their own myceliation.github.io sites when a region passes ~100 MB, to stay under GitHub Pages limits.
10. Keep spoilers for hidden looks out of public pages; move them from AGENTS.md to a private note if you want them truly hidden.

## Maybe later (on hold, 11 Dec 2026)

- Public-records requests outside New Jersey (NY FOIL, PA Right-to-Know, MD PIA, CT and MA public-records laws) for town vacant-building and foreclosure lists, like the NJ OPRA round. On hold by the owner's choice; use published data first.
- FOIL request to Brookhaven for its Chapter 87 vacant-building registry (from the Gemini notes).
- A full parcel-level map of every lot (a free stand-in for paid national parcel data and USPS vacancy flags). Worth doing but too big for this project to host; several statewide and national efforts already compile parcels and could be gathered instead. For now the atlas takes only small filtered slices of parcel data: public owners with a building, and lists a city or state already marks as vacant.
