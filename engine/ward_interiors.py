"""Bounded playable interiors compiled alongside the ward's existing streamed VEC1 shells.

The data is a game layout, not a surveyed floorplan. Cached rows are immutable
source geometry; the ward streamer owns live slots, damage and eviction.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path

import numpy as np

QFRONT_ID = "shibuya2025-layout-v1:557eda346632"
CELL = 0.4  # Exact VEC1 scale step with ENV_MAX_SCALE=6.
WALK = "interior-step"
FURNITURE = "interior-wood"
DECOR = "interior-decor"
_PROFILES = Path(__file__).with_name("data") / "interiors"


@dataclass(frozen=True)
class InteriorPart:
    id: str
    glyphs: tuple[tuple[float, float, float, int, int, str], ...]


@lru_cache(maxsize=1)
def qfront_layout():
    return json.loads((_PROFILES / "qfront_lobby.json").read_text(encoding="utf-8"))


def portal_mask(profile, x, y, z):
    mask = np.zeros_like(x, dtype=bool)
    for portal in profile["portals"]:
        x0, x1, z0, z1 = portal["bounds_xz"]
        mask |= (y < portal["clear_height"]) & (x >= x0) & (x < x1) & (z >= z0) & (z < z1)
    return mask


def _indices(lo, hi):
    return range(round(lo / CELL), round(hi / CELL))


@lru_cache(maxsize=1)
def qfront_parts():
    """Compile fixed stairs and seeded finishes once; no noise in movement or rendering."""
    profile = qfront_layout()
    if profile["building_id"] != QFRONT_ID or profile["cell"] != CELL:
        raise ValueError("QFRONT interior does not match the surveyed shell or VEC1 scale")
    stairs = profile["stairs"]
    left, right = stairs["x"]
    first_z = round(stairs["start_z"] / CELL)
    run = stairs["run_cells"]
    steps = stairs["steps"]
    stair_rows = []
    left_i, right_i = tuple(_indices(left, right))[0], tuple(_indices(left, right))[-1]
    for step in range(steps):
        end = first_z - step * run
        for x in _indices(left, right):
            for z in range(end - run, end):
                stair_rows.append(((x+.5)*CELL, (step+.5)*CELL, (z+.5)*CELL,
                                   0x9B865E if z == end - 1 else 0xB3A181, 5, WALK))
                if x in (left_i, right_i):
                    for row in range(step):
                        stair_rows.append(((x+.5)*CELL, (row+.5)*CELL, (z+.5)*CELL, 0x685B4B, 5, WALK))
    lx0, lx1, lz0, lz1 = stairs["landing_xz"]
    for x in _indices(lx0, lx1):
        for z in _indices(lz0, lz1):
            color = 0x9B865E if x in (round(lx0/CELL), round(lx1/CELL)-1) else 0xB3A181
            stair_rows.append(((x+.5)*CELL, (steps-.5)*CELL, (z+.5)*CELL, color, 5, WALK))
            if x in (round(lx0/CELL), round(lx1/CELL)-1) and z in (round(lz0/CELL), round(lz1/CELL)-1):
                for row in range(steps-1):
                    stair_rows.append(((x+.5)*CELL, (row+.5)*CELL, (z+.5)*CELL, 0x685B4B, 5, WALK))

    # Accent tiles/signs do not participate in collision or serve as steps.
    accents = []
    for x0, x1, z0, z1 in profile["floor_inlay"]:
        for x in _indices(x0, x1):
            for z in _indices(z0, z1):
                accents.append(((x+.5)*CELL, -0.025, (z+.5)*CELL, 0xA68550, 5, DECOR))
    for y in (3.8, 4.2):
        for x in _indices(-22.0, -18.8):
            accents.append(((x+.5)*CELL, y, -31.4, 0x9BD4D0, 10, DECOR))
    for z in _indices(-45.6, -42.4):
        accents.append((-.6, 3.8, (z+.5)*CELL, 0x9BD4D0, 10, DECOR))

    parts = [InteriorPart("stairs-landing", tuple(stair_rows)), InteriorPart("accents", tuple(accents))]
    # Each piece owns canonical collision/render/destruction cells in the ward pool.
    # The seed changes the wood finish, not traversal lanes or state after reload.
    rng = np.random.default_rng(profile["seed"])
    for item in profile["furniture"]:
        rows = []
        w = int(item["width_cells"])
        shape = item["kind"]
        for x in range(w):
            for z in range(2):
                for y in range(3):
                    if shape == "bench" and not (y == 1 or (y == 2 and z == 1) or (y == 0 and x in (0,w-1))):
                        continue
                    if shape == "shelf" and not (y in (0,2) or x in (0,w-1)):
                        continue
                    tone = int(rng.integers(0, 13))
                    color = ((113+tone)<<16) | ((76+tone)<<8) | (51+tone)
                    rows.append((item["x"] + (x-(w-1)/2)*CELL, (y+.5)*CELL,
                                 item["z"] + (z-.5)*CELL, color, 21, FURNITURE))
        parts.append(InteriorPart(item["id"], tuple(rows)))
    return tuple(parts)
