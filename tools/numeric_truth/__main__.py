"""Read pinned inputs in place. Emit JSON evidence to stdout only."""

import hashlib
import json
import math
import platform
import struct
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path
from time import process_time_ns

from . import polygon, query

ROOT = Path(__file__).resolve().parents[2]
LAYOUT = "web/previews/shibuya-scramble/scramble_source_layout.json"
TW = "web/tw-buildings/"
MEMBERS = "data/VW-140-city-members-sample.json"
PINS = {
    LAYOUT: "6b33c52c7a9d7afda290277639936f1af48981c207da85c547fed5cf409e8671",
    TW + "manifest.json": "af806f87947b55644391d47a76ff265a2034c7a6697066a4122aa9d28b25478c",
    MEMBERS: "fbc8b47a293ed36b2cf393c3ee617e2bcda3aa809dba5ffc05067bd66a40f2fc",
}


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_sources(root):
    files = {}

    def read(name, expected):
        data = (root / name).read_bytes()
        if digest(data) != expected:
            raise ValueError("source digest mismatch " + name)
        files[name] = dict(bytes=len(data), sha256=expected)
        return data

    raw = {k: json.loads(read(k, v)) for k, v in PINS.items()}
    frames = {}
    for entry in raw[TW + "manifest.json"]:
        # tools/tw_preview_roles.py and tests/tw_building_preview.test.mjs
        name, n = entry["id"], entry["voxels"]
        data = read(TW + name + ".vec1", entry["sha256"])
        if len(data) != 24 + 18*n or struct.unpack_from("<6I", data) != (0x31434556, 21, n, n, 0, 0):
            raise ValueError("unexpected VEC1 header " + name)
        pts = list(struct.iter_unpack("<3f", data[24:24 + 12*n]))
        if len(set(pts)) != n or not all(math.isfinite(x) for p in pts for x in p):
            raise ValueError("invalid centers " + name)
        frames[name] = pts
    return files, raw[LAYOUT], raw[MEMBERS]["samples"], frames


def windows(pts, width):
    return [pts[i:i + width] for i in range(len(pts) - width + 1)]


def analyze(sources):
    files, layout, samples, frames = sources
    rows, planar, spatial = {}, [], []
    groups = {"buildings": {}, "roads": {}}
    for group in ("buildings", "roads", "walkways"):
        for index, item in enumerate(layout[group]):
            key = f"{group}/{index}"
            rings = item["rings"] if group == "buildings" else item
            row = rows[key] = polygon(rings)
            if group == "buildings":
                row.update({k: item[k] for k in ("source_key", "exact", "fallback")})
            if row["status"] != "VALID":
                continue
            if group in groups:
                groups[group][key] = rings
            row["hole_vertex_checks"] = [polygon(rings, hole[0])["status"] for hole in rings[1:]]
            for ring in rings:
                planar.extend(windows(ring + ring[:2], 3))

    for sample in samples:
        member = sample["member"]
        ring = member["poly"]
        row = rows[member["id"]] = polygon([ring])
        row.update(category=sample["category"], recorded_thickness=sample["thickness"])
        if row["status"] == "VALID":
            planar.extend(windows(ring + ring[:2], 3))

    pairs = {}
    for group, shapes in groups.items():
        # Within one source layer only. Never compare local member frames.
        counts, contacts = Counter(), []
        for (left, a), (right, b) in combinations(shapes.items(), 2):
            for i, p in enumerate(a[0]):
                for j, q in enumerate(b[0]):
                    segments = [p, a[0][(i+1) % len(a[0])], q, b[0][(j+1) % len(b[0])]]
                    result = query("segments", segments)["status"]
                    counts[result] += 1
                    if result != "DISJOINT":
                        contacts.append([left, i, right, j, result])
        pairs[group] = dict(counts=counts, contacts=contacts)

    vectors = {}
    for name, pts in frames.items():
        batch = windows(pts, 4)
        spatial.extend(batch)
        vectors[name] = dict(centers=len(pts), signs=sign_counts("orient3d", batch))
    data = dict(files=files, total_bytes=sum(f["bytes"] for f in files.values()),
                polygons=rows, outer_edge_pairs=pairs, vec1=vectors,
                planar_signs=sign_counts("orient2d", planar))
    return data, planar, spatial


def sign_counts(op, batch):
    return Counter(str(query(op, pts)["sign"]) for pts in batch)


def naive2(p):
    (x, y), (u, v), (a, b) = p
    d = (x-a)*(v-b) - (y-b)*(u-a)
    return (d > 0) - (d < 0)


def naive3(p):
    a, b, c, d = p
    x, y, z = (a[i]-d[i] for i in range(3))
    u, v, w = (b[i]-d[i] for i in range(3))
    h, k, t = (c[i]-d[i] for i in range(3))
    det = x*(v*t-w*k) + u*(k*z-t*y) + h*(y*w-z*v)
    return (det > 0) - (det < 0)


def bench(op, batch, baseline, repeats=41):
    def exact(p):
        return query(op, p)["sign"]

    a = [baseline(p) for p in batch]
    b = [exact(p) for p in batch]
    samples = {"naive": [], "exact": []}
    paths = [("naive", baseline), ("exact", exact)]
    for i in range(repeats):
        for key, fn in paths[::(-1 if i % 2 else 1)]:
            start = process_time_ns()
            for p in batch:
                fn(p)
            samples[key].append(process_time_ns() - start)
    quantiles = {k: {str(n): sorted(v)[math.ceil(n*repeats/100)-1] for n in (50, 95, 99)}
                 for k, v in samples.items()}
    t0, t1 = (quantiles[k]["50"] for k in ("naive", "exact"))
    return dict(cases=len(batch), batch_json_bytes=len(encode(batch)),
                batch_sha256=digest(encode(batch)), naive_differences=sum(x != y for x, y in zip(a, b)),
                batch_cpu_ns=samples, percentiles_ns=quantiles, median_extra_ns=t1-t0, median_ratio=t1/t0)


def main():
    start = process_time_ns()
    try:
        sources = read_sources(ROOT)
    except (OSError, ValueError) as exc:
        print(json.dumps(dict(status="WAIT_INPUT", reason=str(exc))))
        return 2
    loaded = process_time_ns()
    facts, planar, spatial = analyze(sources)
    analyzed = process_time_ns()
    result = dict(status="OFFLINE_ONLY", python=platform.python_version(), host=platform.machine(),
                  input_cpu_ns=loaded-start, analysis_cpu_ns=analyzed-loaded,
                  facts=facts, facts_bytes=len(encode(facts)), facts_sha256=digest(encode(facts)),
                  orient2d=bench("orient2d", planar, naive2), orient3d=bench("orient3d", spatial, naive3),
                  device="WAIT_INPUT", cross_language="WAIT_INPUT", live_eye="WAIT_INPUT")
    sys.stdout.buffer.write(encode(result) + b"\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
