"""Building symbols on old USGS topographic maps. On 1940s-60s 1:24,000 quadrangles a dwelling is a small solid black
square and a barn or outbuilding a small hollow square. This finds those squares in the scanned GeoTIFF and returns their
positions (WGS84). Used for the Tocks Island takings (Walpack and the rest of the Delaware Water Gap)."""
import sys, json, numpy as np, rasterio
from scipy import ndimage
from pyproj import Transformer

def detect(path, clip=None):
    r = rasterio.open(path); a = r.read().astype(np.int16)
    R, G, B = a
    dark = (R < 110) & (G < 110) & (B < 120) & (np.abs(R - G) < 40) & (np.abs(G - B) < 45)
    lab, n = ndimage.label(dark, structure=np.ones((3, 3)))
    objs = ndimage.find_objects(lab)
    sizes = ndimage.sum(dark, lab, range(1, n + 1))
    out = []
    for i, sl in enumerate(objs):
        if sl is None: continue
        h = sl[0].stop - sl[0].start; w = sl[1].stop - sl[1].start
        if not (4 <= h <= 12 and 4 <= w <= 12): continue
        asp = w / h; area = sizes[i]; fill = area / (h * w)
        m = lab[sl] == i + 1
        hole = (ndimage.binary_fill_holes(m) & ~m).sum()
        solid = h <= 10 and w <= 10 and 0.7 <= asp <= 1.4 and (fill >= 0.55 if h >= 6 else fill >= 0.7) and area >= 12 and hole <= 2
        hollow = 6 <= h and 6 <= w and 0.8 <= asp <= 1.25 and 0.25 <= fill <= 0.65 and hole >= 0.2 * h * w
        if not (solid or hollow): continue
        mr, mg, mb = R[sl][m].mean(), G[sl][m].mean(), B[sl][m].mean()
        if max(mr, mg, mb) > 90 or mr - mb > 30 or mr - mg > 30: continue  # brown contour or red road pieces, not black ink
        cy = (sl[0].start + sl[0].stop) / 2; cx = (sl[1].start + sl[1].stop) / 2
        out.append((cy, cx, "dwelling" if solid else "outbuilding"))
    t = Transformer.from_crs(r.crs, "EPSG:4326", always_xy=True)
    res = []
    for cy, cx, kind in out:
        x, y = r.xy(cy, cx); lon, lat = t.transform(x, y)
        res.append([round(lat, 6), round(lon, 6), kind])
    return res

if __name__ == "__main__":
    pts = detect(sys.argv[1]); json.dump(pts, open(sys.argv[2], "w"))
    print(sys.argv[1], len(pts), "symbols", sum(p[2] == "dwelling" for p in pts), "dwellings")
