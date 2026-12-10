#!/usr/bin/env python3
"""Automated Reproducible Ablation Study (消融实验) for Vector World Engine.

Protocol (strict single-variable isolation with fresh subprocess per variant):
- Fixed scene: shibuya_crossing (25 skyscrapers, real 3D voxel geometry)
- Fixed random seed: 42 (PYTHONHASHSEED=42, Python `random`, `numpy.random`)
- Fixed horizon: 900 ticks @ dt=1/30s (30.0s simulated time)
- Deterministic workload exercising all 5 engine pillars:
    * Continuous autonomous Special-Grade combat (Gojo vs Sukuna)
    * t = 5.0s  (tick 150): "召唤黑洞吞噬大楼" (building demolition + gravity collapse)
    * t = 12.0s (tick 360): "召唤龙卷风卷起大楼" (live SIMD vector field across scene)
    * t = 18.0s (tick 540): "五条悟与宿傩对波" (live 8x8 vector clash arbitration)
- Variants (toggling exactly ONE subsystem off per run):
    1. Full System (Ours)
    2. w/o SIMD Vector Batching
    3. w/o Binary Delta Compression
    4. w/o 8x8 Attribute & Clash Matrix
    5. w/o Tactical Read-Counter-Punish AI
    6. w/o Structural Gravity Support Solver

Usage:
    python3 scripts/run_ablation_study.py
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import statistics
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
ENGINE_DIR = ROOT / "engine"
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

SEED = 42
SCENE_ID = "shibuya_crossing"
NUM_TICKS = 900
DT = 1.0 / 30.0
SIM_SECONDS = NUM_TICKS * DT
SCRIPTED_PROMPTS = {
    150: "召唤黑洞吞噬大楼",
    360: "召唤龙卷风卷起大楼",
    540: "五条悟与宿傩对波",
}

VARIANTS = [
    ("full", "Full System (Ours)"),
    ("no_simd", "w/o SIMD Vector Batching"),
    ("no_delta", "w/o Binary Delta Compression"),
    ("no_matrix", "w/o 8x8 Attribute & Clash Matrix"),
    ("no_tactical", "w/o Tactical Read-Counter-Punish AI"),
    ("no_collapse", "w/o Structural Gravity Support Solver"),
]


# ---------------------------------------------------------------------------
# Pure-Python Reference Implementations (for w/o SIMD Vector Batching)
# ---------------------------------------------------------------------------

def _python_loop_vector_field(
    positions: np.ndarray,
    offsets: np.ndarray,
    center: tuple[float, float, float],
    radius: float,
    mode: str = "shockwave",
    strength: float = 1.0,
) -> tuple[int, float]:
    """Pure Python per-particle loop replacement for apply_batch_vector_field."""
    t0 = time.perf_counter()
    cx, cy, cz = float(center[0]), float(center[1]), float(center[2])
    r2 = float(radius) * float(radius)
    inv_r = 1.0 / max(0.5, float(radius))
    pos_list = positions.tolist()
    off_list = offsets.tolist()
    count = 0
    for i in range(len(pos_list)):
        px, py, pz = pos_list[i]
        ox, oy, oz = off_list[i]
        dx = (px + ox) - cx
        dy = (py + oy) - cy
        dz = (pz + oz) - cz
        d2 = dx * dx + dy * dy + dz * dz
        if d2 < r2:
            count += 1
            dist = math.sqrt(d2 if d2 > 1e-4 else 1e-4)
            ux, uy, uz = dx / dist, dy / dist, dz / dist
            falloff = (1.0 - dist * inv_r) * strength
            if mode == "gravity_pull":
                s = falloff * 1.45
                off_list[i][0] = ox - ux * s
                off_list[i][1] = oy - uy * s
                off_list[i][2] = oz - uz * s
            elif mode == "vortex":
                tx, ty, tz = -uz, 0.25, ux
                off_list[i][0] = ox + (tx * 1.15 - ux * 0.45) * falloff
                off_list[i][1] = oy + (ty * 1.15 - uy * 0.45) * falloff
                off_list[i][2] = oz + (tz * 1.15 - uz * 0.45) * falloff
            elif mode == "shear_slash":
                off_list[i][0] = ox + 1.2 * falloff
                off_list[i][1] = oy + 0.35 * falloff
                off_list[i][2] = oz - 0.8 * falloff
            else:
                s = falloff * 1.85
                off_list[i][0] = ox + ux * s
                off_list[i][1] = oy + uy * s
                off_list[i][2] = oz + uz * s
    if count > 0:
        offsets[:] = np.asarray(off_list, dtype=np.float32)
    ms = (time.perf_counter() - t0) * 1000.0
    return count, round(ms, 3)


def _python_loop_rotate_local_pts(
    local_pts: np.ndarray, omega: np.ndarray, dt: float
) -> np.ndarray:
    """Pure Python per-voxel Rodrigues rotation."""
    ox, oy, oz = float(omega[0]), float(omega[1]), float(omega[2])
    speed = math.sqrt(ox * ox + oy * oy + oz * oz)
    if speed < 1e-4:
        return local_pts
    angle = speed * float(dt)
    kx, ky, kz = ox / speed, oy / speed, oz / speed
    ca = math.cos(angle)
    sa = math.sin(angle)
    one_m_ca = 1.0 - ca
    pts = local_pts.tolist()
    out = []
    for vx, vy, vz in pts:
        cx = ky * vz - kz * vy
        cy = kz * vx - kx * vz
        cz = kx * vy - ky * vx
        dot = kx * vx + ky * vy + kz * vz
        out.append((
            vx * ca + cx * sa + kx * dot * one_m_ca,
            vy * ca + cy * sa + ky * dot * one_m_ca,
            vz * ca + cz * sa + kz * dot * one_m_ca,
        ))
    return np.asarray(out, dtype=np.float32)


def _python_loop_step_active_fields(self, bridge, dt: float) -> None:
    """Pure Python per-voxel loop replacement for LiveVectorRuleCompiler.step."""
    if not self.active_fields or bridge.game is None:
        return
    game = bridge.game
    rasterizer = getattr(game, "rasterizer", None)
    if rasterizer is None:
        return
    env_n = int(getattr(bridge, "_vector_env_count", 0))
    if env_n <= 0:
        return
    if not hasattr(game, "displaced_env_indexes"):
        game.displaced_env_indexes = set()

    pos_list = rasterizer.positions[:env_n].tolist()
    off_list = rasterizer.offsets[:env_n].tolist()
    act_list = rasterizer.active[:env_n].tolist()
    sol_list = bridge._vector_solid[:env_n].tolist()

    survivors = []
    for field_rule in self.active_fields:
        field_rule.elapsed += dt
        t0 = time.perf_counter()
        cx, cy, cz = field_rule.center
        r_sq = field_rule.radius * field_rule.radius
        inv_r = 1.0 / field_rule.radius

        matched = []
        for i in range(env_n):
            if not act_list[i] or not sol_list[i]:
                continue
            px = pos_list[i][0] + off_list[i][0]
            py = pos_list[i][1] + off_list[i][1]
            pz = pos_list[i][2] + off_list[i][2]
            if py <= 1.8:
                continue
            dx = px - cx
            dy = py - cy
            dz = pz - cz
            d2 = dx * dx + dy * dy + dz * dz
            if d2 < r_sq:
                matched.append((i, dx, dy, dz, d2))

        if matched:
            if len(matched) > 4500:
                step = (len(matched) - 1) / 4499.0
                matched = [matched[int(round(k * step))] for k in range(4500)]
            moved_idx = []
            for i, dx, dy, dz, d2 in matched:
                d = math.sqrt(d2 if d2 > 1.0 else 1.0)
                ux, uy, uz = dx / d, dy / d, dz / d
                falloff = max(0.15, min(1.0, 1.0 - d * inv_r))
                if field_rule.mode == "tornado_spiral":
                    tx_v, tz_v = -uz, ux
                    off_list[i][0] += (tx_v * field_rule.strength - ux * 6.0) * falloff * dt
                    off_list[i][1] += (11.0 * falloff) * dt
                    off_list[i][2] += (tz_v * field_rule.strength - uz * 6.0) * falloff * dt
                elif field_rule.mode == "black_hole_vortex":
                    tx_v, tz_v = -uz, ux
                    off_list[i][0] += (-ux * field_rule.strength + tx_v * 14.0) * falloff * dt
                    off_list[i][1] += (-uy * field_rule.strength * 0.8 + 3.5) * falloff * dt
                    off_list[i][2] += (-uz * field_rule.strength + tz_v * 14.0) * falloff * dt
                else:
                    off_list[i][0] -= ux * (field_rule.strength * 0.85 * falloff * dt)
                    off_list[i][1] += (14.0 - uy * field_rule.strength * 0.65) * falloff * dt
                    off_list[i][2] -= uz * (field_rule.strength * 0.85 * falloff * dt)

                gy = pos_list[i][1] + off_list[i][1]
                if gy < 0.35:
                    off_list[i][1] += (0.35 - gy)
                moved_idx.append(i)

            rasterizer.offsets[:env_n] = np.asarray(off_list, dtype=np.float32)
            claimed = game.slash_system.claimed
            for i in moved_idx:
                if not claimed[i]:
                    game.displaced_env_indexes.add(i)
                    claimed[i] = True
            field_rule.affected_vectors = len(moved_idx)

        field_rule.last_simd_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        vre = getattr(game, "vector_rule_engine", None)
        if vre is not None:
            vre.simd_dispatches += 1
            vre.last_simd_ms = field_rule.last_simd_ms
        if field_rule.elapsed < field_rule.duration:
            survivors.append(field_rule)

    self.active_fields = survivors


# ---------------------------------------------------------------------------
# Single-Variant Subprocess Worker
# ---------------------------------------------------------------------------

def run_single_variant(variant_key: str, label: str) -> dict:
    import llm_vector_compiler
    import scene_destruction
    import tactical_combat
    import vector_rules_100
    import web_bridge

    random.seed(SEED)
    np.random.seed(SEED)
    force_full_stream = variant_key == "no_delta"

    def _flat_resolve_vector_clash(a, b):
        clash_pt = (a.origin + b.origin) * 0.5
        if a.magnitude >= b.magnitude:
            return vector_rules_100.ClashResolution(
                outcome="a_wins",
                rule_id="FLAT",
                net_vector=a.velocity,
                a_remaining_power=round(max(0.0, a.magnitude - b.magnitude), 2),
                b_remaining_power=0.0,
                dominance_ratio=1.0,
                clash_point=clash_pt,
                summary="flat_subtraction_a",
            )
        return vector_rules_100.ClashResolution(
            outcome="b_wins",
            rule_id="FLAT",
            net_vector=b.velocity,
            a_remaining_power=0.0,
            b_remaining_power=round(max(0.0, b.magnitude - a.magnitude), 2),
            dominance_ratio=1.0,
            clash_point=clash_pt,
            summary="flat_subtraction_b",
        )

    def _flat_hit_multiplier(self, atk_attr, def_attr, *, attacker_name="", defender_name="", elapsed=0.0):
        return 1.0

    def _disabled_tactical_counter(defender, attacker, incoming_skill, dist):
        return tactical_combat.CounterDecision("none", "", 1.0, 0.0, 0.0, 0.0)

    def _disabled_structural_collapse(game, damage_center, damage_radius, strength=1.0, *, structure_hits=None, building=None):
        return 0

    if variant_key == "no_simd":
        vector_rules_100.apply_batch_vector_field = _python_loop_vector_field
        scene_destruction._rotate_local_pts = _python_loop_rotate_local_pts
        llm_vector_compiler.LiveVectorRuleCompiler.step = _python_loop_step_active_fields
    elif variant_key == "no_matrix":
        vector_rules_100.resolve_vector_clash = _flat_resolve_vector_clash
        vector_rules_100.VectorRuleEngine100.resolve_hit_multiplier = _flat_hit_multiplier
    elif variant_key == "no_tactical":
        tactical_combat.plan_tactical_counter = _disabled_tactical_counter
    elif variant_key == "no_collapse":
        scene_destruction._trigger_structural_collapse = _disabled_structural_collapse

    bridge = web_bridge.ArenaBridge(scene_id=SCENE_ID)
    init_bytes = len(bridge.vector_frame(force_full=True, include_actors=False))
    env_count = int(getattr(bridge, "_vector_env_count", 0))

    tick_ms: list[float] = []
    simd_field_tick_ms: list[float] = []
    frame_bytes_list: list[int] = []
    skipped_frames = 0
    peak_rigid_blocks = 0
    first_ko_sec: float | None = None
    seen_tactical_entries: set[tuple] = set()
    tactical_counts = {"READ": 0, "COUNTER": 0, "PUNISH": 0, "OVERWHELM": 0, "OTHER": 0}
    max_destroyed_voxels = 0
    last_simd_count = 0

    for step in range(NUM_TICKS):
        if step in SCRIPTED_PROMPTS:
            bridge.apply_prompt(SCRIPTED_PROMPTS[step])

        t0 = time.perf_counter()
        bridge.advance(DT)
        vec_bytes = bridge.vector_frame(force_full=force_full_stream, include_actors=False)
        t1 = time.perf_counter()

        elapsed_ms = (t1 - t0) * 1000.0
        tick_ms.append(elapsed_ms)

        vre = getattr(bridge.game, "vector_rule_engine", None)
        if vre is not None and int(getattr(vre, "simd_dispatches", 0)) > last_simd_count:
            last_simd_count = int(vre.simd_dispatches)
            simd_field_tick_ms.append(float(getattr(vre, "last_simd_ms", 0.0)))

        n_bytes = len(vec_bytes)
        frame_bytes_list.append(n_bytes)
        if n_bytes == 0:
            skipped_frames += 1

        if step % 10 == 0 or step == NUM_TICKS - 1:
            st = bridge.public_state()
            rb_count = len(st.get("rigid_blocks", []))
            if rb_count > peak_rigid_blocks:
                peak_rigid_blocks = rb_count

            vs = st.get("vector_stats") or {}
            d_vox = int(vs.get("env_destroyed", getattr(bridge, "_vector_env_destroyed", 0)))
            if d_vox > max_destroyed_voxels:
                max_destroyed_voxels = d_vox

            if first_ko_sec is None:
                for a in st.get("actors", []):
                    if float(a.get("hp", 1.0)) <= 0.0:
                        first_ko_sec = round((step + 1) * DT, 2)
                        break

            for entry in st.get("tactical_log", []):
                key = (
                    round(float(entry.get("t", 0.0)), 3),
                    str(entry.get("kind", "")),
                    str(entry.get("text", "")),
                )
                if key not in seen_tactical_entries:
                    seen_tactical_entries.add(key)
                    txt = str(entry.get("text", "")).upper()
                    kind = str(entry.get("kind", "")).upper()
                    if "COUNTER" in kind or "COUNTER" in txt or "反制" in txt or "拆招" in txt:
                        tactical_counts["COUNTER"] += 1
                    elif "READ" in kind or "READ" in txt or "预判" in txt:
                        tactical_counts["READ"] += 1
                    elif "PUNISH" in kind or "PUNISH" in txt or "破绽" in txt:
                        tactical_counts["PUNISH"] += 1
                    elif "OVERWHELM" in kind or "秒杀" in txt:
                        tactical_counts["OVERWHELM"] += 1
                    else:
                        tactical_counts["OTHER"] += 1

    final_state = bridge.public_state()
    vr = final_state.get("vector_rules") or {}
    actors = final_state.get("actors") or []
    final_hps = [round(float(a.get("hp", 0.0)), 1) for a in actors]
    buildings = final_state.get("buildings") or []
    damaged_buildings = sum(1 for b in buildings if float(b.get("integrity", 1.0)) < 0.99)
    final_avg_integrity = (
        round(100.0 * sum(float(b.get("integrity", 1.0)) for b in buildings) / len(buildings), 2)
        if buildings else 100.0
    )
    bridge.close()

    avg_ms = statistics.mean(tick_ms)
    sorted_ms = sorted(tick_ms)
    p95_ms = sorted_ms[int(0.95 * (len(sorted_ms) - 1))]
    max_ms = sorted_ms[-1]
    avg_fps = min(1000.0 / avg_ms, 999.9) if avg_ms > 0 else 999.9
    total_bytes = sum(frame_bytes_list)
    bandwidth_kbs = (total_bytes / SIM_SECONDS) / 1024.0
    avg_frame_kb = (total_bytes / NUM_TICKS) / 1024.0
    skip_rate_pct = 100.0 * skipped_frames / NUM_TICKS

    return {
        "variant_key": variant_key,
        "label": label,
        "env_vector_count": env_count,
        "init_full_frame_kb": round(init_bytes / 1024.0, 2),
        "tick_latency_avg_ms": round(avg_ms, 3),
        "tick_latency_p95_ms": round(p95_ms, 3),
        "tick_latency_max_ms": round(max_ms, 3),
        "simd_field_avg_ms": round(statistics.mean(simd_field_tick_ms), 3) if simd_field_tick_ms else 0.0,
        "simd_dispatches": int(vr.get("simd_dispatches", 0)),
        "theoretical_sim_fps": round(avg_fps, 1),
        "bandwidth_kbs_30hz": round(bandwidth_kbs, 2),
        "avg_frame_kb": round(avg_frame_kb, 2),
        "empty_frame_skip_pct": round(skip_rate_pct, 1),
        "rule_triggers_total": int(vr.get("total_triggers", 0)),
        "active_rules_distinct": int(vr.get("active_rules", 0)),
        "clashes_resolved": int(vr.get("clashes_resolved", 0)),
        "cancellations": int(vr.get("cancellations", 0)),
        "breakthroughs": int(vr.get("breakthroughs", 0)),
        "fusions": int(vr.get("fusions", 0)),
        "tactical_events_total": sum(tactical_counts.values()),
        "tactical_breakdown": tactical_counts,
        "first_ko_sec": first_ko_sec,
        "final_actor_hps": final_hps,
        "peak_rigid_blocks": peak_rigid_blocks,
        "max_destroyed_voxels": max_destroyed_voxels,
        "damaged_buildings": damaged_buildings,
        "final_avg_building_integrity_pct": final_avg_integrity,
    }


# ---------------------------------------------------------------------------
# Dedicated Micro-Benchmarks (Scaling & Diversity Proofs)
# ---------------------------------------------------------------------------

def run_simd_scaling_benchmark() -> list[dict]:
    import vector_rules_100
    rng = np.random.default_rng(SEED)
    results = []
    for n in (10_000, 50_000, 100_000, 200_000):
        pos = rng.uniform(-35.0, 35.0, size=(n, 3)).astype(np.float32)
        center = (0.0, 5.0, 0.0)
        radius = 28.0

        off_simd = np.zeros_like(pos)
        vector_rules_100.apply_batch_vector_field(pos, off_simd, center, radius, mode="vortex", strength=1.5)

        simd_times = []
        for _ in range(10):
            off_simd = np.zeros_like(pos)
            _, ms = vector_rules_100.apply_batch_vector_field(pos, off_simd, center, radius, mode="vortex", strength=1.5)
            simd_times.append(ms)
        simd_ms = statistics.mean(simd_times)

        py_times = []
        repeats = 3 if n <= 50_000 else 1
        for _ in range(repeats):
            off_py = np.zeros_like(pos)
            _, ms = _python_loop_vector_field(pos, off_py, center, radius, mode="vortex", strength=1.5)
            py_times.append(ms)
        py_ms = statistics.mean(py_times)

        results.append({
            "vector_count": n,
            "simd_ms": round(simd_ms, 3),
            "python_loop_ms": round(py_ms, 3),
            "speedup_x": round(py_ms / max(simd_ms, 1e-6), 1),
            "simd_within_60fps_budget": simd_ms < 16.67,
            "python_within_60fps_budget": py_ms < 16.67,
        })
    return results


def run_clash_matrix_diversity_benchmark(n_pairs: int = 1000) -> dict:
    import vector_rules_100
    rng = np.random.default_rng(SEED)
    skills = [
        "lapse_blue", "reversal_red", "hollow_purple", "cleave", "dismantle",
        "fuga_flame", "world_cutting_slash", "black_flash", "agito_nue_lightning",
    ]
    ours_outcomes: dict[str, int] = {}
    flat_outcomes: dict[str, int] = {}
    ours_doms: list[float] = []
    flat_doms: list[float] = []

    for _ in range(n_pairs):
        sa, sb = rng.choice(skills, size=2)
        va = rng.normal(0.0, 1.0, size=3).astype(np.float32)
        vb = -va + rng.normal(0.0, 0.35, size=3).astype(np.float32)
        mag_a = float(rng.uniform(80.0, 140.0))
        mag_b = float(rng.uniform(80.0, 140.0))
        imp_a = vector_rules_100.VectorImpulse(
            origin=np.zeros(3, dtype=np.float32),
            velocity=va * 25.0,
            magnitude=mag_a,
            attr=vector_rules_100.skill_attr_vector(sa),
            scale=1.0,
            skill=str(sa),
        )
        imp_b = vector_rules_100.VectorImpulse(
            origin=np.zeros(3, dtype=np.float32),
            velocity=vb * 25.0,
            magnitude=mag_b,
            attr=vector_rules_100.skill_attr_vector(sb),
            scale=1.0,
            skill=str(sb),
        )
        r_ours = vector_rules_100.resolve_vector_clash(imp_a, imp_b)
        ours_outcomes[r_ours.outcome] = ours_outcomes.get(r_ours.outcome, 0) + 1
        ours_doms.append(float(r_ours.dominance_ratio))

        flat_out = "a_wins" if mag_a >= mag_b else "b_wins"
        flat_outcomes[flat_out] = flat_outcomes.get(flat_out, 0) + 1
        flat_doms.append(1.0)

    def shannon_entropy(counts: dict[str, int]) -> float:
        tot = sum(counts.values())
        return round(-sum((c / tot) * math.log2(c / tot) for c in counts.values() if c > 0), 3)

    return {
        "n_pairs": n_pairs,
        "ours_outcomes": ours_outcomes,
        "flat_outcomes": flat_outcomes,
        "ours_entropy_bits": shannon_entropy(ours_outcomes),
        "flat_entropy_bits": shannon_entropy(flat_outcomes),
        "ours_dom_std": round(statistics.stdev(ours_doms), 4),
        "flat_dom_std": round(statistics.stdev(flat_doms), 4),
        "ours_distinct_outcomes": len(ours_outcomes),
        "flat_distinct_outcomes": len(flat_outcomes),
    }


def main():
    parser = argparse.ArgumentParser(description="Vector World Ablation Study")
    parser.add_argument("--variant", type=str, default=None, help="Run a single isolated variant and emit JSON")
    args = parser.parse_args()

    if args.variant:
        label = dict(VARIANTS)[args.variant]
        res = run_single_variant(args.variant, label)
        print("JSON_RESULT:" + json.dumps(res, ensure_ascii=False))
        return

    print(f"=== Vector World Ablation Study (scene={SCENE_ID}, seed={SEED}, ticks={NUM_TICKS} / {SIM_SECONDS:.0f}s) ===")
    variant_results = []
    env = dict(os.environ)
    env["PYTHONHASHSEED"] = str(SEED)

    for key, label in VARIANTS:
        print(f"Running [{label}] in isolated subprocess...", flush=True)
        proc = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--variant", key],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        json_line = next(line for line in proc.stdout.splitlines() if line.startswith("JSON_RESULT:"))
        res = json.loads(json_line[len("JSON_RESULT:"):])
        variant_results.append(res)
        print(
            f"  -> avg={res['tick_latency_avg_ms']:.2f}ms (p95={res['tick_latency_p95_ms']:.2f}ms, "
            f"field={res['simd_field_avg_ms']:.2f}ms) | BW={res['bandwidth_kbs_30hz']:.1f} KB/s | "
            f"Rules={res['rule_triggers_total']} | Tactical={res['tactical_events_total']} | "
            f"Destroyed={res['max_destroyed_voxels']} | Int={res['final_avg_building_integrity_pct']:.1f}%"
        )

    print("\nRunning SIMD Scaling Micro-benchmark...", flush=True)
    simd_scaling = run_simd_scaling_benchmark()
    for row in simd_scaling:
        print(
            f"  N={row['vector_count']:>7,}: SIMD={row['simd_ms']:6.3f}ms vs PyLoop={row['python_loop_ms']:8.2f}ms "
            f"({row['speedup_x']}x speedup)"
        )

    print("\nRunning 8x8 Attribute & Clash Matrix Diversity Micro-benchmark (1,000 pairs)...", flush=True)
    clash_diversity = run_clash_matrix_diversity_benchmark(1000)
    print("  Ours:", clash_diversity["ours_outcomes"], f"H={clash_diversity['ours_entropy_bits']} bits")
    print("  Flat:", clash_diversity["flat_outcomes"], f"H={clash_diversity['flat_entropy_bits']} bits")

    out_dir = ROOT / "tmp" / "ablation"
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "config": {
            "scene_id": SCENE_ID,
            "seed": SEED,
            "num_ticks": NUM_TICKS,
            "dt": DT,
            "sim_seconds": SIM_SECONDS,
            "scripted_prompts": SCRIPTED_PROMPTS,
        },
        "variants": variant_results,
        "simd_scaling": simd_scaling,
        "clash_diversity": clash_diversity,
    }
    json_path = out_dir / "ablation_results.json"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved JSON results to: {json_path}")


if __name__ == "__main__":
    main()
