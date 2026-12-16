"""Shared breakable connections for authored parts and unlabelled voxel actors."""
from __future__ import annotations

import math
import numpy as np

WAIST = "waist"
LEFT = "arm_left"
RIGHT = "arm_right"
ZONES = (LEFT, RIGHT, WAIST)
CUTS = {"spatial_slash", "dismantle", "cleave", "malevolent_shrine", "world_cutting_slash"}


def zone_for_part(part):
    name = part.lower().replace("-", "_")
    if any(k in name for k in ("arm", "shoulder", "hand", "fore_", "wing", "front_")) and "armor" not in name:
        if "left" in name or name.endswith("_l"):
            return LEFT
        if "right" in name or name.endswith("_r"):
            return RIGHT
    if any(k in name for k in ("waist", "hip", "torso", "chest", "body", "core", "obi", "haori")):
        return WAIST
    return None


def broken(actor):
    result = set(getattr(actor, "body_breaks", ()))
    for part in getattr(actor, "severed_parts", ()):
        zone = zone_for_part(part)
        if zone in (LEFT, RIGHT):
            result.add(zone)
    return result


def restore_arm(actor, zone, raster=None) -> bool:
    """Reattach one live arm and forget only its cut history. Never restore HP."""
    if (zone not in (LEFT, RIGHT) or not actor.alive or actor.severed
            or zone not in broken(actor) or WAIST in actor.body_breaks):
        return False
    fragment = actor.detached_glyphs.pop(zone, None)
    actor.body_breaks.pop(zone, None)
    actor.link_damage.pop(zone, None)
    tagged = {name for name in actor.severed_parts if zone_for_part(name) == zone}
    actor.severed_parts.difference_update(tagged)
    for table in (actor.part_damage, actor.severed_drop):
        for name in tuple(table):
            if zone_for_part(name) == zone:
                table.pop(name)
    # Authored limbs and monolithic meshes take different detachment paths.
    # Only the restored limb may lose its local deformation.
    groups = [ids for name, ids in actor.part_glyphs.items() if zone_for_part(name) == zone]
    if fragment is not None:
        groups.append(fragment[0])
    for ids in groups:
        if actor.cut_offsets:
            for index in ids:
                actor.cut_offsets.pop(int(index), None)
        if raster is not None and len(ids):
            indices = np.asarray(ids, dtype=np.intp)
            raster.offsets[indices[(indices >= 0) & (indices < len(raster.offsets))]] = 0
    return True


def record_hit(game, actor, skill, damage, *, parts=(), point=None, attacker=None):
    """Called only after mitigation. Never apply HP damage a second time."""
    if skill not in CUTS or not math.isfinite(damage) or damage <= 0 or not hasattr(actor, "body_breaks"):
        return
    # The bridge restores protected HP at the end of its tick. Permanent
    # breaks must not survive a hit that is about to be rolled back.
    if getattr(game, "_invincible_until", {}).get(actor.identifier, 0.) > game.elapsed:
        return
    gone = broken(actor)
    if skill == "world_cutting_slash":
        zones = [WAIST]
    elif skill == "malevolent_shrine":
        zones = [next((z for z in ZONES if z not in gone), None)]
    elif parts:
        zones = [zone_for_part(p) for p in parts]
        if not any(zones) and not any(p.endswith(("-arm", "_arm")) for p in parts):
            return
    else:
        zones = []
    if not any(zones):
        # Unlabelled bodies use the impact's lateral offset in the facing frame.
        zone = WAIST
        if point is not None and attacker is not None:
            x, z = actor.anchor
            dx, dz = attacker.anchor[0]-x, attacker.anchor[1]-z
            lateral = ((point[0]-x)*dz - (point[2]-z)*dx) / max(.001, math.hypot(dx, dz))
            if abs(lateral) > .16 * actor.size:
                zone = LEFT if lateral > 0 else RIGHT
        zones = [zone]
    for zone in dict.fromkeys(zones):
        if not zone or zone in gone:
            continue
        # A waist break detaches the entire torso permanently. HP settlement,
        # not accumulated slash pressure or the skill name, decides defeat.
        # A survivor still receives the ordinary hit, recoil and recovery.
        if zone == WAIST:
            if actor.alive:
                continue
        else:
            pressure = actor.link_damage.get(zone, 0.) + damage
            actor.link_damage[zone] = pressure
            if pressure < min(68., max(24., actor.max_hp * .055)) and actor.alive:
                continue
        actor.body_breaks[zone] = {"at": float(game.elapsed), "skill": skill}
        actor.severed_parts.add(zone)
        if zone == WAIST:
            actor.severed = True
        _capture(game, actor, zone)


def _capture(game, actor, zone):
    raster = getattr(game, "rasterizer", None)
    if raster is None or not actor.glyph_indexes:
        return
    ids = np.asarray(actor.glyph_indexes, dtype=np.intp)
    ids = ids[(ids >= 0) & (ids < len(raster.positions))]
    if not len(ids):
        return
    pts = raster.positions[ids]
    if zone == WAIST:
        if actor.upper_glyphs and actor.lower_glyphs:
            mask = np.isin(ids, actor.upper_glyphs)
        else:
            mask = pts[:, 1] >= pts[:, 1].min() + .48 * np.ptp(pts[:, 1])
    else:
        authored = [i for name, group in actor.part_glyphs.items() if zone_for_part(name) == zone for i in group]
        if authored:
            mask = np.isin(ids, authored)
        else:
            # Monolithic meshes have no named limb groups.
            side = 1 if zone == LEFT else -1
            dx = (pts[:, 0] - (pts[:, 0].max()+pts[:, 0].min())*.5) * side
            h = (pts[:, 1]-pts[:, 1].min()) / max(.001, np.ptp(pts[:, 1]))
            mask = (dx > .23 * np.ptp(pts[:, 0])) & (h > .35) & (h < .86)
    for previous, _ in actor.detached_glyphs.values():
        mask &= ~np.isin(ids, previous)
    group = ids[mask]
    if len(group):
        actor.detached_glyphs[zone] = (group, raster.positions[group] + raster.offsets[group])


def pose_fragments(actor, raster, elapsed):
    for zone, (ids, start) in actor.detached_glyphs.items():
        age = min(2., max(0., elapsed - actor.body_breaks[zone]["at"]))
        direction = -1 if zone == RIGHT else 1
        drop = max(0., float(start[:, 1].min()) - actor.base_y)
        offset = (direction * min(age * 3., 1.6) * actor.size, -min(drop, 9.81 * age**2), 0.)
        raster.offsets[ids] = start + offset - raster.positions[ids]
