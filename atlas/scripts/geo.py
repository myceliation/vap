from shapely.geometry import LineString, Polygon, MultiPolygon
from shapely.ops import linemerge, polygonize, unary_union
def rel_polygon(rel):
    outer=[];inner=[]
    for m in rel.get("members",[]):
        if m["type"]!="way" or "geometry" not in m: continue
        ls=LineString([(p["lon"],p["lat"]) for p in m["geometry"] if p])
        (inner if m.get("role")=="inner" else outer).append(ls)
    o=unary_union(list(polygonize(unary_union(outer)))) if outer else None
    if o is None or o.is_empty: return None
    if inner:
        i=unary_union(list(polygonize(unary_union(inner))))
        o=o.difference(i)
    return o.buffer(0)
