"""Independent offline GEOS partition audit of the VW-140 prototype.

Run with Python 3 and libgeos_c (GEOS C API), after regenerating source samples.
No production integration; expected known defects make the CLI exit with code 2.
"""
from __future__ import annotations

from contextlib import contextmanager
import copy
import ctypes as c
from ctypes.util import find_library
from dataclasses import asdict
import json
import math
from pathlib import Path
import sys

from fracture_oracle import HitEvent, apply_hit, evaluate_invariants, init_fracture_state

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "data/VW-140-city-members-sample.json"
ABS_TOL = 1e-8


class Geometry:
    """Use the independent GEOS C library, not the prototype's area/clip code."""

    def __init__(self):
        soname = find_library("geos_c")
        if not soname:
            raise RuntimeError("independent geometry QA requires libgeos_c")
        self.lib = c.CDLL(soname)
        vp, dp = c.c_void_p, c.POINTER(c.c_double)
        for name, rest, args in (
            ("GEOS_init_r", vp, []),
            ("GEOS_finish_r", None, [vp]),
            ("GEOSWKTReader_create_r", vp, [vp]),
            ("GEOSWKTReader_read_r", vp, [vp, vp, c.c_char_p]),
            ("GEOSWKTReader_destroy_r", None, [vp, vp]),
            ("GEOSGeom_destroy_r", None, [vp, vp]),
            ("GEOSisValid_r", c.c_byte, [vp, vp]),
            ("GEOSArea_r", c.c_int, [vp, vp, dp]),
            ("GEOSDifference_r", vp, [vp, vp, vp]),
            ("GEOSSymDifference_r", vp, [vp, vp, vp]),
            ("GEOSIntersection_r", vp, [vp, vp, vp]),
            ("GEOSUnion_r", vp, [vp, vp, vp]),
            ("GEOSversion", c.c_char_p, []),
        ):
            f = getattr(self.lib, name)
            f.restype, f.argtypes = rest, args
        self.ctx = self.lib.GEOS_init_r()
        if not self.ctx:
            raise RuntimeError("GEOS context initialization failed")
        self.reader = self.lib.GEOSWKTReader_create_r(self.ctx)
        self.allocated = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        for p in reversed(self.allocated):
            self.lib.GEOSGeom_destroy_r(self.ctx, p)
        self.lib.GEOSWKTReader_destroy_r(self.ctx, self.reader)
        self.lib.GEOS_finish_r(self.ctx)

    @contextmanager
    def temporary(self):
        pos = len(self.allocated)
        try:
            yield
        finally:
            for p in reversed(self.allocated[pos:]):
                self.lib.GEOSGeom_destroy_r(self.ctx, p)
            del self.allocated[pos:]

    def track(self, p):
        if not p:
            raise ValueError("GEOS invalid input or failed geometry operation")
        self.allocated.append(p)
        return p

    def poly(self, points=()):
        if points:
            ring = tuple(points)
            if len(ring) < 3 or not all(math.isfinite(x) and math.isfinite(y) for x, y in ring):
                raise ValueError("polygon needs 3+ finite vertices")
            wkt = "POLYGON ((" + ", ".join(f"{x:.17g} {y:.17g}" for x, y in ring + ring[:1]) + "))"
        else:
            wkt = "POLYGON EMPTY"
        p = self.track(self.lib.GEOSWKTReader_read_r(self.ctx, self.reader, wkt.encode("ascii")))
        if self.lib.GEOSisValid_r(self.ctx, p) != 1:
            raise ValueError("invalid polygon")
        return p

    def area(self, p):
        out = c.c_double()
        if self.lib.GEOSArea_r(self.ctx, p, c.byref(out)) != 1 or not math.isfinite(out.value):
            raise ValueError("GEOS area failed")
        return out.value

    def op(self, kind, a, b):
        return self.track(getattr(self.lib, f"GEOS{kind}_r")(self.ctx, a, b))

    def union(self, polys):
        result = self.poly()
        for p in polys:
            result = self.op("Union", result, p)
        return result


def unit_rect(u0, v0, u1, v1):
    return ((u0, v0), (u1, v0), (u1, v1), (u0, v1))


def source_shape(entry):
    """Obtain source dimensions directly from the grammar's prism vertices, not exported bounds."""
    m = entry["member"]
    xy, z = m["poly"], m["z"]
    axis = {
        "x": [p[0] for p in xy],
        "y": [p[1] for p in xy],
        "z": list(z),
    }
    u, v = entry["plane_axes"]
    (w,) = set(axis) - {u, v}
    a, b, d, e = min(axis[u]), min(axis[v]), max(axis[u]), max(axis[v])
    t = max(axis[w]) - min(axis[w])
    if u == "x" and v == "y":
        face = xy
    else:
        face = unit_rect(a, b, d, e)
    return face, (a, b, d, e), t


def source_volume(g, entry):
    m = entry["member"]
    return g.area(g.poly(m["poly"])) * abs(m["z"][1] - m["z"][0])


def make_center(entry, hit_id="basis", seed=42):
    _, (a, b, d, e), _ = source_shape(entry)
    return HitEvent(hit_id, (a+d)/2, (b+e)/2, max(.08, .11*(d-a)), max(.08, .11*(e-b)), seed)


def impact_shape(g, entry, hit):
    """Independent signed half-plane or rectangular impact region."""
    if hit.kind == "oblique":
        face, _, _ = source_shape(entry)
        nx, ny = math.cos(math.radians(hit.oblique_angle_deg)), math.sin(math.radians(hit.oblique_angle_deg))
        tx, ty = -ny, nx
        radius = 2 * max(1.0, *(math.hypot(x-hit.cu, y-hit.cv) for x, y in face))
        p = (hit.cu - radius*tx, hit.cv - radius*ty)
        q = (hit.cu + radius*tx, hit.cv + radius*ty)
        return g.poly([p, q, (q[0]+radius*nx, q[1]+radius*ny), (p[0]+radius*nx, p[1]+radius*ny)])
    ru, rv = hit.radius_u, hit.radius_v
    return g.poly(unit_rect(hit.cu-ru, hit.cv-rv, hit.cu+ru, hit.cv+rv)) if ru > 0 and rv > 0 else g.poly()


def geometry_audit(g, entry, state, hits):
    """Recompute union/coverage against source and all hit IDs; include overlaps and exact prism volume."""
    with g.temporary():
        face, _, true_t = source_shape(entry)
        src = g.poly(face)
        ground_truth_volume = source_volume(g, entry)
        expected_intact = src
        imap = {}
        expected_attempted_sequences = {}
        for h in hits:
            if h.hit_id not in imap:
                impact = impact_shape(g, entry, h)
                imap[h.hit_id] = g.op("Intersection", expected_intact, impact)
                if g.area(imap[h.hit_id]) > ABS_TOL:
                    expected_attempted_sequences[h.hit_id] = len(expected_attempted_sequences)+1
                expected_intact = g.op("Difference", expected_intact, impact)
        expected_breached = g.op("Difference", src, expected_intact)
        intact = [g.poly(p.poly) for p in state.intact_pieces]
        shards = [g.poly(p.poly) for p in state.shards]
        intact_union, shard_union = g.union(intact), g.union(shards)
        combined = g.op("Union", intact_union, shard_union)
        ideal_vs_actual = g.area(g.op("SymDifference", intact_union, expected_intact))
        breaches_vs_actual = g.area(g.op("SymDifference", shard_union, expected_breached))
        intersect = g.area(g.op("Intersection", intact_union, shard_union))
        overlap = (sum(g.area(p) for p in intact + shards) - g.area(combined))
        outside = g.area(g.op("Difference", combined, src))
        missing = g.area(g.op("Difference", src, combined))
        wrong_hit_area = 0.0
        mislabeled = 0
        for piece, p in zip(state.shards, shards):
            seq = expected_attempted_sequences.get(piece.hit_id)
            if seq is None or piece.hit_seq != seq:
                mislabeled += 1
            else:
                wrong_hit_area += g.area(g.op("Difference", p, imap[piece.hit_id]))
        ids = [p.child_id for p in state.intact_pieces + state.shards]
        malformed_ids = len(ids) - len(set(ids)) + sum(
            p.parent_id != entry["member"]["id"] or p.material != entry["member"]["role"]
            for p in state.intact_pieces + state.shards
        )
        derived_vol = sum(g.area(p) * true_t for p in intact)
        derived_vol += sum(g.area(p) * true_t * (1 - state.dust_frac) for p in shards)
        derived_dust = g.area(expected_breached) * true_t * state.dust_frac
        derived_vol_mass = derived_vol + derived_dust
        claimed_total = sum(p.volume_m3 for p in state.intact_pieces + state.shards) + state.dust_volume_m3
        claimed_mass = sum(p.mass_kg for p in state.intact_pieces + state.shards) + state.dust_mass_kg
        # Density is a prototype input assumption; not a material measurement.
        assumed_density = state.density_kg_m3
        mass_defect = claimed_mass - ground_truth_volume * assumed_density
        full_depth_debris_overcount = sum(g.area(poly)*piece.thickness - piece.volume_m3
                                          for piece, poly in zip(state.shards, shards))
        checks = {
            "partition": max(ideal_vs_actual, breaches_vs_actual, intersect, overlap, outside, missing) <= ABS_TOL,
            "per_hit_provenance": (not mislabeled and not malformed_ids and wrong_hit_area <= ABS_TOL
                                   and state.applied_hit_ids == list(expected_attempted_sequences)
                                   and state.hit_seq == len(expected_attempted_sequences)),
            "shape_area_matches_source": abs(g.area(src) * true_t - ground_truth_volume) <= ABS_TOL,
            "ledger_volume_matches_exact_source_prism": abs(claimed_total-ground_truth_volume) <= ABS_TOL,
            "ledger_mass_matches_exact_source_assuming_density": abs(mass_defect) <= ABS_TOL,
            "pixel_collision_dust_geometry": "UNTESTED",
        }
        return {
            "checks": checks,
            "intact_difference_m2": ideal_vs_actual,
            "breach_difference_m2": breaches_vs_actual,
            "intact_in_breach_m2": intersect,
            "partition_overlap_m2": overlap,
            "material_outside_member_m2": outside,
            "missing_area_m2": missing,
            "wrong_hit_area_m2": wrong_hit_area,
            "misattributed_shards": mislabeled,
            "malformed_ids": malformed_ids,
            "exact_source_volume_m3": ground_truth_volume,
            "claimed_ledger_volume_difference_m3": claimed_total - ground_truth_volume,
            "reconstructed_ledger_volume_difference_m3": derived_vol_mass - ground_truth_volume,
            "claimed_ledger_mass_difference_kg": mass_defect,
            "volume_if_debris_uses_declared_polygon_and_full_thickness_over_ledger_m3": full_depth_debris_overcount,
        }


def run():
    data = json.loads(SAMPLES.read_text(encoding="utf-8"))
    cases = {}
    with Geometry() as g:
        for entry in data["samples"]:
            st = init_fracture_state(entry)
            h = make_center(entry)
            r = apply_hit(st, h)
            snapshot = asdict(st)
            duplicate = apply_hit(st, h)
            cases[entry["category"]] = {
                "member_id": entry["member"]["id"],
                "material": st.material,
                "original_oracle_pass": evaluate_invariants(st)["passed"],
                "status": r["status"],
                "same_hit_state_equal": asdict(st) == snapshot and duplicate["status"] == "idempotent_noop",
                "shards": len(st.shards),
                **geometry_audit(g, entry, st, [h]),
            }
        entry = next(e for e in data["samples"] if e["category"] == "long_wall")
        _, (u0, v0, u1, v1), _ = source_shape(entry)
        w, h = u1-u0, v1-v0

        for name, event in {
            "oblique_single": HitEvent("diag", u0+w*.72, v0+h*.72, 0, 0, 303, "oblique"),
            "edge_graze": HitEvent("graze", u1+.2, v0+h*.5, .45, .40, 404, "graze"),
            "outside_miss": HitEvent("miss", u1+10, v1+10, .5, .5, 505, "miss"),
        }.items():
            st = init_fracture_state(entry)
            before = asdict(st)
            r = apply_hit(st, event)
            cases[name] = {
                "status": r["status"],
                "same_state": asdict(st) == before,
                **geometry_audit(g, entry, st, [event]),
            }

        a = HitEvent("left", u0+w*.25, v0+h*.5, w*.08, h*.16, 42)
        b = HitEvent("right", u0+w*.75, v0+h*.5, w*.08, h*.16, 43)
        st = init_fracture_state(entry)
        for event in (a, b):
            apply_hit(st, event)
        cases["two_disjoint_holes"] = {
            "original_oracle_pass": evaluate_invariants(st)["passed"],
            "original_continuity_pass": evaluate_invariants(st)["checks"]["breach_continuity"],
            **geometry_audit(g, entry, st, [a,b]),
        }

        st = init_fracture_state(entry)
        a = HitEvent("diagonal", u0+w*.72, v0+h*.72, 0, 0, 303, "oblique")
        # This point is in the previous oblique cut but inside the remnant AABB.
        b = HitEvent("already_empty", u0+w*.86, v0+h*.89, w*.035, h*.025, 443)
        apply_hit(st, a)
        before = asdict(st)
        r = apply_hit(st, b)
        cases["oblique_then_hit_empty_corner"] = {
            "status": r["status"],
            "newly_removed_area_reported_m2": r["removed_area_m2"],
            "old_state_equal": asdict(st) == before,
            **geometry_audit(g, entry, st, [a,b]),
        }

        st = init_fracture_state(entry)
        a = make_center(entry)
        apply_hit(st, a)
        st.shards[1].poly = copy.deepcopy(st.shards[0].poly)
        cases["duplicated_polygon_forged_accounting"] = {
            "original_oracle_pass": evaluate_invariants(st)["passed"],
            **geometry_audit(g, entry, st, [a]),
        }
        st = init_fracture_state(entry)
        apply_hit(st, a)
        trusted_hash = st.state_hash()
        st.shards[0].hit_id = "ghost-hit"
        cases["forged_hit_provenance"] = {
            "old_hash_equal": st.state_hash() == trusted_hash,
            "original_oracle_pass": evaluate_invariants(st)["passed"],
            **geometry_audit(g, entry, st, [a]),
        }

        st = init_fracture_state(entry)
        z = make_center(entry)
        apply_hit(st, z)
        before = asdict(st)
        conflict = HitEvent(z.hit_id, z.cu+0.8, z.cv, z.radius_u, z.radius_v, z.seed+1)
        res = apply_hit(st, conflict)
        cases["conflicting_replay_payload"] = {
            "status": res["status"], "equal_state": asdict(st) == before,
            "contract_status": "POLICY_NOT_IMPLEMENTED",
        }
        version = g.lib.GEOSversion().decode("ascii")
    partition_or_identity_failures = [
        n for n in ["long_wall", "window_edge", "glass_curtain_wall", "floor_slab", "column_pier",
                    "oblique_single", "edge_graze", "outside_miss", "two_disjoint_holes",
                    "oblique_then_hit_empty_corner"]
        if not (cases[n]["checks"]["partition"] and cases[n]["checks"]["per_hit_provenance"])
    ]
    volume_failures = [
        n for n in ["long_wall", "window_edge", "glass_curtain_wall", "floor_slab", "column_pier"]
        if not cases[n]["checks"]["ledger_volume_matches_exact_source_prism"]
    ]
    return {
        "geos_version": version,
        "cases": cases,
        "qa_scope": "CPU planar prism prototype, source sample; not production or rendering",
        "release_gate": "NO_GO" if partition_or_identity_failures or volume_failures else "WAIT_INPUT",
        "planar_partition_or_identity_failures": partition_or_identity_failures,
        "exact_source_volume_failures": volume_failures,
        "support_cascade": "UNTESTED; 2D AABB proximity and clamped scalar are not an independent support graph",
        "floor_slab": "WAIT_INPUT; extracted terrace deck is roof-role, not a habitable floor slab",
        "world_transform_and_contact": "UNTESTED",
        "pixel_collision": "UNTESTED",
    }


if __name__ == "__main__":
    report = run()
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    sys.exit(2 if report["release_gate"] == "NO_GO" else 3)
