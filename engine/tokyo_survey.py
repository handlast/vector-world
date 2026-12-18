"""Opt-in source-backed Tokyo skyline preview; never changes combat geometry."""
from __future__ import annotations

import gzip
import json
import math
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

# Common WGS84 reference near Shibuya crossing. East +X; north -Z; one unit/metre.
ANCHOR_LON_LAT = (139.70055, 35.65950)
EXTENT = 5000.0
CELL = 512.0
INPUT_LIMIT = 40_000_000
RECORD_LIMIT = 250_000
RENDER_PER_CHUNK = 140
SKYLINE_LIMIT = 384
WARDS = ("shibuya", "shinjuku")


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


def _number(value) -> float:
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("non-finite or non-numeric survey value")
    return float(value)


def load_survey_file(path: str | Path) -> dict:
    path = Path(path)
    reader = gzip.open if path.suffix == ".gz" else open
    with reader(path, "rb") as f:
        raw = f.read(INPUT_LIMIT + 1)
    if len(raw) > INPUT_LIMIT:
        raise ValueError("survey manifest exceeds preview size limit")
    return json.loads(raw)


def build_survey_manifest(data: dict, *, inner_cut: float) -> dict:
    """Validate compact source measurements, keep bounded render proxies, never invent heights."""
    if not isinstance(data, dict) or data.get("schema") != "tokyo-survey/1":
        raise ValueError("unknown survey schema")
    wards = data.get("wards")
    if not isinstance(wards, list) or not wards or len(wards) > len(WARDS):
        raise ValueError("invalid survey ward list")
    report, landmarks, tall, cells = {}, [], [], defaultdict(list)
    rowcount = 0
    for ward in wards:
        key = ward.get("id")
        if key not in WARDS or key in report:
            raise ValueError("unknown or repeated ward")
        source = ward.get("source")
        if not isinstance(source, str) or not source.startswith("https://") or len(source) > 500:
            raise ValueError("survey data needs HTTPS provenance")
        coverage = ward.get("coverage")
        if not isinstance(coverage, str) or not coverage.strip() or len(coverage) > 180:
            raise ValueError("survey data needs reported coverage")
        records = ward.get("buildings", [])
        if not isinstance(records, list) or not records or (rowcount := rowcount + len(records)) > RECORD_LIMIT:
            raise ValueError("invalid survey building count")
        seen, clipped, retained = set(), 0, 0
        for record in records:
            if not isinstance(record, list) or len(record) != 5:
                raise ValueError("expected [lon, lat, width, depth, height]")
            lon, lat, w, d, height = map(_number, record)
            if not (139.5 <= lon <= 139.95 and 35.45 <= lat <= 35.95 and
                    .5 <= min(w, d) <= max(w, d) <= 500 and .75 <= height <= 600):
                raise ValueError("source record exceeds Tokyo preview bounds")
            x, z = project(lon, lat)
            # Preserve the authored playable core; don't draw boxes on top of it.
            if (abs(x) + w / 2 > EXTENT or abs(z) + d / 2 > EXTENT or
                    (abs(x) - w / 2 < inner_cut and abs(z) - d / 2 < inner_cut)):
                clipped += 1
                continue
            dedup = (round(x, 1), round(z, 1), round(w, 1), round(d, 1), round(height, 1))
            if dedup in seen:
                continue
            seen.add(dedup)
            seed = ((int(abs(x) * 113) ^ int(abs(z) * 97)) % 1000) / 1000
            row = [*dedup, 0 if key == "shinjuku" else 5, seed]
            if height >= 95:
                tall.append((-height, key, row))
            else:
                cells[(math.floor(x / CELL), math.floor(z / CELL))].append((-height, key, row))
        for point in ward.get("landmarks", [])[:80]:
            if not isinstance(point, list) or len(point) != 3 or not isinstance(point[0], str):
                raise ValueError("invalid survey landmark")
            lon, lat = map(_number, point[1:])
            x, z = project(lon, lat)
            if max(abs(x), abs(z)) <= EXTENT:
                landmarks.append({"id": "%s_%d" % (key, len(landmarks)), "name": point[0][:90],
                                  "x": round(x, 1), "z": round(z, 1), "h": 0})
        report[key] = {"source":source, "coverage":coverage, "source_records":len(records),
                       "clipped_or_core":clipped, "render_proxies":retained}
    tall.sort()
    global_skyline = tall[:SKYLINE_LIMIT]
    for hh, key, row in tall[SKYLINE_LIMIT:]:
        cells[(math.floor(row[0] / CELL), math.floor(row[1] / CELL))].append((hh, key, row))
    grouped = [item for bucket in cells.values() for item in sorted(bucket)[:RENDER_PER_CHUNK]]
    for _, ward_id, _ in global_skyline + grouped:
        report[ward_id]["render_proxies"] += 1
    return {"extent":EXTENT, "seed":202613, "landmarks":landmarks, "parks":[], "corridors":[],
            "buildings":[row for _, _, row in global_skyline + grouped],
            "survey_skyline_count":len(global_skyline),
            "survey":{"kind":"source_building_proxy_preview","wards":report,"origin":ANCHOR_LON_LAT}}


def load_compiled_survey(path: str | Path, *, inner_cut: float) -> dict:
    """Reuse one validated projection across connections; detect explicit file revision."""
    file = Path(path).resolve(strict=True)
    stat = file.stat()
    return _compile_cached(str(file), stat.st_mtime_ns, stat.st_size, float(inner_cut))


@lru_cache(maxsize=2)
def _compile_cached(path: str, _mtime_ns: int, _size: int, inner_cut: float) -> dict:
    return build_survey_manifest(load_survey_file(path), inner_cut=inner_cut)
