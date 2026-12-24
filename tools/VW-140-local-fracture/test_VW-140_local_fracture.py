"""VW-140: QA test suite and evidence generator for local urban member fracture."""

from __future__ import annotations

import copy
import json
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fracture_oracle import (  # noqa: E402
    HitEvent,
    Piece,
    apply_hit,
    evaluate_invariants,
    init_fracture_state,
    member_plane_bounds,
    polygon_area,
    rect_to_poly,
)

SAMPLE_PATH = ROOT / "data" / "VW-140-city-members-sample.json"
EVIDENCE_PATH = ROOT / "data" / "VW-140-fracture-evidence.json"


def _load_samples():
    with SAMPLE_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def _center_hit(entry, hit_id: str, seed: int, frac_u: float = 0.22, frac_v: float = 0.22) -> HitEvent:
    u0, v0, u1, v1, _ = member_plane_bounds(entry)
    cu = 0.5 * (u0 + u1)
    cv = 0.5 * (v0 + v1)
    ru = max(0.08, 0.5 * (u1 - u0) * frac_u)
    rv = max(0.08, 0.5 * (v1 - v0) * frac_v)
    return HitEvent(hit_id=hit_id, cu=cu, cv=cv, radius_u=ru, radius_v=rv, seed=seed, kind="local")


def run_full_qa() -> dict:
    t_suite_start = time.perf_counter_ns()
    data = _load_samples()
    samples = data["samples"]

    positive_results = []
    for entry in samples:
        st = init_fracture_state(entry)
        hit = _center_hit(entry, f"hit:{entry['category']}:1", seed=42)
        res = apply_hit(st, hit)
        ev = evaluate_invariants(st, expect_hit=True, require_irregular=True)
        # Verify repeat hit idempotency
        hash_before = st.state_hash()
        res_dup = apply_hit(st, hit)
        hash_after = st.state_hash()
        idempotent_ok = (res_dup["status"] == "idempotent_noop" and hash_before == hash_after)
        ev["checks"]["idempotent_repeat_hit"] = idempotent_ok
        ev["passed"] = all(ev["checks"].values())
        ev["elapsed_ms"] = round(res["elapsed_ms"], 4)
        ev["dup_elapsed_ms"] = round(res_dup["elapsed_ms"], 4)
        ev["state_hash"] = hash_before[:16]
        positive_results.append(ev)

    long_wall = next(s for s in samples if s["category"] == "long_wall")
    u0, v0, u1, v1, _ = member_plane_bounds(long_wall)

    # Counterexample 1: Same damage region, different seeds (101 vs 202)
    st_s1 = init_fracture_state(long_wall)
    st_s2 = init_fracture_state(long_wall)
    r_s1 = apply_hit(st_s1, _center_hit(long_wall, "hit:seed_cmp:1", seed=101))
    r_s2 = apply_hit(st_s2, _center_hit(long_wall, "hit:seed_cmp:1", seed=202))
    ev_s1 = evaluate_invariants(st_s1)
    ev_s2 = evaluate_invariants(st_s2)
    diff_seed_ok = (
        ev_s1["passed"]
        and ev_s2["passed"]
        and st_s1.state_hash() != st_s2.state_hash()
        and abs(ev_s1["metrics"]["shard_area_cv"] - ev_s2["metrics"]["shard_area_cv"]) > 1e-6
    )

    # Counterexample 2: Oblique diagonal slice
    st_obl = init_fracture_state(long_wall)
    hit_obl = HitEvent(
        hit_id="hit:oblique:1",
        cu=u0 + 0.72 * (u1 - u0),
        cv=v0 + 0.72 * (v1 - v0),
        radius_u=0.0,
        radius_v=0.0,
        seed=303,
        kind="oblique",
        oblique_angle_deg=32.0,
        shard_count=7,
    )
    r_obl = apply_hit(st_obl, hit_obl)
    ev_obl = evaluate_invariants(st_obl, expect_hit=True, require_irregular=True, min_retained_frac=0.35)

    # Counterexample 3: Edge graze (tiny sliver on right edge)
    st_grz = init_fracture_state(long_wall)
    hit_grz = HitEvent(
        hit_id="hit:graze:1",
        cu=u1 + 0.20,
        cv=0.5 * (v0 + v1),
        radius_u=0.45,
        radius_v=0.40,
        seed=404,
        kind="graze",
        shard_count=5,
    )
    r_grz = apply_hit(st_grz, hit_grz)
    ev_grz = evaluate_invariants(st_grz, expect_hit=True, require_irregular=True, min_retained_frac=0.90)

    # Counterexample 4: Miss outside member bounds
    st_miss = init_fracture_state(long_wall)
    hash_miss_before = st_miss.state_hash()
    hit_miss = HitEvent(
        hit_id="hit:miss:1",
        cu=u1 + 10.0,
        cv=v1 + 10.0,
        radius_u=0.5,
        radius_v=0.5,
        seed=505,
        kind="miss",
    )
    r_miss = apply_hit(st_miss, hit_miss)
    ev_miss = evaluate_invariants(st_miss, expect_hit=False, require_irregular=False)
    ev_miss["checks"]["hash_unchanged"] = (st_miss.state_hash() == hash_miss_before)
    ev_miss["passed"] = all(ev_miss["checks"].values())

    # Negative-case rejection suite (bad oracles MUST fail!)
    negative_rejections = []

    # 1. Whole-member delete
    bad_del = init_fracture_state(long_wall)
    bad_del.intact_pieces = []
    bad_del.whole_member_deleted = True
    bad_del.hit_seq = 1
    ev_del = evaluate_invariants(bad_del, expect_hit=True)
    negative_rejections.append({
        "case": "bad_whole_delete",
        "rejected_as_expected": not ev_del["passed"],
        "failed_checks": [k for k, v in ev_del["checks"].items() if not v],
    })

    # 2. Equal-sized axis-aligned cube shards
    bad_cube = init_fracture_state(long_wall)
    apply_hit(bad_cube, _center_hit(long_wall, "hit:bad_cube", seed=1))
    bu0, bv0, bu1, bv1 = bad_cube.breach_bbox
    cube_shards = []
    cols, rows = 2, 2
    cw, ch = (bu1 - bu0) / cols, (bv1 - bv0) / rows
    tot_a = (bu1 - bu0) * (bv1 - bv0)
    idx = 0
    for r in range(rows):
        for c in range(cols):
            p = rect_to_poly(bu0 + c * cw, bv0 + r * ch, bu0 + (c + 1) * cw, bv0 + (r + 1) * ch)
            a = polygon_area(p)
            v = a * bad_cube.thickness * (1.0 - bad_cube.dust_frac)
            cube_shards.append(
                Piece(
                    child_id=f"{bad_cube.parent_id}::h1_cube_{idx}",
                    parent_id=bad_cube.parent_id,
                    hit_id="hit:bad_cube",
                    hit_seq=1,
                    seed=1,
                    material=bad_cube.material,
                    state="shard",
                    poly=p,
                    thickness=bad_cube.thickness,
                    density_kg_m3=bad_cube.density_kg_m3,
                    area_m2=a,
                    volume_m3=v,
                    mass_kg=v * bad_cube.density_kg_m3,
                )
            )
            idx += 1
    bad_cube.shards = cube_shards
    bad_cube.dust_volume_m3 = tot_a * bad_cube.thickness * bad_cube.dust_frac
    bad_cube.dust_mass_kg = bad_cube.dust_volume_m3 * bad_cube.density_kg_m3
    ev_cube = evaluate_invariants(bad_cube, expect_hit=True, require_irregular=True)
    negative_rejections.append({
        "case": "bad_equal_cubes",
        "rejected_as_expected": not ev_cube["passed"],
        "failed_checks": [k for k, v in ev_cube["checks"].items() if not v],
    })

    # 3. Mass/volume leak (15% missing)
    bad_leak = init_fracture_state(long_wall)
    apply_hit(bad_leak, _center_hit(long_wall, "hit:bad_leak", seed=7))
    bad_leak.shards[0].volume_m3 *= 0.2
    bad_leak.shards[0].mass_kg *= 0.2
    ev_leak = evaluate_invariants(bad_leak, expect_hit=True)
    negative_rejections.append({
        "case": "bad_mass_leak",
        "rejected_as_expected": not ev_leak["passed"],
        "failed_checks": [k for k, v in ev_leak["checks"].items() if not v],
    })

    # 4. Orphan child lineage
    bad_orphan = init_fracture_state(long_wall)
    apply_hit(bad_orphan, _center_hit(long_wall, "hit:bad_orphan", seed=9))
    bad_orphan.shards[0].parent_id = "WRONG_BUILDING_ID"
    ev_orphan = evaluate_invariants(bad_orphan, expect_hit=True)
    negative_rejections.append({
        "case": "bad_orphan_child",
        "rejected_as_expected": not ev_orphan["passed"],
        "failed_checks": [k for k, v in ev_orphan["checks"].items() if not v],
    })

    # 5. Unbounded cascade
    bad_casc = init_fracture_state(long_wall)
    apply_hit(bad_casc, _center_hit(long_wall, "hit:bad_casc", seed=13))
    bad_casc.cascade_depth = 3
    bad_casc.cascade_ratio = 0.85
    ev_casc = evaluate_invariants(bad_casc, expect_hit=True)
    negative_rejections.append({
        "case": "bad_unbounded_cascade",
        "rejected_as_expected": not ev_casc["passed"],
        "failed_checks": [k for k, v in ev_casc["checks"].items() if not v],
    })

    total_ms = (time.perf_counter_ns() - t_suite_start) / 1e6
    evidence = {
        "task_id": "VW-140",
        "baseline_commit": data["baseline_commit"],
        "source": data["source"],
        "timing_unit": "ms",
        "gpu_runtime_status": "UNTESTED",
        "browser_physics_collision_status": "UNTESTED",
        "urban_block_integration_status": "WAIT_INPUT",
        "positive_members": positive_results,
        "counterexamples": {
            "different_seed": {
                "passed": diff_seed_ok,
                "seed_101_hash": st_s1.state_hash()[:16],
                "seed_202_hash": st_s2.state_hash()[:16],
                "seed_101_cv": ev_s1["metrics"]["shard_area_cv"],
                "seed_202_cv": ev_s2["metrics"]["shard_area_cv"],
                "elapsed_ms": round(r_s1["elapsed_ms"] + r_s2["elapsed_ms"], 4),
            },
            "oblique_slice": {**ev_obl, "elapsed_ms": round(r_obl["elapsed_ms"], 4)},
            "edge_graze": {**ev_grz, "elapsed_ms": round(r_grz["elapsed_ms"], 4)},
            "miss": {**ev_miss, "elapsed_ms": round(r_miss["elapsed_ms"], 4)},
        },
        "negative_rejections": negative_rejections,
        "summary": {
            "positive_passed": sum(1 for r in positive_results if r["passed"]),
            "positive_total": len(positive_results),
            "counterexamples_passed": sum([
                diff_seed_ok,
                ev_obl["passed"],
                ev_grz["passed"],
                ev_miss["passed"],
            ]),
            "counterexamples_total": 4,
            "negative_rejected": sum(1 for r in negative_rejections if r["rejected_as_expected"]),
            "negative_total": len(negative_rejections),
            "total_suite_ms": round(total_ms, 4),
        },
    }
    return evidence


class TestVW140LocalFracture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = run_full_qa()
        with EVIDENCE_PATH.open("w", encoding="utf-8") as f:
            json.dump(cls.evidence, f, indent=2)
            f.write("\n")

    def test_all_5_real_city_members_pass(self):
        for r in self.evidence["positive_members"]:
            self.assertTrue(r["passed"], msg=f"Failed member {r['category']}: {r['checks']}")

    def test_different_seed_produces_distinct_geometry(self):
        self.assertTrue(self.evidence["counterexamples"]["different_seed"]["passed"])

    def test_oblique_slice_passes(self):
        self.assertTrue(self.evidence["counterexamples"]["oblique_slice"]["passed"])

    def test_edge_graze_passes(self):
        self.assertTrue(self.evidence["counterexamples"]["edge_graze"]["passed"])

    def test_miss_leaves_member_untouched(self):
        self.assertTrue(self.evidence["counterexamples"]["miss"]["passed"])

    def test_all_negative_bad_oracles_rejected(self):
        for neg in self.evidence["negative_rejections"]:
            self.assertTrue(neg["rejected_as_expected"], msg=f"Negative case NOT rejected: {neg}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
