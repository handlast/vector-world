"""Quality gate: python check_plateau_ground.py ASSET_FOLDER CACHE_FOLDER."""
import gzip
import json
from pathlib import Path
from sys import argv

from shapely import Point, Polygon, box, union_all

from build_plateau_ground import FIELDS, lonlat, ward_boundary

PROBES = {
    '13113': [('roads', 139.70055, 35.65952), ('parks', 139.69490, 35.67180)],
    '13104': [('parks', 139.68910, 35.69070), ('parks', 139.71020, 35.68530)],
}


def check(folder, cache, ward):
    mask = ward_boundary(ward, cache)
    manifest = json.loads((folder / f'{ward}-ground.tiles.json').read_bytes())
    for key in ('road', 'luse'):
        cells = []
        for tile in manifest[key]['tiles']:
            z, x, y = map(int, Path(tile['file']).stem.split('-')[2:])
            cells.append(box(*lonlat(x, y + 1, z), *lonlat(x + 1, y, z)))
            if key == 'road' and tile['cell_m'] > .031:
                raise AssertionError('Low resolution road tile: ' + tile['file'])
        if not union_all(cells).covers(mask):
            raise AssertionError(f'Incomplete coverage: {ward} {key}')
    with gzip.open(folder / f'{ward}-ground.json.gz', 'rt', encoding='utf-8') as f:
        doc = json.load(f)
    if doc['ward'] != ward:
        raise AssertionError('Wrong ward')
    for key in FIELDS:
        probes = [Point(x, y) for layer, x, y in PROBES[ward] if layer == key]
        for ring in doc[key]:
            poly = Polygon(ring)
            if ring[0] == ring[-1] or not poly.is_valid or not mask.covers(poly.representative_point()):
                raise AssertionError(f'Invalid or misplaced {ward} {key} polygon')
            probes = [pt for pt in probes if not poly.covers(pt)]
        if probes:
            raise AssertionError(f'Missing {ward} {key} landmark: {probes}')
    print(ward, {key: len(doc[key]) for key in FIELDS}, 'OK')


if __name__ == '__main__':
    for code in PROBES:
        check(Path(argv[1]), Path(argv[2]), code)
