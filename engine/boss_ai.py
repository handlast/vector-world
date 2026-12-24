"""Universal Faction, Aggro & Boss-vs-Boss / Monster Combat AI Engine.

Completely scene-agnostic and actor-agnostic: works identically on built-in Bosses,
JSON BossBlueprints, external .obj/.glb 3D Bosses, and regular monsters across any map.
Includes:
1. Faction hostility & dynamic damage-driven aggro table (Boss vs Boss, 3-way chaos, allies)
2. Archetype behavior state machine (brawler | caster | domain_master | skirmisher)
3. Smart adaptation counter-play (switches damage/skill type when target adapts/is immune)
4. Real skill_runtime VFX + scene_destruction demolition on AI casts
5. Knockback-into-building wall-slam physics (smashing an opponent into a building
   triggers bonus impact damage + rigid-block structural collapse!)
"""

from __future__ import annotations

import math
import actor_body_contact
import duel_roof_routes
from ai_street_pursuit import Pursuit
import body_links
from dataclasses import dataclass

import numpy as np

import combat_feel
import actor_cues
import domain_engine
import domain_shell_contact as shell
import mahoraga_adaptation as adaptation
import tactical_combat
import sound_fx
import scene_destruction
import skill_scene_interactions as scene_skills
import skill_runtime
import universal_combat_rules
import vertical_traversal


CUSTOM_SKILL_PICKERS: dict = {}
CONTEXT_SKILL_PICKERS: dict = {}
CONFIRMED_HIT_OBSERVERS: dict = {}
CUSTOM_CAST_HOOKS: dict = {}

VALID_FACTIONS = ("hostile", "team_a", "team_b", "team_c", "rogue", "ally")


@dataclass(frozen=True)
class AIProfile:
    archetype: str
    preferred_range: float
    move_speed: float
    attack_cooldown: float
    telegraph_time: float
    skills: tuple[str, ...]
    knockback_power: float = 16.0
    vision_range: float = 55.0
    snipe_skill: str = ""
    snipe_range: float = 0.0
    ranged_skills: tuple[str, ...] = ()
    has_gap_closer: bool = False
    dash_cooldown: float = 2.6
    # A spacing preference, not immunity or permission to move through cover.
    burnout_spacing: float = 0.0
    seek_touch: bool = False


ARCHETYPE_PROFILES = {
    "brawler": AIProfile(
        archetype="brawler",
        preferred_range=5.5,
        move_speed=8.8,
        attack_cooldown=1.65,
        telegraph_time=0.40,
        skills=("arcane_impact", "spatial_slash", "reversal_red"),
        knockback_power=22.0,
        vision_range=48.0,
        ranged_skills=(),
        has_gap_closer=True,
        dash_cooldown=2.4,
    ),
    "domain_master": AIProfile(
        archetype="domain_master",
        preferred_range=15.0,
        move_speed=8.2,
        attack_cooldown=1.45,
        telegraph_time=0.38,
        skills=("dismantle", "cleave", "fuga_flame", "malevolent_shrine"),
        knockback_power=18.0,
        vision_range=68.0,
        snipe_skill="dismantle",
        snipe_range=52.0,
        ranged_skills=("dismantle", "fuga_flame"),
        has_gap_closer=True,
        dash_cooldown=3.2,
    ),
    "caster": AIProfile(
        archetype="caster",
        preferred_range=22.0,
        move_speed=7.8,
        attack_cooldown=1.75,
        telegraph_time=0.45,
        skills=("lapse_blue", "hollow_purple", "black_hole", "starfall_meteor"),
        knockback_power=19.0,
        vision_range=72.0,
        snipe_skill="starfall_meteor",
        snipe_range=64.0,
        ranged_skills=("lapse_blue", "hollow_purple", "black_hole", "starfall_meteor"),
        has_gap_closer=False,
    ),
    "skirmisher": AIProfile(
        archetype="skirmisher",
        preferred_range=4.5,
        move_speed=9.5,
        attack_cooldown=1.35,
        telegraph_time=0.30,
        skills=("arcane_impact", "spatial_slash"),
        knockback_power=10.0,
        vision_range=38.0,
        ranged_skills=(),
        has_gap_closer=True,
        dash_cooldown=2.0,
    ),
}

PRESET_DEFAULT_ARCHETYPE = {
    "mahoraga": "brawler",
    "colossus": "brawler",
    "warden": "brawler",
    "dual_scale_pivot": "brawler",
    "sukuna_vessel": "domain_master",
    "abyss_seraph": "domain_master",
    "merlin_archmage": "caster",
    "mirror_phantom": "caster",
    "thrall": "skirmisher",
}

SKILL_DAMAGE_PROFILE = {
    "arcane_impact":     (42.0, "impact", "blast", 5.2, 1.15),
    "spatial_slash":     (48.0, "slash",  "shred", 5.5, 1.15),
    "reversal_red":      (58.0, "force",  "blast", 6.8, 1.35),
    "dismantle":         (36.0, "slash",  "shred", 6.2, 1.10),
    "cleave":            (54.0, "slash",  "shred", 5.8, 1.30),
    "fuga_flame":        (82.0, "fire",   "blast", 8.2, 1.55),
    "malevolent_shrine": (66.0, "slash",  "shred", 12.0, 1.40),
    "lapse_blue":        (40.0, "gravity","uproot", 7.2, 1.20),
    "hollow_purple":     (88.0, "void",   "erase", 7.5, 1.50),
    "black_hole":        (62.0, "gravity","uproot", 8.5, 1.35),
    "starfall_meteor":   (76.0, "fire",   "blast", 8.8, 1.45),
}


def are_factions_hostile(faction_a: str, faction_b: str) -> bool:
    """Universal faction hostility matrix."""
    fa = str(faction_a or "hostile").lower()
    fb = str(faction_b or "hostile").lower()
    if fa == "rogue" or fb == "rogue":
        return True
    if fa == fb:
        return False
    # Different explicit teams/factions are hostile to each other
    return True


def is_hostile_to_player(faction: str) -> bool:
    return str(faction or "hostile").lower() != "ally"


def resolve_profile(actor) -> AIProfile:
    arch = str(getattr(actor, "ai_archetype", "auto") or "auto").lower()
    if arch in ARCHETYPE_PROFILES:
        return ARCHETYPE_PROFILES[arch]
    preset = str(getattr(actor, "preset", "") or "").lower()
    mapped = PRESET_DEFAULT_ARCHETYPE.get(preset)
    if mapped:
        return ARCHETYPE_PROFILES[mapped]
    return ARCHETYPE_PROFILES["brawler" if getattr(actor, "max_hp", 100.0) >= 400.0 else "skirmisher"]


def register_aggro(defender, attacker_id: str, amount: float):
    """Record combat threat so damaged actors dynamically retaliate against their attacker."""
    if not hasattr(defender, "aggro_table") or defender.aggro_table is None:
        defender.aggro_table = {}
    defender.aggro_table[attacker_id] = defender.aggro_table.get(attacker_id, 0.0) + max(1.0, float(amount))


def _actor_pos(actor) -> tuple[float, float, float]:
    ax, az = actor.anchor
    by = float(getattr(actor, "base_y", 0.0)) + float(getattr(actor, "center_height", 2.0))
    return (float(ax), by, float(az))


def furnace_cast_point(actor) -> tuple[float, float, float]:
    """Match the humanoid chest band in legacy scene units for the flame arrow.

    Old sprite hit heights are higher than the Three.js bodies; retain those
    values for other techniques while this projectile uses an explicit band.
    """
    ax, az = actor.anchor
    y = float(getattr(actor, "base_y", 0.0)) + 3.4 * float(getattr(actor, "size", 1.0))
    return float(ax), y, float(az)


_VOXEL_DUELIST_STATURE = {"ryomen_sukuna": 1.87, "gojo_satoru": 1.90}


def slash_release_point(actor, *, metric_height=None):
    """Hand/chest plane at the actor's authoritative support height."""
    if metric_height is not None:
        import web_fps_aim
        _, top_y, _ = web_fps_aim.dims(actor, metric_height=metric_height)
        x, z = actor.anchor
        return (float(x), float(actor.base_y) + top_y * 0.61, float(z))
    height = _VOXEL_DUELIST_STATURE.get(getattr(actor, "preset", ""))
    if height is None:
        return _actor_pos(actor)
    x, z = actor.anchor
    y = float(actor.base_y) + height * (5.844 / 1.8) * float(actor.size) * 0.61
    return (float(x), y, float(z))


def _touch_radius(attacker, target, *, game=None):
    if getattr(game, "_metric_height", None) is not None:
        # Match ordinary close casts, not the old arena's 8.4-unit reach.
        return 3.5
    return 3.2 * (float(getattr(attacker, "size", 1.0)) + float(getattr(target, "size", 1.0))) + 2.0


def cleave_can_reach(game, attacker, target, *, legacy_manual=False) -> bool:
    """Contact-range approximation shared by the AI and web cast paths."""
    height = getattr(game, "_metric_height", None)
    if height is not None:
        start = slash_release_point(attacker, metric_height=height)
        end = slash_release_point(target, metric_height=height)
    else:
        start, end = _actor_pos(attacker), _actor_pos(target)
    # Spectator/manual commands without a sight retain their authored
    # selection range. They still have to clear cover on the actual map.
    reach = _touch_radius(attacker, target, game=None if legacy_manual else game)
    distance = math.dist(start, end)
    if distance > reach:
        return False
    collision = getattr(game, "collision", None)
    vectors = getattr(collision, "vector_buildings", None)
    if vectors is not None:
        steps = max(2, math.ceil(distance / 0.75))
        for i in range(1, steps):
            point = tuple(a + (b - a) * i / steps for a, b in zip(start, end))
            if vectors.blocked(point[0], point[1] - 0.2, point[2], radius=0.3, height=0.4):
                return False
    return True


def _space_while_recovering(game, actor, target, profile, dt: float) -> bool:
    """Use ordinary ground movement to regain a safe band when a ranged kit is offline.

    Prefer a direct retreat; if a wall or the arena rim closes that route,
    try a lateral exit. Score from actual positions, never spend a dodge,
    and allow ordinary close-range defense if every exit is sealed.
    """
    if profile.burnout_spacing <= 0 or float(getattr(actor, "domain_burnout", 0)) <= 0:
        return False
    ax, az = actor.anchor
    tx, tz = target.anchor
    dist = math.hypot(ax - tx, az - tz)
    if dist >= profile.burnout_spacing:
        return True  # already safe: hold rather than close the gap again
    if dist < 1e-5:
        return False
    dx, dz = (ax - tx) / dist, (az - tz) / dist
    stride = min(profile.move_speed * float(getattr(actor, "speed", 1.0)) * dt,
                 profile.burnout_spacing - dist)
    collision = getattr(game, "collision", None)
    center, limit = _movement_bounds(game)
    foot_y = float(getattr(actor, "base_y", 0.0))
    for cos, sin in ((1, 0), (.6, .8), (.6, -.8), (0, 1), (0, -1)):
        mx, mz = stride * (cos * dx - sin * dz), stride * (cos * dz + sin * dx)
        nx, nz = ax + mx, az + mz
        if math.hypot(nx - center[0], nz - center[1]) > limit:
            continue
        if collision is not None and (
            collision.blocked_3d(nx, foot_y, nz) if hasattr(collision, "blocked_3d")
            else collision.blocked(nx, nz)
        ):
            continue
        _move_actor(game, actor, mx, mz)
        if math.dist((ax, az), actor.anchor) > 1e-5:
            return True
    return False


def _nearest_intact_structure(game, x: float, z: float, max_dist: float = 28.0):
    """Return (center_dist, collider, edge_dist) for the closest intact skyscraper/midrise/pillar."""
    coll = getattr(game, "collision", None)
    if coll is None:
        return None
    breached = getattr(coll, "breached_colliders", set())
    boxes = getattr(coll, "boxes", None) or getattr(coll, "colliders", None) or ()
    best = None
    best_edge = max_dist
    for box in boxes:
        if id(box) in breached:
            continue
        if getattr(box, "label", "") not in ("skyscraper", "midrise", "pillar"):
            continue
        bx = float(getattr(box, "x", 0.0))
        bz = float(getattr(box, "z", 0.0))
        hw = float(getattr(box, "half_width", 5.0))
        hd = float(getattr(box, "half_depth", 5.0))
        edge_dx = max(0.0, abs(x - bx) - hw)
        edge_dz = max(0.0, abs(z - bz) - hd)
        edge_d = math.hypot(edge_dx, edge_dz)
        if edge_d < best_edge:
            best_edge = edge_d
            best = (math.hypot(x - bx, z - bz), box, edge_d)
    return best


def _movement_bounds(game):
    """Recovery and pursuit share the map leash, including distant streets."""
    scene = getattr(game, "scene_blueprint", None)
    bounds = getattr(scene, "survey_playable_bounds", None)
    if bounds is not None:
        # The shared sweep owns the real rectangular edges, not a second
        # circular cutoff. This enclosing limit never intersects the map.
        x0, z0, x1, z1 = bounds
        return (0., 0.), math.hypot(max(abs(x0), abs(x1)), max(abs(z0), abs(z1)))
    radius = getattr(scene, "playable_radius", None)
    # The generated outer city derives its playable radius at world load,
    # not in the authored centre blueprint. Use the same map as the player
    # instead of projecting AI/knockback onto the old shrine's 95-unit ring.
    if radius is None and (getattr(scene, "procedural_city", None) or {}).get("macro_extent"):
        radius = getattr(getattr(game, "collision", None), "playable_radius", None)
    if radius is not None:
        return (0., 0.), max(1., float(radius) - 4.)
    return getattr(getattr(game, "world", None), "shrine", (0., -4.)), 95.


def _move_actor(game, actor, dx: float, dz: float, *, allow_wall_pass: bool = False) -> bool:
    """Translate an actor's anchor and rasterizer glyphs with swept sliding collision & soft leash.
    Returns True if the intended path hit an intact structure (so AI can parkour/vault)."""
    dist = math.hypot(dx, dz)
    if dist < 1e-5:
        return False
    sweep = vertical_traversal.sweep_for(game, actor) if not allow_wall_pass else None
    if sweep is None and not allow_wall_pass and dist > 1.5:
        steps = int(math.ceil(dist / 1.5))
        sx, sz = float(dx) / steps, float(dz) / steps
        hit_any = False
        for _ in range(steps):
            if _move_actor(game, actor, sx, sz, allow_wall_pass=False):
                hit_any = True
                break
        return hit_any
    ax, az = float(actor.anchor[0]), float(actor.anchor[1])
    nx, nz = ax + float(dx), az + float(dz)
    (acx, acz), max_r = _movement_bounds(game)
    rx, rz = nx - acx, nz - acz
    rdist = math.hypot(rx, rz)
    if rdist > max_r:
        scale = max_r / rdist
        nx, nz = acx + rx * scale, acz + rz * scale

    hit_wall = False
    coll = getattr(game, "collision", None)
    bounds = getattr(getattr(game, "scene_blueprint", None), "survey_playable_bounds", None)
    if allow_wall_pass and bounds is not None:
        # Scripted spawns can bypass walls, not leave the surveyed ground.
        x0, z0, x1, z1 = bounds
        nx, nz = max(x0, min(x1, nx)), max(z0, min(z1, nz))
    cur_y = float(getattr(actor, "base_y", 0.0))
    _blk = (lambda x_, z_: coll.blocked_3d(x_, cur_y, z_)) if (coll is not None and hasattr(coll, "blocked_3d")) else (lambda x_, z_: coll.blocked(x_, z_))
    if sweep is not None:
        # The AI / knockback body must obey the same swept, live geometry
        # as the controlled body, including protrusions and thin rubble.
        (nx, nz), hit_wall = sweep.resolve((ax, az), (nx, nz), slide=True, report_shell=False)
    elif not allow_wall_pass and coll is not None and _blk(nx, nz):
        hit_wall = True
        if not _blk(nx, az):
            nz = az
        elif not _blk(ax, nz):
            nx = ax
        elif _blk(ax, az):
            # Emergency un-stuck push-out from nearest enclosing intact BoxCollider (below roof height)
            breached = getattr(coll, "breached_colliders", set())
            pushed = False
            for box in getattr(coll, "colliders", ()):
                if id(box) in breached or not hasattr(box, "half_width"):
                    continue
                bh = float(getattr(box, "height", 0.0))
                if bh >= 4.0 and cur_y >= bh - 1.6:
                    continue
                bx, bz = float(box.x), float(box.z)
                ox = (float(box.half_width) + 1.1) - abs(ax - bx)
                oz = (float(box.half_depth) + 1.1) - abs(az - bz)
                if ox > 0.0 and oz > 0.0:
                    if ox < oz:
                        nx = bx + (float(box.half_width) + 1.35) * (1.0 if ax >= bx else -1.0)
                        nz = az
                    else:
                        nx = ax
                        nz = bz + (float(box.half_depth) + 1.35) * (1.0 if az >= bz else -1.0)
                    pushed = True
                    break
            if not pushed:
                return True
        else:
            return True

    # Never treat contact with a stationary player as a building hit or
    # transfer the AI's approach velocity to that player.
    if not allow_wall_pass and not getattr(actor, "_player_controlled", False):
        contact, hit = actor_body_contact.first_contact(
            game, actor, (ax, az), (nx, nz), players_only=True)
        if hit:
            nx, nz = contact
            if sweep is not None and hit_wall:
                (nx, nz), _ = sweep.resolve((ax, az), contact, allow_push=False)

    # Non-vector fallback and scripted motion still respect closed fields.
    # Moving a hidden reserve to its first spawn is not actor travel.
    if sweep is None and getattr(actor, "roster_visible", True):
        (nx, nz), _ = shell.horizontal(game, (ax, az), (nx, nz), cur_y, slide=not allow_wall_pass)
    adx, adz = nx - ax, nz - az
    if abs(adx) < 1e-5 and abs(adz) < 1e-5:
        return hit_wall
    actor.anchor = (nx, nz)
    if game.rasterizer is not None and actor.glyph_indexes:
        idx = np.asarray(actor.glyph_indexes, dtype=np.intp)
        idx = idx[idx < len(game.rasterizer.offsets)]
        if len(idx):
            game.rasterizer.offsets[idx, 0] += float(adx)
            game.rasterizer.offsets[idx, 2] += float(adz)
    return hit_wall


def resolve_actor_motion(game, actor, target_x: float, target_z: float, *, allow_wall_pass: bool = False) -> bool:
    """Move actor toward (target_x, target_z) respecting intact building colliders."""
    ax, az = float(actor.anchor[0]), float(actor.anchor[1])
    if allow_wall_pass:
        coll = getattr(game, "collision", None)
        sweep = vertical_traversal.sweep_for(game, actor)
        if sweep is not None:
            # Director-driven throws are impacts, not teleports. A facade
            # can survive the blast or still contain its active fragments.
            (ix, iz), blocked = sweep.resolve((ax, az), (target_x, target_z), report_shell=False)
            if blocked:
                scene_destruction.destroy(game, "blast", (ix, sweep.feet + 3.2, iz), 8.5, strength=2.1)
            allow_wall_pass = False
        else:
            (target_x, target_z), _ = shell.horizontal(game, (ax, az), (target_x, target_z), actor.base_y)
        if sweep is None and coll is not None and coll.blocked(target_x, target_z):
            impact_pos = (float(target_x), float(getattr(actor, "base_y", 0.0)) + 3.2, float(target_z))
            scene_destruction.destroy(game, "blast", impact_pos, 8.5, strength=2.1)
            coll.breach_colliders_near(target_x, target_z, 8.0)
    return _move_actor(game, actor, float(target_x) - ax, float(target_z) - az, allow_wall_pass=allow_wall_pass)


def _select_target(game, actor, all_actors: list):
    """Universal target selection:
    1. Respects actor's vision_range (unless already provoked in aggro_table -> enables ambush sniping!).
    2. In multi-enemy battles, prioritizes eliminating fragile / healer / low-HP targets first!
    """
    my_faction = getattr(actor, "faction", "hostile")
    profile = resolve_profile(actor)
    vision = float(profile.vision_range)
    ax, az = actor.anchor
    aggro = getattr(actor, "aggro_table", {}) or {}
    best_target = None
    best_score = -1e9
    for other in all_actors:
        if other is actor or not other.alive or not getattr(other, "roster_visible", True):
            continue
        if not are_factions_hostile(my_faction, getattr(other, "faction", "hostile")):
            continue
        ox, oz = other.anchor
        dist = max(1.0, math.hypot(ox - ax, oz - az))
        threat = float(aggro.get(other.identifier, 0.0))
        # Vision gate: cannot see enemies outside vision_range unless they already attacked us!
        if dist > vision and threat <= 0.0:
            continue
        # Focus-fire bonus: eliminate fragile / healer / low-HP targets first (e.g. Agito before Sukuna!)
        hp_ratio = other.hp / max(1.0, other.max_hp)
        fragile_bonus = 180.0 if other.max_hp <= 900.0 else 0.0
        healer_bonus = 240.0 if ("agito" in str(other.preset).lower() or "heal" in str(other.preset).lower()) else 0.0
        execute_bonus = 160.0 * (1.0 - hp_ratio)
        score = (threat * 2.2 + fragile_bonus + healer_bonus + execute_bonus + 110.0) / max(4.0, dist)
        if score > best_score:
            best_score = score
            best_target = other
    return best_target


def _pick_skill(actor, target, profile: AIProfile, *, game=None) -> str:
    """Honor contextual policies, including an intentional hold, before generic ranking."""
    contextual = CONTEXT_SKILL_PICKERS.get(getattr(actor, "preset", ""))
    if contextual is not None:
        chosen = contextual(actor, target, profile, game=game)
        if chosen is not None:
            return chosen
    picker = CUSTOM_SKILL_PICKERS.get(getattr(actor, "preset", ""))
    if picker is not None:
        chosen = picker(actor, target, profile)
        if chosen:
            return chosen
    immune = getattr(target, "adaptation_immune", set()) or set()
    candidates = []
    for sk in profile.skills:
        dmg, dtype, *_ = SKILL_DAMAGE_PROFILE.get(sk, (40.0, "impact", "blast", 5.0, 1.0))
        # Avoid spamming damage types the opponent has already adapted to!
        family = adaptation.phenomenon_for(sk, dtype) if getattr(target, "preset", "") == "mahoraga" else dtype
        penalty = 0.08 if family in immune else 1.0
        # Prefer domain/ultimate when below 70% HP
        hp_ratio = actor.hp / max(1.0, actor.max_hp)
        ult_bonus = 1.65 if (sk in ("malevolent_shrine", "hollow_purple", "fuga_flame", "starfall_meteor") and hp_ratio < 0.72) else 1.0
        candidates.append((dmg * penalty * ult_bonus, sk))
    # Rotate deterministically among top skills to keep fights varied & dramatic
    candidates.sort(key=lambda item: item[0], reverse=True)
    cast_n = int(getattr(actor, "ai_cast_count", 0))
    top_pool = [sk for _, sk in candidates[: min(2, len(candidates))]]
    return top_pool[cast_n % len(top_pool)]


def cleave_health_scale(attacker, target) -> float:
    """One standard unit of Cleave power at most, sampled at impact."""
    reference_hp = max(1.0, float(attacker.max_hp))
    return min(1.0, max(0.0, float(target.hp) / reference_hp))


CLEAVE_RELEASE_DURATION = 0.18


def mark_cleave_release(game, actor, cast_id: str):
    actor_cues.release(game, actor, "cleave", recovery=.31)
    actor._cleave_release = (cast_id, float(game.elapsed) + CLEAVE_RELEASE_DURATION)


def cleave_release_state(release, now: float):
    if not release or release[1] <= now:
        return None
    cast_id, expires = release
    return {"id": cast_id, "skill": "cleave", "remaining": expires - now,
            "duration": CLEAVE_RELEASE_DURATION}


def _apply_damage_to_actor(game, attacker, target, skill_name: str, profile: AIProfile, *, adaptation_exposure=None, impact=None, cast_plan=None, power_scale=1.0, loadout_cast_id="", contact_variant=None, slash_charge=None, body_attachment=False) -> float:
    """Apply damage, adaptation wheel progression, knockback impulse, and VFX/destruction."""
    if skill_name == "black_flash":
        # A damage tag emitted by a confirmed melee exchange, not a cast.
        return 0.0
    metric_height = getattr(game, "_metric_height", None)
    if skill_name == "cleave" and body_attachment is False:
        import cleave_body_marks
        start = slash_release_point(attacker, metric_height=metric_height)
        aim = cleave_body_marks.chest_target(target, metric_height=metric_height)
        distance = math.dist(start, aim)
        reach = _touch_radius(attacker, target, game=game)
        limit = min(1., reach / max(.001, distance))
        end = tuple(a + (b - a) * limit for a, b in zip(start, aim))
        body_attachment = cleave_body_marks.ordinary_attachment(
            game, attacker, target, start, end, .12, are_factions_hostile,
        )
    elif (skill_name == "dismantle" and body_attachment is False and impact is None
          and getattr(game, "roster", None) is not None):
        import cleave_body_marks
        start = slash_release_point(attacker, metric_height=metric_height)
        aim = slash_release_point(target, metric_height=metric_height)
        distance = math.dist(start, aim)
        limit = min(1., 16. / max(.001, distance))
        end = tuple(a + (b - a) * limit for a, b in zip(start, aim))
        body_attachment = cleave_body_marks.dismantle_attachment(
            game, attacker, target, start, end, .65, are_factions_hostile,
        )
    base_dmg, dtype, dest_mode, dest_r, dest_str = SKILL_DAMAGE_PROFILE.get(
        skill_name, (40.0, "impact", "blast", 5.5, 1.1)
    )
    # Healing is an action by the caster, not a damaging hit on its enemy.
    # Duelists share a cast hook; invoking both ends would heal twice.
    scene_rule = scene_skills.rule(skill_name)
    if scene_rule and scene_rule.contact == "healing_los":
        hook = CUSTOM_CAST_HOOKS.get(getattr(attacker, "preset", ""))
        if hook:
            _, note = hook(game,attacker,target,skill_name,0.)
            if note and hasattr(game,"_set_message"):
                game._set_message(note)
        return 0.
    base_dmg *= power_scale
    if skill_name == "cleave":
        # Applies only to the direct contact technique, not Shrine's domain ticks.
        # Bound its base force before normal resistance and counterplay.
        base_dmg *= cleave_health_scale(attacker, target)
    payload_multipliers = {}
    # Apply 100-Rule Vector Engine 8x8 Attribute Matrix (R04/R05) + signature skill telemetry
    _vre = getattr(game, "vector_rule_engine", None)
    if _vre is not None and hasattr(_vre, "resolve_hit_multiplier"):
        _atk_attr_map = {
            "spatial": "spatial", "void": "spatial", "gravity": "gravity",
            "slash": "cutting", "cleave": "cutting", "fire": "thermal",
            "flame": "thermal", "shadow": "shadow", "impact": "physical",
            "black_flash": "cursed", "cursed": "cursed",
        }
        _def_attr_map = {
            "gojo_satoru": "spatial",
            "ryomen_sukuna": "cutting",
            "mahoraga": "cursed",
            "agito": "shadow",
        }
        _a_attr = _atk_attr_map.get(str(dtype).lower(), "physical")
        _d_attr = _def_attr_map.get(getattr(target, "preset", ""), "physical")
        _mult = _vre.resolve_hit_multiplier(
            _a_attr, _d_attr,
            attacker_name=getattr(attacker, "preset", "")[:8],
            defender_name=getattr(target, "preset", "")[:8],
            elapsed=float(getattr(game, "elapsed", 0.0)),
        )
        if cast_plan:
            for component in cast_plan.payloads:
                payload_multipliers[component.phenomenon] = _vre.resolve_hit_multiplier(
                    component.attribute, _d_attr, elapsed=float(getattr(game, "elapsed", 0.0)),
                ) / max(1e-6, _mult)
        base_dmg = base_dmg * _mult
        if "purple" in skill_name:
            _vre.record_rule("R72", "虚式茈·双矢量湮灭掘进", outcome="fusion", dom=2.5, elapsed=float(getattr(game, "elapsed", 0.0)))
        elif "blue" in skill_name:
            _vre.record_rule("R69", "术式顺转·苍 引力奇点牵引", outcome="gravity", dom=1.4, elapsed=float(getattr(game, "elapsed", 0.0)))
        elif "red" in skill_name:
            _vre.record_rule("R70", "术式反转·赫 斥力矢量爆裂", outcome="gravity", dom=1.5, elapsed=float(getattr(game, "elapsed", 0.0)))
        elif "black_flash" in skill_name:
            _vre.record_rule("R08", "黑闪·2.5次方矢量暴击", outcome="fusion", dom=2.5, elapsed=float(getattr(game, "elapsed", 0.0)))
    hook_msg = ""
    for preset_key in (getattr(attacker, "preset", ""), getattr(target, "preset", "")):
        hook = CUSTOM_CAST_HOOKS.get(preset_key)
        if hook is not None:
            base_dmg, msg_part = hook(game, attacker, target, skill_name, base_dmg)
            if msg_part:
                hook_msg = msg_part
    # Universal 5-Interface Cross-System Rule Evaluation (Priority, Defense Boundary, Cost-Exchange, Window, Mimicry)
    u_verdict = universal_combat_rules.evaluate_universal_combat_hit(
        game, attacker, target, skill_name, adaptation_exposure=adaptation_exposure,
    )
    base_dmg *= float(u_verdict.damage_mult)
    if u_verdict.cost_exchange_hp > 0.0 and getattr(attacker, "alive", True):
        attacker.hp = max(1.0, float(attacker.hp) - float(u_verdict.cost_exchange_hp))
    if u_verdict.note and not hook_msg:
        hook_msg = u_verdict.note
    family = adaptation.phenomenon_for(skill_name, dtype) if target.preset == "mahoraga" else ""
    resistance = adaptation.hit_multiplier(target, family) if family else 1.0
    portions = [(family, (cast_plan.carrier_share if cast_plan else 1.0) * resistance)]
    for component in cast_plan.payloads if cast_plan else ():
        payload_resistance = adaptation.hit_multiplier(target, component.phenomenon) if family else 1.0
        portions.append((component.phenomenon, component.share * payload_resistance *
                         payload_multipliers.get(component.phenomenon, 1.0)))
    effective_share = sum(weight for _, weight in portions)
    applied = base_dmg * effective_share

    # Universal Tactical Combat Arbitration:
    # 1) Overwhelming Power-Scale Check -> bypass counterplay & instant-kill!
    arb = tactical_combat.evaluate_power_scale(attacker, target, skill_name)
    overwhelming_kill = False
    hit_guarded = bool(float(u_verdict.damage_mult) <= 0.05)
    hit_guard_broken = False
    prev_stagger = float(getattr(target, "stagger_remaining", 0.0))
    if arb.overwhelming and applied > 0.0:
        applied = max(applied, float(target.hp) + 50.0)
        overwhelming_kill = True
        hook_msg = f"⚡ {arb.reason}"
        tactical_combat.record_tactical_event(
            game,
            f"OVERWHELMING KILL: {attacker.preset} [{skill_name}] obliterated {target.preset} ({arb.ratio:.2f}x scale)",
            kind="overwhelming_kill",
        )
    else:
        # 2) Active Tactical Counter Resolution (Evade / Parry / Guard-Counter -> opens Punish Window!)
        active_ctr = getattr(target, "_active_counter", None)
        if active_ctr is not None and float(getattr(target, "_tactical_active_timer", 0.0)) > 0.0 and applied > 0.0:
            hit_guarded = True
            applied *= float(active_ctr.damage_mult)
            if applied >= 30.0:
                hit_guard_broken = True
            attacker._tactical_recovery_open = max(
                float(getattr(attacker, "_tactical_recovery_open", 0.0)),
                float(active_ctr.punish_window),
            )
            attacker._tactical_tag = "破绽"
            target._tactical_punish_buff = 1.65
            target.ai_cooldown = min(float(getattr(target, "ai_cooldown", 0.0)), 0.18)
            if active_ctr.counter_damage > 0.0 and attacker.alive:
                attacker.hp = max(1.0, float(attacker.hp) - float(active_ctr.counter_damage))
            hook_msg = f"⚔ 拆招成功！{target.preset} [{active_ctr.label_zh}] 化解 [{skill_name}] 并打开破绽！"
            tactical_combat.record_tactical_event(
                game,
                f"COUNTER: {target.preset} [{active_ctr.action}] countered {attacker.preset} [{skill_name}] -> punish_window={active_ctr.punish_window:.2f}s",
                kind="counter",
            )
            target._active_counter = None
        # 3) Counter-Punish Bonus if attacker is cashing in a Punish Window!
        elif float(getattr(attacker, "_tactical_punish_buff", 0.0)) > 0.0 and applied > 0.0:
            applied *= 1.35
            attacker._tactical_punish_buff = 0.0
            if not hook_msg:
                hook_msg = f"💥 反打重击！{attacker.preset} 抓住破绽以 [{skill_name}] 强力反击！"
            tactical_combat.record_tactical_event(
                game,
                f"PUNISH: {attacker.preset} punished {target.preset} with [{skill_name}] (+35% counter dmg)",
                kind="punish",
            )

    if hasattr(target, "apply_damage"):
        actual = float(target.apply_damage(applied, poise_damage=applied * 0.45))
    else:
        actual = min(target.hp, applied)
        target.hp = max(0.0, target.hp - actual)
        if target.hp <= 1e-6:
            target.dead = True
    if overwhelming_kill and target.hp > 0.0:
        target.hp = 0.0
        target.dead = True

    if overwhelming_kill or (
        float(getattr(target, "stagger_remaining", 0.0)) > prev_stagger + 0.05 and actual > 0.0
    ):
        hit_guard_broken = True
    _spark_pt = (
        body_attachment[1] if body_attachment else (impact[0] if impact else None)
    )
    combat_feel.confirm_player_hit(
        attacker,
        target,
        actual,
        critical=skill_name == "black_flash",
        guarded=hit_guarded,
        guard_broken=hit_guard_broken,
        game=game,
        hit_pos=_spark_pt,
    )
    if actual > 0 and skill_name in body_links.CUTS:
        parts = (body_attachment[2]["body_part"],) if body_attachment and "body_part" in body_attachment[2] else ()
        point = body_attachment[1] if body_attachment else (impact[0] if impact else None)
        body_links.record_hit(game, target, skill_name, actual, parts=parts, point=point, attacker=attacker)

    # An unfamiliar finisher lands at full strength. No per-hit or
    # immunity healing can undo it; only a survived hit can teach the wheel.
    if family and target.alive and actual > 0.0 and not adaptation.protected(game, target):
        previous_turn = target.adaptation_turn_count
        newly_immune = False
        for i, (phenomenon, weight) in enumerate(portions):
            if weight <= 0.0:
                continue
            _, _, immune_now = target.register_adaptation(
                skill_name if i == 0 else phenomenon, kind=dtype if i == 0 else phenomenon,
                exposure=adaptation_exposure,
            )
            newly_immune = newly_immune or (i == 0 and immune_now)
        if target.adaptation_turn_count > previous_turn:
            sound_fx.play("wheel_klang")
        if newly_immune and family in target.adaptation_immune:
            for ally in game.roster.actors.values():
                if getattr(ally, "preset", "") == "ryomen_sukuna" and not are_factions_hostile(target.faction, ally.faction):
                    ally._world_slash_unlocked = True

    if cast_plan and hasattr(getattr(game, "combat_feel", None), "loadout_impacts"):
        game.combat_feel.loadout_impact_seq += 1
        game.combat_feel.loadout_impacts.append({
            "seq": game.combat_feel.loadout_impact_seq, "cast_id": loadout_cast_id,
            "carrier": skill_name, "caster": attacker.identifier, "target": target.identifier,
            "damage": round(actual, 3),
            "payloads": [{"attribute": entry.attribute, "phenomenon": entry.phenomenon,
                          "damage": round(actual * weight / effective_share, 3) if effective_share > 0 else 0.0}
                         for entry, (_, weight) in zip(cast_plan.payloads, portions[1:])],
        })

    register_aggro(target, attacker.identifier, actual + 25.0)
    attacker._strike_timer = 0.28
    attacker._combo_step = int(getattr(attacker, '_combo_step', 0)) + 1
    if actual > 0.0:
        target._recoil_timer = max(float(getattr(target, "_recoil_timer", 0.0)), 0.34)
        target._hit_flash = max(float(getattr(target, "_hit_flash", 0.0)), 0.30)
        target._last_hit_at = float(getattr(game, "elapsed", 0.0))
        target._last_hit_damage = round(float(actual), 1)
        observer = CONFIRMED_HIT_OBSERVERS.get(getattr(attacker, "preset", ""))
        if observer is not None:
            observer(game, attacker, target, skill_name, actual)
    dm = getattr(game, "domain_manager", None)
    if dm is not None and actual > 0.0:
        dm.notify_owner_damaged(game, target.identifier, actual)
    register_aggro(attacker, target.identifier, 10.0)

    # Canonical JJK Building-Slam Launch: heavy punches / Black Flash / Red blast victim straight into skyscrapers!
    ax, _, az = _actor_pos(attacker)
    tx, ty, tz = _actor_pos(target)
    dx, dz = tx - ax, tz - az
    dist = max(0.25, math.hypot(dx, dz))
    ux_kb, uz_kb = dx / dist, dz / dist
    blue_pull = skill_name == "lapse_blue" and getattr(attacker, "preset", "") == "gojo_satoru"
    is_mega_launch = resistance > 0.0 and not blue_pull and (applied >= 52.0 or skill_name in ("black_flash", "reversal_red", "hollow_purple", "unlimited_purple", "fuga_flame", "world_cutting_slash"))
    if is_mega_launch:
        coll = getattr(game, "collision", None)
        boxes = getattr(coll, "boxes", None) or getattr(coll, "colliders", None) or []
        best_bx, best_bz, best_score = 0.0, 0.0, 1e9
        breached_set = getattr(coll, "breached_colliders", set())
        for box in boxes:
            if id(box) in breached_set:
                continue
            if getattr(box, "label", "") not in ("skyscraper", "midrise", "pillar"):
                continue
            bx = float(getattr(box, "x", 0.0))
            bz = float(getattr(box, "z", 0.0))
            bd = math.hypot(bx - tx, bz - tz)
            if 6.0 < bd < 105.0:
                dot = ((bx - tx) * ux_kb + (bz - tz) * uz_kb) / bd
                score = bd - dot * 28.0
                if score < best_score:
                    best_score, best_bx, best_bz = score, bx, bz
        if best_score < 1e8:
            bd = math.hypot(best_bx - tx, best_bz - tz) or 1.0
            ux_kb = ux_kb * 0.35 + ((best_bx - tx) / bd) * 0.65
            uz_kb = uz_kb * 0.35 + ((best_bz - tz) / bd) * 0.65
            norm = math.hypot(ux_kb, uz_kb) or 1.0
            ux_kb, uz_kb = ux_kb / norm, uz_kb / norm
        kb = min(92.0, max(64.0, profile.knockback_power * 3.2))
        if getattr(target, "preset", "") != "mahoraga":
            target._jump_vy = max(float(getattr(target, "_jump_vy", 0.0)), 6.5)
        target._slam_penetrations = 0
    else:
        kb = profile.knockback_power * 1.15
    if blue_pull:
        kb = -min(kb, 3.8 * dist)
    if resistance > 0.0 and (not blue_pull or actual > 0.0):
        target._melee_wall_radius = 0.
        target.knockback_vel = [ux_kb * kb, uz_kb * kb]

    # The actual carrier owns its path. A hit on an actor is not five extra
    # hits on distant buildings, nor a source of fictional free rubble.
    if actual > 0:
        point = tuple(impact[0]) if impact is not None else (tx, ty, tz)
        if slash_charge is None:
            scene_skills.actor_contact(game, skill_name, point, scale=power_scale)
        if skill_name == "reversal_red" and target.alive:
            target.stagger_remaining = max(getattr(target, "stagger_remaining", 0.), .9)

    # Trigger visible 3D VFX field so spectator sees the actual clash!
    if hasattr(skill_runtime, "VectorFieldEffect") and hasattr(game, "vector_fields"):
        game.vector_fields.append(
            skill_runtime.VectorFieldEffect(
                kind=skill_name,
                center=(tx, max(1.5, ty * 0.65), tz),
                radius=dest_r,
                remaining=0.85,
                duration=0.85,
                strength=dest_str,
            )
        )
    feel = getattr(game, "combat_feel", None)
    if feel is not None:
        if skill_name in ("dismantle", "cleave") and hasattr(feel, "observe_skill_contact"):
            origin, center = _actor_pos(attacker), _actor_pos(target)
            point, direction = impact if impact is not None else (
                center, tuple(b - a for a, b in zip(origin, center)),
            )
            kind = "actor_hit" if actual > 0.0 else ("immune" if resistance <= 0.0 else "blocked")
            shape = {}
            if kind == "actor_hit" and body_attachment:
                _, point, shape = body_attachment
            feel.observe_skill_contact(skill_name, kind, point=point, direction=direction,
                                       actor_id=attacker.identifier, target_id=target.identifier, damage=actual,
                                       charge=slash_charge or 0.0,
                                       **({"variant": contact_variant} if contact_variant else {}),
                                       **shape)
        cam_pos = getattr(getattr(game, "camera", None), "position", None)
        if metric_height is not None and impact is not None:
            from web_fps_aim import dims
            _, body_height, _ = dims(target, metric_height=metric_height)
            tpos = (tx, float(target.base_y) + body_height + .45, tz)
        else:
            tpos = (tx, ty + 2.8, tz)
        # Spawn crisp 3D anime melee slash arc & impact cross spark so every hit reads clearly!
        arc_col = "#00f5ff" if getattr(attacker, "faction", "") == "team_a" else "#ff2a6d"
        if skill_name in ("black_flash", "world_cutting_slash"):
            arc_col = "#ffffff"
        elif "fuga" in skill_name:
            arc_col = "#ffae42"
        # The Red projectile owns its pressure flash at the swept contact.
        # The generic team-coloured ring and slash would appear metres above it.
        red_shot_hit = skill_name == "reversal_red" and impact is not None and actual > 0.0
        if not red_shot_hit and skill_name not in ("dismantle", "cleave") and hasattr(feel, "spawn_slash_arc"):
            game.combat_feel.spawn_slash_arc(_actor_pos(attacker), _actor_pos(target), color=arc_col, combo_step=int(getattr(attacker, "_combo_step", 0)), skill=skill_name)
        if skill_name in ("black_flash", "unlimited_purple", "world_cutting_slash", "fuga_flame") or actual >= 70.0:
            feel.trigger_hitstop(
                0.085 if actual >= 100.0 else 0.055,
                kind="black_flash" if skill_name == "black_flash" and actual > 0.0 else "impact",
            )
            feel.trigger_shake(1.1 if actual >= 100.0 else 0.65, 0.32, origin=tpos, cam_pos=cam_pos)
            label = f"BLACK FLASH! -{actual:.0f}" if skill_name == "black_flash" else f"{skill_name.upper()} -{actual:.0f}"
            if actual > 0.0:
                feel.spawn_text(tpos, label, "#ff6878" if skill_name == "black_flash" else "#ffe680",
                                duration=1.3, target_id=target.identifier, damage=actual)
            sound_fx.play("black_flash" if skill_name == "black_flash" else ("fuga" if skill_name in ("fuga_flame", "unlimited_purple", "hollow_purple") else "slash"))
        elif actual <= 0.1 and target.preset == "mahoraga":
            feel.spawn_text(tpos, "适应免疫", "#ffd85c", duration=1.0, target_id=target.identifier)
            if hasattr(feel, "spawn_shock_ring"):
                feel.spawn_shock_ring((tx, ty + 1.8, tz), max_radius=4.0, color="#ffd85c", duration=0.35)
        elif actual <= 0.1 and target.preset == "gojo_satoru":
            feel.spawn_text(tpos, "无下限 · 弹开!", "#4de2ff", duration=0.85, target_id=target.identifier)
            if hasattr(feel, "spawn_shock_ring"):
                feel.spawn_shock_ring((tx, ty + 1.8, tz), max_radius=4.2, color="#4de2ff", duration=0.36)
        elif actual > 0.0:
            if actual >= 15.0:
                feel.trigger_hitstop(0.055 if actual >= 50.0 else 0.036, kind="impact")
            feel.trigger_shake(0.45 if actual >= 40.0 else 0.32, 0.20, origin=tpos, cam_pos=cam_pos)
            feel.spawn_text(tpos, f"-{actual:.0f}", "#ffe082" if actual >= 40.0 else "#ffffff",
                            duration=0.95, target_id=target.identifier, damage=actual)
        if actual > 0.0 and not red_shot_hit and hasattr(feel, "spawn_shock_ring"):
            feel.spawn_shock_ring((tx, ty + 1.8, tz), max_radius=max(4.5, min(14.0, dest_r * 1.15)), color=arc_col, duration=0.42)
        dm = getattr(game, "domain_manager", None)
        if actual > 0.0 and dm is not None and target.identifier in getattr(dm, "active", {}):
            heavy_interrupt = actual >= 45.0 or skill_name in (
                "black_flash", "hollow_purple", "unlimited_purple", "reversal_red", "fuga_flame", "world_cutting_slash"
            )
            if heavy_interrupt:
                dm.notify_owner_damaged(game, target.identifier, actual * 0.55)
            dom_now = dm.active.get(target.identifier)
            if dom_now is not None and dom_now.maintain_hp <= 1e-6:
                if feel is not None and hasattr(feel, "spawn_text"):
                    feel.spawn_text((tx, ty + 3.0, tz), "领域打断 · 崩坏!!", "#ff4d6d", duration=1.35)
                dm.update(game, 0.016)
            elif dom_now is not None and heavy_interrupt and feel is not None and hasattr(feel, "spawn_text"):
                feel.spawn_text((tx, ty + 2.6, tz), "领域动摇!", "#ffd15c", duration=0.85)
    if hasattr(game, "_set_message"):
        game._set_message(hook_msg or f"{attacker.identifier.upper()} [{skill_name}] -> {target.identifier.upper()} (-{actual:.0f})")
    return actual


_resolve_skill_hit = _apply_damage_to_actor


def _step_knockback_and_wall_slam(game, actor, dt: float):
    """Integrate actor knockback and trigger building demolition if slammed into a wall/skyscraper!"""
    kv = getattr(actor, "knockback_vel", None)
    if not kv:
        return
    vx, vz = float(kv[0]), float(kv[1])
    speed = math.hypot(vx, vz)
    if speed < 0.4:
        if getattr(actor, "_melee_wall_radius", 0.):
            actor._melee_wall_radius = 0.
        actor.knockback_vel = [0.0, 0.0]
        return

    step_x, step_z = vx * dt, vz * dt
    ax, az = actor.anchor
    nx, nz = ax + step_x, az + step_z

    # Check if knocked-back actor slammed into a skyscraper -> PLOW STRAIGHT THROUGH & COLLAPSE IT!
    collision = getattr(game, "collision", None)
    cur_y = float(getattr(actor, "base_y", 0.0))
    melee_radius = getattr(actor, "_melee_wall_radius", 0.)
    if melee_radius and getattr(actor, "_slam_penetrations", 0):
        # Give newly detached material time to move clear. Re-sweep each
        # tick, never damage again or grant immunity to a surviving wall.
        blocked = _move_actor(game, actor, step_x, step_z)
        damp = math.exp(-(3.4 if blocked or speed < 22. else 1.25) * dt)
        actor.knockback_vel = [vx * damp, vz * damp]
        return
    sweep = vertical_traversal.sweep_for(game, actor) if speed >= 10 else None
    if sweep is not None:
        (ix, iz), _kb_blocked = sweep.resolve((ax, az), (nx, nz), allow_push=False, report_shell=False)
    else:
        (nx, nz), _ = shell.horizontal(game, (ax, az), (nx, nz), cur_y)
        ix, iz = nx, nz
        _kb_blocked = (collision.blocked_3d(nx, cur_y, nz) if hasattr(collision, "blocked_3d")
                       else collision is not None and collision.blocked(nx, nz))
    if collision is not None and speed >= 10.0 and _kb_blocked:
        impact_pos = (ix, cur_y + 3.2, iz)
        if melee_radius and sweep is not None:
            contacts = []
            limit = sweep._vector_limit((ax, az), (nx, nz), contacts=contacts)
            # A world boundary, already fallen rubble or a different solid
            # in front of the building cannot trigger a remote wall slam.
            if (math.dist((ax, az), (ix, iz)) + 1e-4 < limit * speed * dt or
                    not any(collision.vector_buildings.owner[i] >= 0
                            and not game.slash_system.claimed[i] for i in contacts)):
                _move_actor(game, actor, step_x, step_z)
                actor.knockback_vel = [0., 0.]
                actor._melee_wall_radius = 0.
                return
            impact_pos = (ix + sweep.radius * vx / speed, (sweep.feet + sweep.head) * .5,
                          iz + sweep.radius * vz / speed)
            destroyed = scene_destruction.destroy(game, "blast", impact_pos, melee_radius,
                                                  strength=2.35, deform_ground=False)
        else:
            destroyed = scene_destruction.destroy(game, "blast", impact_pos, 9.8, strength=2.35)
        pens = int(getattr(actor, "_slam_penetrations", 0))
        if (sweep is None and pens < 3) or destroyed > 0:
            actor._slam_penetrations = pens + 1
            if pens == 0:
                hp_before = actor.hp
                if hasattr(actor, "apply_damage"):
                    actor.apply_damage(45.0, poise_damage=55.0)
                else:
                    actor.hp = max(0.0, actor.hp - 45.0)
                if hasattr(game, "_set_message"):
                    game._set_message(f"BUILDING CRASH! {actor.preset.upper()} 被一拳轰进摩天大楼！")
                vre = getattr(game, "vector_rule_engine", None)
                if vre is not None and hasattr(vre, "record_rule"):
                    vre.record_rule(
                        "R28",
                        f"一拳撞穿摩天楼 · {destroyed} 建筑向量崩塌",
                        outcome="collapse",
                        dom=2.4,
                        elapsed=float(getattr(game, "elapsed", 0.0)),
                        cooldown=0.6,
                    )
                feel = getattr(game, "combat_feel", None)
                if feel is not None:
                    feel.trigger_hitstop(0.075)
                    feel.trigger_shake(1.15, 0.38, origin=impact_pos, cam_pos=getattr(getattr(game, "camera", None), "position", None))
                    actual = max(0.0, hp_before - actor.hp)
                    feel.spawn_text(impact_pos, f"CRASH THROUGH! -{actual:.0f}" if actual > 0.0 else "CRASH THROUGH!",
                                    "#ff9b54", duration=1.35, target_id=actor.identifier, damage=actual)
                    sound_fx.play("collapse")
        if sweep is None and hasattr(collision, "breach_colliders_near"):
            collision.breach_colliders_near(nx, nz, 8.0)
        # Only an actually clear swept corridor permits passage after impact.
        # Destroying a neighbouring cell is not a licence to cross this one.
        blocked = _move_actor(game, actor, step_x * .92, step_z * .92, allow_wall_pass=sweep is None)
        follow = melee_radius and destroyed > 0
        actor.knockback_vel = [0., 0.] if blocked and not follow else [vx * .76, vz * .76]
        return

    _move_actor(game, actor, step_x, step_z)
    drag_rate = 1.25 if speed >= 22.0 else 3.4
    damp = math.exp(-drag_rate * dt)
    actor.knockback_vel = [vx * damp, vz * damp]



def _try_evade_incoming_projectiles(game, actor, dt: float, events: list[str]) -> bool:
    """Universal active combat evasion: detects incoming hostile projectiles and triggers
    either a high-speed Side-Step Flash Dodge (with afterimages) or an Aerial Jump Evade!"""
    actor._dodge_cd = max(0.0, float(getattr(actor, "_dodge_cd", 0.0)) - dt)
    if (actor._dodge_cd > 0.0 or vertical_traversal.immobilized(actor)
            or getattr(actor, "ai_telegraph", 0.) > 0.
            or getattr(actor, "_traverse_in_air", False)):
        return False
    feel = getattr(game, "combat_feel", None)
    if feel is None or not feel.projectiles:
        return False
    ax, ay, az = _actor_pos(actor)
    my_faction = getattr(actor, "faction", "hostile")
    for proj in feel.projectiles:
        if proj.owner_id == actor.identifier:
            continue
        if not are_factions_hostile(my_faction, proj.faction):
            continue
        rx, rz = ax - proj.position[0], az - proj.position[2]
        dist = math.hypot(rx, rz)
        if dist > 48.0 or dist < 1.5:
            continue
        vx, vz = float(proj.velocity[0]), float(proj.velocity[2])
        vlen = max(1e-4, math.hypot(vx, vz))
        # Check if projectile is genuinely aimed toward this actor (dot > 0.72)
        if (rx * vx + rz * vz) / (dist * vlen) < 0.72:
            continue
        # Interface 2+3: Spatial-filter defenders skip dodging low-tier approach projectiles to press forward
        if universal_combat_rules.should_skip_dodge_for_pressure(actor, proj.skill_name):
            continue

        threat, clears = vertical_traversal.projectile_threat(game, actor, proj, dt)
        if not threat:
            continue
        # Trigger active evasion!
        actor._dodge_cd = 1.85
        ai_col = "#75e8ff" if my_faction == "team_a" else "#ff6878"
        mode = vertical_traversal.launch(game, actor)[0] if clears else None
        if mode:
            feel.spawn_afterimage((ax, float(getattr(actor, "base_y", 0.0)), az), height=12.0, color=ai_col)
            feel.spawn_text((ax, ay + 4.0, az), "JUMP EVADE!", ai_col, duration=0.95, target_id=actor.identifier)
            sound_fx.play("slash")
            events.append(f"{actor.identifier}:jump_evade:{proj.skill_name}")
        else:
            # High-speed perpendicular Side-Step Flash Dodge with 3 afterimages!
            side = 1.0 if ((hash(actor.identifier) + hash(proj.identifier)) % 2 == 0) else -1.0
            px, pz = -vz / vlen * side, vx / vlen * side
            base_y = float(getattr(actor, "base_y", 0.0))
            for frac in (0.0, 0.35, 0.70):
                feel.spawn_afterimage((ax + px * 10.5 * frac, base_y, az + pz * 10.5 * frac), height=12.0, color=ai_col)
            _move_actor(game, actor, px * 10.5, pz * 10.5)
            actor._dodge_timer = 0.36
            actor._dodge_side = side
            feel.spawn_text((ax + px * 5.0, ay + 3.5, az + pz * 5.0), "DODGE!!", ai_col, duration=0.95, target_id=actor.identifier)
            sound_fx.play("slash")
            events.append(f"{actor.identifier}:flash_dodge:{proj.skill_name}")
        return True
    return False



def _step_vertical_physics(game, actor, dt: float):
    """Smooth 3D gravity & rooftop/rubble support surface tracking (never snaps rooftop fighters to 0)."""
    coll = getattr(game, "collision", None)
    ax, az = float(actor.anchor[0]), float(actor.anchor[1])
    cur_y = float(getattr(actor, "base_y", 0.0))
    if coll is not None and hasattr(coll, "support_height"):
        support_y = float(coll.support_height(ax, cur_y, az))
    elif coll is not None:
        support_y = float(coll.ground_height(ax, az))
    else:
        support_y = 0.0
    if getattr(actor, "preset", "") == "mahoraga":
        # This fighter is ground-bound; don't jump him onto an overhanging
        # roof or teleport him to sea level underneath a real terrace.
        if getattr(coll, "vector_buildings", None) is None:
            actor.base_y = max(0.0, float(coll.ground_height(ax, az))) if coll else 0.0
            actor._jump_vy = 0.0
            return
        actor._jump_vy = min(0.0, float(getattr(actor, "_jump_vy", 0.0)))
    if getattr(actor, "_shift_mode", "normal") == "climb" and not vertical_traversal.immobilized(actor):
        actor._jump_vy = 0.0
        return
    traversing = getattr(actor, "_traverse_in_air", False)
    if traversing and vertical_traversal.immobilized(actor):
        actor._traverse_drive = 0.
        actor._jump_vy = min(0., float(getattr(actor, "_jump_vy", 0.)))
    # Signed foot height: a legitimate vector trench can be below world Y=0.
    vy = float(getattr(actor, "_jump_vy", 0.0))
    if cur_y > support_y + 0.06 or vy > 0.05 or traversing:
        vy -= vertical_traversal.GRAVITY * float(getattr(game, "gravity_scale", 1.0)) * dt
        new_y = cur_y + vy * dt
        sweep = vertical_traversal.sweep_for(game, actor)
        clipped = sweep.vertical_limit(cur_y, new_y, actor.anchor) if sweep else new_y
        touched_top = new_y < cur_y and clipped > new_y + 1e-6
        if abs(clipped - new_y) > 1e-6:
            vy = 0.
        new_y = clipped
        # A nearby roof is not a valid landing from *under* it. Check
        # descending feet only; an upward head contact is a ceiling.
        landed = False
        if new_y <= cur_y and new_y <= support_y <= cur_y + .025:
            new_y, vy = support_y, 0.
            landed = True
        # A real VEC1 trench can sit below the flat analytic safety plane.
        ground = float(coll.ground_height(ax, az)) if coll is not None else 0.
        ground_floor = max(-4.5, min(ground, support_y))
        if new_y < ground_floor:
            new_y, vy = ground_floor, 0.0
            landed = True
            if traversing:
                actor._traverse_in_air, actor._traverse_drive = False, 0.0
        accessible_y = shell.vertical(game, actor, new_y)
        if accessible_y != new_y:
            # Shell contact cannot refresh an air dash or end an airborne interval.
            new_y, vy, landed, touched_top = accessible_y, 0., False, False
        actor.base_y, actor._jump_vy = new_y, vy
        if traversing and sweep:
            h = sweep.head - sweep.feet
            sweep.feet, sweep.head = new_y, new_y+h
            vertical_traversal.glide(game,actor,dt,sweep)
        near_floor = new_y <= cur_y and abs(new_y-support_y) < .065 and vy <= 0.
        if near_floor and vy < -.10 and traversing and getattr(actor, "_parkour", None) is not None:
            import parkour_momentum
            if parkour_momentum.is_enabled(actor):
                near_floor = False  # Approaching support is not a landing; let the sweep finish.
        if touched_top or near_floor:
            landed = True
            if traversing:
                actor._traverse_in_air, actor._traverse_drive = False, 0.
        if landed:
            vertical_traversal.refresh_air_dash_if_grounded(actor, game)
    else:
        actor.base_y = shell.vertical(game, actor, support_y)
        actor._jump_vy = 0.0
        vertical_traversal.refresh_air_dash_if_grounded(actor, game)


def _find_rooftop_vantage(game, actor, target, *, min_dist: float = 10.0, max_dist: float = 54.0):
    """Find best intact skyscraper/midrise rooftop for high-ground kiting or pursuit."""
    coll = getattr(game, "collision", None)
    if coll is None:
        return None
    breached = getattr(coll, "breached_colliders", set())
    boxes = getattr(coll, "colliders", ())
    ax, az = float(actor.anchor[0]), float(actor.anchor[1])
    tx, tz = float(target.anchor[0]), float(target.anchor[1])
    cur_box_id = getattr(actor, "_rooftop_box_id", None)
    best = None
    best_score = -1e9
    for box in boxes:
        if id(box) in breached or not hasattr(box, "half_width"):
            continue
        if getattr(box, "label", "") not in ("skyscraper", "midrise"):
            continue
        bh = float(getattr(box, "height", 0.0))
        if bh < 10.0 or bh > 48.0:
            continue
        if id(box) == cur_box_id and float(getattr(actor, "base_y", 0.0)) >= bh - 2.0:
            continue
        bx, bz = float(box.x), float(box.z)
        d_self = math.hypot(bx - ax, bz - az)
        if d_self < 4.0 or d_self > max_dist:
            continue
        d_target = math.hypot(bx - tx, bz - tz)
        if d_target < min_dist:
            continue
        # Prefer mid-long kiting distance (18-34m from target) and clear height advantage
        kite_score = 30.0 - abs(d_target - 25.0) - d_self * 0.25 + min(bh, 32.0) * 0.35
        if kite_score > best_score:
            # Land slightly toward the target side of the roof with 2.0m parapet margin
            dx, dz = tx - bx, tz - bz
            dl = max(0.1, math.hypot(dx, dz))
            mx = max(0.0, float(box.half_width) - 2.0)
            mz = max(0.0, float(box.half_depth) - 2.0)
            rx = bx + (dx / dl) * min(mx, 2.2)
            rz = bz + (dz / dl) * min(mz, 2.2)
            vectors = getattr(coll, "vector_buildings", None)
            if vectors is not None and vectors.owns(box):
                bh = vectors.roof_height(box, rx, bh + 3.0, rz)
                if bh <= 0.0:
                    continue
            best_score = kite_score
            best = (box, rx, bh, rz)
    return best


def _start_roof_approach(game, actor, rx, ry, rz, events):
    """A vantage is an intention, not permission to jump to its coordinates."""
    dx, dz = rx - actor.anchor[0], rz - actor.anchor[1]
    if math.hypot(dx, dz) > 13.:
        return False
    mode, _ = vertical_traversal.launch(game,actor,(dx,dz),
                                        wall_only=ry > actor.base_y + 4.)
    if not mode:
        return False
    events.append(f"{actor.identifier}:roof_approach:{mode}")
    return True


def _try_rooftop_kiting_tactic(game, actor, target, dist: float, dt: float, events: list[str]) -> bool:
    """Smart 3D Rooftop High-Ground Kiting AI:
    - Nearby high ground is a goal; launch only through a legal terrain-supported route.
    - If chased on a roof, leap roof-to-roof to another intact building.
    - If opponent is camping on a roof, leap up to pursue or reposition to adjacent high ground.
    """
    if getattr(actor, "preset", "") == "mahoraga":
        return False
    actor._rooftop_cd = max(0.0, float(getattr(actor, "_rooftop_cd", 0.0)) - dt)
    if actor._rooftop_cd > 0.0:
        return False
    actor._rooftop_cd = .32  # Failed/no purchase: wait before surveying the roofs again.
    cur_y = float(getattr(actor, "base_y", 0.0))
    tgt_y = float(getattr(target, "base_y", 0.0))
    profile = resolve_profile(actor)
    has_ranged = bool(profile.ranged_skills)

    # Case 1: Grounded ranged caster wants high-ground kiting vantage!
    if has_ranged and cur_y < 8.0 and (dist < profile.preferred_range * 1.15 or actor.ai_cooldown <= 0.4):
        vantage = _find_rooftop_vantage(game, actor, target, min_dist=12.0, max_dist=52.0)
        if vantage is not None:
            box, rx, ry, rz = vantage
            if not _start_roof_approach(game,actor,rx,ry,rz,events):
                return False
            actor._rooftop_cd = 6.2
            return True

    # Case 2: Already on rooftop and enemy closed in -> roof-to-roof Shunpo escape!
    if has_ranged and cur_y >= 10.0 and dist < 13.5 and abs(cur_y - tgt_y) < 7.0:
        vantage = _find_rooftop_vantage(game, actor, target, min_dist=15.0, max_dist=58.0)
        if vantage is not None:
            box, rx, ry, rz = vantage
            if not _start_roof_approach(game,actor,rx,ry,rz,events):
                return False
            actor._rooftop_cd = 5.5
            return True

    # Case 3: Opponent is sniping from high ground -> leap up to adjacent/same roof to contest!
    if tgt_y >= 10.0 and cur_y < 6.0 and dist < 44.0:
        vantage = _find_rooftop_vantage(game, actor, target, min_dist=4.0, max_dist=54.0)
        if vantage is not None:
            box, rx, ry, rz = vantage
            if not _start_roof_approach(game,actor,rx,ry,rz,events):
                return False
            actor._rooftop_cd = 5.0
            return True

    return False


def _try_building_combat_tactic(game, actor, target, dist: float, dt: float, events: list[str]) -> bool:
    """Use nearby intact buildings tactically: tear/hurl debris chunks (R32) or take cover when wounded."""
    actor._bldg_tactic_cd = max(0.0, float(getattr(actor, "_bldg_tactic_cd", 0.0)) - float(dt))
    if actor._bldg_tactic_cd > 0.0:
        return False
    ax, az = float(actor.anchor[0]), float(actor.anchor[1])
    actor._bldg_tactic_cd = .25  # Only survey mounted boxes at tactical cadence.
    nearest = _nearest_intact_structure(game, ax, az, max_dist=26.0)
    if nearest is None:
        return False
    _, box, edge_d = nearest
    bx, bz = float(box.x), float(box.z)
    tx, tz = float(target.anchor[0]), float(target.anchor[1])
    feel = getattr(game, "combat_feel", None)
    vre = getattr(game, "vector_rule_engine", None)
    elapsed = float(getattr(game, "elapsed", 0.0))

    # Tactic 1: Tear a vector chunk off the adjacent building and hurl it at the opponent (R32)
    if edge_d < 9.5 and 8.0 <= dist <= 52.0 and feel is not None and actor.ai_cooldown <= 0.6:
        dir_x = ax - bx
        dir_z = az - bz
        norm = max(0.1, math.hypot(dir_x, dir_z))
        chunk_x = bx + (dir_x / norm) * (float(box.half_width) + 0.8)
        chunk_z = bz + (dir_z / norm) * (float(box.half_depth) + 0.8)
        chunk_pos = (chunk_x, 7.5, chunk_z)
        tpos = (tx, float(getattr(target, "base_y", 0.0)) + 2.5, tz)
        scene_destruction.destroy(game, "shred", chunk_pos, 4.2, strength=1.4)
        feel.spawn_projectile(
            actor.identifier,
            str(getattr(actor, "faction", "hostile")),
            "debris_hurl",
            chunk_pos,
            tpos,
            power=48.0,
            dest_mode="blast",
            dest_radius=5.8,
            strength=1.35,
        )
        feel.spawn_text((ax, float(getattr(actor, "base_y", 0.0)) + 5.2, az), "DEBRIS HURL!", "#ffb84d", duration=0.95, target_id=actor.identifier)
        if vre is not None and hasattr(vre, "record_rule"):
            vre.record_rule("R32", f"{actor.preset.upper()} 借建筑掩体拆墙投掷", outcome="debris_hurl", dom=1.5, elapsed=elapsed, cooldown=1.5)
        actor._bldg_tactic_cd = 4.2
        actor.ai_cooldown = max(float(actor.ai_cooldown), 0.9)
        actor._strike_timer = 0.28
        events.append(f"{actor.identifier}:debris_hurl:{target.identifier}")
        return True

    # Tactic 2: Cover strafe behind building when wounded or target is telegraphing
    hp_ratio = float(actor.hp) / max(1.0, float(actor.max_hp))
    if (hp_ratio < 0.65 or float(getattr(target, "ai_telegraph", 0.0)) > 0.0) and edge_d < 14.0:
        away_x = bx - tx
        away_z = bz - tz
        anorm = max(0.1, math.hypot(away_x, away_z))
        cover_x = bx + (away_x / anorm) * (float(box.half_width) + 3.2)
        cover_z = bz + (away_z / anorm) * (float(box.half_depth) + 3.2)
        cdx, cdz = cover_x - ax, cover_z - az
        cdist = max(0.1, math.hypot(cdx, cdz))
        _move_actor(game, actor, (cdx / cdist) * 0.75, (cdz / cdist) * 0.75)
        actor._bldg_tactic_cd = 1.6
        events.append(f"{actor.identifier}:cover_strafe")
    return False




def _separate_overlapping_actors(game, actors: list):
    """Resolve residual body overlap (spawn, landing), not combat spacing."""
    alive = [a for a in actors if a.alive and getattr(a, "roster_visible", True)]
    n = len(alive)
    for i in range(n):
        a = alive[i]
        for j in range(i + 1, n):
            b = alive[j]
            min_sep = actor_body_contact.contact_radius(game, a, b)
            if not min_sep:
                continue
            ax, az = float(a.anchor[0]), float(a.anchor[1])
            bx, bz = float(b.anchor[0]), float(b.anchor[1])
            dx, dz = bx - ax, bz - az
            dist = math.hypot(dx, dz)
            if dist >= min_sep:
                continue
            if dist < 1e-4:
                nx, nz = 1.0, 0.0
            else:
                nx, nz = dx / dist, dz / dist
            overlap = min(min_sep - dist, 1.2)
            a_player = bool(getattr(a, "_player_controlled", False))
            b_player = bool(getattr(b, "_player_controlled", False))
            if a_player and not b_player:
                _move_actor(game, b, nx * overlap, nz * overlap, allow_wall_pass=False)
            elif b_player and not a_player:
                _move_actor(game, a, -nx * overlap, -nz * overlap, allow_wall_pass=False)
            else:
                half = overlap * 0.5
                _move_actor(game, a, -nx * half, -nz * half, allow_wall_pass=False)
                _move_actor(game, b, nx * half, nz * half, allow_wall_pass=False)


def step_all(game, dt: float) -> list[str]:
    """Advance universal Boss-vs-Boss / Monster AI for all active actors in the world."""
    if dt <= 0.0 or not hasattr(game, "roster"):
        return []
    all_actors = list(game.roster.actors.values())
    if len(all_actors) < 2:
        # Still process knockback even for a single actor
        for actor in all_actors:
            if actor.alive:
                _step_knockback_and_wall_slam(game, actor, dt)
                _step_vertical_physics(game, actor, dt)
        return []

    dm = getattr(game, "domain_manager", None)
    # Respond to an actual hostile field before this tick's sure-hit, target
    # selection or a stale committed target can consume the AI's whole turn.
    # This is never a free domain: normal reserve, burnout and 3-D overlap apply.
    counters = {}
    if dm is not None:
        if dm.active:
            for defender in all_actors:
                if (not defender.alive or not getattr(defender, "roster_visible", True)
                        or getattr(defender, "_player_controlled", False) or getattr(defender, "frozen", False)
                        or getattr(defender, "time_lock_remaining", 0.) > 0.
                        or getattr(defender, "stagger_remaining", 0.) > 0.
                        or not dm.can_expand(defender) or not dm.overlaps_hostile_field(defender, game)):
                    continue
                inst = dm.expand(game, defender, _is_counter=True)
                if inst is not None:
                    defender.ai_pending_skill = ""
                    defender.ai_telegraph = 0.
                    defender._committed_ai_target = None
                    defender.ai_cooldown = max(defender.ai_cooldown, .9)
                    counters[defender.identifier] = inst.spec.domain_id
        dm.update(game, dt)
    feel = getattr(game, "combat_feel", None)
    proj_events = feel.step_projectiles(game, dt) if feel is not None else []

    events: list[str] = list(proj_events) + [f"{k}:domain_expand:{v}" for k,v in counters.items()]
    special = set()
    encounter = getattr(game, "duel_preset", None)
    if encounter in ("shinjuku", "yuta"):
        from shinjuku_duel import step_opening_read, step_ten_shadows
        special = step_ten_shadows(game, dt, events)
        if encounter == "shinjuku" and step_opening_read(game, all_actors, feel, dt):
            return events
    for actor in all_actors:
        if (getattr(actor, "_duel_roof_route", None) is not None
                and (getattr(actor, "_player_controlled", False)
                     or getattr(actor, "_void_lock_sources", None)
                     or vertical_traversal.immobilized(actor)
                     or getattr(actor, "ai_telegraph", 0.) > 0.
                     or math.hypot(*getattr(actor, "knockback_vel", (0., 0.))) > 2.)):
            duel_roof_routes.clear(actor, game.elapsed)
        if not actor.alive or not getattr(actor, "roster_visible", True):
            continue
        if getattr(actor, "_void_lock_sources", None):
            # The shadow rescue hook above checks an adapted external spirit.
            # Only voluntary action is locked. Existing momentum and gravity
            # still move the body; leaving the field removes this specific lock.
            _step_knockback_and_wall_slam(game,actor,dt)
            _step_vertical_physics(game,actor,dt)
            continue
        if getattr(actor, "time_lock_remaining", 0.0) > 0.0:
            if getattr(actor, "_traverse_in_air", False):
                _step_vertical_physics(game, actor, dt)
            actor.time_lock_remaining = max(0.0, float(actor.time_lock_remaining) - dt)
            continue
        if (getattr(actor, "frozen", False) or getattr(actor, "_course_dummy", False)
                or (actor.preset == "rift_runner" and not getattr(actor, "_player_controlled", False))):
            if getattr(actor, "_traverse_in_air", False):
                _step_vertical_physics(game, actor, dt)
            continue
        if getattr(actor, "_player_controlled", False):
            actor._street_pursuit = None
            _step_knockback_and_wall_slam(game, actor, dt)
            _step_vertical_physics(game, actor, dt)
            continue

        _step_knockback_and_wall_slam(game, actor, dt)
        _step_vertical_physics(game, actor, dt)

        if actor.preset == "rika" and getattr(actor, "_pair_assist", None):
            # An idle ally may jointly charge, but can never begin a claw
            # mid-charge. Impact, gravity and time locks still run above.
            continue

        if actor.identifier in special or actor.identifier in counters:
            duel_roof_routes.clear(actor, game.elapsed)
            continue

        # A windup belongs to the opponent it advertised. Aggro may change
        # mid-tell (especially when a summon enters); choose anew *after*
        # recovery, never redirect a committed attack onto an uninvolved actor.
        intent = getattr(actor, "_committed_ai_target", None)
        if intent and actor.ai_telegraph > 0.0 and actor.ai_pending_skill == intent[0]:
            target = game.roster.actors.get(intent[1])
            if (target is None or not target.alive or not getattr(target, "roster_visible", True)
                    or not are_factions_hostile(actor.faction, target.faction)):
                actor.ai_target_id = actor.ai_pending_skill = ""
                actor._committed_ai_target = None
                actor.ai_telegraph = 0.0
                actor.ai_cooldown = max(actor.ai_cooldown, .35)
                events.append(f"{actor.identifier}:commit_lost:{intent[0]}")
                continue
        else:
            actor._committed_ai_target = None
            target = _select_target(game, actor, all_actors)
        if target is None:
            duel_roof_routes.clear(actor, game.elapsed)
            actor.ai_target_id = ""
            actor._street_pursuit = None
            continue

        actor.ai_target_id = target.identifier
        # Domain defense takes priority over optional movement. The named web
        # duel preserves its Phase 1 wind-up before a proactive opening cast.
        if dm is not None and dm.can_expand(actor) and getattr(actor, "stagger_remaining", 0.) <= 0.:
            dist_to_target = math.dist(actor.anchor, target.anchor)
            opening_allowed = (not getattr(game, "duel_preset", None)
                               or int(getattr(game, "battle_phase", 2)) >= 2)
            can_open = (opening_allowed and domain_engine.get_actor_domain_spec(target) is not None
                        and int(getattr(actor, "ai_cast_count", 0)) <= 4 and dist_to_target <= 32.0)
            if dm.overlaps_hostile_field(actor, game) or can_open:
                inst = dm.expand(game, actor)
                if inst is not None:
                    actor.ai_telegraph = 0.0
                    actor.ai_pending_skill = ""
                    actor.ai_cooldown = max(actor.ai_cooldown, 0.9)
                    duel_roof_routes.clear(actor, game.elapsed)
                    events.append(f"{actor.identifier}:domain_expand:{inst.spec.domain_id}")
                    continue
        if _try_evade_incoming_projectiles(game, actor, dt, events):
            duel_roof_routes.clear(actor, game.elapsed)
            continue
        profile = resolve_profile(actor)
        contextual_style = actor.preset in CONTEXT_SKILL_PICKERS
        presses_forward = actor.preset == "ryomen_sukuna" and contextual_style
        actor.ai_cooldown = max(0.0, float(getattr(actor, "ai_cooldown", 0.0)) - dt)
        actor._vow_cd = max(0.0, float(getattr(actor, "_vow_cd", 0.0)) - dt)

        ax, az = actor.anchor
        tx, tz = target.anchor
        dx, dz = tx - ax, tz - az
        dist = max(0.1, math.hypot(dx, dz))
        ux, uz = dx / dist, dz / dist

        # Universal Tactical Timers (counter cooldown, recovery-open, punish buff)
        tactical_combat.step_tactical_timers(actor, dt)

        # Environmental Furnace has its own telegraph clock in DomainManager;
        # physics and tactical timers above continue, but no second AI cast.
        if dm is not None and dm.is_furnace_charging(actor.identifier):
            continue

        # Telegraph -> Execute state machine
        tele = float(getattr(actor, "ai_telegraph", 0.0))

        now = float(getattr(game, "elapsed", 0.0))
        slash_time = max(
            float(getattr(target, "ai_telegraph", 0.0)) if getattr(target, "ai_pending_skill", "") == "world_cutting_slash" else 0.0,
            float(getattr(target, "_duel_manual_slash_until", 0.0)) - now,
        )
        world_slash_cue = (
            actor.preset == "gojo_satoru" and target.preset == "ryomen_sukuna"
            and slash_time > 0.0 and getattr(target, "_duel_slash_target_id", "") == actor.identifier
        )
        if world_slash_cue and tele <= 0.0 and float(getattr(actor, "domain_burnout", 0.0)) <= 0.0:
            remaining = slash_time
            if remaining >= 0.16 and now >= float(getattr(actor, "_blue_evade_ready_at", 0.0)):
                from shinjuku_duel import blue_evade_destination
                collision = getattr(game, "collision", None)
                blocked = getattr(collision, "blocked", lambda x, z: False)
                aim = getattr(target, "_duel_slash_vector", (0.0, 0.0, 0.0))
                destination = blue_evade_destination(actor.anchor, target.anchor, (aim[0], aim[2]), blocked)
                if destination is not None:
                    before = _actor_pos(actor)
                    resolve_actor_motion(game, actor, *destination, allow_wall_pass=False)
                    if math.dist((before[0], before[2]), actor.anchor) >= 8.0:
                        actor._blue_evade_ready_at = now + 5.0
                        actor._dodge_timer = 0.32
                        actor.ai_cooldown = max(actor.ai_cooldown, 0.28)
                        if feel is not None:
                            feel.spawn_afterimage(before, color="#48c6ff", duration=0.32)
                            feel.observe_world_slash(game, "blue_step", owner=target.identifier,
                                                     target=actor.identifier, start=before,
                                                     end=_actor_pos(actor))
                        duel_roof_routes.clear(actor, now)
                        events.append(f"{actor.identifier}:blue_evade:{target.identifier}")
                        continue

        # Mandatory Tactical Counter-Reading: if opponent is winding up a peer-tier attack,
        # read the threat and commit to a real counter (Evade / Parry / Guard-Counter) instead of blind spam!
        if not world_slash_cue and tele <= 0.0 and float(getattr(target, "ai_telegraph", 0.0)) > 0.0:
            inc_skill = str(getattr(target, "ai_pending_skill", ""))
            if inc_skill:
                ctr = tactical_combat.plan_tactical_counter(actor, target, inc_skill, dist)
                if ctr.action != "none":
                    actor._active_counter = ctr
                    actor._tactical_state = ctr.action
                    actor._tactical_tag = ctr.label_zh
                    actor._tactical_active_timer = 0.90
                    actor._tactical_counter_cd = 2.60
                    # Lateral flash-step perpendicular to incoming attack vector
                    if ctr.dash_lateral > 0.0:
                        side = 1.0 if ((hash(actor.identifier) + int(getattr(actor, "ai_cast_count", 0))) % 2 == 0) else -1.0
                        _move_actor(game, actor, -uz * side * ctr.dash_lateral, ux * side * ctr.dash_lateral)
                    actor.ai_cooldown = max(float(getattr(actor, "ai_cooldown", 0.0)), 0.35)
                    events.append(f"{actor.identifier}:tactical_counter:{ctr.action}:{inc_skill}")
                    tactical_combat.record_tactical_event(
                        game,
                        f"READ: {actor.preset} read {target.preset}'s [{inc_skill}] -> {ctr.action}",
                        kind="read",
                    )
                    continue

        # If this actor just got countered (Recovery-Open / 破绽), hold off new attacks briefly so defender can punish!
        if tele <= 0.0 and float(getattr(actor, "_tactical_recovery_open", 0.0)) > 0.0:
            continue
        if tele > 0.0:
            tele = max(0.0, tele - dt)
            actor.ai_telegraph = tele
            if tele <= 0.0:
                skill = getattr(actor, "ai_pending_skill", "") or _pick_skill(actor, target, profile, game=game)
                if not skill:
                    continue
                if actor.preset in ("yuta_okkotsu", "rika"):
                    import yuta_combat
                    ok = yuta_combat.ai_release(game, actor, target, skill)
                    actor.ai_pending_skill = ""
                    actor.ai_cooldown = profile.attack_cooldown if ok else .33
                    actor.ai_cast_count += int(ok)
                    events.append(f"{actor.identifier}:{skill}:{target.identifier}:{'release' if ok else 'cancel'}")
                    continue
                if contextual_style and float(getattr(actor, "domain_burnout", 0)) > 0:
                    from shinjuku_duel import INNATE_CT_SKILLS
                    if skill in INNATE_CT_SKILLS:
                        actor.ai_pending_skill = ""
                        actor.ai_cooldown = max(actor.ai_cooldown, .35)
                        events.append(f"{actor.identifier}:cast_cancelled:{skill}:burnout")
                        continue
                if actor.preset == "ryomen_sukuna" and skill in ("summon_mahoraga", "summon_agito"):
                    # Recovery, burnout or another summon can invalidate a
                    # legal start before the cast dispatches its spawn hook.
                    from shinjuku_duel import release_shadow, ten_shadows_status
                    kind = skill.removeprefix("summon_")
                    shadow = release_shadow(game, actor, kind, target)
                    actor.ai_pending_skill = ""
                    if shadow is None:
                        gate = ten_shadows_status(actor, int(getattr(game, "battle_phase", 2)), game)[kind]
                        actor.ai_cooldown = .35
                        events.append(f"{actor.identifier}:summon_cancelled:{skill}:{gate['state']}")
                    else:
                        actor.ai_cast_count += 1
                        actor._chant_hud_release = (skill, actor.ai_cast_count)
                        actor.ai_cooldown = profile.attack_cooldown
                        events.append(f"{actor.identifier}:{skill}:{shadow.identifier}")
                    continue  # spawning allies is not a damaging hit against the foe
                if skill == "melee_strike":
                    from melee_combos import ai_melee_can_reach, resolve_melee_contact
                    actor.ai_pending_skill = ""
                    if not ai_melee_can_reach(game, actor, target):
                        actor.ai_cooldown = .35
                        events.append(f"{actor.identifier}:melee_out_of_reach:{skill}")
                        continue
                    immunity = getattr(game, "_invincible_until", {})
                    result = resolve_melee_contact(
                        game, actor, target, _actor_pos(target), origin=_actor_pos(actor),
                        director=getattr(game, "_anime_director", None), lethal=True,
                        invulnerable=float(getattr(game, "elapsed", 0.0)) < immunity.get(target.identifier, 0.0),
                    )
                    if not result["ok"]:
                        actor.ai_cooldown = .35
                        continue
                    actor.ai_cast_count += 1
                    actor.ai_cooldown = profile.attack_cooldown
                    events.append(f"{actor.identifier}:melee_strike:{target.identifier}:{result['damage']}")
                    continue
                contact_skill = skill == "cleave" or (profile.seek_touch and skill in ("domain_amplification", "black_flash"))
                if skill == "cleave":
                    cast_id = getattr(actor, "_cleave_ai_windup_id", f"{actor.identifier}:{actor.ai_cast_count}:cleave")
                    mark_cleave_release(game, actor, cast_id)
                if (contact_skill and not cleave_can_reach(game, actor, target)) or (
                    contextual_style and skill in (
                        "arcane_impact", "spatial_slash", "black_flash",
                        "domain_amplification", "agito_serpent_lash",
                    ) and math.dist(_actor_pos(actor), _actor_pos(target)) > 14.0
                ):
                    if skill == "cleave" and not cleave_can_reach(game, actor, target):
                        scene_skills.try_touch_surface(game, actor, target)
                    actor.ai_pending_skill = ""
                    actor.ai_cooldown = 0.35
                    events.append(f"{actor.identifier}:melee_out_of_reach:{skill}")
                    continue
                spec = domain_engine.get_actor_domain_spec(actor, game)
                if dm is not None and spec is not None and skill == spec.domain_id:
                    inst = dm.expand(game, actor, spec)
                    actor.ai_cooldown = profile.attack_cooldown
                    actor.ai_pending_skill = ""
                    if inst is not None:
                        actor.ai_cast_count = int(getattr(actor, "ai_cast_count", 0)) + 1
                        actor._chant_hud_release = (skill, actor.ai_cast_count)
                        events.append(f"{actor.identifier}:domain_expand:{skill}")
                    continue
                locked_world_slash = (
                    actor.preset == "ryomen_sukuna" and target.preset == "gojo_satoru"
                    and skill == "world_cutting_slash"
                )
                if actor.preset == "ryomen_sukuna" and skill == "world_cutting_slash":
                    from shinjuku_duel import world_slash_ready
                    if (feel is None or not world_slash_ready(actor, target)
                            or (locked_world_slash and getattr(actor, "_duel_slash_target_id", "") != target.identifier)):
                        actor.ai_pending_skill = ""
                        actor.ai_cooldown = 0.35
                        continue
                loadout = getattr(actor, "_vector_loadout", None)
                plan = loadout.find_carrier(skill) if loadout is not None else None
                dmg = 0.
                if feel is not None and skill in combat_feel.PROJECTILE_VISUALS and (plan or dist >= 16.0 or locked_world_slash or skill in ("dismantle", "fuga_flame")):
                    base_dmg, _dt, dest_mode, dest_r, dest_str = SKILL_DAMAGE_PROFILE.get(
                        skill, (48.0, "impact", "blast", 5.5, 1.15)
                    )
                    shot_point = furnace_cast_point if skill == "fuga_flame" else _actor_pos
                    origin = shot_point(actor)
                    aim = shot_point(target)
                    if locked_world_slash:
                        # Aim was captured before the tell. No reacquisition after Blue moves.
                        aim = tuple(x + d for x, d in zip(origin, actor._duel_slash_vector))
                    if plan:
                        if float(getattr(actor, "domain_burnout", 0.0)) > 0.0 or not loadout.reserve(plan, float(getattr(game, "elapsed", 0.0))):
                            actor.ai_pending_skill = ""
                            actor.ai_cooldown = 0.35
                            events.append(f"{actor.identifier}:loadout_unavailable:{skill}")
                            continue
                        feel.spawn_cast_plan(actor, plan, origin, aim, power=base_dmg, dest_mode=dest_mode,
                                             dest_radius=dest_r, strength=dest_str)
                    else:
                        feel.spawn_projectile(
                            actor.identifier, getattr(actor, "faction", "hostile"), skill, origin, aim,
                            power=base_dmg, dest_mode=dest_mode, dest_radius=dest_r, strength=dest_str,
                        )
                    actor.ai_cast_count = int(getattr(actor, "ai_cast_count", 0)) + 1
                    actor.ai_cooldown = profile.attack_cooldown
                    actor.ai_pending_skill = ""
                    events.append(f"{actor.identifier}:proj_launch:{skill}:{target.identifier}")
                else:
                    dmg = _apply_damage_to_actor(game, actor, target, skill, profile)
                    actor.ai_cast_count = int(getattr(actor, "ai_cast_count", 0)) + 1
                    actor.ai_cooldown = profile.attack_cooldown
                    actor.ai_pending_skill = ""
                    events.append(f"{actor.identifier}:{skill}:{target.identifier}:{dmg:.0f}")
                if actor.preset == "ryomen_sukuna" and target.preset == "gojo_satoru":
                    from shinjuku_duel import record_completed_duel_skill
                    record_completed_duel_skill(actor, target, skill)
                if actor.preset in ("mahoraga", "merged_beast_agito"):
                    point = slash_release_point(target, metric_height=getattr(game, "_metric_height", None))
                    actor_cues.release(game, actor, skill, point=point, amount=dmg, recovery=.54)
                elif skill in ("dismantle", "world_cutting_slash"):
                    actor_cues.release(game, actor, skill, recovery=.65 if locked_world_slash else .42)
                actor._chant_hud_release = (skill, actor.ai_cast_count)
            continue

        if (contextual_style and duel_roof_routes.step(
                game, actor, target, dist, dt, now, events, _move_actor)):
            continue

        if _space_while_recovering(game, actor, target, profile, dt):
            if not getattr(actor, "_resetting_spacing", False):
                tactical_combat.record_tactical_event(game, f"{actor.identifier} 拉开距离等待术式恢复", kind="reset_spacing")
            actor._resetting_spacing = True
            continue
        actor._resetting_spacing = False

        # 1) Opening Long-Range Ambush Snipe (e.g. Gojo 200% Hollow Purple from beyond enemy vision!)
        if (
            profile.snipe_skill
            and (not contextual_style or float(getattr(actor, "domain_burnout", 0.0)) <= 0.0)
            and not getattr(actor, "_opening_snipe_used", False)
            and actor.ai_cooldown <= 0.0
            and 24.0 <= dist <= profile.snipe_range
        ):
            actor._opening_snipe_used = True
            actor._committed_ai_target = (profile.snipe_skill, target.identifier)
            actor.ai_pending_skill = profile.snipe_skill
            actor.ai_telegraph = max(0.30, profile.telegraph_time * 0.85)
            events.append(f"{actor.identifier}:ambush_snipe:{profile.snipe_skill}")
            continue

        # 2) Tactical Self-Preservation Movement: Kiting (ranged) vs Gap-Close Dash (melee)!
        speed = profile.move_speed * (2.15 if dist > 18.0 else 1.55) * float(getattr(actor, "speed", 1.0))
        actor._dash_cd = max(0.0, float(getattr(actor, "_dash_cd", 0.0)) - dt)
        has_ranged = bool(profile.ranged_skills)

        if not contextual_style and _try_rooftop_kiting_tactic(game, actor, target, dist, dt, events):
            continue
        if not contextual_style or (presses_forward and int(getattr(game, "battle_phase", 2)) >= 2):
            _try_building_combat_tactic(game, actor, target, dist, dt, events)
        blocked_wall = False
        sign = 1.0 if (hash(actor.identifier) % 2 == 0) else -1.0
        # Keep navigation independent of player input and the director. Do
        # not let a shared run speed turn the chase into a permanent draw.
        street = (getattr(getattr(game, 'scene_blueprint', None), 'unit_system', '') == 'metre'
                  and getattr(getattr(game, 'collision', None), 'vector_buildings', None) is not None)
        nav = getattr(actor, '_street_pursuit', None) if street else None
        if street and (nav is None or nav.target_id != target.identifier):
            nav = actor._street_pursuit = Pursuit(target.identifier, side=sign)
        steering = None
        retreat = has_ranged and not presses_forward and dist < profile.preferred_range * .72
        touch_goal = None
        if profile.seek_touch and getattr(game, "_metric_height", None) is not None:
            # A touch fighter wants to exchange blows, not orbit at maximum
            # cast range. This is only a steering goal, never a separation
            # constraint. The player can still walk all the way to contact.
            body = actor_body_contact.contact_radius(game, actor, target)
            if body:
                touch_goal = body + .35
        chase_range = profile.preferred_range + 1.5
        if profile.seek_touch:
            chase_range = touch_goal or _touch_radius(actor, target, game=game) - .15
        if nav is not None:
            sign = nav.side
            chasing = not retreat and dist > chase_range
            speed *= nav.pressure(now, dist, target.anchor, chasing)
            if nav.turns:
                steering = nav.steer(now, actor.anchor, target.anchor, speed * dt,
                                     vertical_traversal.sweep_for(game, actor))
        if steering is not None:
            blocked_wall = _move_actor(game, actor, *steering)
        elif retreat and nav is not None and now < nav.flank_until:
            blocked_wall = _move_actor(game, actor, -uz * sign * speed * dt, ux * sign * speed * dt)
        elif retreat:
            # Self-preservation kiting: backpedal away from melee rush while poking from safety!
            blocked_wall = _move_actor(game, actor, -ux * speed * 0.92 * dt, -uz * speed * 0.92 * dt)
        elif (not has_ranged or presses_forward) and profile.has_gap_closer and dist > profile.preferred_range + 4.5 and actor._dash_cd <= 0.0:
            # Pure melee gap-closer dash: burst lunge across the arena to punish kiting!
            dash_step = min(dist - profile.preferred_range * 0.6, 10.5)
            blocked_wall = _move_actor(game, actor, ux * dash_step, uz * dash_step)
            # This step is horizontal; airborne maneuvers require legal purchase.
            actor._dash_cd = profile.dash_cooldown
            events.append(f"{actor.identifier}:gap_close_dash:{target.identifier}")
        elif touch_goal is not None and dist <= profile.preferred_range + 1.5:
            # Cap the last step and the angular speed of ordinary footwork.
            # Running sideways at 12.4 m/s around two touching bodies used
            # to circle at ~17 rad/s. Leave actual evasive bursts untouched.
            if dist > touch_goal + .05:
                step = min(speed * dt, dist - touch_goal)
                blocked_wall = _move_actor(game, actor, ux * step, uz * step)
            elif .35 < actor.ai_cooldown % .9 <= .55:
                # Take a short lateral step between planted guard beats.
                # Endless orbit makes even a held forward walk spiral past.
                step = min(speed * .50, 2., dist * 1.2) * dt * sign
                blocked_wall = _move_actor(game, actor, -uz * step, ux * step)
        elif profile.seek_touch and dist <= profile.preferred_range + 1.5 and (
            abs(_actor_pos(actor)[1] - _actor_pos(target)[1]) < _touch_radius(actor, target, game=game)
            and math.dist(_actor_pos(actor), _actor_pos(target)) > chase_range
        ):
            # Close the last gap rather than circling just outside reach.
            # Expensive occlusion is checked on intent and release, not each step.
            blocked_wall = _move_actor(game, actor, ux * speed * dt, uz * speed * dt)
        elif dist > profile.preferred_range + 1.5:
            blocked_wall = _move_actor(game, actor, ux * speed * dt, uz * speed * dt)
        else:
            blocked_wall = _move_actor(game, actor, -uz * sign * speed * 0.50 * dt, ux * sign * speed * 0.50 * dt)

        if blocked_wall:
            if nav is not None:
                # Touching a facade is not a request to jump. Prefer walking
                # through an opening, including a detour away from the target.
                # Only pursue an elevated opponent vertically, not a street
                # target hidden behind a tower.
                if retreat:
                    nav.flank_until = now + .38
                nav.side *= -1.
                dy = target.base_y - actor.base_y
                if (not nav.turns and 3. < dy < 20. and now >= nav.next_vault
                        and (not nav.last_vault_from or math.dist(actor.anchor, nav.last_vault_from) > 3.)
                        and not getattr(actor, "_traverse_in_air", False)):
                    nav.next_vault = now + 3.5
                    wall_mode, _ = vertical_traversal.launch(game, actor, (ux, uz), wall_only=True)
                    if wall_mode:
                        nav.last_vault_from = actor.anchor
                        events.append(f"{actor.identifier}:wall_kick")
                if not getattr(actor, "_traverse_in_air", False) and now >= nav.next_plan:
                    sweep = vertical_traversal.sweep_for(game, actor)
                    # Navigation is advisory. The actual step still checks the
                    # complete map boundary, terrain, bodies and live vectors.
                    if sweep is not None and (dist >= 60. or sweep._vector_limit(actor.anchor, target.anchor) < 1.):
                        nav.plan(now, actor.anchor, target.anchor, sweep)
                    else:
                        nav.next_plan = now + .25
                        nav.turns.clear()
            else:
                # Parkour Wall-Kick Vault (R49): kick off the building facade and flank around!
                wall_mode, _ = vertical_traversal.launch(game, actor, (ux,uz), wall_only=True)
                _move_actor(game, actor, -uz * sign * 2.4, ux * sign * 2.4)
                _vre_pk = getattr(game, "vector_rule_engine", None)
                if wall_mode and _vre_pk is not None and hasattr(_vre_pk, "record_rule"):
                    _vre_pk.record_rule("R49", f"{actor.preset.upper()} 墙面蹬踏跃迁绕侧", outcome="wall_kick", dom=1.2, elapsed=float(getattr(game, "elapsed", 0.0)), cooldown=1.8)
                if wall_mode:
                    events.append(f"{actor.identifier}:wall_kick")

        # 2.5) Update 4-Stage Battle Phase Director (universal across any boss duel)
        _combatants = [a for a in all_actors if a.alive and getattr(a, "roster_visible", True) and getattr(a, "max_hp", 0.0) >= 400.0]
        if len(_combatants) >= 2:
            _min_ratio = min(a.hp / max(1.0, a.max_hp) for a in _combatants)
            _has_summons = any(a.preset in ("mahoraga", "merged_beast_agito") for a in _combatants)
            _duelist = next((a for a in _combatants if a.preset == "ryomen_sukuna"), None)
            _allied_summons = {a.preset for a in _combatants if _duelist is not None and a.faction == _duelist.faction}
            _three_on_one = {"mahoraga", "merged_beast_agito"}.issubset(_allied_summons) and any(
                a.preset == "gojo_satoru" and a.faction != _duelist.faction for a in _combatants
            )
            _elapsed_t = float(getattr(game, "elapsed", 0.0))
            if _min_ratio <= 0.35:
                _phase, _plabel = 4, "PHASE 4: FINAL CLIMAX"
            elif _has_summons or _min_ratio <= 0.62:
                _phase, _plabel = 3, "PHASE 3: TEN SHADOWS 3v1" if _three_on_one else "PHASE 3: TACTICAL PRESSURE"
            elif _min_ratio <= 0.86 or _elapsed_t >= 4.2 or not getattr(game, "duel_preset", None):
                _phase, _plabel = 2, "PHASE 2: DOMAIN WARFARE"
            else:
                _phase, _plabel = 1, "PHASE 1: OPENING CLASH"
            if _phase == 3 and int(getattr(game, "battle_phase", 0)) == 3:
                game.battle_phase_label = _plabel
            if _phase > int(getattr(game, "battle_phase", 0)):
                game.battle_phase = _phase
                game.battle_phase_label = _plabel
                if _phase >= 2 and hasattr(game, "_set_message"):
                    game._set_message(f"=== {_plabel} ===", 3.0)
        _cur_phase = int(getattr(game, "battle_phase", 2))

        # 4) Skill selection: prefer ranged poke when kiting at distance!
        max_cast_dist = max(profile.preferred_range + 14.0, profile.snipe_range * 0.65 if has_ranged else 18.0)
        if actor.ai_cooldown <= 0.0 and dist <= max_cast_dist:
            picked = _pick_skill(actor, target, profile, game=game)
            if not picked:
                continue
            if (
                not contextual_style and has_ranged
                and dist > profile.preferred_range * 1.15
                and picked not in ("summon_mahoraga", "summon_agito", "unlimited_purple", "world_cutting_slash")
                and picked not in profile.ranged_skills
            ):
                picked = profile.ranged_skills[int(getattr(actor, "ai_cast_count", 0)) % len(profile.ranged_skills)]
            if _cur_phase == 1 and picked in ("hollow_purple", "unlimited_purple", "fuga_flame", "world_cutting_slash", "malevolent_shrine", "unlimited_void"):
                _basic_pool = [s for s in profile.skills if s not in ("hollow_purple", "unlimited_purple", "fuga_flame", "world_cutting_slash", "malevolent_shrine", "unlimited_void")]
                if _basic_pool:
                    picked = _basic_pool[int(getattr(actor, "ai_cast_count", 0)) % len(_basic_pool)]
            if actor.preset == "ryomen_sukuna" and target.preset == "gojo_satoru" and picked == "world_cutting_slash":
                actor._duel_slash_target_id = target.identifier
                actor._duel_slash_vector = tuple(b - a for a, b in zip(_actor_pos(actor), _actor_pos(target)))
            actor._committed_ai_target = (picked, target.identifier)
            if picked == "cleave":
                actor._cleave_ai_windup_id = f"{actor.identifier}:ai-cleave:{round(now * 1000)}"
            actor.ai_pending_skill = picked
            actor.ai_telegraph = profile.telegraph_time
            if actor.preset == "yuta_okkotsu" and picked == "pair_beam":
                import yuta_combat
                beam = yuta_combat.coordinate_beam(game, actor)
                if beam is None:
                    actor.ai_pending_skill, actor.ai_telegraph = "", 0.
                    actor._committed_ai_target = None
                else:
                    actor.ai_telegraph = beam.due - beam.start

    combat_feel.step_actor_animations(game, dt, float(getattr(game, "elapsed", 0.0)))
    _separate_overlapping_actors(game, all_actors)
    return events


def active_duel_pair(game):
    """Return (actor_a, actor_b) if two opposing Bosses are actively dueling, for HUD VS display."""
    if not hasattr(game, "roster"):
        return None
    actors = list(game.roster.actors.values())
    by_id = {a.identifier: a for a in actors}
    for a in actors:
        tid = getattr(a, "ai_target_id", "")
        if a.alive and tid and tid in by_id and by_id[tid].alive:
            return (a, by_id[tid])
    return None
