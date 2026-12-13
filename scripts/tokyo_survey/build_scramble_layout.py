"""Clip official PLATEAU data for the Shibuya crossing art preview.

Trace crossing outlines against the GSI aerial reference; only digitized
marking geometry is shipped. Source images are not copied or redistributed.
"""
import json
import math
import sys
from pathlib import Path

from shapely import Polygon, box, make_valid, union_all
from shapely.affinity import rotate, translate
ANCHOR_LON_LAT = (139.70055, 35.65950)

def _ecef(lon: float, lat: float) -> tuple[float, float, float]:
    lon, lat = math.radians(lon), math.radians(lat)
    s, c = math.sin(lat), math.cos(lat)
    v = 6378137.0 / math.sqrt(1.0 - .0066943799901413165 * s * s)
    return v * c * math.cos(lon), v * c * math.sin(lon), v * (1.0 - .0066943799901413165) * s


_LON, _LAT = map(math.radians, ANCHOR_LON_LAT)
_ORIGIN = _ecef(*ANCHOR_LON_LAT)


def project(lon: float, lat: float) -> tuple[float, float]:
    """Earth-fixed WGS84 → local east and negative-north at the common origin."""
    x, y, z = (p - q for p, q in zip(_ecef(lon, lat), _ORIGIN))
    e = -math.sin(_LON) * x + math.cos(_LON) * y
    n = -math.sin(_LAT) * (math.cos(_LON) * x + math.sin(_LON) * y) + math.cos(_LAT) * z
    return e, -n

# Pixel positions in a four-tile GSI z18 mosaic; NW tile (232798,103245).
# Each list is the first curb edge (2 endpoints), then opposite curb edge
# in matching side order, not a closed outline.
TRACES = {
    "斜穿主线": [[188.5,241.0],[206.0,235.6],[224.6,291.7],[241.2,285.0]],
    "北侧": [[215.8,213.0],[211.2,232.1],[245.1,218.0],[242.0,238.2]],
    "东侧": [[246.2,251.2],[262.4,255.7],[244.2,285.7],[257.0,285.6]],
    "南侧": [[172.6,289.5],[176.4,303.3],[213.4,296.0],[204.4,306.1]],
    "西侧": [[148.1,237.8],[161.6,238.2],[143.8,275.0],[156.6,275.0]],
}

# Approximate paved corners inferred from the same photo; not surveyed curbs.
CURBS = [
    [[130,215],[152,219],[166,222],[161.6,238.2],[148.1,237.8],[131,235]],
    [[184,196],[216,196],[215.8,213],[211.2,232.1],[206,235.6],[188.5,241],[180,225]],
    [[259,199],[305,199],[305,247],[278,251],[262.4,255.7],[246.2,251.2],[242,238.2],[245.1,218]],
    [[244.2,285.7],[257,285.6],[272,282],[303,288],[303,326],[211,326],[204.4,306.1],[213.4,296],[224.6,291.7],[241.2,285]],
    [[143.8,275],[156.6,275],[164,284],[172.6,289.5],[176.4,303.3],[170,330],[138,329],[135,279]],
]


def mosaic_project(px, pz):
    n = 2 ** 18
    gx = 232798 + px/256
    gz = 103245 + pz/256
    lon = gx/n*360 - 180
    lat = math.degrees(math.atan(math.sinh(math.pi*(1 - 2*gz/n))))
    return project(lon, lat)


def rounded(r):
    return [[round(a, 2), round(b, 2)] for a, b in list(r.coords)[:-1]]


def polygons(shape):
    if shape.geom_type == 'Polygon':
        return [shape] if shape.area > .04 else []
    return [p for member in getattr(shape,'geoms',()) for p in polygons(member)]


def packs(shape):
    return [[rounded(p.exterior), *[rounded(ring) for ring in p.interiors]] for p in polygons(shape)]


def build(source):
    limit = box(-76, -72, 79, 76)
    roads = []
    for ring in source['roads']:
        if not ring or not any(-95 < x < 98 and -91 < z < 95 for x,z in ring):
            continue
        poly = Polygon(ring)
        clipped = (poly if poly.is_valid else make_valid(poly)).intersection(limit)
        roads.extend(polygons(clipped))
    assert roads
    road_surface = union_all(roads)
    marks = []
    cross_geoms = []
    for name, pixels in TRACES.items():
        a,b,c,d = points = [mosaic_project(*pair) for pair in pixels]
        geom = Polygon([a,b,d,c])
        cross_geoms.append(geom)
        assert geom.is_valid and geom.area > 40, name
        ratio = geom.intersection(road_surface.buffer(1)).area/geom.area
        marks.append(dict(name=name,points=[[round(x,2),round(z,2)] for x,z in points],
            length=round((math.dist(a,c)+math.dist(b,d))*.5,1),road_overlap=round(ratio,3)))

    walkways = union_all([Polygon([mosaic_project(*p) for p in ring]) for ring in CURBS])
    walkways = walkways.intersection(road_surface).difference(union_all(cross_geoms).buffer(.045))
    assert walkways.area > 400
    footprints = dict(source['footprints'])
    buildings=[]
    for i,(x,z,w,d,h,area,angle,fallback) in enumerate(source['buildings']):
        if not (-114 < x < 116 and -108 < z < 112):
            continue
        raw = footprints.get(i)
        if raw:
            fp = translate(Polygon(raw),x,z)
        else:
            fp = translate(rotate(box(-w/2,-d/2,w/2,d/2),-angle,use_radians=True),x,z)
        if not fp.is_valid:
            fp=make_valid(fp)
        # Rectangular proxy footprints lack recesses; do not let them obstruct
        # the faithfully traced roads in this art preview.
        if not raw:
            fp = fp.difference(road_surface.buffer(.45))
        for p in polygons(fp.intersection(limit)):
            if p.area > 5:
                # Stable for this source snapshot without depending on array or split-part order.
                # A later importer should replace this positional surrogate with the original GML id.
                source_key = f"shibuya2025:{x:.2f}:{z:.2f}"
                buildings.append(dict(source_key=source_key,rings=packs(p)[0],height=round(h,1),exact=bool(raw),fallback=bool(fallback)))
    return dict(anchor=ANCHOR_LON_LAT,bounds=[-76,-72,79,76],roads=packs(road_surface),walkways=packs(walkways),marks=marks,buildings=buildings)


if __name__=='__main__':
    inp,out = map(Path,sys.argv[1:3])
    result = build(json.loads(inp.read_text()))
    out.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'))+'\n')
    print([(x['name'],x['length'],x['road_overlap']) for x in result['marks']])
