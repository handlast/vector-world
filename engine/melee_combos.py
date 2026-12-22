"""Character-specific modular melee combo kits, passive Black Flash, and
building/terrain tactical vaulting (assault & kiting) for Vector World.
"""
from __future__ import annotations

import math
import random
import body_links
import domain_shell_contact as shell
from dataclasses import dataclass, replace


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

# Presentation has its own cycle (Gojo has five poses over an unchanged
# four-hit damage kit). Do not turn a visual footwork clip into a dash.
BASIC_ATTACK_MOTIONS = {
    "gojo_satoru": ("wingchun_right_punch", "wingchun_left_punch", "uppercut_launch",
                    "aerial_downward_kick", "wingchun_sun_punch"),
    "ryomen_sukuna": ("slash_claw_right", "slash_elbow_left", "shrine_slash_kick",
                      "shrine_cleave_finisher"),
}

COMBO_RESET_WINDOW = 1.85
BLACK_FLASH_DAMAGE_MULT = 2.5
BLACK_FLASH_ZONE_DURATION = 12.0
BLACK_FLASH_ZONE_FADE_SECONDS = 6.0
BLACK_FLASH_MOVE_BONUS_CAP = 0.06


@dataclass(frozen=True)
class BlackFlashProfile:
    opener: float
    zone_bonus: float
    chain_bonus: float
    chance_cap: float


_STANDARD_BLACK_FLASH = BlackFlashProfile(.12, .22, .025, .53)
_BLACK_FLASH_PROFILES = {
    "ryomen_sukuna": BlackFlashProfile(.14, .30, .040, .72),
    # Data only: used if the Yuji preset is added to the roster.
    "yuji_itadori": BlackFlashProfile(.15, .34, .045, .77),
}

# Tunable parameters for Gojo Blue / Red imbued melee punches (术式衍生附魔普攻)
IMBUED_MELEE_SKILLS = ("lapse_blue", "reversal_red")
BLUE_PUNCH_PULL_DURATION = 0.45
BLUE_PUNCH_PULL_SPEED = 18.0
BLUE_PUNCH_HOLD_DISTANCE = 1.6
BLUE_PUNCH_DEBRIS_RADIUS = 8.0
BLUE_PUNCH_DEBRIS_IMPULSE = -7.5

RED_PUNCH_SHOCKWAVE_RADIUS = 0.50  # 1.0m diameter / 0.50m radius shockwave
RED_PUNCH_KNOCKBACK = 14.0
RED_PUNCH_EXPLOSION_DAMAGE = 18.0
RED_PUNCH_DEBRIS_RADIUS = 7.5
RED_PUNCH_DEBRIS_IMPULSE = 9.5


@dataclass
class BluePunchPull:
    attacker_id: str
    target_id: str
    dir_x: float
    dir_z: float
    remaining: float
    hold_distance: float = BLUE_PUNCH_HOLD_DISTANCE
    pull_speed: float = BLUE_PUNCH_PULL_SPEED


def step_blue_punch_pulls(game, dt: float) -> int:
    """Step active Blue-punch suction tethers using real LOS & wall collision."""
    pulls = getattr(game, "_blue_punch_pulls", None)
    if not pulls or dt <= 0.0:
        return 0
    import boss_ai
    import skill_scene_interactions as scene_skills

    roster = getattr(getattr(game, "roster", None), "actors", {})
    kept = []
    moved_count = 0
    for pull in pulls:
        pull.remaining -= dt
        if pull.remaining <= 0.0:
            continue
        attacker = roster.get(pull.attacker_id)
        target = roster.get(pull.target_id)
        if attacker is None or target is None or not attacker.alive or not target.alive:
            continue
        a_pos = boss_ai._actor_pos(attacker)
        t_pos = boss_ai._actor_pos(target)
        # Never pull through walls: require real clear segment between attacker & target
        if not scene_skills.clear_segment(game, a_pos, t_pos, reach=max(12.0, math.dist(a_pos, t_pos) + 0.5)):
            continue
        goal_x = float(attacker.anchor[0]) + pull.dir_x * pull.hold_distance
        goal_z = float(attacker.anchor[1]) + pull.dir_z * pull.hold_distance
        dx = goal_x - float(target.anchor[0])
        dz = goal_z - float(target.anchor[1])
        dist = math.hypot(dx, dz)
        if dist > 0.08:
            step_d = min(dist, pull.pull_speed * dt)
            boss_ai._move_actor(
                game, target, (dx / dist) * step_d, (dz / dist) * step_d,
                allow_wall_pass=False,
            )
            moved_count += 1
        kept.append(pull)
    game._blue_punch_pulls = kept
    return moved_count


def get_melee_kit(preset: str) -> tuple[MeleeMove, ...]:
    return MELEE_KITS.get(str(preset or ""), DEFAULT_MELEE_KIT)


def in_black_flash_zone(actor, now: float) -> bool:
    return float(getattr(actor, "_black_flash_zone_until", 0.0)) > float(now)


def black_flash_chance(actor, move: MeleeMove, now: float) -> float:
    """Per eligible impact, not a chance to activate an independent skill."""
    profile = _BLACK_FLASH_PROFILES.get(getattr(actor, "preset", ""), _STANDARD_BLACK_FLASH)
    move_bonus = min(BLACK_FLASH_MOVE_BONUS_CAP, max(0., move.black_flash_bonus_chance * .35))
    opener = profile.opener + move_bonus
    remaining = float(getattr(actor, "_black_flash_zone_until", 0.0)) - now
    if remaining <= 0.0:
        return opener
    consecutive = max(0, int(getattr(actor, "_black_flash_streak", 0)))
    boosted = min(profile.chance_cap, opener + profile.zone_bonus
                  + max(0, consecutive - 1) * profile.chain_bonus)
    # Keep the first half of Zone strong, then fade without a discontinuity.
    return opener + (boosted - opener) * min(1., remaining / BLACK_FLASH_ZONE_FADE_SECONDS)


def _roll_passive_black_flash(actor, move: MeleeMove, now: float) -> bool:
    """Black Flash is a passive spatial-cursed-energy distortion on melee hits."""
    if getattr(actor, "_force_next_black_flash", False):
        actor._force_next_black_flash = False
        return True
    return random.random() < black_flash_chance(actor, move, now)


def kick_only(actor):
    missing = body_links.broken(actor)
    return body_links.LEFT in missing and body_links.RIGHT in missing


def can_swing(actor):
    # A humanoid summon can also lose its authored legs before wheel repair.
    if not kick_only(actor):
        return True
    names = getattr(actor, "severed_parts", ())
    return not all(any(part.replace("_", "-").endswith("leg-" + side) for part in names)
                   for side in ("left", "right"))


def _live_motion(actor, motion):
    if kick_only(actor):
        return "shrine_slash_kick" if actor.preset == "ryomen_sukuna" else "aerial_downward_kick"
    cycle = BASIC_ATTACK_MOTIONS.get(actor.preset)
    if cycle:
        missing = body_links.broken(actor)
        if body_links.RIGHT in missing:
            return cycle[1]  # left punch / elbow
        if body_links.LEFT in missing and motion == cycle[1]:
            return cycle[0]
    return motion


def resolve_melee_contact(game, actor, opponent, hit_pos, *, origin=None, director=None, invulnerable=False, lethal=False, imbued_skill: str | None = None, punch_direction=None) -> dict:
    """Execute the next step of the actor's character-specific melee combo,
    with passive Black Flash proc and Domain Clash interruption."""
    import boss_ai

    if not can_swing(actor):
        return {"ok": False, "reason": "no_striking_limb", "black_flash": False}
    hp_floor = 0.0 if lethal else 1.0
    damage_room = max(0.0, float(opponent.hp) - hp_floor)
    if not opponent.alive or invulnerable or damage_room <= 0.0:
        return {"ok": False, "reason": "no_damage_contact", "black_flash": False}
    guard = getattr(opponent, "_active_counter", None)
    guard_active = guard is not None and float(getattr(opponent, "_tactical_active_timer", 0.0)) > 0.0
    if guard_active and float(guard.damage_mult) <= 0.0:
        import combat_feel
        combat_feel.confirm_player_hit(actor, opponent, 0.0, guarded=True, game=game, hit_pos=hit_pos)
        return {"ok": False, "reason": "guarded", "black_flash": False}

    kit = get_melee_kit(getattr(actor, "preset", ""))
    now = float(getattr(game, "elapsed", 0.0))
    last_at = float(getattr(actor, "_player_combo_at", -10.0))
    if now - last_at > COMBO_RESET_WINDOW:
        step = 0
    else:
        step = int(getattr(actor, "_player_combo_idx", 0)) % len(kit)
    move = kit[step]
    if kick_only(actor):
        # Keep this step's budget, reach, launch and cadence. Never upgrade
        # the first tap to a finisher or transfer a hand enchantment.
        move = replace(move, name="unarmed_kick", label="踢击", action="combo_kick")
        imbued_skill = None
    actor._player_combo_idx = (step + 1) % len(kit)
    actor._player_combo_at = now
    actor._strike_timer = 0.30
    actor._combo_step = step

    # A successful guard consumes the contact without opening a Black Flash roll.
    bf_proc = not guard_active and _roll_passive_black_flash(actor, move, now)
    in_zone_before = in_black_flash_zone(actor, now)
    zone_mult = 1.20 if in_zone_before else 1.0
    damage = min(damage_room, round(move.damage * zone_mult * (BLACK_FLASH_DAMAGE_MULT if bf_proc else 1.0)
                                    * (guard.damage_mult if guard_active else 1.0), 1))

    if bf_proc:
        previous_streak = int(getattr(actor, "_black_flash_streak", 0)) if in_zone_before else 0
        actor._black_flash_streak = previous_streak + 1
        actor._black_flash_zone_until = now + BLACK_FLASH_ZONE_DURATION
        actor._black_flash_count = int(getattr(actor, "_black_flash_count", 0)) + 1
        if float(getattr(actor, "domain_burnout", 0.0)) > 0.0:
            actor.domain_burnout = max(0.0, float(actor.domain_burnout) - 2.5)
    elif not guard_active:
        # A landed, eligible non-Black-Flash breaks the chain, not the flow state.
        actor._black_flash_streak = 0

    visuals = BASIC_ATTACK_MOTIONS.get(getattr(actor, "preset", ""), ())
    motion = ""
    if visuals:
        visual_step = 0 if now - last_at > COMBO_RESET_WINDOW else int(getattr(actor, "_basic_motion_idx", 0)) % len(visuals)
        motion = visuals[visual_step]
        actor._basic_motion_idx = (visual_step + 1) % len(visuals)
    motion = _live_motion(actor, motion)
    if director is not None:
        director.active_combo = None
        director._set_action(actor.identifier, move.action, 0.30, motion=motion)
        director._set_action(
            opponent.identifier,
            "launched" if (move.launch or bf_proc) else "hit_flinch",
            0.44 if bf_proc else (0.38 if move.launch else 0.32),
            airborne=(move.launch or bf_proc),
            hit_flash=0.45 if bf_proc else (0.32 if move.launch else 0.24),
        )

    opponent.hp = max(hp_floor, float(opponent.hp) - damage)
    if lethal and opponent.hp <= 0.0:
        opponent.dead = True
    import combat_feel
    combat_feel.confirm_player_hit(
        actor,
        opponent,
        damage,
        critical=bf_proc,
        guarded=guard_active,
        guard_broken=bool(guard_active and damage >= 24.0),
        game=game,
        hit_pos=hit_pos,
    )
    if bf_proc and damage > 0.0:
        observer = boss_ai.CONFIRMED_HIT_OBSERVERS.get(getattr(actor, "preset", ""))
        if observer is not None:
            observer(game, actor, opponent, "black_flash", damage)
    if guard_active:
        opponent._active_counter = None
        actor._tactical_recovery_open = max(float(getattr(actor, "_tactical_recovery_open", 0.0)), guard.punish_window)
        actor.hp = max(1.0, float(actor.hp) - guard.counter_damage)
    opponent._hit_flash = max(float(getattr(opponent, "_hit_flash", 0.0)), 0.45 if bf_proc else (0.34 if move.launch else 0.24))
    opponent._recoil_timer = max(float(getattr(opponent, "_recoil_timer", 0.0)), 0.48 if bf_proc else (0.40 if move.launch else 0.28))
    opponent._last_hit_damage = damage
    opponent._last_hit_at = now

    # Directional knockback away from attacker (never pushes through walls)
    dx = float(opponent.anchor[0]) - float(actor.anchor[0])
    dz = float(opponent.anchor[1]) - float(actor.anchor[1])
    dist = math.hypot(dx, dz)
    # On metric vector maps the fourth hit launches a body, not an
    # instantaneous blast at the fist. No homing to a nearby building.
    vector_contacts = (getattr(getattr(game, "scene_blueprint", None), "unit_system", "") == "metre"
                       and getattr(getattr(game, "collision", None), "vector_buildings", None) is not None)
    launch_body = (dist > 1e-4 and move.launch and not guard_active and not imbued_skill
                   and opponent.alive and damage > 0. and vector_contacts)
    if launch_body:
        speed = move.knockback * 3.2  # same conversion as heavy skill launches
        opponent.knockback_vel = [dx / dist * speed, dz / dist * speed]
        opponent._slam_penetrations = 0
        opponent._melee_wall_radius = max(move.blast_radius, 9.2 if bf_proc else 0.)
    elif dist > 1e-4 and move.launch:
        nx, nz = dx / dist, dz / dist
        kb_dist = move.knockback * (0.24 if bf_proc else 0.18)
        boss_ai._move_actor(
            game,
            opponent,
            nx * kb_dist,
            nz * kb_dist,
            allow_wall_pass=False,
        )
    if move.launch or bf_proc:
        opponent._jump_vy = max(float(getattr(opponent, "_jump_vy", 0.0)), 8.2 if bf_proc else 7.2)

    feel = game.combat_feel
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
    callout = f"黑闪 · 被动触发!! -{damage:.0f}" if bf_proc else f"{move.label} -{damage:.0f}"
    feel.spawn_text(
        (float(hit_pos[0]), float(hit_pos[1]) + (1.6 if bf_proc else 1.0), float(hit_pos[2])),
        callout,
        "#ff1a3c" if bf_proc else move.color,
        duration=1.25 if bf_proc else 0.90,
        target_id=opponent.identifier, damage=damage,
    )
    ring_r = 13.5 if bf_proc else move.shock_radius
    if ring_r > 0.0:
        feel.spawn_shock_ring(hit_pos, max_radius=ring_r, color=arc_color, duration=0.52 if bf_proc else 0.42)
    blast_r = max(move.blast_radius, 9.2 if bf_proc else 0.0)
    if vector_contacts and bf_proc:
        # A body contact can push loose fragments. Only a later collision of
        # the launched victim with a solid face owns structural destruction.
        import skill_scene_interactions as scene_skills
        scene_skills.actor_contact(game, "black_flash", hit_pos)
    elif not vector_contacts and blast_r > 0.0 and hasattr(game, "destruct_environment"):
        try:
            game.destruct_environment("blast", hit_pos, blast_r, strength=2.6 if bf_proc else 2.2)
        except Exception:
            pass

    # Domain clash interruption: melee pressure (especially passive Black Flash) strains & shatters domains
    dm = getattr(game, "domain_manager", None)
    if dm is not None and opponent.identifier in getattr(dm, "active", {}):
        interrupt_mult = 2.1 if bf_proc else (1.8 if move.launch else 1.35)
        dm.notify_owner_damaged(game, opponent.identifier, damage * interrupt_mult)
        dom = dm.active.get(opponent.identifier)
        if dom is not None and dom.maintain_hp <= 1e-6:
            feel.spawn_text(
                (float(hit_pos[0]), float(hit_pos[1]) + 2.4, float(hit_pos[2])),
                "领域打断 · 崩坏!!",
                "#ff4d6d",
                duration=1.3,
            )
            feel.spawn_shock_ring(hit_pos, max_radius=14.0, color="#ff4d6d", duration=0.55)
            feel.trigger_hitstop(0.085, kind="black_flash" if bf_proc else "impact")
            dm.update(game, 0.016)
        elif dom is not None and (move.launch or bf_proc):
            feel.spawn_text(
                (float(hit_pos[0]), float(hit_pos[1]) + 2.1, float(hit_pos[2])),
                "领域动摇!",
                "#ffd15c",
                duration=0.9,
            )

    imbued_info = None
    if imbued_skill in IMBUED_MELEE_SKILLS:
        import skill_scene_interactions as scene_skills
        # Resolve punch force direction (horizontal XZ unit vector)
        if punch_direction is not None and math.hypot(punch_direction[0], punch_direction[2]) > 1e-5:
            plen = math.hypot(punch_direction[0], punch_direction[2])
            p_dx, p_dz = float(punch_direction[0]) / plen, float(punch_direction[2]) / plen
        elif dist > 1e-4:
            p_dx, p_dz = dx / dist, dz / dist
        else:
            p_dx, p_dz = 0.0, -1.0

        if imbued_skill == "lapse_blue":
            # 苍拳：短时吸力牵引对手至拳前（走真实碰撞/不隔墙），并卷吸附近已脱落轻碎块
            if not hasattr(game, "_blue_punch_pulls"):
                game._blue_punch_pulls = []
            game._blue_punch_pulls.append(
                BluePunchPull(
                    attacker_id=actor.identifier,
                    target_id=opponent.identifier,
                    dir_x=p_dx,
                    dir_z=p_dz,
                    remaining=BLUE_PUNCH_PULL_DURATION,
                    hold_distance=BLUE_PUNCH_HOLD_DISTANCE,
                    pull_speed=BLUE_PUNCH_PULL_SPEED,
                )
            )
            debris_pulled = scene_skills.move_loose(
                game,
                hit_pos,
                radius=BLUE_PUNCH_DEBRIS_RADIUS,
                impulse=BLUE_PUNCH_DEBRIS_IMPULSE,
                require_los=True,
            )
            feel.spawn_shock_ring(hit_pos, max_radius=4.5, color="#28b8ff", duration=0.35)
            imbued_info = {
                "skill": "lapse_blue",
                "pull_duration": BLUE_PUNCH_PULL_DURATION,
                "debris_moved": int(debris_pulled),
            }
        elif imbued_skill == "reversal_red":
            # 赫拳：以真实接触点为中心，强击退 + 少量爆炸伤害 + 直径1m/半径0.5m冲击波 + 外推碎块
            # 同一目标仅结算一次爆炸伤害，黑闪仅随原拳判定一次（此处不再重掷）
            boss_ai._move_actor(
                game,
                opponent,
                p_dx * (RED_PUNCH_KNOCKBACK * 0.25),
                p_dz * (RED_PUNCH_KNOCKBACK * 0.25),
                allow_wall_pass=False,
            )
            kb_x, kb_z = getattr(opponent, "knockback_vel", None) or (0.0, 0.0)
            opponent.knockback_vel = [float(kb_x) + p_dx * RED_PUNCH_KNOCKBACK, float(kb_z) + p_dz * RED_PUNCH_KNOCKBACK]

            explosion_targets = []
            settled_ids = set()
            hx, hy, hz = float(hit_pos[0]), float(hit_pos[1]), float(hit_pos[2])
            for candidate in game.roster.actors.values():
                if candidate.identifier == actor.identifier or not candidate.alive:
                    continue
                if not boss_ai.are_factions_hostile(actor.faction, getattr(candidate, "faction", "hostile")):
                    continue
                if candidate.identifier in settled_ids:
                    continue
                cx, cy, cz = boss_ai._actor_pos(candidate)
                # Primary contact target is at contact point; others must be within 0.50m radius of hit_pos
                is_primary = candidate.identifier == opponent.identifier
                in_wave = math.hypot(cx - hx, cz - hz) <= RED_PUNCH_SHOCKWAVE_RADIUS + 1e-9
                if not (is_primary or in_wave):
                    continue
                settled_ids.add(candidate.identifier)
                candidate.hp = max(1.0, float(candidate.hp) - RED_PUNCH_EXPLOSION_DAMAGE)
                explosion_targets.append(candidate.identifier)

            debris_pushed = scene_skills.move_loose(
                game,
                hit_pos,
                radius=RED_PUNCH_DEBRIS_RADIUS,
                impulse=RED_PUNCH_DEBRIS_IMPULSE,
                require_los=True,
            )
            feel.spawn_shock_ring(hit_pos, max_radius=RED_PUNCH_SHOCKWAVE_RADIUS, color="#ff4455", duration=0.35)
            imbued_info = {
                "skill": "reversal_red",
                "shockwave_radius": RED_PUNCH_SHOCKWAVE_RADIUS,
                "explosion_damage": RED_PUNCH_EXPLOSION_DAMAGE,
                "knockback": RED_PUNCH_KNOCKBACK,
                "explosion_targets": explosion_targets,
                "debris_moved": int(debris_pushed),
            }

    if hasattr(game, "_set_message"):
        tag = f"黑闪·{move.label}" if bf_proc else move.label
        game._set_message(f"{actor.identifier.upper()} [{tag}] -> {opponent.identifier.upper()} (-{damage:.0f})")
    return {
        "ok": True,
        "command": "player_attack",
        "actor": actor.identifier,
        "target": opponent.identifier,
        "action": move.action,
        **({"motion": motion} if motion else {}),
        "contact": [round(float(c), 3) for c in hit_pos],
        "move": move.name,
        "label": move.label,
        "combo_step": step + 1,
        "damage": damage,
        "black_flash": bf_proc,
        "black_flash_streak": int(getattr(actor, "_black_flash_streak", 0)) if in_black_flash_zone(actor, now) else 0,
        "in_zone": in_black_flash_zone(actor, now),
        **({"imbued": imbued_info} if imbued_info is not None else {}),
    }



def play_melee_whiff(game, director, actor):
    """Show the next basic swing without changing combo, hit, or movement state."""
    kit = get_melee_kit(actor.preset)
    now = float(game.elapsed)
    fresh = now - float(getattr(actor, "_player_combo_at", -10.0)) > COMBO_RESET_WINDOW
    step = 0 if fresh else int(getattr(actor, "_player_combo_idx", 0)) % len(kit)
    visuals = BASIC_ATTACK_MOTIONS.get(actor.preset, ())
    motion = visuals[(0 if fresh else int(getattr(actor, "_basic_motion_idx", 0))) % len(visuals)] if visuals else ""
    motion = _live_motion(actor, motion)
    action = "combo_kick" if kick_only(actor) else kit[step].action
    director._set_action(actor.identifier, action, .30, motion=motion)
    return motion


def execute_melee_attack(bridge, actor, opponent, hit_pos, *, origin=None, imbued_skill=None, punch_direction=None) -> dict:
    until = bridge.invincible_until.get(opponent.identifier, 0.0)
    return resolve_melee_contact(bridge.game, actor, opponent, hit_pos, origin=origin, director=bridge.director,
                                 invulnerable=float(bridge.game.elapsed) < until, imbued_skill=imbued_skill,
                                 punch_direction=punch_direction)


def ai_melee_can_reach(game, actor, opponent):
    if not (actor.alive and opponent.alive and can_swing(actor)) or math.dist(actor.anchor, opponent.anchor) > 3.5:
        return False
    import boss_ai
    import skill_scene_interactions
    return skill_scene_interactions.clear_segment(game, boss_ai._actor_pos(actor), boss_ai._actor_pos(opponent), reach=3.5)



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
            actor.base_y = shell.vertical(bridge.game, actor, float(near_bldg.height))
            actor._jump_vy = 3.5
            label = "苍 · 借楼拉扯!" if is_gojo else "借楼拉扯 · 制高点!"
        else:
            boss_ai._move_actor(bridge.game, actor, -ux * 11.5, -uz * 11.5, allow_wall_pass=False)
            actor._jump_vy = max(float(getattr(actor, "_jump_vy", 0.0)), 7.6)
            label = "苍 · 压缩拉扯!" if is_gojo else "地形拉扯 · 脱战!"

    new_pos = (float(actor.anchor[0]), float(actor.base_y) + 1.8, float(actor.anchor[1]))
    bridge.director._set_action(actor.identifier, "dash_in", 0.32, dashing=True)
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
