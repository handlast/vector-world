"""Compile the surveyed scramble into live VEC1 cells; no procedural outskirts.

World +X east, -Z north. Cell widths round-trip exactly through VEC1's scale
byte. The web facade is a pristine visual LOD, never a hit or support proxy.
"""
from hashlib import sha256
import json
import math
from pathlib import Path

import numpy as np

import structural_support_rules

SCENE = "shibuya_scramble"
SURVEY = Path(__file__).resolve().parents[1] / "web" / "previews" / "shibuya-scramble"
VERSION = "shibuya2025-layout-v1"
CELL = 1.2
TILE = 2.0
FLOOR_Y = -0.28  # existing flattened VEC1 ground top at 0
LANDMARKS = {
    "shibuya2025:-16.89:-43.19": dict(wall=2, glass=9, upperPitch=4.1, color=0x726e71),
    "shibuya2025:34.20:-37.54": dict(wall=27, glass=8, upperPitch=3.8, color=0x84969f),
    "shibuya2025:59.46:48.04": dict(wall=2, glass=12, upperPitch=4.8, color=0xa0a59d),
}


def _canonical(ring, ccw):
    # Same round-to-positive-infinity tie rule as Math.round in part_fingerprint_browser.js.
    points = []
    for point in ring:
        pair = tuple(math.floor(a * 100 + .5) for a in point)
        if not points or points[-1] != pair:
            points.append(pair)
    if len(points) > 1 and points[0] == points[-1]:
        points.pop()
    area = sum(x * v - z * u for (x, z), (u, v) in zip(points, points[1:] + points[:1]))
    if bool(area > 0) != ccw:
        points.reverse()
    i = points.index(min(points))
    return ";".join(f"{x},{z}" for x, z in points[i:] + points[:i])


def part_id(building):
    outer, *holes = building["rings"]
    inner = "|".join(sorted(_canonical(hole, False) for hole in holes))
    height = math.floor(building["height"] * 10 + .5)
    key = f"{VERSION}|h={height}|outer={_canonical(outer, True)}|holes={inner}"
    return f"{VERSION}:{sha256(key.encode('ascii')).hexdigest()[:12]}"


def _contains(rings, x, z):
    inside = np.zeros_like(x, dtype=bool)
    for ring in rings:
        x0, z0 = ring[-1]
        for x1, z1 in ring:
            if z0 != z1:
                inside ^= ((z0 > z) != (z1 > z)) & (x < (x1-x0)*(z-z0)/(z1-z0)+x0)
            x0, z0 = x1, z1
    return inside


def compile_ground(builder, blueprint):
    """Ground prefix in row-major X,Z order, then stable sorted part owners."""
    layout = json.loads((SURVEY / "scramble_source_layout.json").read_text(encoding="utf-8"))
    allocations = json.loads((SURVEY / "facades/exported_frontage_allocations.json").read_text(encoding="utf-8"))
    if allocations["data_version"] != VERSION:
        raise ValueError("Survey version changed; re-export the frontage allocation")
    x0, z0, x1, z1 = layout["bounds"]
    # The station slice is rectangular, not a combat ring. Retain half a
    # floor tile of safety at the surveyed crop; all interior streets use
    # their existing live vector collision and support.
    inset = TILE / 2
    blueprint.survey_playable_bounds = (x0 + inset, z0 + inset, x1 - inset, z1 - inset)
    xs, zs = np.meshgrid(np.arange(x0, x1, TILE)+TILE/2, np.arange(z0, z1, TILE)+TILE/2)
    road = np.zeros_like(xs, dtype=bool)
    for rings in layout["roads"]:
        road |= _contains(rings, xs, zs)
    for x, z, paved in zip(xs.flat, zs.flat, road.flat):
        builder.add((x, FLOOR_Y, z), (0, 1, 0), ".", "#3c444b" if paved else "#99958a", "road" if paved else "path")
    # This blueprint owns no other props. Populate once per compile, never append on reset.
    props = []
    for building in sorted(layout["buildings"], key=part_id):
        key, source = part_id(building), building["source_key"]
        if props and key == props[-1]["part_id"]:
            raise ValueError("Duplicate survey part identity")
        rec = allocations["allocations"].get(key, {})
        profile = rec.get("params") if rec.get("source_group_id") == source else LANDMARKS.get(source)
        props.append({**building, "kind": "survey_shell", "part_id": key,
                      "vector_only": True, "finish": profile or {}})
    blueprint.props[:] = props
    return (0, len(builder.glyphs), TILE)


def add_shell(builder, colliders, prop, box):
    """One common city lattice; walls from a 4-neighbour boundary + full roof."""
    profile = structural_support_rules.get_building_profile(SCENE, prop["part_id"])
    if profile is not None:
        structural_support_rules.compile_structured_shell(
            builder, colliders, prop, box, profile, cell=CELL, contains_fn=_contains
        )
        return
    xs, zs = np.asarray(prop["rings"][0]).T
    def axis(v):
        return (np.arange(math.floor(min(v)/CELL), math.ceil(max(v)/CELL))+.5)*CELL
    x, z = np.meshgrid(axis(xs), axis(zs))
    filled = _contains(prop["rings"], x, z)
    if not filled.any():
        raise ValueError("Part narrower than battle lattice: " + prop["part_id"])
    pad = np.pad(filled, 1)
    edge = filled & ~(pad[1:-1, :-2] & pad[1:-1, 2:] & pad[:-2, 1:-1] & pad[2:, 1:-1])
    wall = list(zip(x[edge].tolist(), z[edge].tolist()))
    h = prop["height"]
    n = max(2, math.ceil(h / CELL))
    finish = prop["finish"]
    pitch = finish.get("upperPitch", finish.get("upperFloorHeight", 3.8))
    for j in range(n-1):
        # Exact roof top and foundation contact with at most one row's overlap
        # distributed over all levels. First centres stay above the flatten band.
        y = CELL/2 + j*(h-CELL)/(n-1)
        podium = y < finish.get("podiumHeight", finish.get("shopHeight", 0))
        tint = finish.get("podiumColor" if podium else "color", 0x8897a3)
        for px, pz in wall:
            window = (bool(finish) and y > 1 and .23 < (y/pitch)%1 < .9
                      and (math.floor(px/CELL) + math.floor(pz/CELL)) % 4 != 0)
            builder.add((px, y, pz), (0, 0, 1), "#", "#466076" if window else f"#{tint:06x}",
                        ("podium-" if podium else "") + ("glass" if window else "concrete"))
    for px, pz in zip(x[filled], z[filled]):
        builder.add((px, h-CELL/2, pz), (0, 1, 0), "#", "#919da3", "concrete-cap")
    # The existing web VectorBuildings reads roof CENTRES from collider.height.
    # Its broad-phase bounds do not override the exact live box occupancy test.
    xx, zz = x[filled], z[filled]
    colliders.append(box(float((xx.max()+xx.min())/2), float((zz.max()+zz.min())/2),
                         float((np.ptp(xx)+CELL)/2), float((np.ptp(zz)+CELL)/2), "midrise", height=h-CELL/2))


def materials(world, props):
    glyphs = world.entity.glyphs
    values = np.zeros(len(glyphs), dtype=np.uint16)
    first = world.prop_geometry[0].start
    values[:first] = [32 if g.part == "road" else 35 for g in glyphs[:first]]
    for geo in world.prop_geometry:
        profile = props[geo.prop_index]["finish"]
        slots = {"concrete": profile.get("wall", 2), "glass": profile.get("glass", 9),
                 "podium-concrete": profile.get("podiumWall", 24), "podium-glass": profile.get("podiumGlass", 9),
                 "concrete-cap": profile.get("roof", 5),
                 "struct-bearing": profile.get("podiumWall", 24),
                 "struct-slab": profile.get("roof", 5),
                 "struct-wall": profile.get("wall", 2),
                 "struct-glass": profile.get("glass", 9),
                 "struct-decor": profile.get("podiumWall", 24)}
        values[geo.start:geo.stop] = [slots[g.part] for g in glyphs[geo.start:geo.stop]]
    return values


def ownership(world, blueprint):
    props = blueprint.props
    return {"playable_radius": blueprint.playable_radius,
            "playable_bounds": blueprint.survey_playable_bounds,
            "floor_count": world.prop_geometry[0].start, "tile": TILE, "floor_y": FLOOR_Y,
            "parts": [{"part_id": props[g.prop_index]["part_id"], "source_key": props[g.prop_index]["source_key"],
                       "start": g.start, "stop": g.stop} for g in world.prop_geometry]}
