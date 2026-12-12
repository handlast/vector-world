"""Bounded, pointwise Shrine samples. Damage is applied by the normal destruction engine."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import math
import numpy as np

MAX_CUT_SEGMENTS_PER_PULSE = 12
MAX_DUST_SAMPLES_PER_PULSE = 8
MAX_SHATTER_SAMPLES_PER_PULSE = 48


@dataclass(frozen=True)
class AcceptedCut:
    a: tuple[float, float, float] | None
    b: tuple[float, float, float] | None
    normal: tuple[float, float, float] | None = None
    material: str | None = None


def _finite3(vec) -> bool:
    return vec is not None and len(vec) == 3 and math.isfinite(vec[0]) and math.isfinite(vec[1]) and math.isfinite(vec[2])


def segment_intersects_sphere(a, b, center, radius_sq: float) -> bool:
    """Return True if the closed line segment a->b intersects or lies inside the sphere."""
    ax, ay, az = float(a[0]), float(a[1]), float(a[2])
    bx, by, bz = float(b[0]), float(b[1]), float(b[2])
    cx, cy, cz = float(center[0]), float(center[1]), float(center[2])
    abx, aby, abz = bx - ax, by - ay, bz - az
    ab_len2 = abx * abx + aby * aby + abz * abz
    if ab_len2 <= 1e-12:
        dx, dy, dz = ax - cx, ay - cy, az - cz
        return (dx * dx + dy * dy + dz * dz) <= radius_sq
    t = ((cx - ax) * abx + (cy - ay) * aby + (cz - az) * abz) / ab_len2
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    qx = ax + t * abx - cx
    qy = ay + t * aby - cy
    qz = az + t * abz - cz
    return (qx * qx + qy * qy + qz * qz) <= radius_sq


def segment_clear_of_excluded(a, b, excluded) -> bool:
    """Return True iff the entire closed segment a->b stays strictly outside every excluded sphere."""
    for center, r2 in excluded:
        if segment_intersects_sphere(a, b, center, float(r2)):
            return False
    return True


def _point_clear_of_excluded(pt, excluded) -> bool:
    px, py, pz = float(pt[0]), float(pt[1]), float(pt[2])
    for center, r2 in excluded:
        dx = px - float(center[0])
        dy = py - float(center[1])
        dz = pz - float(center[2])
        if (dx * dx + dy * dy + dz * dz) <= float(r2):
            return False
    return True


def cut_visual_sample(accepted_cuts, *, excluded=(), limit: int = MAX_CUT_SEGMENTS_PER_PULSE) -> list[dict]:
    """Sample up to `limit` representative straight cut segments from accepted vector-block cuts."""
    valid = []
    for cut in accepted_cuts:
        a = getattr(cut, "a", None)
        b = getattr(cut, "b", None)
        if not (_finite3(a) and _finite3(b)):
            continue
        pa = tuple(round(float(v), 4) for v in a)
        pb = tuple(round(float(v), 4) for v in b)
        if pa == pb:
            continue
        if excluded and not segment_clear_of_excluded(pa, pb, excluded):
            continue
        valid.append((pa, pb, getattr(cut, "normal", None), getattr(cut, "material", None)))
    if not valid or limit <= 0:
        return []
    if len(valid) > limit:
        chosen = [valid[i * len(valid) // limit] for i in range(limit)]
    else:
        chosen = valid
    segments = []
    for pa, pb, normal, material in chosen:
        seg = {"a": list(pa), "b": list(pb)}
        if _finite3(normal):
            nx, ny, nz = (float(v) for v in normal)
            nlen = math.sqrt(nx * nx + ny * ny + nz * nz)
            if nlen > 1e-4:
                seg["normal"] = [round(nx / nlen, 4), round(ny / nlen, 4), round(nz / nlen, 4)]
        if isinstance(material, str) and material:
            seg["material"] = material
        segments.append(seg)
    return segments


def dust_visual_sample(dust_points, *, excluded=(), limit: int = MAX_DUST_SAMPLES_PER_PULSE) -> list[list[float]]:
    """Sample up to `limit` real pulverized vector-block world coordinates."""
    valid = []
    for pt in dust_points:
        if not _finite3(pt):
            continue
        if excluded and not _point_clear_of_excluded(pt, excluded):
            continue
        valid.append(pt)
    if not valid or limit <= 0:
        return []
    if len(valid) > limit:
        valid = [valid[i * len(valid) // limit] for i in range(limit)]
    return [[round(float(v), 4) for v in pt] for pt in valid]


def shatter_visual_sample(shatter_points, *, excluded=(), limit: int = MAX_SHATTER_SAMPLES_PER_PULSE) -> list[list]:
    """Sample up to `limit` real erased/pulverized voxel `[x, y, z, rgb_hex]` entries for micro-voxel bursts."""
    valid = []
    for entry in shatter_points:
        if entry is None or len(entry) < 3:
            continue
        pt = (entry[0], entry[1], entry[2])
        if not _finite3(pt):
            continue
        if excluded and not _point_clear_of_excluded(pt, excluded):
            continue
        color = int(entry[3]) & 0xFFFFFF if len(entry) >= 4 else 0x8E95A3
        valid.append((pt[0], pt[1], pt[2], color))
    if not valid or limit <= 0:
        return []
    if len(valid) > limit:
        valid = [valid[i * len(valid) // limit] for i in range(limit)]
    return [[round(float(x), 3), round(float(y), 3), round(float(z), 3), int(c)] for x, y, z, c in valid]


def prepare_shrine_index(game):
    """Index static candidates by their authored environment cells."""
    slash = game.slash_system
    raw = np.fromiter((i for bucket in slash.environment_cells.values() for i in bucket),
                      dtype=np.intp)
    raw = raw[raw < len(game._destructible_env_mask)]
    ids = raw[game._destructible_env_mask[raw] & ~game._bonded_mask[raw]]
    # Match SlashSystem._environment_cell, which divides in double precision.
    xyz = game.rasterizer.positions[ids].astype(np.float64)
    cells = np.floor(xyz / slash.environment_cell_size).astype(np.int32).T.copy()
    slash._shrine_index = ids, cells


class ShrineVectorField:
    # Alternate sectors each pulse to bound the candidate scan.
    def __init__(self, center, radius):
        self.center = np.asarray(center, dtype=np.float32)
        self.radius = float(radius)
        self.wide_area = self.radius > 42.0  # Preserve the standard 42 m field.
        self.excluded = ()
        self.indices = None
        self.sectors = None
        self.turn = 0
        self.pulverized = 0
        self.contacts = []
        self.accepted_cuts: list[AcceptedCut] = []
        self.dust_points: list[tuple[float, float, float]] = []
        self.shatter_points = []
        self.fatigue = {}

    def begin(self, excluded):
        self.excluded = tuple((np.asarray(c, dtype=np.float32), float(r)**2) for c,r in excluded)
        self.turn += 1
        self.pulverized = 0
        self.contacts = []
        self.accepted_cuts = []
        self.dust_points = []
        self.shatter_points = []

    def inside(self, pts):
        d = pts-self.center
        ok = np.einsum("ij,ij->i", d,d) <= self.radius**2
        for c,r2 in self.excluded:
            d = pts-c
            ok &= np.einsum("ij,ij->i", d,d) > r2
        return ok

    def candidates(self, game):
        if self.indices is None:
            # Compile this stationary field once from occupied static buckets.
            # Do not inherit small per-impact scan limits or miss the 42m rim.
            slash = game.slash_system
            cmin = slash._environment_cell(self.center-self.radius)
            cmax = slash._environment_cell(self.center+self.radius)
            index = getattr(slash, "_shrine_index", None)
            if index is None:
                raw = np.fromiter((i for (x, y, z), bucket in slash.environment_cells.items()
                                   if cmin[0] <= x <= cmax[0] and cmin[1] <= y <= cmax[1]
                                   and cmin[2] <= z <= cmax[2] for i in bucket), dtype=np.intp)
                raw = raw[raw < len(game._destructible_env_mask)]
                self.indices = raw[game._destructible_env_mask[raw] & ~game._bonded_mask[raw]]
            else:
                ids, (x, y, z) = index
                self.indices = ids[(x >= cmin[0]) & (x <= cmax[0]) &
                                   (y >= cmin[1]) & (y <= cmax[1]) &
                                   (z >= cmin[2]) & (z <= cmax[2])]
            pos = game.rasterizer.positions[self.indices]-self.center
            x, _, z = pos.T
            self.sectors = np.floor(np.arctan2(z, x) * (4 / np.pi)).astype(np.int8) % 8
            if self.wide_area:
                # Rank once per field. Clear successive foundation layers
                # from the center out before spending cuts on loose props.
                height = game.rasterizer.positions[self.indices, 1]
                layer = np.floor(np.maximum(height, 0.0) / 3.68)
                structures = getattr(getattr(game, "collision", None), "vector_buildings", None)
                if structures is not None:
                    layer[structures.owner[self.indices] < 0] += self.radius
                order = np.argsort(layer * (self.radius * 0.35)**2 + x * x + z * z, kind="stable")
                self.indices = self.indices[order]
                self.sectors = self.sectors[order]
            odd = (self.sectors & 1) != 0
            self._halves = self.indices[~odd], self.indices[odd]
        return self._halves[self.turn % 2]

    def spread(self, ids, maximum):
        if not self.wide_area and len(ids) > maximum:
            return ids[np.arange(maximum) * len(ids) // maximum]
        return ids[:maximum]

    def load_bonds(self, assembly, delivered):
        # Exposure fatigue belongs to this active field. Only a live, directly
        # touched member builds it; hard edges shear on repeated pulses but
        # untouched supports and independent buildings retain their strength.
        for name,peak in tuple(delivered.items()):
            k=(id(assembly),name)
            cumulative=min(8.,self.fatigue.get(k,0.)+.56*peak)
            self.fatigue[k]=cumulative
            delivered[name]=peak+cumulative-.56*peak

    def witness(self, points):
        if len(points):
            slots = min(4-len(self.contacts), len(points))
            if slots:
                self.contacts.extend(points[i].tolist() for i in np.arange(slots)*len(points)//slots)

    def record_dust_groups(self, game, ids, groups):
        """Match record_dust per group, with one gather and sphere test."""
        raster = game.rasterizer
        points = raster.positions[ids] + raster.offsets[ids]
        inside = self.inside(points)
        starts = np.cumsum(np.fromiter(map(len, groups), dtype=np.intp))
        counts = np.add.reduceat(inside, np.r_[0, starts[:-1]])
        counts = counts[counts > 0]
        first = np.cumsum(counts) - counts
        picks = np.column_stack((first, first + counts // 2))
        mask = np.column_stack((counts > 0, counts > 1))
        chosen = np.flatnonzero(inside)[picks[mask]]
        self._record_samples(raster, points[chosen], np.asarray(ids)[chosen])

    def _record_samples(self, raster, points, ids):
        colors = getattr(raster, "colors", None)
        for point, vid in zip(points.tolist(), ids.tolist()):
            self.dust_points.append(tuple(point))
            color = 0x8E95A3
            if colors is not None and 0 <= vid < len(colors):
                # Raster stores red in the low byte. Three.js setHex expects RRGGBB.
                packed = int(colors[vid])
                color = ((packed & 255) << 16) | (packed & 0xFF00) | ((packed >> 16) & 255)
            self.shatter_points.append((*point, color))

    def record_dust(self, game, ids):
        """Record real world coordinates of actually pulverized vector blocks."""
        if ids is None or len(ids) == 0:
            return
        idx = np.asarray(ids, dtype=np.intp)
        raster = getattr(game, "rasterizer", None)
        if raster is None or len(idx) == 0:
            return
        pts = raster.positions[idx] + raster.offsets[idx]
        mask = self.inside(pts)
        if not mask.any():
            return
        valid = np.flatnonzero(mask)
        chosen = valid[::max(1, len(valid) // 2)][:2]
        self._record_samples(raster, pts[chosen], idx[chosen])

    def record_cut(self, game, ids, *, material_classifier=None):
        """Record a real straight cut segment from accepted vector-block indices inside this field."""
        if self.wide_area and len(self.accepted_cuts) >= MAX_CUT_SEGMENTS_PER_PULSE:
            return
        if ids is None or len(ids) < 2:
            return
        idx = np.asarray(ids, dtype=np.intp)
        raster = getattr(game, "rasterizer", None)
        if raster is None or len(idx) < 2:
            return
        pts = raster.positions[idx] + raster.offsets[idx]
        mask = self.inside(pts)
        if int(mask.sum()) < 2:
            return
        valid_ids = idx[mask]
        valid_pts = pts[mask]
        # True spatial diameter of the accepted cut cluster (both endpoints are
        # actual accepted vector blocks inside the uncontested Shrine volume).
        centroid = valid_pts.mean(axis=0)
        d0 = np.einsum("ij,ij->i", valid_pts - centroid, valid_pts - centroid)
        i_a = int(np.argmax(d0))
        pa = valid_pts[i_a]
        d1 = np.einsum("ij,ij->i", valid_pts - pa, valid_pts - pa)
        i_b = int(np.argmax(d1))
        if float(d1[i_b]) <= 1e-6:
            return
        pb = valid_pts[i_b]
        # Drop any segment whose interior crosses an excluded/clashed domain sphere.
        if self.excluded and not segment_clear_of_excluded(pa, pb, self.excluded):
            return

        normal = None
        material = None
        glyphs = getattr(getattr(getattr(game, "world", None), "entity", None), "glyphs", None)
        if glyphs is not None:
            n_glyphs = len(glyphs)
            nx = ny = nz = 0.0
            n_count = 0
            mats = Counter()
            for raw_i in valid_ids:
                gi = int(raw_i)
                if 0 <= gi < n_glyphs:
                    g = glyphs[gi]
                    gn = getattr(g, "normal", None)
                    if _finite3(gn):
                        nx += float(gn[0])
                        ny += float(gn[1])
                        nz += float(gn[2])
                        n_count += 1
                    if callable(material_classifier):
                        part = getattr(g, "part", "")
                        if part:
                            mats[material_classifier(part)] += 1
            if n_count:
                nlen = math.sqrt(nx * nx + ny * ny + nz * nz)
                if nlen > 1e-4:
                    normal = (nx / nlen, ny / nlen, nz / nlen)
            if mats:
                material = mats.most_common(1)[0][0]

        self.accepted_cuts.append(AcceptedCut(
            a=(float(pa[0]), float(pa[1]), float(pa[2])),
            b=(float(pb[0]), float(pb[1]), float(pb[2])),
            normal=normal,
            material=material,
        ))
