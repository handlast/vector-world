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
from dataclasses import dataclass

import numpy as np

import combat_feel
import domain_engine
import tactical_combat
import sound_fx
import scene_destruction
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
    "sukuna_vessel": "domain_master",
    "abyss_seraph": "domain_master",
    "merlin_archmage": "caster",
    "mirror_phantom": "caster",
    "thrall": "skirmisher",
}

SKILL_DAMAGE_PROFILE = {
    "magic_missile":     (28.0, "impact", "blast", 3.0, .80),
    "arcane_impact":     (42.0, "impact", "blast", 5.2, 1.15),
    "spatial_slash":     (48.0, "slash",  "shred", 5.5, 1.15),
    "reversal_red":      (58.0, "force",  "blast", 6.8, 1.35),
    "dismantle":         (36.0, "slash",  "shred", 6.2, 1.10),
    "cleave":            (54.0, "slash",  "shred", 5.8, 1.30),
    "fuga_flame":        (82.0, "fire",   "blast", scene_destruction.CITY_BLOCK_CENTER_TO_CORNER_M, 1.55),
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


# Voxel humanoid stature in the arena's shared units (5.844 / 1.8 per metre).
# Legacy center_height belongs to the old collision/model and is above these heads.
_VOXEL_DUELIST_STATURE = {"ryomen_sukuna": 1.87, "gojo_satoru": 1.90}


def slash_release_point(actor):
    """Hand/chest plane at the actor's authoritative support height."""
    height = _VOXEL_DUELIST_STATURE.get(getattr(actor, "preset", ""))
    if height is None:
        return _actor_pos(actor)
    x, z = actor.anchor
    y = float(actor.base_y) + height * (5.844 / 1.8) * float(actor.size) * 0.61
    return (float(x), y, float(z))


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


def _move_actor(game, actor, dx: float, dz: float, *, allow_wall_pass: bool = False) -> bool:
    """Translate an actor's anchor and rasterizer glyphs with swept sliding collision & soft leash.
    Returns True if the intended path hit an intact structure (so AI can parkour/vault)."""
    dist = math.hypot(dx, dz)
    if dist < 1e-5:
        return False
    if not allow_wall_pass and dist > 1.5:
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
    # Universal arena soft-leash inside WORLD_LIMIT (99m)
    arena_c = getattr(getattr(game, "world", None), "shrine", (0.0, -4.0))
    acx, acz = float(arena_c[0]), float(arena_c[1])
    rx, rz = nx - acx, nz - acz
    rdist = math.hypot(rx, rz)
    max_r = 95.0
    if rdist > max_r:
        scale = max_r / rdist
        nx, nz = acx + rx * scale, acz + rz * scale

    hit_wall = False
    coll = getattr(game, "collision", None)
    cur_y = float(getattr(actor, "base_y", 0.0))
    _blk = (lambda x_, z_: coll.blocked_3d(x_, cur_y, z_)) if (coll is not None and hasattr(coll, "blocked_3d")) else (lambda x_, z_: coll.blocked(x_, z_))
    if not allow_wall_pass and coll is not None and _blk(nx, nz):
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
        if coll is not None and coll.blocked(target_x, target_z):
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
        penalty = 0.08 if dtype in immune else 1.0
        # Prefer domain/ultimate when below 70% HP
        hp_ratio = actor.hp / max(1.0, actor.max_hp)
        ult_bonus = 1.65 if (sk in ("malevolent_shrine", "hollow_purple", "fuga_flame", "starfall_meteor") and hp_ratio < 0.72) else 1.0
        candidates.append((dmg * penalty * ult_bonus, sk))
    # Rotate deterministically among top skills to keep fights varied & dramatic
    candidates.sort(key=lambda item: item[0], reverse=True)
    cast_n = int(getattr(actor, "ai_cast_count", 0))
    top_pool = [sk for _, sk in candidates[: min(2, len(candidates))]]
    return top_pool[cast_n % len(top_pool)]


def _apply_damage_to_actor(game, attacker, target, skill_name: str, profile: AIProfile, *, cast_plan=None, power_scale=1.0, loadout_cast_id="", impact=None, slash_charge=None, body_attachment=False, **_) -> float:
    """Apply damage, adaptation wheel progression, knockback impulse, and VFX/destruction."""
    if skill_name == "cleave" and body_attachment is False:
        # Legacy AI/lock-on casts still need a real short contact for their
        # cosmetic wound. Do this before damage can kill/move the recipient.
        import cleave_body_marks
        start, aim = slash_release_point(attacker), cleave_body_marks.chest_target(target)
        distance = math.dist(start, aim)
        limit = min(1., 3.5 / max(.001, distance))
        end = tuple(a+(b-a)*limit for a,b in zip(start, aim))
        body_attachment = cleave_body_marks.ordinary_attachment(
            game, attacker, target, start, end, .12, are_factions_hostile,
        )
    elif (skill_name == "dismantle" and body_attachment is False and impact is None
          and getattr(game, "roster", None) is not None):
        # The close AI path has no projectile object. Use its authored release
        # line, never an artificial impact-to-target ray after adjudication.
        import cleave_body_marks
        start, aim = slash_release_point(attacker), slash_release_point(target)
        distance = math.dist(start, aim)
        limit = min(1., 16. / max(.001, distance))  # farther AI casts launch a projectile
        end = tuple(a + (b - a) * limit for a, b in zip(start, aim))
        body_attachment = cleave_body_marks.dismantle_attachment(
            game, attacker, target, start, end, .65, are_factions_hostile,
        )
    base_dmg, dtype, dest_mode, dest_r, dest_str = SKILL_DAMAGE_PROFILE.get(
        skill_name, (40.0, "impact", "blast", 5.5, 1.1)
    )
    base_dmg *= max(0.0, float(power_scale))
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
    u_verdict = universal_combat_rules.evaluate_universal_combat_hit(game, attacker, target, skill_name)
    base_dmg *= float(u_verdict.damage_mult)
    if u_verdict.cost_exchange_hp > 0.0 and getattr(attacker, "alive", True):
        attacker.hp = max(1.0, float(attacker.hp) - float(u_verdict.cost_exchange_hp))
    if u_verdict.note and not hook_msg:
        hook_msg = u_verdict.note
    # Canonical Mahoraga Wheel: progressive resistance (0% -> 35% -> 65% -> 85% -> 100% immune),
    # AND every wheel spin triggers instant regeneration of missing HP unless obliterated by a huge unadapted burst!
    wheel_healed = 0.0
    if target.preset == "mahoraga":
        if dtype in target.adaptation_immune:
            applied = 0.0
            # Even adapted hits keep the wheel humming & top off minor scratches
            wheel_healed = min(target.max_hp - target.hp, target.max_hp * 0.12)
            target.hp += wheel_healed
        else:
            prior_stacks = target.adaptation_stacks.get(dtype, 0)
            resist_curve = (1.0, 0.65, 0.35, 0.15)
            applied = base_dmg * resist_curve[min(3, prior_stacks)]
            # Only unadapted obliteration finishers (unlimited_purple / fuga_flame / world_cutting_slash) bypass emergency wheel regen
            is_obliteration = skill_name in ("unlimited_purple", "fuga_flame", "world_cutting_slash") and prior_stacks == 0
            if not is_obliteration:
                stacks = prior_stacks + 1
                target.adaptation_stacks[dtype] = stacks
                target.adaptation_wheel_angle = getattr(target, "adaptation_wheel_angle", 0.0) + math.pi * 0.25
                if stacks >= 4:
                    target.adaptation_immune.add(dtype)
                    # Pass offensive adaptation blueprint to allied Sukuna!
                    for ally in game.roster.actors.values():
                        if getattr(ally, "preset", "") == "ryomen_sukuna" and not are_factions_hostile(target.faction, ally.faction):
                            ally._world_slash_unlocked = True
    else:
        applied = base_dmg

    # Universal Tactical Combat Arbitration:
    # 1) Overwhelming Power-Scale Check -> bypass counterplay & instant-kill!
    arb = tactical_combat.evaluate_power_scale(attacker, target, skill_name)
    overwhelming_kill = False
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
            applied *= float(active_ctr.damage_mult)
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

    # Canonical Mahoraga Wheel-Turn Regeneration: if not vaporized, spinning the wheel regenerates 45% missing HP!
    if target.preset == "mahoraga" and target.alive and actual > 0.0:
        is_oblit = skill_name in ("unlimited_purple", "fuga_flame", "world_cutting_slash") and target.adaptation_stacks.get(dtype, 0) <= 1
        if not is_oblit:
            regen = min(target.max_hp - target.hp, (target.max_hp - target.hp) * 0.48 + 75.0)
            target.hp = min(target.max_hp, target.hp + regen)
            sound_fx.play("wheel_klang")
            if not hook_msg:
                hook_msg = f"KLANG! 魔虚罗转动法轮适应 [{dtype}] 并瞬间再生 +{regen:.0f} HP！"

    if cast_plan is not None and hasattr(getattr(game, "combat_feel", None), "loadout_impacts"):
        feel = game.combat_feel
        feel.loadout_impact_seq += 1
        feel.loadout_impacts.append({
            "seq": feel.loadout_impact_seq,
            "cast_id": loadout_cast_id,
            "carrier": skill_name,
            "caster": attacker.identifier,
            "target": target.identifier,
            "damage": round(actual, 3),
            "payloads": [
                {
                    "attribute": payload.attribute,
                    "phenomenon": payload.phenomenon,
                    "damage": round(actual * payload.share, 3),
                }
                for payload in cast_plan.payloads
            ],
        })

    register_aggro(target, attacker.identifier, actual + 25.0)
    attacker._strike_timer = 0.28
    attacker._combo_step = int(getattr(attacker, '_combo_step', 0)) + 1
    if actual > 0.0:
        target._recoil_timer = 0.22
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
    is_mega_launch = not blue_pull and (applied >= 52.0 or skill_name in ("black_flash", "reversal_red", "hollow_purple", "unlimited_purple", "fuga_flame", "world_cutting_slash"))
    if actual > 0.0 and skill_name == "reversal_red":
        target.stagger_remaining = max(float(target.stagger_remaining), 0.9)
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
    if not blue_pull or actual > 0.0:
        target.knockback_vel = [ux_kb * kb, uz_kb * kb]

    # Trigger real universal environment destruction at impact point!
    if slash_charge is None:
        scene_destruction.destroy(game, dest_mode, (tx, max(1.0, ty * 0.5), tz), dest_r, strength=dest_str)
    # Super-long skill ray-carving: Dismantle / World Slash / Purple / Red / Fuga slice straight through background skyscrapers!
    if slash_charge is None and skill_name in ("dismantle", "world_cutting_slash", "hollow_purple", "unlimited_purple", "reversal_red", "fuga_flame"):
        ray_mode = "shred" if skill_name in ("dismantle", "world_cutting_slash") else "erase"
        ray_r = 9.5 if skill_name in ("world_cutting_slash", "unlimited_purple", "hollow_purple") else 6.8
        ray_hit_total = 0
        for step_d in (18.0, 34.0, 50.0, 68.0, 84.0):
            rx = ax + ux_kb * step_d
            rz = az + uz_kb * step_d
            ray_hit_total += scene_destruction.destroy(game, ray_mode, (rx, 14.0, rz), ray_r, strength=2.2)
        if ray_hit_total >= 12:
            _vre2 = getattr(game, "vector_rule_engine", None)
            if _vre2 is not None and hasattr(_vre2, "record_rule"):
                _vre2.record_rule(
                    "R24",
                    f"超长技能贯通大楼 · {skill_name} 斩碎 {ray_hit_total} 建筑向量",
                    outcome="collapse",
                    dom=2.2,
                    elapsed=float(getattr(game, "elapsed", 0.0)),
                    cooldown=0.8,
                )
    # Environmental Debris Throw (R26): hurl massive concrete skyscraper rubble at opponent!
    if slash_charge is None and int(getattr(attacker, "ai_cast_count", 0)) % 3 == 2 and getattr(game, "combat_feel", None) is not None:
        _feel_env = game.combat_feel
        if hasattr(_feel_env, "spawn_projectile"):
            _feel_env.spawn_projectile(
                owner_id=attacker.identifier,
                faction=getattr(attacker, "faction", "hostile"),
                skill_name="debris_throw",
                origin=(ax + ux_kb * 2.5, 4.2, az + uz_kb * 2.5),
                target_pos=(tx, 2.5, tz),
                power=34.0,
                dest_mode="crater",
                dest_radius=6.5,
                strength=1.55,
            )
            _vre3 = getattr(game, "vector_rule_engine", None)
            if _vre3 is not None and hasattr(_vre3, "record_rule"):
                _vre3.record_rule(
                    "R26",
                    f"场景建筑投掷 · {attacker.preset[:8]} 掀飞摩天楼残骸砸击",
                    outcome="collapse",
                    dom=1.6,
                    elapsed=float(getattr(game, "elapsed", 0.0)),
                    cooldown=1.5,
                )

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
        cam_pos = getattr(getattr(game, "camera", None), "position", None)
        tpos = (tx, ty + 2.8, tz)
        # Typed, damage-confirmed cuts replace the legacy decorative laser cards.
        native_cut = skill_name in ("dismantle", "cleave")
        if native_cut and actual > 0 and hasattr(feel, "observe_skill_contact"):
            origin, center = _actor_pos(attacker), _actor_pos(target)
            point, direction = impact if impact is not None else (
                center, tuple(b - a for a, b in zip(origin, center)),
            )
            shape = {}
            if body_attachment:
                _, point, shape = body_attachment
            feel.observe_skill_contact(skill_name, "actor_hit", point=point, direction=direction,
                                       actor_id=attacker.identifier, target_id=target.identifier, damage=actual,
                                       charge=slash_charge or 0.0, **shape)
        if not native_cut and hasattr(feel, "spawn_slash_arc"):
            arc_col = "#00f5ff" if getattr(attacker, "faction", "") == "team_a" else "#ff2a6d"
            if skill_name in ("black_flash", "world_cutting_slash"):
                arc_col = "#ffffff"
            elif "fuga" in skill_name:
                arc_col = "#ffae42"
            game.combat_feel.spawn_slash_arc(_actor_pos(attacker), _actor_pos(target), color=arc_col, combo_step=int(getattr(attacker, "_combo_step", 0)))
        if skill_name in ("black_flash", "unlimited_purple", "world_cutting_slash", "fuga_flame") or actual >= 70.0:
            feel.trigger_hitstop(
                0.085 if actual >= 100.0 else 0.055,
                kind="black_flash" if skill_name == "black_flash" and actual > 0.0 else "impact",
            )
            feel.trigger_shake(1.1 if actual >= 100.0 else 0.65, 0.32, origin=tpos, cam_pos=cam_pos)
            label = f"BLACK FLASH! -{actual:.0f}" if skill_name == "black_flash" else f"{skill_name.upper()} -{actual:.0f}"
            feel.spawn_text(tpos, label, "#ff6878" if skill_name == "black_flash" else "#ffe680", duration=1.3)
            sound_fx.play("black_flash" if skill_name == "black_flash" else ("fuga" if skill_name in ("fuga_flame", "unlimited_purple", "hollow_purple") else "slash"))
        elif actual <= 0.1 and target.preset == "mahoraga":
            feel.spawn_text(tpos, "IMMUNE (ADAPTED)", "#ffd85c", duration=1.0)
        elif actual > 0.0:
            feel.trigger_shake(0.32, 0.16, origin=tpos, cam_pos=cam_pos)
            feel.spawn_text(tpos, f"-{actual:.0f}", "#ffffff", duration=0.85)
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
        actor.knockback_vel = [0.0, 0.0]
        start = getattr(actor, "_knockback_start", None)
        if start is not None:
            actor._knockback_landing = {
                "pos": [float(actor.anchor[0]), float(actor.base_y), float(actor.anchor[1])],
                "distance": round(math.dist((start[0], start[2]), actor.anchor), 3),
                "elapsed": round(float(getattr(game, "elapsed", 0.0)), 3),
            }
        return

    step_x, step_z = vx * dt, vz * dt
    ax, az = actor.anchor
    nx, nz = ax + step_x, az + step_z

    # Check if knocked-back actor slammed into a skyscraper -> PLOW STRAIGHT THROUGH & COLLAPSE IT!
    collision = getattr(game, "collision", None)
    cur_y = float(getattr(actor, "base_y", 0.0))
    radius = 0.55 * max(1.0, float(actor.size))
    body_height = max(3.4 * float(actor.size), 2.0 * float(actor.center_height))
    contact = None
    if collision is not None and speed >= 10.0 and hasattr(collision, "first_blocked_contact"):
        contact = collision.first_blocked_contact(
            (ax, az), (nx, nz), cur_y,
            radius=radius, height=body_height, structural_only=True,
        )
    _kb_blocked = contact is not None
    if collision is not None and speed >= 10.0 and _kb_blocked:
        contact_x, contact_z = contact["contact"] if contact is not None else (nx, nz)
        impact_pos = (contact_x, cur_y + 3.2, contact_z)
        breached_before = set(getattr(collision, "breached_colliders", set()))
        destroyed = scene_destruction.destroy(game, "blast", impact_pos, 9.8, strength=2.35)
        pens = int(getattr(actor, "_slam_penetrations", 0))
        if hasattr(collision, "breach_colliders_near"):
            collision.breach_colliders_near(contact_x, contact_z, 8.0)
        breached_after = set(getattr(collision, "breached_colliders", set()))
        opened = int(destroyed > 0 or breached_after != breached_before)
        if opened:
            actor._slam_penetrations = pens + 1
            if pens == 0:
                nearest_box = None
                nearest_edge = math.inf
                for box in getattr(collision, "colliders", ()):
                    if not hasattr(box, "half_width"):
                        continue
                    edge_x = max(0.0, abs(contact_x - float(box.x)) - float(box.half_width))
                    edge_z = max(0.0, abs(contact_z - float(box.z)) - float(box.half_depth))
                    edge = math.hypot(edge_x, edge_z)
                    if edge < nearest_edge:
                        nearest_edge = edge
                        nearest_box = box
                actor._first_wall_impact = {
                    "body_contact": [round(contact_x, 3), round(impact_pos[1], 3), round(contact_z, 3)],
                    "swept_center": [round(value, 3) for value in (contact or {}).get("center", (nx, nz))],
                    "speed": round(speed, 3),
                    "destroyed_vectors": int(destroyed),
                    "opened": bool(opened),
                    "elapsed": round(float(getattr(game, "elapsed", 0.0)), 3),
                    "building": (
                        {
                            "label": str(getattr(nearest_box, "label", "")),
                            "center": [round(float(nearest_box.x), 3), round(float(nearest_box.z), 3)],
                            "size": [
                                round(float(nearest_box.half_width) * 2.0, 3),
                                round(float(nearest_box.height), 3),
                                round(float(nearest_box.half_depth) * 2.0, 3),
                            ],
                        }
                        if nearest_box is not None else None
                    ),
                }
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
                    feel.spawn_text(impact_pos, "CRASH THROUGH! -45", "#ff9b54", duration=1.35)
                    sound_fx.play("collapse")
            actor.knockback_vel = [vx * 0.42, vz * 0.42]
            _move_actor(game, actor, step_x * 0.92, step_z * 0.92, allow_wall_pass=True)
            return
        # No material was removed: stay on the near side instead of silently
        # passing through an intact facade.
        actor.knockback_vel = [0.0, 0.0]
        start = getattr(actor, "_knockback_start", None)
        if start is not None and getattr(actor, "_knockback_landing", None) is None:
            actor._knockback_landing = {
                "pos": [float(ax), float(cur_y), float(az)],
                "distance": round(math.dist((start[0], start[2]), actor.anchor), 3),
                "elapsed": round(float(getattr(game, "elapsed", 0.0)), 3),
                "blocked": True,
            }
        return

    # The structural sweep above is authoritative for a heavy launch. Small
    # props cannot silently stop or steer the body between sampled ticks.
    _move_actor(game, actor, step_x, step_z, allow_wall_pass=True)
    drag_rate = 1.25 if speed >= 22.0 else 3.4
    damp = math.exp(-drag_rate * dt)
    remaining_speed = speed * damp
    actor.knockback_vel = [vx * damp, vz * damp]
    if remaining_speed < 0.4:
        start = getattr(actor, "_knockback_start", None)
        if start is not None:
            actor._knockback_landing = {
                "pos": [float(actor.anchor[0]), float(actor.base_y), float(actor.anchor[1])],
                "distance": round(math.dist((start[0], start[2]), actor.anchor), 3),
                "elapsed": round(float(getattr(game, "elapsed", 0.0)), 3),
            }



def _try_evade_incoming_projectiles(game, actor, dt: float, events: list[str]) -> bool:
    """Universal active combat evasion: detects incoming hostile projectiles and triggers
    either a high-speed Side-Step Flash Dodge (with afterimages) or an Aerial Jump Evade!"""
    actor._dodge_cd = max(0.0, float(getattr(actor, "_dodge_cd", 0.0)) - dt)
    if actor._dodge_cd > 0.0 or not getattr(actor, "aggro_table", None):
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
        if dist > 22.0 or dist < 1.5:
            continue
        vx, vz = float(proj.velocity[0]), float(proj.velocity[2])
        vlen = max(1e-4, math.hypot(vx, vz))
        # Check if projectile is genuinely aimed toward this actor (dot > 0.72)
        if (rx * vx + rz * vz) / (dist * vlen) < 0.72:
            continue
        # Interface 2+3: Spatial-filter defenders skip dodging low-tier approach projectiles to press forward
        if universal_combat_rules.should_skip_dodge_for_pressure(actor, proj.skill_name):
            continue

        # Trigger active evasion!
        actor._dodge_cd = 1.85
        ai_col = "#75e8ff" if my_faction == "team_a" else "#ff6878"
        if getattr(actor, "preset", "") != "mahoraga" and (int(getattr(actor, "ai_cast_count", 0)) + hash(proj.identifier)) % 3 == 0:
            # Aerial Jump Evade!
            actor._jump_vy = 18.5
            actor._dodge_timer = 0.32
            feel.spawn_afterimage((ax, float(getattr(actor, "base_y", 0.0)), az), height=12.0, color=ai_col)
            feel.spawn_text((ax, ay + 4.0, az), "JUMP EVADE!", ai_col, duration=0.95)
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
            feel.spawn_text((ax + px * 5.0, ay + 3.5, az + pz * 5.0), "DODGE!!", ai_col, duration=0.95)
            sound_fx.play("slash")
            events.append(f"{actor.identifier}:flash_dodge:{proj.skill_name}")
        return True
    return False



def _step_vertical_physics(game, actor, dt: float):
    """Smooth 3D gravity & rooftop/rubble support surface tracking (never snaps rooftop fighters to 0)."""
    coll = getattr(game, "collision", None)
    ax, az = float(actor.anchor[0]), float(actor.anchor[1])
    cur_y = float(getattr(actor, "base_y", 0.0))
    if getattr(actor, "preset", "") == "mahoraga":
        support_y = float(coll.ground_height(ax, az)) if coll is not None else 0.0
        actor.base_y = max(0.0, support_y)
        actor._jump_vy = 0.0
        return
    if coll is not None and hasattr(coll, "support_height"):
        support_y = float(coll.support_height(ax, cur_y, az))
    elif coll is not None:
        support_y = float(coll.ground_height(ax, az))
    else:
        support_y = 0.0
    # Flat-city vector roads can legitimately be slightly above zero and a
    # destroyed street tile can become a real negative trench.
    traversing = bool(getattr(actor, "_traverse_in_air", False))
    if traversing and getattr(actor, "_traverse_mode", "") == "wall_run":
        contact_sweep = vertical_traversal.sweep_for(game, actor)
        contact = vertical_traversal.wall_ahead(game, actor, contact_sweep)
        if contact is None:
            if vertical_traversal.settle_ledge(game, actor, contact_sweep):
                return
            traversing = False
            actor._traverse_in_air = False
            actor._traverse_drive = 0.0
            actor._traverse_landed = "support_lost"
            actor._jump_vy = min(0.0, float(getattr(actor, "_jump_vy", 0.0)))
        else:
            support = getattr(actor, "_traverse_support", None)
            if isinstance(support, dict):
                support["wall"] = contact
    if traversing and vertical_traversal.immobilized(actor):
        actor._traverse_drive = 0.0
        actor._jump_vy = min(0.0, float(getattr(actor, "_jump_vy", 0.0)))
    vy = float(getattr(actor, "_jump_vy", 0.0))
    if cur_y > support_y + 0.06 or vy > 0.05 or traversing:
        vy -= vertical_traversal.GRAVITY * float(getattr(game, "gravity_scale", 1.0)) * dt
        new_y = cur_y + vy * dt
        sweep = vertical_traversal.sweep_for(game, actor)
        clipped = sweep.vertical_limit(cur_y, new_y, actor.anchor) if sweep else new_y
        touched_top = new_y < cur_y and clipped > new_y + 1e-6
        if abs(clipped - new_y) > 1e-6:
            vy = 0.0
        new_y = clipped
        # A roof above the body is a ceiling until the feet actually arrive
        # at its walking plane.
        if new_y <= cur_y and new_y <= support_y <= cur_y + 0.025:
            new_y, vy = support_y, 0.0
        actor.base_y = new_y
        actor._jump_vy = vy
        mounted = False
        if traversing and sweep:
            height = sweep.head - sweep.feet
            sweep.feet, sweep.head = new_y, new_y + height
            vertical_traversal.glide(game, actor, dt, sweep)
            mounted = vertical_traversal.settle_ledge(game, actor, sweep, previous_feet=cur_y)
            if mounted:
                new_y = actor.base_y
                vy = 0.0
            level = float(coll.support_height(actor.anchor[0], actor.base_y + 0.04, actor.anchor[1])) if coll is not None else 0.0
            if level <= actor.base_y + 0.08:
                actor._support_point = [
                    round(float(actor.anchor[0]), 3),
                    round(float(level), 3),
                    round(float(actor.anchor[1]), 3),
                ]
        landed = new_y <= cur_y and abs(new_y - support_y) < 0.065 and vy <= 0.0
        if traversing and (touched_top or landed or mounted):
            actor._traverse_in_air = False
            actor._traverse_drive = 0.0
            if not mounted:
                actor._traverse_landed = "ceiling" if touched_top else "support"
    else:
        actor.base_y = support_y
        actor._jump_vy = 0.0
        actor._support_point = [
            round(float(ax), 3), round(float(support_y), 3), round(float(az), 3),
        ]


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


def _teleport_to_rooftop(game, actor, box, rx: float, ry: float, rz: float, events: list[str], tag: str):
    """Shunpo / high-leap an actor cleanly onto an intact building rooftop with afterimage trail."""
    ax, az = float(actor.anchor[0]), float(actor.anchor[1])
    ay = float(getattr(actor, "base_y", 0.0))
    feel = getattr(game, "combat_feel", None)
    if feel is not None:
        ai_col = "#56e6ff" if getattr(actor, "preset", "") == "gojo_satoru" else "#ff4c6e"
        for frac in (0.15, 0.45, 0.75):
            feel.spawn_afterimage(
                (ax + (rx - ax) * frac, ay + (ry - ay) * frac + math.sin(frac * math.pi) * 4.0, az + (rz - az) * frac),
                height=11.0,
                color=ai_col,
            )
        feel.spawn_text((rx, ry + 5.0, rz), tag, ai_col, duration=1.15)
    dx, dz = rx - ax, rz - az
    actor.anchor = (float(rx), float(rz))
    actor.base_y = float(ry)
    actor._jump_vy = 0.0
    actor._rooftop_box_id = id(box)
    if game.rasterizer is not None and actor.glyph_indexes:
        idx = np.asarray(actor.glyph_indexes, dtype=np.intp)
        idx = idx[idx < len(game.rasterizer.offsets)]
        if len(idx):
            game.rasterizer.offsets[idx, 0] += float(dx)
            game.rasterizer.offsets[idx, 2] += float(dz)
    vre = getattr(game, "vector_rule_engine", None)
    if vre is not None and hasattr(vre, "record_rule"):
        vre.record_rule(
            "R49",
            f"{actor.preset} 瞬步登顶 ({ry:.0f}m 高地放风筝)",
            outcome="tactical",
            dom=1.6,
            elapsed=float(getattr(game, "elapsed", 0.0)),
            cooldown=2.0,
        )
    events.append(f"{actor.identifier}:rooftop_shunpo:{ry:.1f}")


def _try_rooftop_kiting_tactic(game, actor, target, dist: float, dt: float, events: list[str]) -> bool:
    """Smart 3D Rooftop High-Ground Kiting AI:
    - Ranged fighters (Gojo/Sukuna) Shunpo onto intact building roofs to kite & snipe from elevation.
    - If chased on a roof, leap roof-to-roof to another intact building.
    - If opponent is camping on a roof, leap up to pursue or reposition to adjacent high ground.
    """
    if getattr(actor, "preset", "") == "mahoraga":
        return False
    actor._rooftop_cd = max(0.0, float(getattr(actor, "_rooftop_cd", 0.0)) - dt)
    if actor._rooftop_cd > 0.0:
        return False
    cur_y = float(getattr(actor, "base_y", 0.0))
    tgt_y = float(getattr(target, "base_y", 0.0))
    profile = resolve_profile(actor)
    has_ranged = bool(profile.ranged_skills)

    # Case 1: Grounded ranged caster wants high-ground kiting vantage!
    if has_ranged and cur_y < 8.0 and (dist < profile.preferred_range * 1.15 or actor.ai_cooldown <= 0.4):
        vantage = _find_rooftop_vantage(game, actor, target, min_dist=12.0, max_dist=52.0)
        if vantage is not None:
            box, rx, ry, rz = vantage
            _teleport_to_rooftop(game, actor, box, rx, ry, rz, events, "高地瞬步 · ROOFTOP KITE")
            actor._rooftop_cd = 6.2
            return True

    # Case 2: Already on rooftop and enemy closed in -> roof-to-roof Shunpo escape!
    if has_ranged and cur_y >= 10.0 and dist < 13.5 and abs(cur_y - tgt_y) < 7.0:
        vantage = _find_rooftop_vantage(game, actor, target, min_dist=15.0, max_dist=58.0)
        if vantage is not None:
            box, rx, ry, rz = vantage
            _teleport_to_rooftop(game, actor, box, rx, ry, rz, events, "屋顶换位 · ROOF HOP")
            actor._rooftop_cd = 5.5
            return True

    # Case 3: Opponent is sniping from high ground -> leap up to adjacent/same roof to contest!
    if tgt_y >= 10.0 and cur_y < 6.0 and dist < 44.0:
        vantage = _find_rooftop_vantage(game, actor, target, min_dist=4.0, max_dist=54.0)
        if vantage is not None:
            box, rx, ry, rz = vantage
            _teleport_to_rooftop(game, actor, box, rx, ry, rz, events, "高空追击 · ROOF PURSUIT")
            actor._rooftop_cd = 5.0
            return True

    return False


def _try_building_combat_tactic(game, actor, target, dist: float, dt: float, events: list[str]) -> bool:
    """Use nearby intact buildings tactically: tear/hurl debris chunks (R32) or take cover when wounded."""
    actor._bldg_tactic_cd = max(0.0, float(getattr(actor, "_bldg_tactic_cd", 0.0)) - float(dt))
    if actor._bldg_tactic_cd > 0.0:
        return False
    ax, az = float(actor.anchor[0]), float(actor.anchor[1])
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
        feel.spawn_text((ax, float(getattr(actor, "base_y", 0.0)) + 5.2, az), "DEBRIS HURL!", "#ffb84d", duration=0.95)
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


def step_all(game, dt: float) -> list[str]:
    """Advance universal Boss-vs-Boss / Monster AI for all active actors in the world."""
    if dt <= 0.0 or not hasattr(game, "roster"):
        return []
    all_actors = list(game.roster.actors.values())
    if len(all_actors) < 2:
        # Still process knockback even for a single actor
        for actor in all_actors:
            if actor.alive:
                if getattr(actor, "preset", "") == "mahoraga":
                    actor.base_y = 0.0
                    actor._jump_vy = 0.0
                _step_knockback_and_wall_slam(game, actor, dt)
        # Canonical time-based Mahoraga wheel rotation: once a phenomenon is experienced, adaptation progresses over time
        if actor.preset == "mahoraga" and actor.adaptation_stacks:
            actor._wheel_timer = float(getattr(actor, "_wheel_timer", 0.0)) + dt
            if actor._wheel_timer >= 4.5:
                actor._wheel_timer = 0.0
                for dkey, st in list(actor.adaptation_stacks.items()):
                    if dkey not in actor.adaptation_immune and st < 4:
                        actor.adaptation_stacks[dkey] = st + 1
                        actor.adaptation_wheel_angle = getattr(actor, "adaptation_wheel_angle", 0.0) + math.pi * 0.25
                        regen = min(actor.max_hp - actor.hp, (actor.max_hp - actor.hp) * 0.45 + 60.0)
                        actor.hp = min(actor.max_hp, actor.hp + regen)
                        if st + 1 >= 4:
                            actor.adaptation_immune.add(dkey)
                            for ally in all_actors:
                                if getattr(ally, "preset", "") == "ryomen_sukuna" and not are_factions_hostile(actor.faction, ally.faction):
                                    ally._world_slash_unlocked = True
                        break
        return []

    dm = getattr(game, "domain_manager", None)
    if dm is not None:
        dm.update(game, dt)
    feel = getattr(game, "combat_feel", None)
    proj_events = feel.step_projectiles(game, dt) if feel is not None else []

    events: list[str] = list(proj_events)
    for actor in all_actors:
        if not actor.alive or not getattr(actor, "roster_visible", True):
            continue
        if getattr(actor, "time_lock_remaining", 0.0) > 0.0:
            actor.time_lock_remaining = max(0.0, float(actor.time_lock_remaining) - dt)
            continue
        if getattr(actor, "frozen", False):
            continue
        if getattr(actor, "_player_controlled", False):
            _step_knockback_and_wall_slam(game, actor, dt)
            _step_vertical_physics(game, actor, dt)
            continue

        if getattr(actor, "preset", "") == "mahoraga":
            actor.base_y = 0.0
            actor._jump_vy = 0.0
        _step_knockback_and_wall_slam(game, actor, dt)
        _step_vertical_physics(game, actor, dt)
        if getattr(actor, "_replay_frozen", False):
            continue
        velocity = getattr(actor, "knockback_vel", None) or (0.0, 0.0)
        if math.hypot(float(velocity[0]), float(velocity[1])) > 1.0:
            continue

        target = _select_target(game, actor, all_actors)
        if target is None:
            actor.ai_target_id = ""
            continue

        actor.ai_target_id = target.identifier
        # Domain defense takes priority over optional movement. The named web
        # duel preserves its Phase 1 wind-up before a proactive opening cast.
        if dm is not None and dm.can_expand(actor):
            dist_to_target = math.dist(actor.anchor, target.anchor)
            opening_allowed = (not getattr(game, "duel_preset", None)
                               or int(getattr(game, "battle_phase", 2)) >= 2)
            can_open = (opening_allowed and float(getattr(actor, "ai_telegraph", 0.0)) <= 0.0
                        and domain_engine.get_actor_domain_spec(target) is not None
                        and int(getattr(actor, "ai_cast_count", 0)) <= 4 and dist_to_target <= 32.0)
            if dm.overlaps_hostile_field(actor) or can_open:
                inst = dm.expand(game, actor)
                if inst is not None:
                    actor.ai_telegraph = 0.0
                    actor.ai_pending_skill = ""
                    actor.ai_cooldown = max(actor.ai_cooldown, 0.9)
                    events.append(f"{actor.identifier}:domain_expand:{inst.spec.domain_id}")
                    continue
        if _try_evade_incoming_projectiles(game, actor, dt, events):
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
                if contextual_style and skill in (
                    "arcane_impact", "spatial_slash", "cleave", "black_flash",
                    "domain_amplification", "agito_serpent_lash",
                ) and math.dist(_actor_pos(actor), _actor_pos(target)) > 14.0:
                    actor.ai_pending_skill = ""
                    actor.ai_cooldown = 0.35
                    events.append(f"{actor.identifier}:melee_out_of_reach:{skill}")
                    continue
                spec = domain_engine.get_actor_domain_spec(actor)
                if dm is not None and spec is not None and skill == spec.domain_id:
                    inst = dm.expand(game, actor, spec)
                    actor.ai_cooldown = profile.attack_cooldown
                    actor.ai_pending_skill = ""
                    if inst is not None:
                        actor.ai_cast_count = int(getattr(actor, "ai_cast_count", 0)) + 1
                        events.append(f"{actor.identifier}:domain_expand:{skill}")
                    continue
                locked_world_slash = (
                    actor.preset == "ryomen_sukuna" and target.preset == "gojo_satoru"
                    and skill == "world_cutting_slash"
                )
                if locked_world_slash:
                    from shinjuku_duel import world_slash_ready
                    if feel is None or not world_slash_ready(actor, target) or getattr(actor, "_duel_slash_target_id", "") != target.identifier:
                        actor.ai_pending_skill = ""
                        actor.ai_cooldown = 0.35
                        continue
                loadout = getattr(actor, "_vector_loadout", None)
                plan = loadout.find_carrier(skill) if loadout is not None else None
                if feel is not None and skill in combat_feel.PROJECTILE_VISUALS and (
                    plan is not None or dist >= 16.0 or locked_world_slash
                ):
                    base_dmg, _dt, dest_mode, dest_r, dest_str = SKILL_DAMAGE_PROFILE.get(
                        skill, (48.0, "impact", "blast", 5.5, 1.15)
                    )
                    origin = _actor_pos(actor)
                    aim = _actor_pos(target)
                    if skill == "dismantle":
                        origin, aim = slash_release_point(actor), slash_release_point(target)
                    if locked_world_slash:
                        # Aim was captured before the tell. No reacquisition after Blue moves.
                        aim = tuple(x + d for x, d in zip(origin, actor._duel_slash_vector))
                    if plan is not None:
                        if float(getattr(actor, "domain_burnout", 0.0)) > 0.0 or not loadout.reserve(
                            plan, float(getattr(game, "elapsed", 0.0)),
                        ):
                            actor.ai_pending_skill = ""
                            actor.ai_cooldown = 0.35
                            events.append(f"{actor.identifier}:loadout_unavailable:{skill}")
                            continue
                        feel.spawn_cast_plan(
                            actor, plan, origin, aim, power=base_dmg,
                            dest_mode=dest_mode, dest_radius=dest_r, strength=dest_str,
                        )
                    else:
                        feel.spawn_projectile(
                            actor.identifier,
                            getattr(actor, "faction", "hostile"),
                            skill,
                            origin,
                            aim,
                            power=base_dmg,
                            dest_mode=dest_mode,
                            dest_radius=dest_r,
                            strength=dest_str,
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
            continue

        # 1) Opening Long-Range Ambush Snipe (e.g. Gojo 200% Hollow Purple from beyond enemy vision!)
        if (
            profile.snipe_skill
            and (not contextual_style or float(getattr(actor, "domain_burnout", 0.0)) <= 0.0)
            and not getattr(actor, "_opening_snipe_used", False)
            and actor.ai_cooldown <= 0.0
            and 24.0 <= dist <= profile.snipe_range
        ):
            actor._opening_snipe_used = True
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
        if has_ranged and not presses_forward and dist < profile.preferred_range * 0.72:
            # Self-preservation kiting: backpedal away from melee rush while poking from safety!
            blocked_wall = _move_actor(game, actor, -ux * speed * 0.92 * dt, -uz * speed * 0.92 * dt)
        elif (not has_ranged or presses_forward) and profile.has_gap_closer and dist > profile.preferred_range + 4.5 and actor._dash_cd <= 0.0:
            # Pure melee gap-closer dash: burst lunge across the arena to punish kiting!
            dash_step = min(dist - profile.preferred_range * 0.6, 10.5)
            blocked_wall = _move_actor(game, actor, ux * dash_step, uz * dash_step)
            if getattr(actor, "preset", "") != "mahoraga": actor._jump_vy = max(float(getattr(actor, "_jump_vy", 0.0)), 8.5)
            actor._dash_cd = profile.dash_cooldown
            events.append(f"{actor.identifier}:gap_close_dash:{target.identifier}")
        elif dist > profile.preferred_range + 1.5:
            blocked_wall = _move_actor(game, actor, ux * speed * dt, uz * speed * dt)
        else:
            blocked_wall = _move_actor(game, actor, -uz * sign * speed * 0.50 * dt, ux * sign * speed * 0.50 * dt)

        if blocked_wall:
            # Parkour Wall-Kick Vault (R49): kick off the building facade and flank around!
            if getattr(actor, "preset", "") != "mahoraga" and float(getattr(actor, "base_y", 0.0)) <= 4.0:
                actor._jump_vy = max(float(getattr(actor, "_jump_vy", 0.0)), 13.5)
            _move_actor(game, actor, -uz * sign * 2.4, ux * sign * 2.4)
            _vre_pk = getattr(game, "vector_rule_engine", None)
            if _vre_pk is not None and hasattr(_vre_pk, "record_rule"):
                _vre_pk.record_rule("R49", f"{actor.preset.upper()} 墙面蹬踏跃迁绕侧", outcome="wall_kick", dom=1.2, elapsed=float(getattr(game, "elapsed", 0.0)), cooldown=1.8)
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
            actor.ai_pending_skill = picked
            actor.ai_telegraph = profile.telegraph_time

    # Universal hard actor-to-actor separation so fighters NEVER melt into one overlapping blob!
    _alive_sep = [a for a in all_actors if a.alive and getattr(a, "roster_visible", True) and getattr(a, "max_hp", 0.0) >= 300.0]
    for _i in range(len(_alive_sep)):
        for _j in range(_i + 1, len(_alive_sep)):
            _a, _b = _alive_sep[_i], _alive_sep[_j]
            _ak = getattr(_a, "knockback_vel", None) or (0.0, 0.0)
            _bk = getattr(_b, "knockback_vel", None) or (0.0, 0.0)
            if (
                math.hypot(float(_ak[0]), float(_ak[1])) > 1.0
                or math.hypot(float(_bk[0]), float(_bk[1])) > 1.0
                or float(getattr(_a, "_recoil_timer", 0.0)) > 0.0
                or float(getattr(_b, "_recoil_timer", 0.0)) > 0.0
            ):
                continue
            _dx = _b.anchor[0] - _a.anchor[0]
            _dz = _b.anchor[1] - _a.anchor[1]
            _d = math.hypot(_dx, _dz)
            _min_sep = 8.0
            if _d < _min_sep:
                if _d < 1e-3:
                    _ux, _uz = (1.0, 0.0) if (_i % 2 == 0) else (0.0, 1.0)
                else:
                    _ux, _uz = _dx / _d, _dz / _d
                _push = (_min_sep - _d) * 0.42
                _move_actor(game, _a, -_ux * _push, -_uz * _push)
                _move_actor(game, _b, _ux * _push, _uz * _push)

    combat_feel.step_actor_animations(game, dt, float(getattr(game, "elapsed", 0.0)))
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
