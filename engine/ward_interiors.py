"""Bounded playable interiors compiled on demand alongside streamed VEC1 shells.

All interior layouts are game-design spaces inside surveyed building footprints,
never surveyed real-world floorplans. Far away, only lightweight RoomTemplate
descriptors (layout + fixed seed) are held; rooms compile lazily on approach,
batch decorative accents together, and let the ward streamer own live slots,
budget eviction, and delta-only destruction persistence.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
from typing import Any

import numpy as np

import room_furniture_planner as rfp

QFRONT_ID = "shibuya2025-layout-v1:557eda346632"
MAGNET_ID = "shibuya2025-layout-v1:7f2b5a232aed"
KOEN_DORI_ARCADE_ID = "bldg_840056c1-4ff3-45cb-9401-4973f8fd5ed1"
CELL = 0.4  # Exact VEC1 scale step with ENV_MAX_SCALE=6.
DEFAULT_PRELOAD_RADIUS_M = 85.0
WALK = "interior-step"
FURNITURE = "interior-wood"
DECOR = "interior-decor"
_PROFILES = Path(__file__).with_name("data") / "interiors"


@dataclass(frozen=True)
class InteriorPart:
    id: str
    glyphs: tuple[tuple[float, float, float, int, int, str], ...]
    role: str = ""
    optional: bool = False


@dataclass(frozen=True)
class RoomTemplate:
    """Lightweight far-distance room descriptor (template + fixed seed, zero voxel arrays)."""
    building_id: str
    seed: int
    preload_radius_m: float
    profile: dict[str, Any]
    is_surveyed_interior: bool = False


def portal_mask(profile: dict[str, Any], x, y, z):
    mask = np.zeros_like(x, dtype=bool)
    for portal in profile.get("portals", ()):
        x0, x1, z0, z1 = portal["bounds_xz"]
        mask |= (y < portal["clear_height"]) & (x >= x0) & (x < x1) & (z >= z0) & (z < z1)
    return mask


def _indices(lo: float, hi: float):
    return range(round(lo / CELL), round(hi / CELL))


def furniture_bounds_xz(item: dict[str, Any]) -> tuple[float, float, float, float]:
    w = int(item["width_cells"])
    d = int(item.get("depth_cells", 2))
    hw = w * CELL * 0.5
    hd = d * CELL * 0.5
    cx, cz = float(item["x"]), float(item["z"])
    return (cx - hw, cx + hw, cz - hd, cz + hd)


def _boxes_overlap_xz(a: tuple[float, float, float, float], b: tuple[float, float, float, float], eps: float = 1e-4) -> bool:
    return (a[0] < b[1] - eps) and (a[1] > b[0] + eps) and (a[2] < b[3] - eps) and (a[3] > b[2] + eps)


def validate_room_profile(profile: dict[str, Any]) -> None:
    """Enforce deterministic layout rules: exact scale, unique stable IDs, clear walk lanes."""
    if float(profile.get("cell", 0.0)) != CELL:
        raise ValueError(f"Interior {profile.get('building_id')} cell must be {CELL}")
    seen_ids: set[str] = set()
    walk_lanes = list(profile.get("walk_lanes") or ())
    portals = list(profile.get("portals") or ())
    for item in profile.get("furniture") or ():
        fid = str(item["id"])
        if not fid or fid in seen_ids:
            raise ValueError(f"Duplicate or empty furniture id {fid!r} in {profile.get('building_id')}")
        seen_ids.add(fid)
        fbox = furniture_bounds_xz(item)
        for lane in walk_lanes:
            lbox = tuple(float(v) for v in lane["bounds_xz"])
            if _boxes_overlap_xz(fbox, lbox):
                raise ValueError(
                    f"Furniture {fid!r} overlaps guaranteed walk lane {lane.get('id')!r} in {profile.get('building_id')}"
                )
        for portal in portals:
            pbox = tuple(float(v) for v in portal["bounds_xz"])
            if _boxes_overlap_xz(fbox, pbox):
                raise ValueError(
                    f"Furniture {fid!r} overlaps portal {portal.get('id')!r} in {profile.get('building_id')}"
                )


def _compile_stairs_rows(stairs: dict[str, Any]) -> tuple[tuple[float, float, float, int, int, str], ...]:
    left, right = stairs["x"]
    first_z = round(stairs["start_z"] / CELL)
    run = int(stairs["run_cells"])
    steps = int(stairs["steps"])
    stair_rows = []
    xs = tuple(_indices(left, right))
    left_i, right_i = xs[0], xs[-1]
    for step in range(steps):
        end = first_z - step * run
        for x in xs:
            for z in range(end - run, end):
                stair_rows.append((
                    (x + 0.5) * CELL, (step + 0.5) * CELL, (z + 0.5) * CELL,
                    0x9B865E if z == end - 1 else 0xB3A181, 5, WALK,
                ))
                if x in (left_i, right_i):
                    for row in range(step):
                        stair_rows.append((
                            (x + 0.5) * CELL, (row + 0.5) * CELL, (z + 0.5) * CELL,
                            0x685B4B, 5, WALK,
                        ))
    lx0, lx1, lz0, lz1 = stairs["landing_xz"]
    lxs = tuple(_indices(lx0, lx1))
    lzs = tuple(_indices(lz0, lz1))
    for x in lxs:
        for z in lzs:
            color = 0x9B865E if x in (lxs[0], lxs[-1]) else 0xB3A181
            stair_rows.append(((x + 0.5) * CELL, (steps - 0.5) * CELL, (z + 0.5) * CELL, color, 5, WALK))
            if x in (lxs[0], lxs[-1]) and z in (lzs[0], lzs[-1]):
                for row in range(steps - 1):
                    stair_rows.append(((x + 0.5) * CELL, (row + 0.5) * CELL, (z + 0.5) * CELL, 0x685B4B, 5, WALK))
    return tuple(stair_rows)


def mandatory_support_slots(profile: dict[str, Any]) -> int:
    """Count mandatory structural walk/stair slots without compiling optional furniture/decor."""
    stairs = profile.get("stairs")
    if not stairs:
        return 0
    return len(_compile_stairs_rows(stairs))


def _compile_furniture_part(item: dict[str, Any], rng: np.random.Generator) -> InteriorPart:
    """Compile one gameplay cover furniture piece with deterministic seeded style/tint variation."""
    rows = []
    w = int(item["width_cells"])
    d = int(item.get("depth_cells", 2))
    shape = str(item["kind"])
    # Seeded style accent & wood/metal tone shift (computed once on room load, never per-frame)
    style_variant = int(rng.integers(0, 3))
    base_rgb = (
        (113, 76, 51) if style_variant == 0 else
        (98, 72, 54) if style_variant == 1 else
        (124, 86, 58)
    )
    for x in range(w):
        for z in range(d):
            for y in range(3):
                if shape == "bench" and not (y == 1 or (y == 2 and z == d - 1) or (y == 0 and x in (0, w - 1))):
                    continue
                if shape == "shelf" and not (y in (0, 2) or x in (0, w - 1)):
                    continue
                if shape == "desk" and not (y == 2 or (y in (0, 1) and x in (0, w - 1))):
                    continue
                if shape == "chair" and not ((y == 1) or (y == 0 and x in (0, w - 1) and z in (0, d - 1)) or (y == 2 and z == d - 1)):
                    continue
                if shape == "cabinet" and not (y in (0, 1, 2)):
                    continue
                if shape == "table_chair":
                    # Front strip (z in [0, 1]): table with legs + tabletop; back strip (z == d-1): paired chair
                    if z < max(1, d - 2):
                        if not (y == 2 or (y in (0, 1) and x in (0, w - 1) and z == 0)):
                            continue
                    elif z == d - 1 and 1 <= x <= max(1, w - 2):
                        if not (y == 1 or (y == 0 and x in (1, max(1, w - 2))) or (y == 2 and x in (1, max(1, w - 2)))):
                            continue
                    else:
                        continue
                if shape == "office_desk":
                    # Front strip (z < d-2): wide desk + side drawer pedestal; back strip (z == d-1): chair
                    if z < max(1, d - 2):
                        if not (y == 2 or (y in (0, 1) and (x == 0 or x == w - 1 or x == w - 2))):
                            continue
                    elif z == d - 1 and 1 <= x <= max(1, w - 3):
                        if not (y == 1 or (y == 0 and x in (1, max(1, w - 3))) or (y == 2 and x == 1)):
                            continue
                    else:
                        continue
                tone = int(rng.integers(0, 13))
                color = ((base_rgb[0] + tone) << 16) | ((base_rgb[1] + tone) << 8) | (base_rgb[2] + tone)
                rows.append((
                    float(item["x"]) + (x - (w - 1) / 2.0) * CELL,
                    (y + 0.5) * CELL,
                    float(item["z"]) + (z - (d - 1) / 2.0) * CELL,
                    color,
                    21,
                    FURNITURE,
                ))
    return InteriorPart(str(item["id"]), tuple(rows), role=FURNITURE, optional=False)


def _compile_batched_decor(profile: dict[str, Any], rng: np.random.Generator) -> InteriorPart | None:
    """Batch all small visual-only decorative props (inlays, signs, plinths) into one part."""
    accents = []
    for x0, x1, z0, z1 in profile.get("floor_inlay") or ():
        for x in _indices(x0, x1):
            for z in _indices(z0, z1):
                accents.append(((x + 0.5) * CELL, -0.025, (z + 0.5) * CELL, 0xA68550, 5, DECOR))
    for trim in profile.get("sign_trims") or ():
        axis = trim["axis"]
        fixed = float(trim["fixed_coord"])
        lo, hi = trim["span"]
        color = int(trim.get("color", 0x9BD4D0))
        for y in trim.get("ys", (3.8,)):
            for idx in _indices(lo, hi):
                coord = (idx + 0.5) * CELL
                if axis == "x":
                    accents.append((coord, float(y), fixed, color, 10, DECOR))
                else:
                    accents.append((fixed, float(y), coord, color, 10, DECOR))
    for prop in profile.get("small_decor") or ():
        w = int(prop.get("width_cells", 2))
        tone = int(rng.integers(0, 18))
        color = ((148 + tone) << 16) | ((152 + tone) << 8) | (160 + tone)
        for x in range(w):
            accents.append((
                float(prop["x"]) + (x - (w - 1) / 2.0) * CELL,
                0.22,
                float(prop["z"]),
                color,
                10,
                DECOR,
            ))
    if not accents:
        return None
    return InteriorPart("accents", tuple(accents), role=DECOR, optional=True)


def compile_room_parts(
    profile: dict[str, Any],
    *,
    include_furniture: bool = True,
    include_decor: bool = True,
    footprint_rings: list[Any] | None = None,
    wall_pitch: float = 1.2,
    auto_furniture: bool = True,
    plan_out: dict[str, Any] | None = None,
    balance_inlay_budget: bool = False,
) -> tuple[InteriorPart, ...]:
    """Compile room parts in strict budget priority order:
    1. Mandatory walk/stairs (WALK)
    2. Gameplay cover furniture with stable IDs (FURNITURE): authored + auto-planned
    3. Single batched visual-only small decor part (DECOR, dropped FIRST when budget is tight)
    """
    validate_room_profile(profile)
    parts: list[InteriorPart] = []
    if profile.get("stairs"):
        parts.append(InteriorPart("stairs-landing", _compile_stairs_rows(profile["stairs"]), role=WALK, optional=False))
    rng = np.random.default_rng(int(profile["seed"]))
    if include_furniture:
        for item in profile.get("furniture") or ():
            parts.append(_compile_furniture_part(item, rng))

    # Compile legacy decoration independently of automatic furniture. Never
    # recolor existing signage/decor because a new furniture item was selected.
    decor = _compile_batched_decor(profile, rng) if include_decor else None
    if include_furniture and auto_furniture and footprint_rings is not None:
        plan = rfp.plan_room_furniture(
            profile, footprint_rings=footprint_rings, wall_pitch=wall_pitch, cell=CELL,
        )
        auto_rng = np.random.default_rng(int(profile["seed"]) ^ 0x144D)
        eligible = [i for i, g in enumerate(decor.glyphs) if g[1] == -0.025 and g[4] == 5] if decor else []
        selected = []
        cost = 0
        for item in plan.items:
            part = _compile_furniture_part(item, auto_rng)
            if balance_inlay_budget and cost + len(part.glyphs) > len(eligible):
                continue
            parts.append(part)
            selected.append(item)
            cost += len(part.glyphs)
        if balance_inlay_budget and cost:
            # Spend only non-solid ground-inlay glyphs. Thin the old inlays
            # evenly; keep every non-inlay glyph (including signage) verbatim.
            assert decor is not None and cost <= len(eligible)
            drop = {eligible[(i * len(eligible)) // cost] for i in range(cost)}
            # The ordinary destruction ledger addresses entries by local row
            # within a part. A reduced row order must never reuse the old
            # accents owner (even though all accents are non-solid).
            decor = InteriorPart("accents-vw144-v2", tuple(g for i, g in enumerate(decor.glyphs) if i not in drop),
                                 role=decor.role, optional=decor.optional)
        if plan_out is not None:
            metrics = dict(plan.metrics)
            metrics.update(placed_count=len(selected), proposed_count=len(plan.items),
                           auto_glyphs=cost, inlay_glyphs_spent=cost if balance_inlay_budget else 0)
            reason = plan.reason if len(selected) == len(plan.items) else "insufficient_optional_inlay_budget"
            plan_out["plan"] = rfp.FurniturePlan(tuple(selected), reason, metrics)
    if decor is not None and decor.glyphs:
        parts.append(decor)
    return tuple(parts)


class InteriorRoomRegistry:
    """Lightweight template + seed registry with bounded LRU compilation cache."""

    def __init__(self, cache_limit: int = 32):
        self._templates: dict[str, RoomTemplate] = {}
        self._compiled: OrderedDict[tuple[Any, ...], tuple[tuple[InteriorPart, ...], rfp.FurniturePlan | None]] = OrderedDict()
        self.last_furniture_plans: dict[str, rfp.FurniturePlan] = {}
        self._cache_limit = max(4, int(cache_limit))

    def register_profile(self, profile: dict[str, Any]) -> RoomTemplate:
        validate_room_profile(profile)
        bid = str(profile["building_id"])
        tmpl = RoomTemplate(
            building_id=bid,
            seed=int(profile["seed"]),
            preload_radius_m=float(profile.get("preload_radius_m", DEFAULT_PRELOAD_RADIUS_M)),
            profile=profile,
            is_surveyed_interior=bool(profile.get("is_surveyed_interior", False)),
        )
        self._templates[bid] = tmpl
        return tmpl

    def get(self, building_id: str) -> RoomTemplate | None:
        return self._templates.get(building_id)

    def __len__(self) -> int:
        return len(self._templates)

    def __contains__(self, building_id: str) -> bool:
        return building_id in self._templates

    @staticmethod
    def profile_cache_key(tmpl: RoomTemplate) -> str:
        # Profile lists and rings are data, not merely a seed or owner id.
        return json.dumps(tmpl.profile, sort_keys=True, separators=(",", ":"), allow_nan=False)

    def compile_parts(
        self,
        building_id: str,
        *,
        include_furniture: bool = True,
        include_decor: bool = True,
        footprint_rings: list[Any] | None = None,
        wall_pitch: float = 1.2,
        auto_furniture: bool = True,
        balance_inlay_budget: bool = False,
    ) -> tuple[InteriorPart, ...]:
        tmpl = self._templates.get(building_id)
        if tmpl is None:
            return ()
        use_auto = bool(include_furniture and auto_furniture and footprint_rings is not None)
        key = (
            building_id,
            self.profile_cache_key(tmpl),
            bool(include_furniture),
            bool(include_decor),
            use_auto,
            rfp.layout_geometry_key(footprint_rings, wall_pitch) if use_auto else (),
            bool(balance_inlay_budget),
        )
        cached = self._compiled.get(key)
        if cached is not None:
            self._compiled.move_to_end(key)
            parts, plan = cached
            if plan is not None:
                self.last_furniture_plans[building_id] = plan
            return parts
        plan_out: dict[str, Any] = {}
        parts = compile_room_parts(
            tmpl.profile,
            include_furniture=include_furniture,
            include_decor=include_decor,
            footprint_rings=footprint_rings,
            wall_pitch=wall_pitch,
            auto_furniture=auto_furniture,
            plan_out=plan_out,
            balance_inlay_budget=balance_inlay_budget,
        )
        plan = plan_out.get("plan")
        if plan is not None:
            self.last_furniture_plans[building_id] = plan
        self._compiled[key] = (parts, plan)
        while len(self._compiled) > self._cache_limit:
            self._compiled.popitem(last=False)
        return parts

    def clear_compiled_cache(self) -> None:
        self._compiled.clear()
        self.last_furniture_plans.clear()

    @property
    def compiled_cache_size(self) -> int:
        return len(self._compiled)


@lru_cache(maxsize=1)
def default_registry() -> InteriorRoomRegistry:
    reg = InteriorRoomRegistry()
    for fname in ("qfront_lobby.json", "magnet_street_shop.json", "koen_dori_arcade.json"):
        path = _PROFILES / fname
        if path.is_file():
            reg.register_profile(json.loads(path.read_text(encoding="utf-8")))
    return reg


@lru_cache(maxsize=1)
def qfront_layout():
    return default_registry().get(QFRONT_ID).profile


@lru_cache(maxsize=1)
def magnet_layout():
    return default_registry().get(MAGNET_ID).profile


def qfront_parts():
    """Compatibility wrapper returning cached QFRONT room parts."""
    return default_registry().compile_parts(QFRONT_ID, include_furniture=True, include_decor=True)


def magnet_parts():
    """Return cached MAGNET streetfront shop room parts."""
    return default_registry().compile_parts(MAGNET_ID, include_furniture=True, include_decor=True)
