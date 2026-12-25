"""One immutable display sample. No query surface, scene writes or GPU claims."""
import hashlib
import json
import math
import platform
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

import vw261_depth_reconstruction as depth
import vw262_depth_hierarchy_prefilter as hierarchy
import vw263_normal_from_depth as normals
import vw266_ao_composite_contract as lighting

SHA = "ae859a4be886a7911dd97faebaea7ed3d87584a7889044910b41ccef44e99e31"
CAMERA = dict(projection="symmetric-ortho", eye=[5, 14, 15], target=[-19, 14, -17],
              up=[0, 1, 0], width=65, height=65, span=32, near=1, far=80,
              reverseZ=False, units="m Y-up", depth="normalized01", clear=1,
              pixels="top-left centers")
N, MAX_CODE = 65, (1 << 24) - 1
KERNELS = {
    depth: "c3db659b4566bf7d97b88496b7e77ff61c97ae64e577b45798e6aaad37c6c2de",
    hierarchy: "0059e18a6315c01bb6843d774da4074e387d48734778ff4453c14094696b68aa",
    normals: "9e580961c4caab5e54f053b9bc225e69c0a4c5a7d4cc756c5d2928d0a7c91f70",
    lighting: "248097445ecc8455d7f31981e8d05db13367d898974356e8f3fcb4a970556cf2",
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def finite(x):
    return type(x) in (float, int) and math.isfinite(x)


def vector(v, lo, hi):
    return (type(v) in (list, tuple) and len(v) == 3
            and all(finite(x) and lo <= x <= hi for x in v))


def load(path):
    require(path.is_file(), "WAIT_INPUT: capture file required")
    for module, digest in KERNELS.items():
        require(hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest() == digest,
                "R2 kernel changed")
    with path.open("rb") as fp:
        raw = fp.read(1_231_910)
    require(len(raw) == 1_231_909 and hashlib.sha256(raw).hexdigest() == SHA,
            "WAIT_INPUT: missing or changed display snapshot (including camera/IDs/oracle)")
    return json.loads(raw)


def raster(positions, triangles):
    # Camera basis for the one pinned pose. Project float32 vertices in double,
    # interpolate axial metres, then round only the nearest surface to UNORM24.
    projected = []
    for i in range(0, len(positions), 3):
        x, y, z = positions[i]-5, positions[i+1]-14, positions[i+2]-15
        projected.append((32 + (.8*x-.6*z)*N/32, 32 - y*N/32, -.6*x-.8*z))
    nearest = [80.] * (N*N)
    candidates = [[] for _ in nearest]
    faces = [-1] * (N*N)
    for face, (_, vertices, _) in enumerate(triangles):
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = (projected[k] for k in vertices)
        area = (bx-ax)*(cy-ay) - (by-ay)*(cx-ax)
        if area >= 0:  # screen Y points down, FrontSide only
            continue
        for y in range(max(0, math.ceil(min(ay, by, cy))), min(N, 1+int(max(ay, by, cy)))):
            for x in range(max(0, math.ceil(min(ax, bx, cx))), min(N, 1+int(max(ax, bx, cx)))):
                u = ((x-ax)*(cy-ay)-(y-ay)*(cx-ax))/area
                v = ((bx-ax)*(y-ay)-(by-ay)*(x-ax))/area
                if min(u, v, 1-u-v) < -1e-12:
                    continue
                d = az + (bz-az)*u + (cz-az)*v
                k = y*N+x
                if 1 <= d < 80:
                    candidates[k].append((d, face))
                if 1 <= d < nearest[k]:
                    faces[k], nearest[k] = face, d
    ties = {}
    for k, hits in enumerate(candidates):
        close = [f for d, f in hits if d-nearest[k] <= 1e-9]
        if len(close) > 1:
            ties[k] = close
            faces[k] = -2
    return faces, [round((d-1)*MAX_CODE/79) for d in nearest], nearest, ties


def unproject(x, y, code, face):
    require(all(type(i) is int and 0 <= i < N for i in (x, y)), "pixel")
    require(type(code) is int and 0 <= code <= MAX_CODE, "depth code")
    require(type(face) is int and -2 <= face < 4644 and
            (face == -1) == (code == MAX_CODE), "clear/face")
    if face == -1:
        return None
    p = depth.reconstruct_view_pos_ortho(x, y, code/MAX_CODE, N, N, -16, 16, -16, 16, 1, 80)
    require(vector(p, -80, 16) and -80 < p[2] <= -1, "position")
    return p


def pyramid(grid):
    require(type(grid) is list and len(grid) == N and all(
        type(row) is list and len(row) == N and all(
            finite(v) and (v == -1 or 1 <= v < 80) for v in row) for row in grid), "metric grid")
    return hierarchy.build_depth_pyramid(grid, mode="min", levels=8, sentinel=-1.)


def shade(rgb, n, ao, baked):
    require(vector(rgb, 0, 1) and finite(ao) and 0 <= ao <= 1 and type(baked) is bool,
            "linear inputs")
    require(vector(n, -1, 1) and n[2] > 0 and abs(math.hypot(*n)-1) < 1e-9, "normal")
    # Unit view light (0.6, 0, 0.8). Both AO and emission are diagnostic controls.
    lambert = max(0., .6*n[0]+.8*n[2])
    out = lighting.compose_linear_lighting(tuple(.2*c for c in rgb),
                                          tuple(.7*c*lambert for c in rgb),
                                          (.01, .02, .03), ao, baked_ao_applied=baked)
    require(vector(out, 0, 1), "linear output")
    return out


def combine(faces, codes, triangles):
    require(len(faces) == len(codes) == N*N, "frame length")
    pos = [[unproject(x, y, codes[y*N+x], faces[y*N+x]) for x in range(N)] for y in range(N)]
    levels = pyramid([[-p[2] if p else -1. for p in row] for row in pos])
    outputs = []
    for k, face in enumerate(faces):
        y, x = divmod(k, N)
        if face == -1:
            outputs.append(None)
            continue
        p = pos[y][x]
        # Four neighbors must belong to the same isolated quad. Reject all silhouettes.
        if (face == -2 or x in (0, N-1) or y in (0, N-1)
                or any(faces[k+j]//2 != face//2 for j in (-N, N, -1, 1))):
            outputs.append([p, None])
            continue
        result = normals.reconstruct_normal_at(pos, x, y, discontinuity_threshold=.8)
        require(result["valid"], "invalid planar stencil")
        n = result["normal"]
        rgb = triangles[face][2]
        outputs.append([p, n, shade(rgb, n, .35, False), shade(rgb, n, 0., False),
                        shade(rgb, n, .35, True)])
    return levels, outputs


def verify(data, frame, levels, outputs):
    faces, codes, distances, ties = frame
    ref, tris, ids = data["oracle"], data["triangles"], data["ids"]
    require(len(ref) == len(outputs) == N*N and len(set(ids)) == len(ids) == 387, "coverage")
    counts, err = Counter(), Counter()
    seen, shaded = set(), set()

    def check(key, delta, limit):
        require(finite(delta) and 0 <= delta <= limit, f"{key} error {delta}")
        err[key] = max(err[key], delta)

    for i, hit in enumerate(ref):
        face, out = faces[i], outputs[i]
        if hit is None:
            require(face == -1 and out is None and codes[i] == MAX_CODE, "background")
            counts["clear"] += 1
            continue
        fi, metres, xyz, normal, close = hit
        require(ties.get(i, [face]) == close, f"nearest set at {i}")
        if len(close) > 1:
            counts["ambiguous"] += 1
            require(face == -2 and out[1] is None, "ambiguous identity")
        require((face == fi or face == -2) and out is not None, f"triangle at {i}: {face} vs {fi}")
        require(codes[i] == round((metres-1)*MAX_CODE/79), "wrong depth word")
        member, _, color = tris[fi]
        if face >= 0:
            seen.add(ids[member])
        counts["hit"] += 1
        check("rasterM", abs(distances[i]-metres), 1e-9)
        check("positionM", math.dist(out[0], xyz), 2.36e-6)
        y, x = divmod(i, N)
        neighbors = [ref[i+d] for d in (-N, -1, 1, N)] if 0 < x < N-1 and 0 < y < N-1 else []
        planar = len(close) == 1 and len(neighbors) == 4 and all(
            h and len(h[4]) == 1 and tris[h[0]][0] == member and math.dist(h[3], normal) < 1e-9 for h in neighbors)
        require(planar == (out[1] is not None), "stencil selection")
        if not planar:
            counts["rejectedBoundary"] += 1
            continue
        shaded.add(ids[member])
        counts["shaded"] += 1
        check("normalDeg", math.degrees(2*math.asin(math.dist(normal, out[1])/2)), .001)
        cosine = max(0., math.fsum(a*b for a, b in zip(normal, (3, 0, 4)))/5)
        for index, ao in enumerate((.35, 0., 1.), 2):
            truth = [c*(.7*cosine+.2*ao)+(j+1)/100 for j, c in enumerate(color)]
            require(vector(out[index], 0, 1), "nonfinite result")
            check("linearRGB", max(abs(v-w) for v, w in zip(out[index], truth)), 1e-5)
    require((counts["hit"], counts["ambiguous"], counts["shaded"]) == (2244, 115, 436),
            "empty/changed coverage")
    require(len(levels) == 8, "level count")
    for z, level in enumerate(levels):
        s = 2**z
        width = math.ceil(N/s)
        require(len(level) == width and all(len(r) == width for r in level), "pyramid shape")
        for y, row in enumerate(level):
            for x, value in enumerate(row):
                hits = [ref[j*N+i][1] for j in range(s*y, min(N, s*y+s))
                        for i in range(s*x, min(N, s*x+s)) if ref[j*N+i]]
                if hits:
                    check("minM", abs(value-min(hits)), 2.36e-6)
                else:
                    require(value == -1., "min background")
                counts["minCellsIncludingBase"] += 1
    differences = []
    for x, y, uid, distance in data["observer"]:
        k = y*N+x
        if faces[k] == -2:
            require(uid in [ids[tris[j][0]] for j in ties[k]], "ambiguous observer UID")
            check("observerM", abs(distance-distances[k]), 1e-9)
            counts["ambiguousObserver"] += 1
        elif faces[k] == -1:
            if uid is None:
                counts["bothEmpty"] += 1
            else:
                differences.append([x, y, uid, distance])
        else:
            require(ids[tris[faces[k]][0]] == uid, "full scene UID")
            check("observerM", abs(distance-distances[k]), 1e-9)
            counts["sameObserverHit"] += 1
    require(counts["sameObserverHit"] + counts["ambiguousObserver"] == 31 and counts["bothEmpty"] == 49
            and len(differences) == 1, "observer coverage")
    return dict(counts=counts, maxErrors=err, hitMembers=len(seen), shadedMembers=len(shaded),
                fullSceneOnly=differences)


def run(path):
    data = load(path)
    require(data["camera"] == CAMERA, "camera")

    def once():
        t0, w0 = time.process_time_ns(), time.perf_counter_ns()
        frame = raster(data["positions"], data["triangles"])
        t1 = time.process_time_ns()
        levels, out = combine(*frame[:2], data["triangles"])
        t2 = time.process_time_ns()
        result = verify(data, frame, levels, out)
        t3 = time.process_time_ns()
        timings = [(t1-t0)/1e6, (t2-t1)/1e6, (t3-t2)/1e6, (t3-t0)/1e6,
                   (time.perf_counter_ns()-w0)/1e6]
        return result, timings, frame, levels, out

    result, _, frame, levels, out = once()
    samples = []
    for _ in range(9):
        report, timing, f, l, o = once()
        require((report, f, l, o) == (result, frame, levels, out), "unstable result")
        samples.append(timing)
    raw = b"".join(i.to_bytes(3, "little") for i in frame[1])
    result.update(status="OFFLINE_DISPLAY_ONLY", gpu="WAIT_INPUT", actualPixels="UNKNOWN",
                  compilerObserverIntegration="WAIT_INPUT", snapshotSHA256=SHA,
                  sourceBufferBytes=data["bytes"], snapshotBytes=path.stat().st_size,
                  packedDepthBytes=len(raw), packedDepthSHA256=hashlib.sha256(raw).hexdigest(),
                  timing=dict(python=platform.python_version(), platform=platform.platform(),
                              columnsMs=["rasterCPU","combineCPU","verifyCPU","totalCPU","wall"],
                              warmups=1, samples=samples, median=list(map(statistics.median,zip(*samples)))))
    return dict(report=result, depth24=frame[1], triangle=frame[0], ties=frame[3], rasterM=frame[2],
                minLevelsM=levels, samples=out)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("WAIT_INPUT: supply capture.mjs output")
    try:
        print(json.dumps(run(Path(sys.argv[1])), allow_nan=False, separators=(",", ":")))
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
