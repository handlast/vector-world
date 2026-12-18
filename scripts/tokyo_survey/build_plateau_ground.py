"""Rebuild Vector World's Shibuya/Shinjuku ground overlays from 2025 PLATEAU.

Offline asset pipeline only. Install shapely==2.2.0 and mapbox-vector-tile==2.3.0.
Run: python build_plateau_ground.py path/to/13113-ground.tiles.json cache/ output/
The manifest pins the actual source tiles and SHA-256 of *uncompressed* MVT
payloads. Missing tiles are retrieved once from the official asset host.
"""
import argparse
import collections
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
from urllib.parse import urlsplit
from urllib.request import urlopen
from zipfile import ZipFile

import mapbox_vector_tile as mvt
from shapely import constrained_delaunay_triangles, make_valid, prepare, union_all
from shapely.geometry import Polygon, box, shape

FIELDS = ('roads', 'parks', 'water', 'rail', 'forest')
NAMES = {'13104': '新宿区', '13113': '渋谷区'}


def payload(root, item, cache, ward, layer):
    name = item['file']
    match = re.fullmatch(rf'{ward}-{layer}-(14|16)-(\d{{5}})-(\d{{4,5}})\.mvt', name)
    if not match:
        raise ValueError(f'Invalid tile name: {name}')
    z, x, y = map(int, match.groups())
    path = cache / name
    if path.exists():
        raw = path.read_bytes()
    else:
        url = root.format(z=z, x=x, y=y)
        host = urlsplit(url)
        if host.scheme != 'https' or host.netloc != 'assets.cms.plateau.reearth.io':
            raise ValueError(f'Not a PLATEAU asset: {url}')
        with urlopen(url, timeout=60) as response:
            raw = response.read()
        if raw[:2] == b'\x1f\x8b':
            raw = gzip.decompress(raw)
    if hashlib.sha256(raw).hexdigest() != item['sha256']:
        raise ValueError(f'Unexpected data: {name}')
    if not path.exists():
        path.write_bytes(raw)
    return z, x, y, raw


def lonlat(x, y, z):
    n = 2 ** z
    return [round(x / n * 360 - 180, 7),
            round(math.degrees(math.atan(math.sinh(math.pi * (1 - 2*y/n)))), 7)]


def polygons(g):
    if g.is_empty:
        return
    if g.geom_type == 'Polygon':
        if g.interiors:
            yield from constrained_delaunay_triangles(g).geoms
        else:
            yield g
    elif hasattr(g, 'geoms'):
        for child in g.geoms:
            yield from polygons(child)


def category(props):
    if props.get('feature_type') == 'tran:Road':
        section = props.get('uro_RoadStructureAttribute_uro_sectionType')
        return None if section in ('トンネル', '高架橋') else 'roads'
    typ = props.get('uro_orgLandUse', '')
    if typ.startswith('公園、運動場等'):
        return 'parks'
    return {'水面・河川・水路': 'water', '鉄道・港湾等': 'rail', '森林': 'forest'}.get(typ)


def ward_boundary(ward, cache):
    path = cache / 'boundary.zip'
    url = 'https://nlftp.mlit.go.jp/ksj/gml/data/N03/N03-2025/N03-20250101_13_GML.zip'
    if not path.exists():
        with urlopen(url, timeout=60) as response:
            path.write_bytes(response.read())
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != 'e73a70ca903c5a37daba66158ee5de7c48bb7cd7d45f31f7fa4a178c9456702f':
        raise ValueError('Unexpected N03 boundary archive')
    with ZipFile(path) as src:
        features = json.loads(src.read('N03-20250101_13.geojson'))['features']
    mask = union_all([shape(f['geometry']) for f in features if f['properties']['N03_007'] == ward])
    if mask.is_empty or not mask.is_valid:
        raise ValueError('Invalid ward geometry')
    prepare(mask)
    return mask


def convert_tile(tile, ward, kind, output, counts, ids, mask):
    z, x, y, raw = tile
    layers = mvt.decode(raw, default_options={'y_coord_down': True})
    layer = layers['Road' if kind == 'road' else 'luse']
    size = layer['extent']
    clip = box(0, 0, size, size)
    m = 40075016.69 * math.cos(math.radians(lonlat(x, y+.5, z)[1])) / (size * (2**z))
    for feature in layer['features']:
        props = feature['properties']
        key = category(props)
        if key is None:
            continue
        if str(props['city_code']) != ward:
            raise ValueError('Unexpected ward')
        g = shape(feature['geometry'])
        if not g.is_valid:
            g = make_valid(g)
        if not clip.contains(g):
            g = g.intersection(clip)
        if g.is_empty:
            continue
        if key == 'roads':
            g = g.simplify(.13/m, preserve_topology=True)
        for p in polygons(g):
            if p.area*m*m < .1:
                counts['tiny'] += 1
                continue
            q = [lonlat(x+i/size, y+j/size, z) for i, j in list(p.exterior.coords)[:-1]]
            pg = Polygon(q)
            if not pg.is_valid:
                pg = make_valid(pg)
                counts['repair'] += 1
            # PLATEAU may include streets beyond its indicated administrative code.
            if not mask.contains(pg):
                pg = pg.intersection(mask)
            for poly in polygons(pg):
                if poly.area <= 1.e-11:  # ~0.1 m²
                    continue
                output[key].append(list(poly.exterior.coords)[:-1])
                ids[key].add(props['gml_id'])



def run(manifest, cache, dest):
    ward = manifest.name.split('-')[0]
    if ward not in NAMES:
        raise ValueError('Unknown ward')
    cache.mkdir(exist_ok=True, parents=True)
    output = {k: [] for k in FIELDS}
    ids = {k: set() for k in FIELDS}
    counts = collections.Counter()
    mask = ward_boundary(ward, cache)
    meta = json.loads(manifest.read_bytes())
    for kind in ('road', 'luse'):
        info = meta[kind]
        for item in info['tiles']:
            tile = payload(info['url'], item, cache, ward, kind)
            convert_tile(tile, ward, kind, output, counts, ids, mask)
    output['ward'] = ward
    output['source'] = {
        'name': f'東京都・国土交通省 Project PLATEAU 3D都市モデル（{NAMES[ward]}、2025年度）を加工',
        'license': 'CC BY 4.0',
        'license_url': 'https://creativecommons.org/licenses/by/4.0/',
        'boundary': '国土交通省 国土数値情報 行政区域データ（2025年）を加工し区境で切り抜き',
        'boundary_url': 'https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-N03-2025.html',
        'datasets': [f'https://api.plateauview.mlit.go.jp/datacatalog/mvt/{ward}-{typ}-2025/tilejson.json'
                     for typ in ('tran-lod1', 'luse')],
        'features': {k: len(v) for k, v in ids.items()},
        'counts': dict(counts),
        'scope': 'Road polygons (excludes tunnels and viaducts), parks/sports grounds, '
                 'water, railway/port land, forest. MVT tiles clipped to tile boundary; '
                 'rings open, holes triangulated. Not tracks, routing, parcel boundaries or terrain elevations.',
    }
    dest.mkdir(exist_ok=True, parents=True)
    encoded = json.dumps(output, separators=(',', ':'), ensure_ascii=False).encode()
    blob = gzip.compress(encoded, compresslevel=6, mtime=0)
    (dest/f'{ward}-ground.json.gz').write_bytes(blob)
    print(ward, len(blob), {k: len(output[k]) for k in FIELDS}, output['source']['features'], counts)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('manifest', 'cache', 'dest'):
        parser.add_argument(key, type=Path)
    run(**vars(parser.parse_args()))
