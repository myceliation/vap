# Decay Atlas map data

This repository holds the built data for the Decay Atlas map at <https://myceliation.github.io/vap/>. The map page reads it from <https://myceliation.github.io/atlas-data/>.

It is kept apart from the main site so that the data has its own GitHub Pages size allowance (1 GB) and so that rebuilding it does not add to the main site's history. Each upload replaces the previous one as a single commit.

The scripts that make the data are in [myceliation/vap](https://github.com/myceliation/vap) under `atlas/scripts`. The workflow in `.github/workflows/rebuild.yml` reruns them on the 3rd of each month.

| Path | Contents |
|---|---|
| `meta.json` | Categories, labels, counties, and the index of 1-degree cells |
| `pts.bin.gz` | Every place as fixed-width columns (position, type, status, rating, size, county) |
| `n/` | Names and short descriptions, one file per 1-degree cell |
| `d/` | Full details, one file per county |
| `b/`, `l/` | Detailed basemap and abandoned rail and road lines, one file per 1-degree cell |
| `base_lo.json`, `lines_lo.json` | Simplified basemap for the whole-region view |
| `vap.json` | Municipal vacant and abandoned property lists (VAP tab) |

Data sources are listed on each place's card and on the map page.

## License

The data in this repository is released under the Viral Public License (VPL); see `LICENSE`. Two exceptions apply. Features drawn from OpenStreetMap stay under the Open Database License (ODbL) 1.0, © OpenStreetMap contributors. Rows from other sources keep their own terms, which are listed in the [myceliation/vap](https://github.com/myceliation/vap#license) README.
