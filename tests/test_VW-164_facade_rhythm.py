#!/usr/bin/env python3
"""VW-164 standalone offline reference implementation & unit tests.

Pure Python stdlib. Zero production/engine dependencies.
Reports CPU execution timing strictly in milliseconds (ms), never FPS.
Does NOT validate GPU rendering, lighting, physics, or live gameplay.
"""
from __future__ import annotations

import json
import math
import sys
import time
import unittest
from dataclasses import dataclass
from typing import Dict, List, Literal, Sequence, Tuple

RhythmMode = Literal["modular_beat", "harmonic_split", "grouped_cluster"]
BandRole = Literal["podium", "shaft", "crown"]


def splitmix64(x: int) -> int:
    x = (x + 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF
    z = x
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF
    return (z ^ (z >> 31)) & 0xFFFFFFFFFFFFFFFF


def stable_str_hash(text: str) -> int:
    h = 0xCBF29CE484222325
    for b in text.encode("utf-8"):
        h ^= b
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


def hash_2d_unit(ix: int, iy: int, seed: int) -> float:
    mixed = splitmix64(
        seed
        ^ splitmix64(ix & 0xFFFFFFFFFFFFFFFF)
        ^ splitmix64((iy * 0x9E3779B1) & 0xFFFFFFFFFFFFFFFF)
    )
    return (mixed / 0xFFFFFFFFFFFFFFFF) * 2.0 - 1.0


def smoothstep(t: float) -> float:
    return t * t * (3.0 - 2.0 * t)


def value_noise_2d(
    u: float,
    v: float,
    lu: float,
    lv: float,
    seed: int,
    octaves: int = 2,
    decay: float = 0.4,
) -> float:
    if lu <= 0.0 or lv <= 0.0:
        raise ValueError("Noise wavelength must be positive")
    total = 0.0
    amp_sum = 0.0
    amp = 1.0
    freq = 1.0
    for oct_idx in range(max(1, min(octaves, 3))):
        x = (u * freq) / lu
        y = (v * freq) / lv
        x0 = math.floor(x)
        y0 = math.floor(y)
        fx = smoothstep(x - x0)
        fy = smoothstep(y - y0)
        o_seed = splitmix64(seed ^ (oct_idx * 0xD6E8FEB86659FD93))
        v00 = hash_2d_unit(x0, y0, o_seed)
        v10 = hash_2d_unit(x0 + 1, y0, o_seed)
        v01 = hash_2d_unit(x0, y0 + 1, o_seed)
        v11 = hash_2d_unit(x0 + 1, y0 + 1, o_seed)
        ix0 = v00 + (v10 - v00) * fx
        ix1 = v01 + (v11 - v01) * fx
        total += amp * (ix0 + (ix1 - ix0) * fy)
        amp_sum += amp
        amp *= decay
        freq *= 2.0
    return total / amp_sum if amp_sum > 0 else 0.0


def snap(value: float, step: float) -> float:
    if step <= 0.0:
        raise ValueError("cell_size_m must be > 0")
    return round(value / step) * step


def vec1_cell_size_m(byte_val: int) -> float:
    if type(byte_val) is not int or not (1 <= byte_val <= 255):
        raise ValueError("VEC1 cell size byte must be in [1, 255]")
    return (byte_val * 6.0) / 255.0


@dataclass(frozen=True)
class FacadeConfig:
    world_seed: int = 16401
    bldg_id: str = "demo_bldg_01"
    facade_id: str = "north"
    width_m: float = 28.8
    floor_heights_m: Tuple[float, ...] = (4.2, 3.2, 3.2, 3.2, 3.2, 3.2, 3.2, 3.6)
    cell_size_byte: int = 17  # 0.4m exact VEC1 step
    rhythm_mode: RhythmMode = "modular_beat"
    bay_count: int = 8
    beat_weights: Tuple[float, ...] = (1.0, 1.3, 1.0)
    harmonic_ratio: float = 1.25
    group_size: int = 2
    pier_fraction: float = 0.28
    w_o_min_m: float = 0.6
    h_o_min_m: float = 0.9
    door_min_w_m: float = 1.1  # prior QA capsule diameter, necessary only
    door_min_h_m: float = 1.8  # prior QA capsule total height, necessary only
    w_p_min_m: float = 0.3
    sill_min_m: float = 0.8
    pane_min_m: float = 0.25
    mullion_thickness_m: float = 0.06
    target_pane_w_m: float = 0.8
    target_pane_h_m: float = 1.0
    max_mullions_x: int = 4
    max_mullions_y: int = 3
    noise_lu_m: float = 14.0
    noise_lv_m: float = 8.0
    tau_on: float = 0.15
    recess_step_m: float = 0.4
    max_balcony_proj_m: float = 2.4
    balcony_proj_m: float = 1.2
    cornice_crown_proj_m: float = 0.6
    cornice_belt_proj_m: float = 0.2
    max_checkerboard_rate: float = 0.30
    grouped_variation: bool = True
    per_cell_random_override: bool = False
    door_sill_override_m: float = 0.0
    mullion_count_override_x: int | None = None

    @property
    def cell_size_m(self) -> float:
        return vec1_cell_size_m(self.cell_size_byte)


@dataclass(frozen=True)
class BayMember:
    floor_idx: int
    bay_idx: int
    group_idx: int
    role: BandRole
    u_min_m: float
    u_max_m: float
    z_min_m: float
    z_max_m: float
    opening_w_m: float
    opening_h_m: float
    pier_w_m: float
    sill_h_m: float
    is_door: bool
    mullions_x: int
    mullions_y: int
    pane_w_m: float
    pane_h_m: float
    opening_u_min_m: float
    opening_u_max_m: float
    opening_v_min_m: float
    opening_v_max_m: float
    candidate_mullion_m: float
    recess_d_m: float
    balcony_on: bool
    balcony_proj_m: float
    cornice_proj_m: float


def classify_band(floor_idx: int, total_floors: int) -> BandRole:
    if floor_idx == 0:
        return "podium"
    if floor_idx == total_floors - 1:
        return "crown"
    return "shaft"


def partition_bays(cfg: FacadeConfig) -> List[Tuple[float, float]]:
    n = cfg.bay_count
    if type(n) is not int or not 1<=n<=10000:
        raise ValueError("bay_count must be positive and bounded")
    if cfg.rhythm_mode == "modular_beat":
        raw = [cfg.beat_weights[i % len(cfg.beat_weights)] for i in range(n)]
    elif cfg.rhythm_mode == "harmonic_split":
        raw = [cfg.harmonic_ratio ** ((i % 3) - 1) for i in range(n)]
    elif cfg.rhythm_mode == "grouped_cluster":
        raw = [
            1.0 + (0.25 if (i // max(1, cfg.group_size)) % 2 == 1 else 0.0)
            for i in range(n)
        ]
    else:
        raise ValueError(f"Unknown rhythm_mode: {cfg.rhythm_mode}")
    if not raw or any(not math.isfinite(w) or w<=0 for w in raw):
        raise ValueError("finite positive bay weights required")
    total_w = sum(raw)
    step=cfg.cell_size_m
    cells=math.floor(cfg.width_m/step+1e-9)
    if cells<n:raise ValueError("insufficient cells for positive bay widths")
    shares=[cells*w/total_w for w in raw]
    counts=[int(math.floor(v)) for v in shares]
    for i in sorted(range(n),key=lambda i:(-(shares[i]-counts[i]),i))[:cells-sum(counts)]:counts[i]+=1
    if any(c<=0 for c in counts):raise ValueError("rhythm creates zero-width bay")
    bays=[];cur=0
    for w in counts:
        bays.append((cur*step,(cur+w)*step));cur+=w
    assert cur==cells
    return bays


def checkerboard_flip_rate(members: Sequence[BayMember]) -> float:
    grid: Dict[Tuple[int, int], Tuple[bool, int]] = {}
    for m in members:
        grid[(m.floor_idx, m.bay_idx)] = (m.balcony_on, m.recess_d_m)
    flips = 0
    edges = 0
    for (f, b), state in grid.items():
        for nb in ((f, b + 1), (f + 1, b)):
            if nb in grid:
                edges += 1
                if grid[nb] != state:
                    flips += 1
    return (flips / edges) if edges > 0 else 0.0


def generate_facade(cfg: FacadeConfig) -> Tuple[List[BayMember], Dict[str, object]]:
    t0 = time.perf_counter()
    step = cfg.cell_size_m
    if type(cfg.world_seed) is not int or not isinstance(cfg.bldg_id,str) or not cfg.bldg_id or not isinstance(cfg.facade_id,str) or not cfg.facade_id:
        raise ValueError("stable integer and string identities required")
    if not cfg.beat_weights or any(not math.isfinite(x) or x<=0 for x in cfg.beat_weights):
        raise ValueError("invalid beat weights")
    if not 1<=len(cfg.floor_heights_m)<=10000 or any(not math.isfinite(h) or h<=0 for h in cfg.floor_heights_m):
        raise ValueError("positive finite floor heights required")
    for k,v in vars(cfg).items():
        if k=="floor_heights_m":continue
        if k.endswith("_m") or k in ("pier_fraction","harmonic_ratio","tau_on","max_checkerboard_rate"):
            if type(v) not in (int,float) or not math.isfinite(v):raise ValueError("finite "+k)
            if k.endswith("_m") and v<0:raise ValueError("negative "+k)
    for k in ("group_size","max_mullions_x","max_mullions_y"):
        if type(getattr(cfg,k)) is not int or not 1<=getattr(cfg,k)<=10000:raise ValueError("invalid "+k)
    if min(cfg.harmonic_ratio,cfg.noise_lu_m,cfg.noise_lv_m,cfg.target_pane_w_m,cfg.target_pane_h_m)>0 and 0<=cfg.pier_fraction<=1 and 0<=cfg.max_checkerboard_rate<=1:pass
    else:raise ValueError("invalid ratio, wavelength or threshold policy")
    if cfg.bay_count*len(cfg.floor_heights_m)>10000:raise ValueError("offline formula size bound")
    facade_seed=splitmix64(stable_str_hash(json.dumps(["world",cfg.world_seed,"building",cfg.bldg_id,"face",cfg.facade_id],ensure_ascii=False,separators=(",",":"))))
    # Integer grid candidate separate from continuous design requests.
    ceil=lambda v:math.ceil(v/step-1e-9)
    floor=lambda v:math.floor(v/step+1e-9)
    actual_heights=[floor(h)*step for h in cfg.floor_heights_m]
    if any(h<=0 for h in actual_heights):raise ValueError("degenerate floor after snapping")
    bays = partition_bays(cfg)
    total_floors = len(cfg.floor_heights_m)
    members: List[BayMember] = []
    errors: List[str] = []
    z_cur = 0.0
    prev_role: BandRole | None = None

    for k, h_k in enumerate(actual_heights):
        role = classify_band(k, total_floors)
        if role == "crown":
            cornice_proj = snap(cfg.cornice_crown_proj_m,step)
        elif prev_role is not None and role != prev_role:
            cornice_proj = snap(cfg.cornice_belt_proj_m,step)
        else:
            cornice_proj = 0.0

        for b_idx, (u0, u1) in enumerate(bays):
            g_idx = b_idx // max(1, cfg.group_size)
            if cfg.per_cell_random_override:
                n_val = hash_2d_unit(b_idx, k, facade_seed)
            elif cfg.grouped_variation:
                first=g_idx*cfg.group_size;last=min(first+cfg.group_size,len(bays))-1
                g_u=(bays[first][0]+bays[last][1])/2
                g_v = z_cur + 0.5 * h_k
                n_val = value_noise_2d(g_u, g_v, cfg.noise_lu_m, cfg.noise_lv_m, facade_seed)
            else:
                n_val = value_noise_2d(
                    0.5 * (u0 + u1), z_cur + 0.5 * h_k, cfg.noise_lu_m, cfg.noise_lv_m, facade_seed
                )

            balc_on = (role == "shaft") and (n_val > cfg.tau_on)
            if cfg.per_cell_random_override:
                balc_on = n_val > 0.0
            balc_proj = snap(cfg.balcony_proj_m,step) if balc_on else 0.0
            if balc_proj > cfg.max_balcony_proj_m + 1e-9:
                errors.append(
                    f"balcony_over_projection f={k} b={b_idx}: {balc_proj:.3f}m > {cfg.max_balcony_proj_m:.3f}m"
                )

            recess_levels = 2 if n_val < -0.25 else (1 if n_val < 0.1 else 0)
            recess_d = snap(recess_levels * cfg.recess_step_m, step)

            bay_cells=round((u1-u0)/step)
            # Preserve the paid grid frontage, both jambs and adjacent opening separation.
            pier_jamb=max(1,ceil(cfg.w_p_min_m/2))
            target_o=round(bay_cells*(1-cfg.pier_fraction))
            if bay_cells-target_o<2*pier_jamb:
                errors.append(f"pier_collapse f={k} b={b_idx}: requested opening leaves too little jamb")
            o_cells=max(0,min(target_o,bay_cells-2*pier_jamb))
            remaining=bay_cells-o_cells
            left=remaining//2
            w_o=o_cells*step;w_p=remaining*step
            if o_cells<ceil(cfg.w_o_min_m) or o_cells<=0:
                errors.append(f"opening_too_narrow f={k} b={b_idx}")
            is_door=(role=="podium") and b_idx in (cfg.bay_count//2-1,cfg.bay_count//2)
            if is_door and abs(cfg.door_sill_override_m)>1e-9:
                errors.append(f"door_sill_blocked f={k} b={b_idx}")
            sill_cells=0 if is_door else ceil(cfg.sill_min_m)
            sill_h=sill_cells*step
            lintel_cells=max(1,ceil(.5))
            h_cells=max(0,round(h_k/step)-sill_cells-lintel_cells)
            h_o=h_cells*step
            if is_door and (o_cells<ceil(cfg.door_min_w_m) or h_cells<ceil(cfg.door_min_h_m)):
                errors.append(f"door_capsule_dimensions_insufficient f={k} b={b_idx}")
            if h_cells<ceil(cfg.h_o_min_m) or h_cells<=0:errors.append(f"opening_too_short f={k} b={b_idx}")
            # Thin source mullion is not necessarily representable. Candidate is
            # explicitly widened to a positive integer-cell alternative, never
            # claim source thickness parity, and never fill a clear doorway.
            thick=max(1,ceil(cfg.mullion_thickness_m))
            pane_min=max(1,ceil(cfg.pane_min_m))
            def panes(c,target,lim):
                max_fit=(c+thick)//(pane_min+thick)
                return max(1,min(max_fit,lim,int(c*step/max(.1,target))))
            mx=1 if is_door else (cfg.mullion_count_override_x if cfg.mullion_count_override_x is not None else panes(o_cells,cfg.target_pane_w_m,cfg.max_mullions_x))
            my=1 if is_door else panes(h_cells,cfg.target_pane_h_m,cfg.max_mullions_y)
            if type(mx) is not int or mx<=0 or mx>10000:
                errors.append(f"mullion_crushed_opening f={k} b={b_idx}: invalid pane count");mx=1
            pane_w_cells=(o_cells-(mx-1)*thick)//mx
            pane_h_cells=(h_cells-(my-1)*thick)//my
            pane_w,pane_h=pane_w_cells*step,pane_h_cells*step
            if min(pane_w_cells,pane_h_cells)<pane_min:
                errors.append(f"mullion_crushed_opening f={k} b={b_idx}: minimum actual pane insufficient")
            if is_door and (mx,my)!=(1,1):raise AssertionError("door must not be subdivided")
            ou0=u0+left*step;ov0=z_cur+sill_h
            members.append(
                BayMember(
                    floor_idx=k,
                    bay_idx=b_idx,
                    group_idx=g_idx,
                    role=role,
                    u_min_m=round(u0, 9),
                    u_max_m=round(u1, 9),
                    z_min_m=round(z_cur, 9),
                    z_max_m=round(z_cur + h_k, 9),
                    opening_w_m=round(w_o, 9),
                    opening_h_m=round(h_o, 9),
                    pier_w_m=round(w_p, 9),
                    sill_h_m=round(sill_h, 9),
                    is_door=is_door,
                    mullions_x=mx,
                    mullions_y=my,
                    pane_w_m=round(pane_w, 9),
                    pane_h_m=round(pane_h,6),
                    opening_u_min_m=round(ou0,9),opening_u_max_m=round(ou0+w_o,9),
                    opening_v_min_m=round(ov0,9),opening_v_max_m=round(ov0+h_o,9),
                    candidate_mullion_m=round(thick*step,9),
                    recess_d_m=round(recess_d, 9),
                    balcony_on=balc_on,
                    balcony_proj_m=round(balc_proj, 9),
                    cornice_proj_m=round(cornice_proj, 9),
                )
            )
        z_cur += h_k
        prev_role = role

    chk_rate = checkerboard_flip_rate(members)
    policy_notes=[]
    if chk_rate > cfg.max_checkerboard_rate + 1e-9:
        policy_notes.append(f"checkerboard_rate_exceeded: {chk_rate:.3f} > {cfg.max_checkerboard_rate:.3f}")

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    summary: Dict[str, object] = {
        "rhythm_mode": cfg.rhythm_mode,
        "member_count": len(members),
        "cell_size_m": round(step, 6),
        "checkerboard_flip_rate": round(chk_rate, 4),
        "error_count": len(errors),
        "errors": errors,
        "status": "OFFLINE_FORMULA_PASS" if not errors else "OFFLINE_FORMULA_FAIL",
        "cpu_elapsed_ms": round(elapsed_ms, 3),
        "gpu_verified": False,
        "runtime_status":"WAIT_INPUT",
        "requested_width_m":cfg.width_m,"candidate_width_m":bays[-1][1],
        "requested_floor_heights_m":cfg.floor_heights_m,"candidate_floor_heights_m":actual_heights,
        "requested_mullion_m":cfg.mullion_thickness_m,"candidate_mullion_m":max(1,ceil(cfg.mullion_thickness_m))*step,
        "requested_mullion_exact":abs(max(1,ceil(cfg.mullion_thickness_m))*step-cfg.mullion_thickness_m)<=1e-6,
        "scope":"planar snapped proposal; no emitted compiler members, depth occupancy, support, real doorway route or style score",
        "rhythm_threshold_policy":"a design diagnostic, not an engine requirement",
        "rhythm_policy_status":"ABOVE_REQUESTED_THRESHOLD" if policy_notes else "WITHIN_REQUESTED_THRESHOLD",
        "rhythm_policy_notes":policy_notes,
    }
    return members, summary


class TestVW164FacadeRhythm(unittest.TestCase):
    def test_positive_modes_pass_and_stay_deterministic(self) -> None:
        for mode in ("modular_beat", "harmonic_split", "grouped_cluster"):
            cfg = FacadeConfig(rhythm_mode=mode)
            m1, s1 = generate_facade(cfg)
            m2, s2 = generate_facade(cfg)
            self.assertEqual(s1["status"], "OFFLINE_FORMULA_PASS", f"{mode} failed: {s1['errors']}")
            self.assertEqual(m1, m2, f"{mode} must be deterministic")
            self.assertTrue(0<=s1["checkerboard_flip_rate"]<=1)
            self.assertEqual(s1["runtime_status"],"WAIT_INPUT")
            self.assertFalse(s1["gpu_verified"])
            self.assertIn("cpu_elapsed_ms", s2)

    def test_vec1_cell_size_snapping_precision(self) -> None:
        step = vec1_cell_size_m(17)
        self.assertAlmostEqual(step, 0.4, delta=1e-6)
        cfg = FacadeConfig(cell_size_byte=17)
        members, _ = generate_facade(cfg)
        for m in members:
            rem_w = abs(m.opening_w_m / step - round(m.opening_w_m / step)) * step
            rem_r = abs(m.recess_d_m / step - round(m.recess_d_m / step)) * step
            self.assertLessEqual(rem_w, 1e-6)
            self.assertLessEqual(rem_r, 1e-6)

    def test_negative_per_cell_random_flagged_as_checkerboard(self) -> None:
        cfg = FacadeConfig(per_cell_random_override=True)
        _, summary = generate_facade(cfg)
        self.assertEqual(summary["rhythm_policy_status"],"ABOVE_REQUESTED_THRESHOLD")
        self.assertTrue(any("checkerboard_rate_exceeded" in e for e in summary["rhythm_policy_notes"]))

    def test_exact_planar_geometry_and_seed_sweep(self):
        counts={"within":0,"above":0};signatures=set()
        for mode in ("modular_beat","harmonic_split","grouped_cluster"):
            for seed in range(64):
                cfg=FacadeConfig(world_seed=seed,rhythm_mode=mode)
                members,r=generate_facade(cfg)
                self.assertEqual(r["status"],"OFFLINE_FORMULA_PASS",r["errors"])
                self.assertEqual(members,generate_facade(cfg)[0])
                signatures.add(tuple((m.balcony_on,m.recess_d_m) for m in members))
                counts["within" if r["rhythm_policy_status"]=="WITHIN_REQUESTED_THRESHOLD" else "above"]+=1
                s=cfg.cell_size_m
                for m in members:
                    for v in (m.u_min_m,m.u_max_m,m.z_min_m,m.z_max_m,m.opening_u_min_m,m.opening_u_max_m,
                          m.opening_v_min_m,m.opening_v_max_m,m.pier_w_m,m.candidate_mullion_m,m.pane_w_m,m.pane_h_m):
                        self.assertLess(abs(v/s-round(v/s))*s,1e-6)
                    self.assertTrue(m.u_min_m<m.opening_u_min_m<m.opening_u_max_m<m.u_max_m)
                    self.assertLessEqual(m.opening_v_max_m,m.z_max_m-s+1e-8)
                    self.assertGreaterEqual(m.opening_v_min_m,m.z_min_m)
                    if m.is_door:self.assertEqual((m.mullions_x,m.mullions_y,m.sill_h_m),(1,1,0.))
                for k in range(len(cfg.floor_heights_m)):
                    row=[m for m in members if m.floor_idx==k]
                    self.assertAlmostEqual(row[-1].u_max_m,r["candidate_width_m"])
                    for a,b in zip(row,row[1:]):
                        self.assertAlmostEqual(a.u_max_m,b.u_min_m)
                        self.assertGreaterEqual(b.opening_u_min_m-a.opening_u_max_m,cfg.w_p_min_m-1e-8)
        self.assertGreater(len(signatures),1);self.assertGreater(counts["within"],0);self.assertGreater(counts["above"],0)

    def test_adversarial_parameters_and_vertical_pane(self):
        for cfg in (FacadeConfig(cell_size_byte=True),FacadeConfig(beat_weights=()),
                    FacadeConfig(floor_heights_m=(0.,)),FacadeConfig(width_m=.3),
                    FacadeConfig(harmonic_ratio=float("nan")),FacadeConfig(group_size=0)):
            with self.assertRaises(ValueError):generate_facade(cfg)
        _,r=generate_facade(FacadeConfig(floor_heights_m=(4.2,1.6),pane_min_m=1.2))
        self.assertTrue(any("mullion_crushed_opening" in e for e in r["errors"]))
        _,bad=generate_facade(FacadeConfig(floor_heights_m=(2.,3.2)))
        self.assertTrue(any("door_capsule_dimensions_insufficient" in e for e in bad["errors"]))
        m,r=generate_facade(FacadeConfig());self.assertEqual(r["candidate_floor_heights_m"][0],4.)
        self.assertEqual(r["requested_mullion_m"],.06)
        self.assertAlmostEqual(r["candidate_mullion_m"],.4)
        self.assertFalse(r["requested_mullion_exact"])

    def test_negative_mullion_crushes_opening(self) -> None:
        cfg = FacadeConfig(mullion_count_override_x=8, mullion_thickness_m=0.25)
        _, summary = generate_facade(cfg)
        self.assertEqual(summary["status"], "OFFLINE_FORMULA_FAIL")
        self.assertTrue(any("mullion_crushed_opening" in e for e in summary["errors"]))

    def test_negative_balcony_over_projection(self) -> None:
        cfg = FacadeConfig(balcony_proj_m=4.5, max_balcony_proj_m=2.4, tau_on=-2.0)
        _, summary = generate_facade(cfg)
        self.assertEqual(summary["status"], "OFFLINE_FORMULA_FAIL")
        self.assertTrue(any("balcony_over_projection" in e for e in summary["errors"]))

    def test_negative_pier_collapse(self) -> None:
        cfg = FacadeConfig(pier_fraction=0.0)
        _, summary = generate_facade(cfg)
        self.assertEqual(summary["status"], "OFFLINE_FORMULA_FAIL")
        self.assertTrue(any("pier_collapse" in e for e in summary["errors"]))

    def test_negative_door_sill_blocked(self) -> None:
        cfg = FacadeConfig(door_sill_override_m=0.4)
        _, summary = generate_facade(cfg)
        self.assertEqual(summary["status"], "OFFLINE_FORMULA_FAIL")
        self.assertTrue(any("door_sill_blocked" in e for e in summary["errors"]))


def main() -> int:
    if "--report" in sys.argv:
        cases = {
            "positive_modular_beat": FacadeConfig(rhythm_mode="modular_beat"),
            "positive_harmonic_split": FacadeConfig(rhythm_mode="harmonic_split"),
            "positive_grouped_cluster": FacadeConfig(rhythm_mode="grouped_cluster"),
            "negative_per_cell_random": FacadeConfig(per_cell_random_override=True),
            "negative_mullion_crushed": FacadeConfig(mullion_count_override_x=8, mullion_thickness_m=0.25),
            "negative_balcony_over_proj": FacadeConfig(balcony_proj_m=4.5, max_balcony_proj_m=2.4, tau_on=-2.0),
            "negative_pier_collapse": FacadeConfig(pier_fraction=0.0),
            "negative_door_sill_blocked": FacadeConfig(door_sill_override_m=0.4),
        }
        report = {name: generate_facade(cfg)[1] for name, cfg in cases.items()}
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0
    return 0 if unittest.main(exit=False).result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
