#!/usr/bin/env python3
"""VW-167 standalone offline streetscape organic layout formula draft tool.

Strictly read-only with respect to production code and engine collision.
All timings are offline Python CPU math latency in milliseconds (ms),
never browser/WebGL2 GPU frame time.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

GOLDEN_RATIO_INV = (math.sqrt(5.0) - 1.0) * 0.5
MASK64 = (1 << 64) - 1
MAX_PROPOSALS = 2048


class LayoutValidationError(ValueError):
    """Raised when a segment or rule violates hard structural invariants."""


@dataclass(frozen=True)
class GroundSample:
    height_m: float
    slope_tan: float
    surface_tag: str


@dataclass(frozen=True)
class Placement:
    id: str
    category: str
    algorithm: str
    s_m: float
    t_m: float
    x_m: float
    y_m: float
    z_m: float
    yaw_rad: float
    footprint_radius_m: float
    collision_affecting: bool
    decorative_only: bool
    owner_policy: str


class KeyedPRNG:
    """Deterministic SplitMix64-based PRNG keyed by semantic identifiers."""

    def __init__(self, seed: int, *keys: str | int) -> None:
        h = hashlib.blake2b(digest_size=8)
        if not isinstance(seed,int) or isinstance(seed,bool) or not 0<=seed<=MASK64:
            raise LayoutValidationError("invalid uint64 seed")
        payload = json.dumps([seed,*keys],ensure_ascii=False,separators=(",",":")).encode("utf-8")
        h.update(payload)
        self._state = int.from_bytes(h.digest(), "little")

    def next_u64(self) -> int:
        self._state = (self._state + 0x9E3779B97F4A7C15) & MASK64
        z = self._state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK64
        return z ^ (z >> 31)

    def uniform(self, low: float = 0.0, high: float = 1.0) -> float:
        u = (self.next_u64() >> 11) * (1.0 / (1 << 53))
        return low + (high - low) * u


def make_ground_fn(profile: dict[str, Any]) -> Callable[[float, float], GroundSample | None]:
    kind = profile.get("kind", "flat")
    base_y = finite(profile.get("base_y_m",0.0),"base_y_m")
    tag = str(profile.get("surface_tag", "sidewalk_curb"))

    if kind == "flat":
        return lambda s, t: GroundSample(base_y, 0.0, tag)
    if kind == "linear_slope":
        ms = finite(profile.get("slope_s",0.0),"slope_s")
        mt = finite(profile.get("slope_t",0.0),"slope_t")
        slope_tan = math.hypot(ms, mt)
        return lambda s, t: GroundSample(base_y + ms * s + mt * t, slope_tan, tag)
    if kind == "gentle_wave":
        amp = finite(profile.get("amp_m",0.1),"amp_m")
        wl = finite(profile.get("wavelength_m",20.0),"wavelength_m")
        if wl < 1e-3: raise LayoutValidationError("invalid wavelength")
        omega = 2.0 * math.pi / wl
        return lambda s, t: GroundSample(
            base_y + amp * math.sin(omega * s),
            abs(amp * omega),  # conservative whole analytic profile slope bound
            tag,
        )
    if kind == "missing":
        return lambda s, t: None
    raise LayoutValidationError(f"unsupported ground profile kind: {kind}")


def finite(value: Any,name: str) -> float:
    if isinstance(value,bool) or not isinstance(value,(int,float)) or abs(value)>1e6 or not math.isfinite(value):
        raise LayoutValidationError(f"invalid numeric field: {name}")
    return float(value)


def identifier(v: Any,name: str) -> str:
    if not isinstance(v,str) or not v.strip() or ":" in v or not v.isprintable():
        raise LayoutValidationError(f"invalid identifier: {name}")
    return v


def bounded_count(count: int) -> int:
    if count > MAX_PROPOSALS: raise LayoutValidationError("proposal budget exceeded")
    return count


def validate_segment(segment: dict[str, Any]) -> tuple[float, float, float, float]:
    length = finite(segment["length_m"],"length_m")
    sw_width = finite(segment["sidewalk_width_m"],"sidewalk_width_m")
    curb_off = finite(segment["curb_offset_m"],"curb_offset_m")
    curb_w = finite(segment["curb_zone_width_m"],"curb_zone_width_m")
    clear_w = finite(segment["sidewalk_clear_width_m"],"sidewalk_clear_width_m")
    corner = finite(segment.get("corner_setback_m",0.0),"corner_setback_m")
    identifier(segment["id"],"segment.id")
    for key in ("origin_x_m","origin_z_m","yaw_rad"): finite(segment.get(key,0.0),key)

    if length <= 0.0 or sw_width <= 0.0 or curb_w <= 0.0 or clear_w < 0.0 or curb_off < 0.0:
        raise LayoutValidationError("invalid_segment_dimension")
    if corner < 0.0 or corner * 2.0 >= length:
        raise LayoutValidationError("invalid_corner_setback")

    band_t0 = curb_off
    band_t1 = curb_off + curb_w
    clear_t0 = sw_width - clear_w
    if band_t1 > clear_t0 + 1e-9:
        raise LayoutValidationError(
            f"clear_width_overlap: band_end={band_t1:.3f}m > clear_start={clear_t0:.3f}m"
        )
    for door in segment.get("doorways",[]):
        sc=finite(door["s_center_m"],"door.s_center_m")
        hw=finite(door["half_width_m"],"door.half_width_m")
        dep=finite(door["front_depth_m"],"door.front_depth_m")
        if not (0<=sc<=length and hw>0 and 0<dep<=sw_width): raise LayoutValidationError("invalid doorway")

    return band_t0, band_t1, clear_t0, sw_width


def validate_rule(rule: dict[str, Any]) -> None:
    if rule.get("collision_affecting", False) is not False:
        raise LayoutValidationError("collision_invariant_violated: collision_affecting must be False")
    if rule.get("decorative_only", True) is not True:
        raise LayoutValidationError("collision_invariant_violated: decorative_only must be True")
    identifier(rule["category"],"rule.category")
    priority=rule.get("priority",0)
    if not isinstance(priority,int) or isinstance(priority,bool): raise LayoutValidationError("invalid_rule_parameter: priority")
    if finite(rule.get("density_per_m",0.0),"density_per_m") < 0.0:
        raise LayoutValidationError("invalid_rule_parameter: density_per_m < 0")
    if finite(rule.get("min_spacing_m",0.0),"min_spacing_m") < 1e-6:
        raise LayoutValidationError("invalid_rule_parameter: min_spacing_m <= 0")
    if finite(rule.get("footprint_radius_m",0.0),"footprint_radius_m") < 0.0:
        raise LayoutValidationError("invalid_rule_parameter: footprint_radius_m < 0")
    if not 0<=finite(rule.get("max_slope_tan",0.25),"max_slope_tan"): raise LayoutValidationError("invalid slope limit")
    for name in ("jitter_s_ratio","jitter_t_ratio"):
        if not 0<=finite(rule.get(name,0.25),name)<=1: raise LayoutValidationError("invalid jitter ratio")
    k=rule.get("poisson_k_attempts",24)
    if not isinstance(k,int) or isinstance(k,bool) or not 4<=k<=256: raise LayoutValidationError("invalid poisson attempts")
    allowed=rule.get("allowed_surfaces",["sidewalk_curb"])
    if not isinstance(allowed,list) or not allowed or not all(isinstance(x,str) and x for x in allowed):
        raise LayoutValidationError("invalid allowed surfaces")
    if rule.get("algorithm") not in {"jittered_grid", "poisson_disk_strip", "low_discrepancy_strip"}:
        raise LayoutValidationError(f"invalid_rule_parameter: unknown algorithm {rule.get('algorithm')}")


def pair_min_distance(
    cat_a: str,
    r_a: float,
    min_a: float,
    cat_b: str,
    r_b: float,
    distance_matrix: dict[str, float],
    min_b: float = 0.0,
) -> float:
    k1 = f"{cat_a}:{cat_b}"
    k2 = f"{cat_b}:{cat_a}"
    v1=distance_matrix.get(k1)
    v2=distance_matrix.get(k2)
    if v1 is not None and v2 is not None and v1!=v2:
        raise LayoutValidationError("asymmetric distance matrix")
    base = float(v1 if v1 is not None else v2) if v1 is not None or v2 is not None else max(min_a,min_b)
    if cat_a==cat_b: base=max(base,min_a,min_b)
    return base + r_a + r_b


def sample_jittered_grid(
    segment: dict[str, Any],
    rule: dict[str, Any],
    band_t0: float,
    band_t1: float,
    rng: KeyedPRNG,
) -> list[tuple[float, float, float]]:
    density = float(rule["density_per_m"])
    if density <= 0.0:
        return []
    length = float(segment["length_m"])
    corner = float(segment.get("corner_setback_m", 0.0))
    radius = float(rule["footprint_radius_m"])
    min_sp = float(rule["min_spacing_m"])

    usable_s0 = corner + radius
    usable_s1 = length - corner - radius
    if usable_s1 <= usable_s0:
        return []

    step = max(min_sp + 2.0 * radius, 1.0 / density)
    safe_jitter_s = max(0.0, 0.5 * (step - (min_sp + 2.0 * radius)))
    js = safe_jitter_s * max(0.0, min(1.0, float(rule.get("jitter_s_ratio", 0.35))))

    inner_t0 = band_t0 + radius
    inner_t1 = band_t1 - radius
    if inner_t1 < inner_t0:
        return []
    else:
        t_center = 0.5 * (inner_t0 + inner_t1)
        jt = 0.5 * (inner_t1 - inner_t0) * max(0.0, min(1.0, float(rule.get("jitter_t_ratio", 0.25))))

    candidates: list[tuple[float, float, float]] = []
    span = usable_s1 - usable_s0
    count = bounded_count(min(int(math.floor(span*density+0.5)),int(math.floor(span/step))+1))
    if count<=0: return []
    offset0 = 0.5 * (span - (count - 1) * step)
    for k in range(count):
        s = usable_s0 + offset0 + k * step + rng.uniform(-js, js)
        t = t_center + rng.uniform(-jt, jt)
        yaw = rng.uniform(-0.12, 0.12)
        candidates.append((s, t, yaw))
    return candidates


def sample_poisson_disk_strip(
    segment: dict[str, Any],
    rule: dict[str, Any],
    band_t0: float,
    band_t1: float,
    rng: KeyedPRNG,
) -> list[tuple[float, float, float]]:
    density = float(rule["density_per_m"])
    if density <= 0.0:
        return []
    length = float(segment["length_m"])
    corner = float(segment.get("corner_setback_m", 0.0))
    radius = float(rule["footprint_radius_m"])
    d_min = float(rule["min_spacing_m"]) + 2.0 * radius
    k_attempts = max(4, int(rule.get("poisson_k_attempts", 24)))

    s0 = corner + radius
    s1 = length - corner - radius
    t0 = band_t0 + radius
    t1 = band_t1 - radius
    if s1 <= s0 or t1 < t0:
        return []
    if t1 - t0 < 1e-6:
        t0 = t1 = 0.5 * (band_t0 + band_t1)

    target_cap = bounded_count(int(math.floor((s1-s0)*density+0.5)))
    if target_cap<=0: return []
    cell = d_min / math.sqrt(2.0)
    grid: dict[tuple[int,int],list[int]] = {}
    points: list[tuple[float, float, float]] = []
    active: list[int] = []

    def cell_of(s: float, t: float) -> tuple[int, int]:
        return (int(math.floor((s - s0) / cell)), int(math.floor((t - t0) / cell)))

    def fits_local(s: float, t: float) -> bool:
        if s < s0 or s > s1 or t < t0 or t > t1:
            return False
        cx, cy = cell_of(s, t)
        for dx in (-2, -1, 0, 1, 2):
            for dy in (-2, -1, 0, 1, 2):
                for idx in grid.get((cx + dx, cy + dy),[]):
                    ps, pt, _ = points[idx]
                    if math.hypot(s - ps, t - pt) < d_min:
                        return False
        return True

    first = (rng.uniform(s0, s1), rng.uniform(t0, t1), rng.uniform(0.0, 2.0 * math.pi))
    points.append(first)
    grid.setdefault(cell_of(first[0],first[1]),[]).append(0)
    active.append(0)

    while active and len(points) < target_cap:
        a_pos = int(rng.uniform(0, len(active)))
        if a_pos >= len(active):
            a_pos = len(active) - 1
        base_idx = active[a_pos]
        bs, bt, _ = points[base_idx]
        found = False
        for _ in range(k_attempts):
            ang = rng.uniform(0.0, 2.0 * math.pi)
            # Area-uniform annulus in 2D; signed interval in the exact 1D case.
            dist = d_min*math.sqrt(1.0+3.0*rng.uniform()) if t1>t0 else rng.uniform(d_min,2*d_min)
            ns = bs + math.cos(ang)*dist if t1>t0 else bs+(dist if math.cos(ang)>=0 else -dist)
            nt = bt + math.sin(ang)*dist if t1>t0 else t0
            if fits_local(ns, nt):
                new_idx = len(points)
                points.append((ns, nt, rng.uniform(0.0, 2.0 * math.pi)))
                grid.setdefault(cell_of(ns,nt),[]).append(new_idx)
                active.append(new_idx)
                found = True
                if len(points) >= target_cap:
                    break
        if not found:
            active.pop(a_pos)

    return points


def sample_low_discrepancy_strip(
    segment: dict[str, Any],
    rule: dict[str, Any],
    band_t0: float,
    band_t1: float,
    rng: KeyedPRNG,
) -> list[tuple[float, float, float]]:
    density = float(rule["density_per_m"])
    if density <= 0.0:
        return []
    length = float(segment["length_m"])
    corner = float(segment.get("corner_setback_m", 0.0))
    radius = float(rule["footprint_radius_m"])
    s0 = corner + radius
    s1 = length - corner - radius
    if s1 <= s0:
        return []

    count = bounded_count(int(math.floor((s1-s0)*density+0.5)))
    phase_s = rng.uniform(0.0, 1.0)
    phase_t = rng.uniform(0.0, 1.0)
    inner_t0 = band_t0+radius
    inner_t1 = band_t1-radius
    if inner_t1<inner_t0:return []

    out: list[tuple[float, float, float]] = []
    for k in range(count):
        u = (phase_s + k * GOLDEN_RATIO_INV) % 1.0
        v = (phase_t + k * 0.7548776662466927) % 1.0
        s = s0 + u * (s1 - s0)
        t = inner_t0 + v * (inner_t1 - inner_t0)
        yaw = rng.uniform(-0.1, 0.1)
        out.append((s, t, yaw))
    return out


def inside_doorway(
    s: float,
    t: float,
    radius: float,
    sidewalk_width_m: float,
    doorways: list[dict[str, Any]],
) -> bool:
    for d in doorways:
        sc = float(d["s_center_m"])
        hw = float(d["half_width_m"])
        depth = float(d["front_depth_m"])
        door_t_start = sidewalk_width_m - depth
        if abs(s - sc) < hw + radius and (t + radius) > door_t_start:
            return True
    return False


def place_streetscape(
    segment: dict[str, Any],
    rules: list[dict[str, Any]],
    distance_matrix: dict[str, float],
    seed: int = 42,
    ground_fn: Callable[[float, float], GroundSample | None] | None = None,
) -> tuple[list[Placement], dict[str, int]]:
    band_t0, band_t1, clear_t0, sw_width = validate_segment(segment)
    if not isinstance(seed,int) or isinstance(seed,bool) or not 0<=seed<=MASK64: raise LayoutValidationError("invalid uint64 seed")
    if ground_fn is None:
        if "ground_profile" not in segment: raise LayoutValidationError("missing ground profile")
        ground_fn = make_ground_fn(segment["ground_profile"])
    for rule in rules: validate_rule(rule)
    if len(rules)>128:raise LayoutValidationError("rule count budget exceeded")
    mins={r["category"]:float(r["min_spacing_m"]) for r in rules}
    if len(mins)!=len(rules):raise LayoutValidationError("duplicate category")
    for key,value in distance_matrix.items():
        if not isinstance(key,str) or key.count(":")!=1 or not all(key.split(":")) or finite(value,"distance_matrix")<0:raise LayoutValidationError("invalid distance matrix")
        a,b=key.split(":")
        if f"{b}:{a}" in distance_matrix and distance_matrix[f"{b}:{a}"]!=value: raise LayoutValidationError("asymmetric distance matrix")
    yaw0=segment.get("yaw_rad",0.0); cos0=math.cos(yaw0);sin0=math.sin(yaw0)
    ox=segment.get("origin_x_m",0.0); oz=segment.get("origin_z_m",0.0)

    length = float(segment["length_m"])
    corner = float(segment.get("corner_setback_m", 0.0))
    doorways = list(segment.get("doorways", []))
    ordered_rules = sorted(rules,key=lambda r:(-r.get("priority",0),r["category"]))

    accepted: list[Placement] = []
    proposed_total = 0
    rejections: dict[str, int] = {}

    def reject(reason: str) -> None:
        rejections[reason] = rejections.get(reason, 0) + 1

    for rule in ordered_rules:
        validate_rule(rule)
        cat = str(rule["category"])
        algo = str(rule["algorithm"])
        radius = float(rule["footprint_radius_m"])
        min_sp = float(rule["min_spacing_m"])
        max_slope = float(rule.get("max_slope_tan", 0.25))
        allowed_surfaces = set(rule.get("allowed_surfaces", ["sidewalk_curb"]))
        rng = KeyedPRNG(seed, segment["id"], cat, algo)

        if algo == "jittered_grid":
            cands = sample_jittered_grid(segment, rule, band_t0, band_t1, rng)
        elif algo == "poisson_disk_strip":
            cands = sample_poisson_disk_strip(segment, rule, band_t0, band_t1, rng)
        else:
            cands = sample_low_discrepancy_strip(segment, rule, band_t0, band_t1, rng)

        proposed_total += len(cands)
        bounded_count(proposed_total)
        for idx, (s, t, yaw) in enumerate(cands):
            if not all(math.isfinite(x) for x in (s,t,yaw)):
                reject("invalid_candidate");continue
            if s - radius < corner or s + radius > length - corner:
                reject("corner_setback")
                continue
            if t + radius > clear_t0 + 1e-9:
                reject("sidewalk_clear_width")
                continue
            if t-radius < band_t0 or t+radius > band_t1:
                reject("placement_band_boundary")
                continue
            if inside_doorway(s, t, radius, sw_width, doorways):
                reject("doorway_clearance")
                continue

            # A custom terrain callback is sampled, not a continuous-footprint proof.
            g = ground_fn(s,t)
            samples=[g]+[ground_fn(s+radius*math.cos(k*math.pi/4),t+radius*math.sin(k*math.pi/4)) for k in range(8)] if radius>0 else [g]
            if any(q is None or q.surface_tag not in allowed_surfaces or not isinstance(q.height_m,(int,float)) or not isinstance(q.slope_tan,(int,float)) or not math.isfinite(q.height_m) or not math.isfinite(q.slope_tan) or q.slope_tan<0 for q in samples):
                reject("invalid_ground_surface");continue
            if any(q.slope_tan>max_slope for q in samples):
                reject("slope_exceeded");continue

            conflict = False
            for existing in accepted:
                req = pair_min_distance(
                    cat, radius, min_sp,
                    existing.category, existing.footprint_radius_m,
                    distance_matrix,min_b=mins[existing.category],
                )
                if math.hypot(s - existing.s_m, t - existing.t_m) < req:
                    conflict = True
                    break
            if conflict:
                reject("min_spacing_conflict")
                continue

            accepted.append(
                Placement(
                    id=f"{segment['id']}:{cat}:{idx}",
                    category=cat,
                    algorithm=algo,
                    s_m=s,
                    t_m=t,
                    x_m=ox+cos0*s+sin0*t,
                    y_m=g.height_m,
                    z_m=oz-sin0*s+cos0*t,
                    yaw_rad=yaw+yaw0,
                    footprint_radius_m=radius,
                    collision_affecting=False,
                    decorative_only=True,
                    owner_policy="read_only_no_engine_mutation",
                )
            )

    return accepted, rejections


def run_fixtures(fixture_path: Path, seed: int, bench: bool) -> int:
    data = json.loads(fixture_path.read_text(encoding="utf-8"))
    rules = data["default_rules"]
    dist_mat = data["distance_matrix_m"]
    ids=[identifier(seg["id"],"segment.id") for seg in data["segments"]]
    if len(set(ids))!=len(ids):raise LayoutValidationError("duplicate segment id")
    summary: dict[str, Any] = {
        "task_id": "VW-167",
        "mode": "offline_python_math_only_not_gpu",
        "seed": seed,
        "segments": {},
    }

    t0 = time.perf_counter()
    for seg in data["segments"]:
        st0 = time.perf_counter()
        placements, rejections = place_streetscape(seg, rules, dist_mat, seed=seed)
        elapsed_ms = (time.perf_counter() - st0) * 1000.0
        by_cat: dict[str, int] = {}
        for p in placements:
            by_cat[p.category] = by_cat.get(p.category, 0) + 1
        summary["segments"][seg["id"]] = {
            "accepted_total": len(placements),
            "by_category": by_cat,
            "rejections": rejections,
            "offline_cpu_ms": round(elapsed_ms, 4),
        }

    total_ms = (time.perf_counter() - t0) * 1000.0
    summary["total_offline_cpu_ms"] = round(total_ms, 4)

    if bench:
        runs = 100
        bt0 = time.perf_counter()
        for r in range(runs):
            for seg in data["segments"]:
                place_streetscape(seg, rules, dist_mat, seed=seed + r)
        avg_ms = (time.perf_counter() - bt0) * 1000.0 / runs
        summary["bench_100_runs_avg_ms_per_suite"] = round(avg_ms, 4)

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="VW-167 streetscape organic layout draft tool")
    parser.add_argument(
        "--fixtures",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data" / "VW-167-streetscape-layout-fixtures.json",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--run-fixtures", action="store_true")
    parser.add_argument("--bench", action="store_true")
    args = parser.parse_args(argv)

    if args.run_fixtures or args.bench:
        return run_fixtures(args.fixtures, args.seed, args.bench)
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
