"""Character-specific modular melee combo kits, passive Black Flash, and
building/terrain tactical vaulting (assault & kiting) for Vector World.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass


@dataclass(frozen=True)
class MeleeMove:
    name: str
    label: str
    action: str
    damage: float
    color: str
    hitstop: float
    knockback: float
    launch: bool = False
    shock_radius: float = 0.0
    blast_radius: float = 0.0
    black_flash_bonus_chance: float = 0.0


GOJO_MELEE_KIT: tuple[MeleeMove, ...] = (
    MeleeMove(
        name="gojo_infinity_jab",
        label="苍蓝寸劲",
        action="combo_jab",
        damage=26.0,
        color="#4de2ff",
        hitstop=0.028,
        knockback=2.2,
    ),
    MeleeMove(
        name="gojo_blue_hook",
        label="引力勾拳",
        action="combo_hook",
        damage=34.0,
        color="#28b8ff",
        hitstop=0.036,
        knockback=3.4,
        shock_radius=5.2,
    ),
    MeleeMove(
        name="gojo_limitless_kick",
        label="无下限连环踢",
        action="combo_kick",
        damage=44.0,
        color="#5cf4ff",
        hitstop=0.048,
        knockback=6.5,
        shock_radius=7.8,
        black_flash_bonus_chance=0.08,
    ),
    MeleeMove(
        name="gojo_blue_detonation_palm",
        label="苍蓝引爆·崩拳!",
        action="combo_launch",
        damage=58.0,
        color="#78f6ff",
        hitstop=0.072,
        knockback=11.5,
        launch=True,
        shock_radius=11.0,
        blast_radius=7.8,
        black_flash_bonus_chance=0.18,
    ),
)

SUKUNA_MELEE_KIT: tuple[MeleeMove, ...] = (
    MeleeMove(
        name="sukuna_cursed_claw",
        label="诅咒裂爪",
        action="combo_jab",
        damage=28.0,
        color="#ff3850",
        hitstop=0.030,
        knockback=2.6,
    ),
    MeleeMove(
        name="sukuna_dismantle_elbow",
        label="解·附魔肘击",
        action="combo_hook",
        damage=36.0,
        color="#ff2038",
        hitstop=0.040,
        knockback=4.0,
        shock_radius=5.8,
    ),
    MeleeMove(
        name="sukuna_shrine_kick",
        label="伏魔重蹴",
        action="combo_kick",
        damage=46.0,
        color="#ff4838",
        hitstop=0.052,
        knockback=7.2,
        shock_radius=8.4,
        black_flash_bonus_chance=0.08,
    ),
    MeleeMove(
        name="sukuna_shrine_breaker",
        label="伏魔·裂地重击!",
        action="combo_launch",
        damage=64.0,
        color="#ff1a3c",
        hitstop=0.082,
        knockback=12.8,
        launch=True,
        shock_radius=12.0,
        blast_radius=8.5,
        black_flash_bonus_chance=0.20,
    ),
)

DEFAULT_MELEE_KIT: tuple[MeleeMove, ...] = GOJO_MELEE_KIT

MELEE_KITS: dict[str, tuple[MeleeMove, ...]] = {
    "gojo_satoru": GOJO_MELEE_KIT,
    "ryomen_sukuna": SUKUNA_MELEE_KIT,
}

COMBO_RESET_WINDOW = 1.85
BLACK_FLASH_BASE_CHANCE = 0.16
BLACK_FLASH_ZONE_BONUS = 0.18
BLACK_FLASH_DAMAGE_MULT = 2.5
BLACK_FLASH_ZONE_DURATION = 12.0
DOMAIN_AMP_DURATION = 6.0
HEAVY_LAUNCH_SPEED = 104.0


def has_domain_amplification(actor, now: float) -> bool:
    return float(getattr(actor, "_domain_amp_until", 0.0)) > float(now)


def activate_domain_amplification(bridge, actor) -> dict:
    """Activate Domain Amplification (领域展延). Explicitly allowed even while
    Malevolent Shrine is active or during CT burnout, letting Sukuna neutralize
    Gojo's Infinity on melee contact."""
    now = float(getattr(bridge.game, "elapsed", 0.0))
    if getattr(actor, "preset", "") != "ryomen_sukuna":
        return {"ok": False, "reason": "unsupported_actor", "skill": "domain_amplification"}
    actor._domain_amp_until = now + DOMAIN_AMP_DURATION
    feel = bridge.game.combat_feel
    pos = (float(actor.anchor[0]), float(getattr(actor, "base_y", 0.0)) + 1.8, float(actor.anchor[1]))
    feel.spawn_shock_ring(pos, max_radius=6.8, color="#ff2a4d", duration=0.40)
    feel.spawn_text((pos[0], pos[1] + 1.9, pos[2]), "领域展延 · 展开!", "#ff4066", duration=1.05)
    if hasattr(bridge.game, "_set_message"):
        bridge.game._set_message(f"{actor.identifier.upper()} [领域展延 · 破限]")
    if hasattr(bridge, "event_feed"):
        bridge.event_feed.append({
            "t": round(now, 2),
            "text": f"宿傩展开【领域展延】（持续 {DOMAIN_AMP_DURATION:.0f}s，领域开启期间亦可施展，体术可贯通无下限）",
        })
    return {
        "ok": True,
        "actor": actor.identifier,
        "skill": "domain_amplification",
        "domain_amplification": round(DOMAIN_AMP_DURATION, 2),
        "pos": list(actor.anchor),
    }


def get_melee_kit(preset: str) -> tuple[MeleeMove, ...]:
    return MELEE_KITS.get(str(preset or ""), DEFAULT_MELEE_KIT)


def in_black_flash_zone(actor, now: float) -> bool:
    return float(getattr(actor, "_black_flash_zone_until", 0.0)) > float(now)


def _roll_passive_black_flash(actor, move: MeleeMove, now: float) -> bool:
    """Black Flash is a passive spatial-cursed-energy distortion on melee hits."""
    if getattr(actor, "_force_next_black_flash", False):
        actor._force_next_black_flash = False
        return True
    if not move.launch:
        return False
    chance = BLACK_FLASH_BASE_CHANCE + move.black_flash_bonus_chance
    if in_black_flash_zone(actor, now):
        chance += BLACK_FLASH_ZONE_BONUS
    return random.random() < min(0.65, chance)


def execute_melee_attack(
    bridge, actor, opponent, hit_pos, *, origin=None, attack_dir=None,
) -> dict:
    """Execute the next step of the actor's character-specific melee combo,
    with passive Black Flash proc and Domain Clash interruption."""
    import boss_ai

    kit = get_melee_kit(getattr(actor, "preset", ""))
    now = float(getattr(bridge.game, "elapsed", 0.0))
    last_at = float(getattr(actor, "_player_combo_at", -10.0))
    if now - last_at > COMBO_RESET_WINDOW:
        step = 0
    else:
        step = int(getattr(actor, "_player_combo_idx", 0)) % len(kit)
    move = kit[step]
    actor._player_combo_idx = (step + 1) % len(kit)
    actor._player_combo_at = now
    actor._strike_timer = 0.30
    actor._combo_step = step

    bf_proc = _roll_passive_black_flash(actor, move, now)
    zone_mult = 1.20 if in_black_flash_zone(actor, now) else 1.0
    amp_active = has_domain_amplification(actor, now)
    infinity_target = (
        getattr(opponent, "preset", "") == "gojo_satoru"
        and float(getattr(opponent, "domain_burnout", 0.0)) <= 0.0
    )
    amp_mult = 1.15 if (amp_active and infinity_target) else 1.0
    damage = round(move.damage * zone_mult * amp_mult * (BLACK_FLASH_DAMAGE_MULT if bf_proc else 1.0), 1)

    if bf_proc:
        actor._black_flash_zone_until = now + BLACK_FLASH_ZONE_DURATION
        actor._black_flash_count = int(getattr(actor, "_black_flash_count", 0)) + 1
        if float(getattr(actor, "domain_burnout", 0.0)) > 0.0:
            actor.domain_burnout = max(0.0, float(actor.domain_burnout) - 2.5)

    bridge.director.active_combo = None
    bridge.director._set_action(actor.identifier, move.action, 0.30)
    bridge.director._set_action(
        opponent.identifier,
        "launched" if (move.launch or bf_proc) else "hit_flinch",
        0.44 if bf_proc else (0.38 if move.launch else 0.32),
        airborne=(move.launch or bf_proc),
        hit_flash=0.45 if bf_proc else (0.32 if move.launch else 0.24),
    )

    opponent.hp = max(1.0, float(opponent.hp) - damage)
    opponent._hit_flash = max(float(getattr(opponent, "_hit_flash", 0.0)), 0.45 if bf_proc else (0.34 if move.launch else 0.24))
    opponent._recoil_timer = max(float(getattr(opponent, "_recoil_timer", 0.0)), 0.48 if bf_proc else (0.40 if move.launch else 0.28))
    opponent._last_hit_damage = damage
    opponent._last_hit_at = now

    # Heavy hits enter the shared tick-driven wall-slam path.  A whiff never
    # reaches this function, so no velocity or damage can precede contact.
    dx = float(opponent.anchor[0]) - float(actor.anchor[0])
    dz = float(opponent.anchor[1]) - float(actor.anchor[1])
    dist = math.hypot(dx, dz)
    if attack_dir is not None:
        ax, az = float(attack_dir[0]), float(attack_dir[1])
        attack_length = math.hypot(ax, az)
        nx, nz = (ax / attack_length, az / attack_length) if attack_length > 1e-5 else (0.0, 0.0)
    elif dist > 1e-4:
        nx, nz = dx / dist, dz / dist
    else:
        nx, nz = 0.0, 0.0
    launch_velocity = None
    if (move.launch or bf_proc) and (nx or nz):
        launch_velocity = [nx * HEAVY_LAUNCH_SPEED, nz * HEAVY_LAUNCH_SPEED]
        opponent.knockback_vel = list(launch_velocity)
        opponent._slam_penetrations = 0
        opponent._first_wall_impact = None
        opponent._knockback_landing = None
        opponent._knockback_start = [
            float(opponent.anchor[0]), float(opponent.base_y), float(opponent.anchor[1]),
        ]
        opponent._knockback_origin = list(launch_velocity)
    if move.launch or bf_proc:
        opponent._jump_vy = max(float(getattr(opponent, "_jump_vy", 0.0)), 8.2 if bf_proc else 7.2)

    feel = bridge.game.combat_feel
    start_pos = origin if origin is not None else (
        float(actor.anchor[0]),
        float(actor.base_y) + 2.2,
        float(actor.anchor[1]),
    )
    arc_color = "#ff1a3c" if bf_proc else move.color
    feel.spawn_slash_arc(
        start_pos,
        hit_pos,
        color=arc_color,
        combo_step=step,
        duration=0.34 if bf_proc else 0.28,
    )
    feel.trigger_hitstop(
        0.11 if bf_proc else move.hitstop,
        kind="black_flash" if bf_proc else "impact",
    )
    feel.trigger_shake(0.88 if bf_proc else (0.55 if move.launch else 0.28), 0.30 if bf_proc else 0.16)
    if bf_proc:
        callout = f"黑闪 · 被动触发!! -{damage:.0f}"
    elif amp_active and infinity_target:
        callout = f"展延破限 · {move.label} -{damage:.0f}"
    else:
        callout = f"{move.label} -{damage:.0f}"
    feel.spawn_text(
        (float(hit_pos[0]), float(hit_pos[1]) + (1.6 if bf_proc else 1.0), float(hit_pos[2])),
        callout,
        "#ff1a3c" if bf_proc else move.color,
        duration=1.25 if bf_proc else 0.90,
    )
    ring_r = 13.5 if bf_proc else move.shock_radius
    if ring_r > 0.0:
        feel.spawn_shock_ring(hit_pos, max_radius=ring_r, color=arc_color, duration=0.52 if bf_proc else 0.42)
    blast_r = max(move.blast_radius, 9.2 if bf_proc else 0.0)
    if blast_r > 0.0 and hasattr(bridge.game, "destruct_environment"):
        try:
            bridge.game.destruct_environment("blast", hit_pos, blast_r, strength=2.6 if bf_proc else 2.2)
        except Exception:
            pass

    # Domain clash interruption: melee pressure (especially passive Black Flash) strains & shatters domains
    dm = getattr(bridge.game, "domain_manager", None)
    if dm is not None and opponent.identifier in getattr(dm, "active", {}):
        interrupt_mult = 2.1 if bf_proc else (1.8 if move.launch else 1.35)
        dm.notify_owner_damaged(bridge.game, opponent.identifier, damage * interrupt_mult)
        dom = dm.active.get(opponent.identifier)
        if dom is not None and dom.maintain_hp <= 1e-6:
            feel.spawn_text(
                (float(hit_pos[0]), float(hit_pos[1]) + 2.4, float(hit_pos[2])),
                "领域打断 · 崩坏!!",
                "#ff4d6d",
                duration=1.3,
            )
            feel.spawn_shock_ring(hit_pos, max_radius=14.0, color="#ff4d6d", duration=0.55)
            feel.trigger_hitstop(0.085, kind="black_flash")
            dm.update(bridge.game, 0.016)
        elif dom is not None and (move.launch or bf_proc):
            feel.spawn_text(
                (float(hit_pos[0]), float(hit_pos[1]) + 2.1, float(hit_pos[2])),
                "领域动摇!",
                "#ffd15c",
                duration=0.9,
            )

    if hasattr(bridge.game, "_set_message"):
        tag = f"黑闪·{move.label}" if bf_proc else move.label
        bridge.game._set_message(f"{actor.identifier.upper()} [{tag}] -> {opponent.identifier.upper()} (-{damage:.0f})")
    return {
        "ok": True,
        "command": "player_attack",
        "actor": actor.identifier,
        "target": opponent.identifier,
        "action": move.action,
        "contact": [round(float(c), 3) for c in hit_pos],
        "move": move.name,
        "label": move.label,
        "combo_step": step + 1,
        "damage": damage,
        "attack_dir": [round(nx, 6), round(nz, 6)],
        "knockback_velocity": launch_velocity,
        "black_flash": bf_proc,
        "domain_amplification_pierce": bool(amp_active and infinity_target),
        "in_zone": in_black_flash_zone(actor, now),
    }


def _find_nearby_building(game, ax: float, az: float, max_dist: float = 18.0):
    """Locate the nearest intact building/structure for wall-kick assault or rooftop kiting."""
    coll = getattr(game, "collision", None)
    if coll is None:
        return None
    breached = getattr(coll, "breached_colliders", set())
    best = None
    best_d = max_dist
    for box in getattr(coll, "colliders", ()):
        if id(box) in breached or not hasattr(box, "half_width"):
            continue
        h = float(getattr(box, "height", 0.0))
        if h < 3.5:
            continue
        dx = max(0.0, abs(ax - float(box.x)) - float(box.half_width))
        dz = max(0.0, abs(az - float(box.z)) - float(box.half_depth))
        d = math.hypot(dx, dz)
        if d < best_d:
            best_d = d
            best = box
    return best


def execute_terrain_vault(bridge, actor, opponent=None) -> dict:
    """Use nearby buildings/terrain for ranged-to-melee assault (>6.5m) or
    melee-to-ranged kiting/high-ground disengage (<=6.5m)."""
    import boss_ai

    if opponent is None:
        opponent = bridge._opponent(actor)
    if opponent is None:
        return {"ok": False, "reason": "no_opponent", "skill": "terrain_vault"}

    ax, az = float(actor.anchor[0]), float(actor.anchor[1])
    ay = float(getattr(actor, "base_y", 0.0))
    ox, oz = float(opponent.anchor[0]), float(opponent.anchor[1])
    dx, dz = ox - ax, oz - az
    dist = math.hypot(dx, dz)
    ux, uz = (dx / dist, dz / dist) if dist > 1e-4 else (1.0, 0.0)

    near_bldg = _find_nearby_building(bridge.game, ax, az, max_dist=18.0)
    color = "#4de2ff" if getattr(actor, "preset", "") == "gojo_satoru" else "#ff3850"
    feel = bridge.game.combat_feel
    old_pos = (ax, ay + 1.8, az)

    # Gojo Satoru special: warp directly to an active Blue orb/projectile (借助苍空间瞬移)!
    is_gojo = getattr(actor, "preset", "") == "gojo_satoru"
    if is_gojo and float(getattr(actor, "domain_burnout", 0.0)) <= 0.0:
        blue_anchor = None
        for orb in getattr(bridge.director, "limitless_orbs", ()):
            if orb.get("kind") == "blue_persistent" and float(orb.get("remaining", 0.0)) > 0.0:
                blue_anchor = tuple(float(v) for v in orb["pos"])
                break
        if blue_anchor is None:
            for proj in getattr(bridge.game.combat_feel, "projectiles", ()):
                if proj.skill_name == "lapse_blue" and proj.owner_id == actor.identifier:
                    blue_anchor = tuple(float(v) for v in proj.position)
                    break
        if blue_anchor is not None:
            feel.spawn_shock_ring(old_pos, max_radius=5.0, color="#38d8ff", duration=0.30)
            bx, by, bz = blue_anchor
            boss_ai._move_actor(bridge.game, actor, bx - ax, bz - az, allow_wall_pass=False)
            actor._jump_vy = max(float(getattr(actor, "_jump_vy", 0.0)), 4.8)
            new_pos = (float(actor.anchor[0]), float(actor.base_y) + 1.8, float(actor.anchor[1]))
            feel.spawn_shock_ring(new_pos, max_radius=6.2, color="#38d8ff", duration=0.35)
            bridge.director._set_action(actor.identifier, "dash_in", 0.30, dashing=True)
            bridge.director._spawn_dash_trail(actor, old_pos, new_pos)
            label = "苍 · 空间瞬移!"
            feel.spawn_text((new_pos[0], new_pos[1] + 1.8, new_pos[2]), label, "#38d8ff", duration=0.95)
            if hasattr(bridge.game, "_set_message"):
                bridge.game._set_message(f"{actor.identifier.upper()} [{label}]")
            return {
                "ok": True,
                "skill": "terrain_vault",
                "mode": "blue_warp",
                "used_blue": True,
                "used_building": False,
                "actor": actor.identifier,
                "pos": list(actor.anchor),
                "base_y": round(float(actor.base_y), 2),
                "label": label,
            }

    if dist > 6.5:
        # Ranged -> Melee Building/Terrain Assault!
        mode = "assault"
        travel = max(3.0, min(18.0, dist - 2.6))
        # Lateral curve off nearby building wall if available
        side_x, side_z = -uz * 1.2, ux * 1.2
        if near_bldg is not None:
            bx, bz = float(near_bldg.x), float(near_bldg.z)
            kick_pos = (bx, ay + 2.8, bz)
            feel.spawn_shock_ring(kick_pos, max_radius=6.0, color=color, duration=0.35)
            label = "苍 · 借楼瞬移!" if is_gojo else "借楼突击 · 贴身!"
        else:
            feel.spawn_shock_ring(old_pos, max_radius=5.2, color=color, duration=0.32)
            label = "苍 · 压缩突进!" if is_gojo else "地形突击 · 贴身!"
        boss_ai._move_actor(
            bridge.game,
            actor,
            ux * travel + side_x * 0.35,
            uz * travel + side_z * 0.35,
            allow_wall_pass=False,
        )
        actor._jump_vy = max(float(getattr(actor, "_jump_vy", 0.0)), 6.2)
    else:
        # Melee -> Ranged Terrain/Rooftop Kiting!
        mode = "kite"
        feel.spawn_shock_ring(old_pos, max_radius=5.8, color=color, duration=0.35)
        if near_bldg is not None and float(getattr(near_bldg, "height", 0.0)) <= 24.0:
            # Vault back and up onto nearby building rooftop ledge for high-ground kiting
            tx = float(near_bldg.x)
            tz = float(near_bldg.z)
            boss_ai._move_actor(bridge.game, actor, tx - ax, tz - az, allow_wall_pass=True)
            actor.base_y = float(near_bldg.height)
            actor._jump_vy = 3.5
            actor._rooftop_run_timer = 0.65
            label = "苍 · 借楼奔袭!" if is_gojo else "借楼奔袭 · 制高点!"
        else:
            boss_ai._move_actor(bridge.game, actor, -ux * 11.5, -uz * 11.5, allow_wall_pass=False)
            actor._jump_vy = max(float(getattr(actor, "_jump_vy", 0.0)), 7.6)
            label = "苍 · 压缩拉扯!" if is_gojo else "地形拉扯 · 脱战!"

    new_pos = (float(actor.anchor[0]), float(actor.base_y) + 1.8, float(actor.anchor[1]))
    vault_action = "rooftop_run" if float(getattr(actor, "base_y", 0.0)) > 0.8 else "dash_in"
    bridge.director._set_action(actor.identifier, vault_action, 0.45 if vault_action == "rooftop_run" else 0.32, dashing=True)
    bridge.director._spawn_dash_trail(actor, old_pos, new_pos)
    feel.spawn_text((new_pos[0], new_pos[1] + 1.8, new_pos[2]), label, color, duration=0.95)
    if hasattr(bridge.game, "_set_message"):
        bridge.game._set_message(f"{actor.identifier.upper()} [{label}]")
    return {
        "ok": True,
        "skill": "terrain_vault",
        "mode": mode,
        "used_building": near_bldg is not None,
        "actor": actor.identifier,
        "pos": list(actor.anchor),
        "base_y": round(float(actor.base_y), 2),
        "label": label,
    }
