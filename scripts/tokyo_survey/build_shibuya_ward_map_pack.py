"""Build the playable 2025 Shibuya Ward full-district map pack for Vector World.

Offline reproducible GIS pipeline (not a runtime game dependency).
Inputs:
  - 2025 MLIT Project PLATEAU Shibuya Ward (13113) LOD1 B3DM tiles (154 leaves)
  - 2025 MLIT Project PLATEAU Shibuya Ward (13113) Road & Land-Use MVT tiles
  - 2025 MLIT National Land Numerical Information (N03-2025) Shibuya Ward boundary
  - Existing authored Shibuya Scramble Crossing survey (web/previews/shibuya-scramble/)

Outputs (under --output, default data/city-maps/shibuya-ward-2025):
  - shibuya_ward_2025_manifest.json.gz : metadata, N03 boundary, skyline, landmarks, overview
  - shibuya_ward_2025_chunks.json.gz   : 256m x 256m chunks (buildings + pre-sliced shell specs + ground)
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import shapely
from shapely import prepare, union_all
from shapely.geometry import Point, Polygon, box, shape
from shapely.strtree import STRtree

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "engine"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import plateau_buildings as pb
import tokyo_survey

CHUNK_SIZE = 256.0
SKYLINE_MIN_HEIGHT = 45.0
N03_SHA256 = "e73a70ca903c5a37daba66158ee5de7c48bb7cd7d45f31f7fa4a178c9456702f"

# Semantic style IDs (keep synchronized with engine/shibuya_ward_battle.py and web/shibuya_ward_renderer.js)
STYLE_SCRAMBLE_CORE = 0
STYLE_LANDMARK_TOWER = 1
STYLE_SHRINE_TEMPLE = 2
STYLE_STATION_TRANSIT = 3
STYLE_PARK_PAVILION = 4
STYLE_COMMERCIAL_RETAIL = 5
STYLE_OFFICE_HIGHRISE = 6
STYLE_RESIDENTIAL = 7

STYLE_NAMES = {
    STYLE_SCRAMBLE_CORE: "scramble_core",
    STYLE_LANDMARK_TOWER: "landmark_tower",
    STYLE_SHRINE_TEMPLE: "shrine_temple",
    STYLE_STATION_TRANSIT: "station_transit",
    STYLE_PARK_PAVILION: "park_pavilion",
    STYLE_COMMERCIAL_RETAIL: "commercial_retail",
    STYLE_OFFICE_HIGHRISE: "office_highrise",
    STYLE_RESIDENTIAL: "residential",
}

# Hand-selected iconic Shibuya Ward landmarks with distinct architectural profiles
FEATURED_LANDMARKS = [
    {"profile": "scramble_square", "label": "渋谷スクランブルスクエア (Shibuya Scramble Square)", "target": (153.2, 123.8), "min_h": 180.0, "style": STYLE_LANDMARK_TOWER},
    {"profile": "hikarie", "label": "渋谷ヒカリエ (Shibuya Hikarie)", "target": (281.8, 46.2), "min_h": 140.0, "style": STYLE_LANDMARK_TOWER},
    {"profile": "shibuya_stream", "label": "渋谷ストリーム (Shibuya Stream)", "target": (237.3, 253.7), "min_h": 140.0, "style": STYLE_LANDMARK_TOWER},
    {"profile": "cerulean_tower", "label": "セルリアンタワー東急ホテル (Cerulean Tower)", "target": (-87.9, 341.1), "min_h": 140.0, "style": STYLE_LANDMARK_TOWER},
    {"profile": "mark_city", "label": "渋谷マークシティ (Shibuya Mark City)", "target": (-173.5, 137.5), "min_h": 75.0, "style": STYLE_LANDMARK_TOWER},
    {"profile": "nhk_center", "label": "NHK放送センター (NHK Broadcasting Center)", "target": (-389.9, -633.7), "min_h": 55.0, "style": STYLE_LANDMARK_TOWER},
    {"profile": "harajuku_station", "label": "原宿駅 (Harajuku Station)", "target": (191.5, -1303.9), "min_h": 8.0, "name_hint": "原宿駅", "style": STYLE_STATION_TRANSIT},
    {"profile": "meiji_jingu_treasure", "label": "明治神宮宝物殿 (Meiji Jingu Treasure Museum)", "target": (-234.3, -2273.8), "min_h": 12.0, "name_hint": "明治神宮宝物殿", "style": STYLE_SHRINE_TEMPLE},
    {"profile": "meiji_jingu_museum", "label": "明治神宮ミュージアム (Meiji Jingu Museum)", "target": (145.8, -1415.9), "min_h": 10.0, "name_hint": "明治神宮", "style": STYLE_SHRINE_TEMPLE},
    {"profile": "ntt_docomo_yoyogi", "label": "NTTドコモ代々木ビル (NTT Docomo Yoyogi)", "target": (232.6, -2762.4), "min_h": 200.0, "style": STYLE_LANDMARK_TOWER},
    {"profile": "tokyo_opera_city", "label": "東京オペラシティ (Tokyo Opera City)", "target": (-1245.1, -2604.7), "min_h": 200.0, "style": STYLE_LANDMARK_TOWER},
    {"profile": "ebisu_garden_place", "label": "恵比寿ガーデンプレイス (Ebisu Garden Place)", "target": (1180.2, 1946.9), "min_h": 140.0, "style": STYLE_LANDMARK_TOWER},
    {"profile": "ebisu_station", "label": "恵比寿駅 (Ebisu Station)", "target": (883.9, 1456.0), "min_h": 50.0, "name_hint": "恵比寿駅", "style": STYLE_STATION_TRANSIT},
    {"profile": "yoyogi_station", "label": "代々木駅 (Yoyogi Station)", "target": (141.5, -2712.9), "min_h": 8.0, "name_hint": "代々木駅", "style": STYLE_STATION_TRANSIT},
]

# Meiji Jingu inner shrine precinct metric box (verified against PLATEAU/N03)
MEIJI_JINGU_BOX = box(-550.0, -2450.0, 220.0, -1320.0)


def _proj_ring(lonlat_ring: list[list[float]], precision: int = 2) -> list[list[float]]:
    out = []
    for lon, lat in lonlat_ring:
        x, z = tokyo_survey.project(float(lon), float(lat))
        pt = [round(x, precision), round(z, precision)]
        if not out or out[-1] != pt:
            out.append(pt)
    if len(out) > 1 and out[0] == out[-1]:
        out.pop()
    return out


def _load_ward_boundary(boundary_zip: Path) -> tuple[Polygon, list[list[float]]]:
    digest = hashlib.sha256(boundary_zip.read_bytes()).hexdigest()
    if digest != N03_SHA256:
        raise ValueError(f"Unexpected N03 boundary archive SHA-256: {digest}")
    with ZipFile(boundary_zip) as zf:
        features = json.loads(zf.read("N03-20250101_13.geojson"))["features"]
    wgs_poly = union_all([shape(f["geometry"]) for f in features if f["properties"]["N03_007"] == "13113"])
    if wgs_poly.geom_type == "MultiPolygon":
        wgs_poly = max(wgs_poly.geoms, key=lambda g: g.area)
    ring = _proj_ring(list(wgs_poly.exterior.coords), precision=1)
    metric_poly = Polygon(ring)
    if not metric_poly.is_valid:
        metric_poly = shapely.make_valid(metric_poly)
    # Simplify slightly for fast point-in-polygon & clean boundary rendering (<= 1.5m tolerance)
    simp = metric_poly.simplify(1.5, preserve_topology=True)
    simp_ring = [[round(x, 1), round(z, 1)] for x, z in list(simp.exterior.coords)[:-1]]
    return metric_poly, simp_ring


def _load_ground_layers(ground_gz: Path) -> tuple[dict[str, list[Polygon]], dict[str, list[list[list[float]]]]]:
    raw = json.loads(gzip.decompress(ground_gz.read_bytes()))
    polys_by_layer: dict[str, list[Polygon]] = {}
    rings_by_layer: dict[str, list[list[list[float]]]] = {}
    for layer in ("roads", "parks", "water", "rail"):
        polys = []
        rings = []
        for lonlat_ring in raw.get(layer, ()):
            if len(lonlat_ring) < 3:
                continue
            r = _proj_ring(lonlat_ring, precision=1)
            if len(r) < 3:
                continue
            p = Polygon(r)
            if not p.is_valid:
                p = shapely.make_valid(p)
            if p.is_empty or p.area < 0.5:
                continue
            if p.geom_type == "Polygon":
                polys.append(p)
                rings.append(r)
            elif hasattr(p, "geoms"):
                for g in p.geoms:
                    if g.geom_type == "Polygon" and g.area >= 0.5:
                        polys.append(g)
                        rings.append([[round(x, 1), round(z, 1)] for x, z in list(g.exterior.coords)[:-1]])
        polys_by_layer[layer] = polys
        rings_by_layer[layer] = rings
    return polys_by_layer, rings_by_layer


def _classify_style(
    x: float,
    z: float,
    h: float,
    usage: str,
    name: str,
    park_tree: STRtree,
    park_polys: list[Polygon],
    rail_tree: STRtree,
    rail_polys: list[Polygon],
) -> int:
    pt = Point(x, z)
    if any(k in name for k in ("神宮", "神社", "八幡", "宝物殿", "寺")):
        return STYLE_SHRINE_TEMPLE
    if MEIJI_JINGU_BOX.contains(pt) and h < 32.0:
        return STYLE_SHRINE_TEMPLE
    if "駅" in name or usage == "運輸倉庫施設":
        return STYLE_STATION_TRANSIT
    for idx in rail_tree.query(pt, predicate="intersects"):
        if rail_polys[idx].contains(pt):
            return STYLE_STATION_TRANSIT
    for idx in park_tree.query(pt, predicate="intersects"):
        if park_polys[idx].contains(pt):
            return STYLE_PARK_PAVILION
    if usage in ("商業施設", "店舗等併用住宅"):
        return STYLE_COMMERCIAL_RETAIL
    if usage in ("業務施設", "官公庁施設", "宿泊施設", "文教厚生施設") or h >= 28.0:
        return STYLE_OFFICE_HIGHRISE
    if usage in ("住宅", "共同住宅"):
        return STYLE_RESIDENTIAL
    # Commercial core proximity fallback for usage='不明' or 'その他'
    if math.hypot(x, z) < 420.0 and h >= 14.0:
        return STYLE_COMMERCIAL_RETAIL
    return STYLE_RESIDENTIAL


def _shell_pitch(h: float, area: float, style: int) -> float:
    if style == STYLE_SCRAMBLE_CORE:
        return 1.2
    if h >= 90.0 or area >= 4500.0:
        return 3.6
    if h >= 40.0 or area >= 1600.0:
        return 3.0
    return 2.4


def build_pack(bldg_cache: Path, ground_gz: Path, boundary_zip: Path, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    scramble_layout_path = REPO_ROOT / "web" / "previews" / "shibuya-scramble" / "scramble_source_layout.json"
    scramble_layout = json.loads(scramble_layout_path.read_text(encoding="utf8"))
    sx0, sz0, sx1, sz1 = scramble_layout["bounds"]
    scramble_box = box(sx0, sz0, sx1, sz1)

    print("1/5 Loading MLIT N03-2025 Shibuya Ward boundary...", flush=True)
    ward_poly, ward_ring = _load_ward_boundary(boundary_zip)
    bx0, bz0, bx1, bz1 = ward_poly.bounds

    print("2/5 Loading PLATEAU 2025 Shibuya roads & land-use...", flush=True)
    ground_polys, ground_rings = _load_ground_layers(ground_gz)
    park_tree = STRtree(ground_polys["parks"])
    rail_tree = STRtree(ground_polys["rail"])

    print("3/5 Extracting all 154 Shibuya PLATEAU 2025 LOD1 B3DM leaves (with bldg:usage & footprints)...", flush=True)
    tileset_path = bldg_cache / "tileset.json"
    tile_names = list(pb.leaves(json.loads(tileset_path.read_text(encoding="utf8"))["root"]))
    assert len(tile_names) == 154, f"Expected 154 Shibuya leaves, got {len(tile_names)}"

    all_buildings = []
    seen_gml = set()
    usage_counts = Counter()
    style_counts = Counter()
    fallback3m_count = 0
    measured_count = 0
    scramble_excluded_count = 0

    for tname in tile_names:
        tpath = bldg_cache / tname
        records = list(pb.b3dm(tpath, with_faces=False))
        rect, obb = pb.project([pts for _attr, pts in records])
        for (attr, pts), (_lon, _lat, _w, _d), (cx_lon, cy_lat, length, span, yaw_ccw) in zip(
            records, rect.tolist(), obb.tolist()
        ):
            gml_id, city, height, name, kind, usage, _roof_area = attr
            assert city == "13113" and gml_id and gml_id not in seen_gml
            seen_gml.add(gml_id)
            fb3m = False
            if height is None or not height > 0:
                if kind == "取得不可のため一律値（3m）":
                    height = 3.0
                    fb3m = True
                    fallback3m_count += 1
                else:
                    height = float(np.ptp(pts[:, 2]))
            else:
                measured_count += 1

            x, z = tokyo_survey.project(cx_lon, cy_lat)
            # Exclude raw PLATEAU duplicates inside the authored Scramble core box
            if sx0 <= x <= sx1 and sz0 <= z <= sz1:
                scramble_excluded_count += 1
                continue

            name_s = str(name or "").strip()
            usage_s = str(usage or "不明").strip()
            usage_counts[usage_s] += 1
            style = _classify_style(
                x, z, float(height), usage_s, name_s,
                park_tree, ground_polys["parks"], rail_tree, ground_polys["rail"],
            )
            # Convert PLATEAU yaw (CCW deg from east in X-east Y-north) to our X-east -Z-north yaw
            # Rotation around +Y in Three.js rotates +X toward -Z by +theta, which is identical to CCW from east!
            all_buildings.append({
                "id": gml_id,
                "x": round(x, 2),
                "z": round(z, 2),
                "l": round(max(1.5, float(length)), 2),
                "w": round(max(1.5, float(span)), 2),
                "yaw": round(float(yaw_ccw), 1),
                "h": round(float(height), 2),
                "style": style,
                "fb3m": 1 if fb3m else 0,
                "name": name_s,
                "tile": tname,
            })

    # Match featured landmarks by proximity + height/name hint
    matched_landmarks = {}
    landmark_records = []
    for spec in FEATURED_LANDMARKS:
        tx, tz = spec["target"]
        hint = spec.get("name_hint")
        best = None
        for idx, b in enumerate(all_buildings):
            if idx in matched_landmarks:
                continue
            if b["h"] < spec["min_h"]:
                continue
            d = math.hypot(b["x"] - tx, b["z"] - tz)
            if d > 120.0:
                continue
            score = d - (80.0 if hint and hint in b["name"] else 0.0)
            if best is None or score < best[0]:
                best = (score, idx)
        if best is not None:
            idx = best[1]
            b = all_buildings[idx]
            b["style"] = spec["style"]
            b["lm_profile"] = spec["profile"]
            if not b["name"]:
                b["name"] = spec["label"]
            matched_landmarks[idx] = spec
            landmark_records.append({
                "profile": spec["profile"],
                "label": spec["label"],
                "gml_id": b["id"],
                "x": b["x"],
                "z": b["z"],
                "h": b["h"],
                "style": b["style"],
            })

    # Extract exact polygon footprints for featured landmarks & tall towers (>= 75m) from B3DM faces
    wanted_gml_tiles = defaultdict(set)
    bldg_by_gml = {}
    for idx, b in enumerate(all_buildings):
        bldg_by_gml[b["id"]] = b
        if idx in matched_landmarks or b["h"] >= 75.0 or (b["style"] in (STYLE_SHRINE_TEMPLE, STYLE_STATION_TRANSIT) and b["l"] * b["w"] >= 500.0):
            wanted_gml_tiles[b["tile"]].add(b["id"])

    exact_ring_count = 0
    for tname, gml_set in wanted_gml_tiles.items():
        for attr, tris in pb.b3dm(bldg_cache / tname, with_faces=True):
            gml_id = attr[0]
            if gml_id not in gml_set:
                continue
            ring = pb.outline(tris) or pb.outline(tris, roof=True)
            if ring:
                proj = _proj_ring(ring, precision=1)
                if len(proj) >= 3:
                    bldg_by_gml[gml_id]["ring"] = proj
                    exact_ring_count += 1

    print(f"   Extracted {len(all_buildings)} ward buildings (+23 Scramble core, {scramble_excluded_count} raw inside Scramble box replaced), {exact_ring_count} exact footprints, {len(landmark_records)} featured landmarks.", flush=True)

    print("4/5 Partitioning buildings & ground layers into 256m x 256m chunks...", flush=True)
    chunk_buildings: dict[str, list[dict]] = defaultdict(list)
    skyline = []
    for b in all_buildings:
        style_counts[STYLE_NAMES[b["style"]]] += 1
        cx = math.floor(b["x"] / CHUNK_SIZE)
        cz = math.floor(b["z"] / CHUNK_SIZE)
        ckey = f"{cx},{cz}"
        pitch = _shell_pitch(b["h"], b["l"] * b["w"], b["style"])
        rec = {
            "id": b["id"],
            "x": b["x"],
            "z": b["z"],
            "l": b["l"],
            "w": b["w"],
            "yaw": b["yaw"],
            "h": b["h"],
            "s": b["style"],
            "p": pitch,
        }
        if b["fb3m"]:
            rec["fb3m"] = 1
        if b.get("lm_profile"):
            rec["lm"] = b["lm_profile"]
        if b["name"]:
            rec["n"] = b["name"][:48]
        if "ring" in b:
            rec["r"] = b["ring"]
        chunk_buildings[ckey].append(rec)

        if b["h"] >= SKYLINE_MIN_HEIGHT or b.get("lm_profile"):
            srec = {
                "id": b["id"],
                "ck": ckey,
                "x": b["x"],
                "z": b["z"],
                "l": b["l"],
                "w": b["w"],
                "yaw": b["yaw"],
                "h": b["h"],
                "s": b["style"],
            }
            if b.get("lm_profile"):
                srec["lm"] = b["lm_profile"]
            if "ring" in b:
                srec["r"] = b["ring"]
            skyline.append(srec)

    # Sort buildings in each chunk by volume descending so priority & indexing are 100% deterministic
    for ckey, blist in chunk_buildings.items():
        blist.sort(key=lambda r: (-(1 if "lm" in r else 0), -(r["l"] * r["w"] * r["h"]), r["id"]))

    # Partition ground polygons into 256m x 256m chunks (assign by bbox overlap so no gaps at chunk edges!)
    chunk_ground: dict[str, dict[str, list]] = defaultdict(lambda: {"roads": [], "parks": [], "water": [], "rail": []})
    overview_ground = {"parks": [], "water": [], "rail": []}
    for layer in ("roads", "parks", "water", "rail"):
        for poly, ring in zip(ground_polys[layer], ground_rings[layer]):
            # Skip road polygons completely inside the Scramble core box (Scramble renders its own high-res curb/crosswalk layer)
            if layer == "roads" and scramble_box.contains(poly):
                continue
            gx0, gz0, gx1, gz1 = poly.bounds
            cx0, cx1 = math.floor(gx0 / CHUNK_SIZE), math.floor(gx1 / CHUNK_SIZE)
            cz0, cz1 = math.floor(gz0 / CHUNK_SIZE), math.floor(gz1 / CHUNK_SIZE)
            # Clip large polygons (like Yoyogi Park or long rail strips) cleanly to each chunk
            if cx0 == cx1 and cz0 == cz1:
                chunk_ground[f"{cx0},{cz0}"][layer].append(ring)
            else:
                for cx in range(cx0, cx1 + 1):
                    for cz in range(cz0, cz1 + 1):
                        cbox = box(cx * CHUNK_SIZE, cz * CHUNK_SIZE, (cx + 1) * CHUNK_SIZE, (cz + 1) * CHUNK_SIZE)
                        clipped = poly.intersection(cbox)
                        if clipped.is_empty:
                            continue
                        geoms = [clipped] if clipped.geom_type == "Polygon" else getattr(clipped, "geoms", [])
                        for g in geoms:
                            if g.geom_type == "Polygon" and g.area >= 0.5:
                                cr = [[round(px, 1), round(pz, 1)] for px, pz in list(g.exterior.coords)[:-1]]
                                if len(cr) >= 3:
                                    chunk_ground[f"{cx},{cz}"][layer].append(cr)
            # Keep ward-wide overview for large parks, water, and rail
            if layer in overview_ground and poly.area >= 120.0:
                simp = poly.simplify(3.0, preserve_topology=True)
                if simp.geom_type == "Polygon" and simp.area >= 120.0:
                    overview_ground[layer].append([[round(px, 1), round(pz, 1)] for px, pz in list(simp.exterior.coords)[:-1]])

    all_chunk_keys = sorted(set(chunk_buildings.keys()) | set(chunk_ground.keys()) | {"0,0"})
    chunks_payload = {}
    for ckey in all_chunk_keys:
        chunks_payload[ckey] = {
            "b": chunk_buildings.get(ckey, []),
            "g": chunk_ground.get(ckey, {"roads": [], "parks": [], "water": [], "rail": []}),
        }

    manifest = {
        "schema": "shibuya-ward-battle-pack/1",
        "region": "shibuya-ward-13113",
        "data_version": "plateau-2025-n03-2025-v1",
        "anchor_lon_lat": list(tokyo_survey.ANCHOR_LON_LAT),
        "chunk_size": CHUNK_SIZE,
        "ward_bounds": [round(bx0, 1), round(bz0, 1), round(bx1, 1), round(bz1, 1)],
        "ward_area_km2": round(ward_poly.area / 1e6, 2),
        "ward_boundary_ring": ward_ring,
        "scramble_core_bounds": [sx0, sz0, sx1, sz1],
        "chunk_keys": all_chunk_keys,
        "skyline": skyline,
        "featured_landmarks": landmark_records,
        "overview_ground": overview_ground,
        "coverage_and_limitations": {
            "total_plateau_buildings": len(seen_gml),
            "ward_chunk_buildings": len(all_buildings),
            "scramble_core_parts": len(scramble_layout["buildings"]),
            "scramble_replaced_raw_buildings": scramble_excluded_count,
            "measured_pointcloud_heights": measured_count,
            "fallback_3m_approximate_heights": fallback3m_count,
            "exact_polygon_footprints": exact_ring_count + len(scramble_layout["buildings"]),
            "oriented_obb_footprints": len(all_buildings) - exact_ring_count,
            "road_polygons": len(ground_polys["roads"]),
            "park_polygons": len(ground_polys["parks"]),
            "water_polygons": len(ground_polys["water"]),
            "rail_polygons": len(ground_polys["rail"]),
            "style_counts": dict(style_counts),
            "usage_counts": dict(usage_counts),
            "notes": [
                "681 PLATEAU buildings carry official 3.0m fallback height ('取得不可のため一律値（3m）') and are explicitly flagged with fb3m=1.",
                "PLATEAU LOD1 heights represent point-cloud medians, not spire tips or parapet details.",
                "Ground elevation is flattened to y=0m for combat physics; DEM10B terrain slope is not yet applied to walking collision.",
                "Ordinary buildings use PLATEAU oriented bounding rectangles (OBBs) aligned to street yaw; featured landmarks, tall towers (>=75m), major stations/shrines, and Scramble core use exact PLATEAU polygon footprints.",
                "Building interiors are hollow destructible shells; full multi-floor interior furnishings are not modeled.",
            ],
        },
        "sources_and_licenses": [
            {
                "dataset": "Project PLATEAU 3D都市モデル（渋谷区 13113、2025年度）建築物LOD1",
                "provider": "国土交通省 (MLIT)",
                "url": pb.URIS["13113"],
                "license": "CC BY 4.0",
                "license_url": "https://www.mlit.go.jp/plateau/site-policy/",
            },
            {
                "dataset": "Project PLATEAU 3D都市モデル（渋谷区 13113、2025年度）道路・土地利用 MVT",
                "provider": "東京都・国土交通省 (MLIT)",
                "url": "https://api.plateauview.mlit.go.jp/datacatalog/mvt/13113-tran-lod1-2025/tilejson.json",
                "license": "CC BY 4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
            },
            {
                "dataset": "国土数値情報 行政区域データ（東京都 N03-20250101_13）",
                "provider": "国土交通省 (MLIT)",
                "url": "https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-N03-2025.html",
                "license": "国土数値情報ダウンロードサービス利用約款 / CC BY 4.0",
                "sha256": N03_SHA256,
            },
            {
                "dataset": "渋谷駅前スクランブル交差点 5本横断歩道標線（地理院地図 全国最新写真 z18 由来）",
                "provider": "国土地理院 (GSI)",
                "url": "https://maps.gsi.go.jp/development/ichiran.html",
                "license": "国土地理院コンテンツ利用規約",
            },
        ],
    }

    print("5/5 Writing compressed map pack...", flush=True)
    m_bytes = gzip.compress(json.dumps(manifest, separators=(",", ":"), ensure_ascii=False).encode("utf8"), compresslevel=6, mtime=0)
    c_bytes = gzip.compress(json.dumps(chunks_payload, separators=(",", ":"), ensure_ascii=False).encode("utf8"), compresslevel=6, mtime=0)
    m_path = out_dir / "shibuya_ward_2025_manifest.json.gz"
    c_path = out_dir / "shibuya_ward_2025_chunks.json.gz"
    m_path.write_bytes(m_bytes)
    c_path.write_bytes(c_bytes)
    print(f"Done! manifest={len(m_bytes)/1024:.1f} KB, chunks={len(c_bytes)/1024:.1f} KB, total={(len(m_bytes)+len(c_bytes))/1024/1024:.2f} MB, chunks_count={len(all_chunk_keys)}", flush=True)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bldg-cache", type=Path, required=True, help="Directory with 13113 B3DM tiles & tileset.json")
    parser.add_argument("--ground-gz", type=Path, required=True, help="Path to 13113-ground.json.gz")
    parser.add_argument("--boundary-zip", type=Path, required=True, help="Path to N03-20250101_13_GML.zip")
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "data" / "city-maps" / "shibuya-ward-2025")
    args = parser.parse_args()
    build_pack(args.bldg_cache, args.ground_gz, args.boundary_zip, args.output)


if __name__ == "__main__":
    main()
