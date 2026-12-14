"""Subset of PLATEAU's Tokyo 2025 LOD1 FME B3DM layout. Offline only.
Requires DracoPy, pyproj, shapely 2.x, numpy. Not a general 3D Tiles reader.
"""

import json
import math
import struct
from collections import Counter
from pathlib import Path

import DracoPy
import numpy as np
import pyproj
import shapely

ECEF = pyproj.Transformer.from_crs(4978, 4979, always_xy=True)


def b3dm(path, with_faces=False):
    d = path.read_bytes()
    tag, ver, total, ft, fb, bt, bb = struct.unpack_from("<4s6I", d)
    assert tag == b"b3dm" and ver == 1 and len(d) == total, path
    n = json.loads(d[28 : 28 + ft])["BATCH_LENGTH"]
    start = 28 + ft + fb
    table = json.loads(d[start : start + bt])

    def field(key):
        x = table.get(key, [None] * n)
        if type(x) == list:
            return x
        fmt = {
            "DOUBLE": "<f8",
            "FLOAT": "<f4",
            "BYTE": "i1",
            "UNSIGNED_BYTE": "u1",
            "SHORT": "<i2",
            "UNSIGNED_SHORT": "<u2",
            "INT": "<i4",
            "UNSIGNED_INT": "<u4",
        }[x["componentType"]]
        return np.frombuffer(
            d, dtype=fmt, count=n, offset=start + bt + x["byteOffset"]
        ).tolist()

    glb = d[start + bt + bb :]
    j = struct.unpack_from("<I", glb, 12)[0]
    meta = json.loads(glb[20 : 20 + j])
    center = meta["extensions"]["CESIUM_RTC"]["center"]
    points = []
    ids = []
    faces = []
    offset = 0
    for mesh in meta["meshes"]:
        for prim in mesh["primitives"]:
            desc = prim["extensions"]["KHR_draco_mesh_compression"]
            buf = meta["bufferViews"][desc["bufferView"]]
            pos = 28 + j + buf.get("byteOffset", 0)
            m = DracoPy.decode(glb[pos : pos + buf["byteLength"]])
            ids.append(
                m.get_attribute_by_unique_id(desc["attributes"]["_BATCHID"])["data"]
                .ravel()
                .copy()
            )
            if with_faces:
                faces.append(m.faces.astype(np.int64) + offset)
                offset += len(m.points)
            points.append(m.points.copy())
    ids = np.concatenate(ids)
    xyz = np.concatenate(points)[:, [0, 2, 1]] * [1, -1, 1] + center
    lon, lat, alt = ECEF.transform(*xyz.T)
    order = np.argsort(ids, kind="stable")
    groups = np.split(order, np.bincount(ids.astype(int), minlength=n).cumsum()[:-1])
    if with_faces:
        triangles = np.concatenate(faces)
        fids = ids[triangles[:, 0]].astype(int)
        assert np.all(ids[triangles] == fids[:, None])
        by_group = np.split(
            np.argsort(fids), np.bincount(fids, minlength=n).cumsum()[:-1]
        )
        coords = np.column_stack([lon, lat, alt])
    attrs = [
        field(k)
        for k in (
            "gml_id",
            "city_code",
            "bldg:measuredHeight",
            "gml:name",
            "uro:lod1HeightType",
            "bldg:usage",
            "uro:BuildingDetailAttribute_uro:buildingRoofEdgeArea",
        )
    ]
    for idx, group in enumerate(groups):
        if not len(group):
            raise ValueError(f"Missing batch {idx} in {path}")
        if with_faces:
            yield tuple(x[idx] for x in attrs), coords[triangles[by_group[idx]]]
            continue
        yield (
            tuple(x[idx] for x in attrs),
            np.column_stack((lon[group], lat[group], alt[group])),
        )


def leaves(t):
    if t.get("children"):
        assert t["refine"] == "REPLACE"
        for node in t["children"]:
            yield from leaves(node)
    else:
        yield Path(t["content"]["uri"]).name


URIS = {
    "13104": "https://assets.cms.plateau.reearth.io/assets/bd/858f21-55cb-46da-afcf-885d44eee90f/13104_shinjuku-ku_pref_2025_citygml_1_op_bldg_3dtiles_13104_shinjuku-ku_lod1/tileset.json",
    "13113": "https://assets.cms.plateau.reearth.io/assets/cf/26763c-faae-41b3-b110-2a4dd602f250/13113_shibuya-ku_pref_2025_citygml_1_op_bldg_3dtiles_13113_shibuya-ku_lod1/tileset.json",
}


def project(records):
    # Ellipsoidal metres per degree per feature; axis convention X east, Y north.
    p = np.concatenate(records)[:, :2]
    lengths = np.array([len(r) for r in records])
    idx = np.cumsum(lengths) - lengths
    ll = np.minimum.reduceat(p, idx)
    ur = np.maximum.reduceat(p, idx)
    mid = (ll + ur) * 0.5
    lat = np.deg2rad(mid[:, 1])
    w = 1.0 - 0.0066943799901413165 * np.sin(lat) ** 2
    factor = 6378137.0 * math.pi / 180.0
    scale = np.column_stack(
        [factor * np.cos(lat) / np.sqrt(w), factor * 0.9933056200098587 / w**1.5]
    )
    extent = (ur - ll) * scale
    points = (p - mid.repeat(lengths, axis=0)) * scale.repeat(lengths, axis=0)
    geoms = shapely.multipoints(
        shapely.points(points), indices=np.repeat(np.arange(len(mid)), lengths)
    )
    boxes = shapely.oriented_envelope(geoms)
    if not np.all(shapely.get_type_id(boxes) == 3):
        raise ValueError("Degenerate footprint: inspect before publishing.")
    q = shapely.get_coordinates(boxes).reshape(-1, 5, 2)
    u = q[:, 1] - q[:, 0]
    v = q[:, 2] - q[:, 1]
    lu = np.linalg.norm(u, axis=1)
    lv = np.linalg.norm(v, axis=1)
    l = np.where((lu > lv)[:, None], u, v)
    yaw = ((np.rad2deg(np.arctan2(l[:, 1], l[:, 0])) + 90.0) % 180.0) - 90.0
    oriented = np.column_stack(
        (
            mid + (q[:, 0] + q[:, 2]) * 0.5 / scale,
            np.maximum(lu, lv),
            np.minimum(lu, lv),
            yaw,
        )
    )
    return np.column_stack((mid, extent)), oriented


def convert(code, tileset, source, dest):
    root = json.loads(Path(tileset).read_text(encoding="utf8"))["root"]
    paths = list(leaves(root))
    missing = []
    seen = set()
    buildings = []
    oriented = []
    names = {}
    fallback = []
    unknown = []
    types = Counter()
    for f in paths:
        file = Path(source, f)
        if not file.is_file():
            missing.append(f)
            continue
        data = list(b3dm(file))
        if not data:
            raise ValueError("No records: " + f)
        rect, obb = project([v for a, v in data])
        for (attr, points), (x, y, width, depth), (cx, cy, length, span, ang) in zip(
            data, rect.tolist(), obb.tolist()
        ):
            gmlid, city, height, name, kind, _usage, _area = attr
            assert city == code and gmlid and gmlid not in seen, (f, attr)
            seen.add(gmlid)
            i = len(buildings)
            if name:
                names[i] = name
            types[kind or "Unspecified"] += 1
            if height is None or not height > 0:
                if kind == "取得不可のため一律値（3m）":
                    height = 3.0
                    fallback.append(i)
                else:
                    height = float(np.ptp(points[:, 2]))
                    unknown.append(i)
            assert (
                139.64 < x < 139.77
                and 35.60 < y < 35.77
                and width > 0
                and depth > 0
                and height > 0
            ), attr
            buildings.append(
                [
                    round(x, 7),
                    round(y, 7),
                    round(width, 2),
                    round(depth, 2),
                    round(height, 2),
                ]
            )
            oriented.append(
                [
                    round(cx, 7),
                    round(cy, 7),
                    round(length, 2),
                    round(span, 2),
                    round(ang, 1),
                ]
            )
    if missing:
        raise ValueError("Missing files: " + ",".join(missing))
    meta = {
        "ward": code,
        "year": 2025,
        "url": URIS[code],
        "license": "CC BY 4.0",
        "licenseURL": "https://www.mlit.go.jp/plateau/site-policy/",
        "credit": "国土交通省 Project PLATEAU 3D都市モデル（2025年度）建築物LOD1を加工して作成",
        "tilesExpected": len(paths),
        "tilesRead": len(paths) - len(missing),
        "missing": missing,
        "count": len(seen),
        "distribution": types,
        "measuredHeight": len(seen) - len(unknown) - len(fallback),
        "default3m": len(fallback),
        "derivedMeshHeight": len(unknown),
        "format": "buildings [lon,lat,EW m,NS m,height m]; oriented [lon,lat,long m,short m,CCW deg from east]; names and fallback3m/geometryHeight keyed by zero-based row index. EPSG:4978 to EPSG:4979. REPLACE leaves only. Rectangular proxies, not original polygons. Height: bldg:measuredHeight or explicitly flagged.",
    }
    print(
        code,
        meta["count"],
        meta["tilesRead"],
        meta["tilesExpected"],
        types,
        len(fallback),
        len(unknown),
        flush=True,
    )
    doc = {
        "metadata": meta,
        "buildings": buildings,
        "oriented": oriented,
        "names": names,
        "fallback3m": fallback,
        "geometryHeight": unknown,
    }
    tmp = Path(str(dest) + ".tmp")
    tmp.write_text(
        json.dumps(doc, separators=(",", ":"), ensure_ascii=False, allow_nan=False),
        encoding="utf8",
    )
    tmp.replace(dest)


def outline(pts, roof=False):
    # Decode only horizontal faces. Exclude wall triangles, avoid fragile
    # overlaps between ground and roof by using the lower horizontal surface.
    alt = pts[:, :, 2]
    flat = np.ptp(alt, axis=1) < 0.15
    low = alt.mean(axis=1) < (alt.min() + alt.max()) * 0.5
    xy = pts[flat & (~low if roof else low), :, :2]
    if not len(xy):
        return
    center = xy[0][0]
    scale = np.array([111319.49 * np.cos(np.deg2rad(center[1])), 110950.0])
    polygons = shapely.polygons((xy - center) * scale)
    g = shapely.union_all(polygons, grid_size=0.01)
    if g.geom_type == "MultiPolygon":
        g = g.buffer(0.025, join_style="mitre").buffer(-0.025, join_style="mitre")
    if g.is_empty:
        return
    if g.geom_type == "MultiPolygon":
        primary = max(g.geoms, key=lambda v: v.area)
        if primary.area < g.area * 0.99:
            return
        g = primary
    if g.geom_type != "Polygon" or g.area < 10:
        return
    if shapely.Polygon(g.exterior).area > g.area * 1.05:
        return
    ring = (
        (np.array(g.simplify(0.06).exterior.coords) / scale + center).round(7).tolist()
    )
    if not shapely.Polygon(ring).is_valid:
        return
    return ring


def export(manifest, tileset, raw, dest):
    doc = json.loads(Path(manifest).read_text(encoding="utf8"))
    assert not doc["metadata"]["missing"]
    names = doc["names"]
    wanted = {
        i
        for i, (x, y, w, d, h) in enumerate(doc["buildings"])
        if (
            h >= 75
            or "駅" in names.get(str(i), "")
            or "都庁" in names.get(str(i), "")
            or ("渋谷" in names.get(str(i), "") and h > 35)
        )
    }
    out = []
    index = 0
    for f in leaves(json.loads(Path(tileset).read_text(encoding="utf8"))["root"]):
        path = Path(raw, f)
        with path.open("rb") as s:
            s.seek(12)
            length = int.from_bytes(s.read(4), "little")
            s.seek(28)
            count = json.loads(s.read(length))["BATCH_LENGTH"]
        if not any(i in wanted for i in range(index, index + count)):
            index += count
            continue
        for attrs, tris in b3dm(path, True):
            i = index
            index += 1
            if i not in wanted:
                continue
            assert names.get(str(i)) == (attrs[3] or None)
            ring = outline(tris) or outline(tris, roof=True)
            if ring is None:
                continue
            out.append(
                {
                    "idx": i,
                    "name": attrs[3] or "",
                    "lonlatRing": ring,
                    "height": doc["buildings"][i][4],
                }
            )
    assert index == len(doc["buildings"])
    Path(dest).write_text(
        json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf8"
    )
    print(dest, len(out), "of", len(wanted))


def prepare_cache(code, raw, *, offline):
    """Download only the pinned leaf tiles; never fetch data inside the game."""
    from concurrent.futures import ThreadPoolExecutor
    from urllib.request import urlopen

    def fetch(pair):
        path, url = pair
        if path.exists():
            return
        if offline:
            raise FileNotFoundError(path)
        with urlopen(url, timeout=90) as r:
            payload = r.read()
        if path.suffix == ".json":
            json.loads(payload)
        elif (
            payload[:4] != b"b3dm"
            or len(payload) != struct.unpack_from("<I", payload, 8)[0]
        ):
            raise ValueError(f"Bad B3DM download: {url}")
        path.write_bytes(payload)

    root = raw / "tileset.json"
    raw.mkdir(parents=True, exist_ok=True)
    url = URIS[code]
    fetch((root, url))
    tiles = list(leaves(json.loads(root.read_text(encoding="utf8"))["root"]))
    expected = {"13104": 149, "13113": 154}[code]
    if len(set(tiles)) != expected or len(tiles) != expected:
        raise ValueError("Unexpected number of tiles in pinned release")
    jobs = [(raw / f, url.rsplit("/", 1)[0] + "/data/" + f) for f in tiles]
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(fetch, jobs))
    return root


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cache",
        type=Path,
        required=True,
        help="Directory for raw official data, outside the repository",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--offline", action="store_true", help="Do not fetch missing tiles"
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    for code, ward in [("13104", "shinjuku"), ("13113", "shibuya")]:
        raw = args.cache / code
        root = prepare_cache(code, raw, offline=args.offline)
        manifest = args.output / f"{ward}.json"
        convert(code, root, raw, manifest)
        export(manifest, root, raw, args.output / f"{ward}-landmarks.json")


if __name__ == "__main__":
    main()
