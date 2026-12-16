"""Original colossus, arena geometry and combat state for Sunfall Vale."""

from __future__ import annotations

import math
import random
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

import mahoraga_adaptation as adaptation
from skill_effects import BuffModifier


ARENA_CENTER = (55.0, -35.0)
ARENA_RADIUS = 30.0
BOSS_AGGRO_RADIUS = ARENA_RADIUS + 4.0
BOSS_HEIGHT = 17.2
BOSS_MAX_HP = 750.0
BOSS_MAX_POISE = 300.0


def _normalize(vector):
    length = math.sqrt(sum(value * value for value in vector))
    if length <= 1e-12:
        return (0.0, 1.0, 0.0)
    return tuple(value / length for value in vector)


def _sub(left, right):
    return tuple(a - b for a, b in zip(left, right))


def _distance_to_segment(point, start, end):
    segment = _sub(end, start)
    length_squared = sum(value * value for value in segment)
    if length_squared <= 1e-12:
        return math.dist(point, start), 0.0
    relative = _sub(point, start)
    ratio = max(0.0, min(1.0, sum(
        a * b for a, b in zip(relative, segment)
    ) / length_squared))
    closest = tuple(
        start[index] + segment[index] * ratio
        for index in range(3)
    )
    return math.dist(point, closest), ratio


@dataclass
class ArenaRingCollider:
    x: float
    z: float
    radius: float
    gate_angle: float = math.pi * 0.5
    gate_half_angle: float = math.radians(11.0)
    gate_open: bool = True
    thickness: float = 1.7
    label: str = "arena-ring"

    def contains_boundary(self, x, z, clearance=0.55):
        dx, dz = x - self.x, z - self.z
        radial = math.hypot(dx, dz)
        if abs(radial - self.radius) > self.thickness + clearance:
            return False
        angle = math.atan2(dz, dx)
        delta = abs((angle - self.gate_angle + math.pi) % math.tau - math.pi)
        if self.gate_open and delta <= self.gate_half_angle:
            return False
        return True


@dataclass(frozen=True)
class BossCollider:
    x: float
    z: float
    radius: float
    label: str = "boss"


@dataclass
class ArmorPlate:
    identifier: str
    glyph_indexes: tuple[int, ...]
    destroyed: bool = False


@dataclass
class MonsterActor:
    identifier: str
    preset: str
    anchor: tuple[float, float]
    glyph_indexes: tuple[int, ...]
    base_y: float
    max_hp: float
    hp: float
    speed: float = 1.0
    size: float = 1.0
    move_axis: tuple[float, float] = (1.0, 0.0)
    move_span: float = 0.0
    max_poise: float = 0.0
    poise: float = 0.0
    freeze_remaining: float = 0.0
    vector_mode: str = ""
    vector_strength: float = 0.0
    vector_anchor: tuple[float, float, float] = (0.0, 0.0, 0.0)
    vector_control_remaining: float = 0.0
    time_lock_remaining: float = 0.0
    dead: bool = False
    roster_visible: bool = True
    bleed_per_second: float = 0.0
    severed: bool = False
    armor: tuple[ArmorPlate, ...] = ()
    core_indexes: tuple[int, ...] = ()
    phase: int = 1
    stagger_remaining: float = 0.0
    last_hit: float = 0.0
    last_event: str = ""
    buffs: list[BuffModifier] = field(default_factory=list)
    part_glyphs: dict[str, tuple[int, ...]] = field(
        default_factory=dict,
        repr=False,
    )
    upper_glyphs: tuple[int, ...] = ()
    lower_glyphs: tuple[int, ...] = ()
    severed_parts: set[str] = field(default_factory=set)
    body_breaks: dict = field(default_factory=dict, init=False)
    arm_rct_zone: str = field(default="", init=False)
    arm_rct_remaining: float = field(default=0., init=False)
    link_damage: dict = field(default_factory=dict, init=False)
    detached_glyphs: dict = field(default_factory=dict, init=False, repr=False)
    cut_offsets: dict[int, tuple[float, float, float]] = field(
        default_factory=dict,
        repr=False,
    )
    center_height: float = 1.8
    patrol_phase: float = 0.0
    adaptation_stacks: dict[str, int] = field(default_factory=dict)
    adaptation_immune: set[str] = field(default_factory=set)
    adaptation_wheel_angle: float = 0.0
    adaptation_last_family: str = ""
    adaptation_turn_count: int = 0
    limb_repair: adaptation.LimbRepair | None = field(default=None, init=False, repr=False)
    domain_clashed: bool = False
    mirror_echoes: int = 0
    field_pressure: float = 0.0
    stance: str = "normal"
    part_damage: dict[str, float] = field(default_factory=dict)
    magic_absorbed_total: float = 0.0
    severed_drop: dict[str, float] = field(default_factory=dict)
    faction: str = "hostile"
    ai_archetype: str = "auto"
    aggro_table: dict[str, float] = field(default_factory=dict)
    ai_target_id: str = ""
    ai_cooldown: float = 0.0
    ai_telegraph: float = 0.0
    ai_pending_skill: str = ""
    ai_cast_count: int = 0
    knockback_vel: list[float] = field(default_factory=lambda: [0.0, 0.0])

    @property
    def alive(self):
        return not self.dead and self.hp > 0.0

    @property
    def frozen(self):
        return self.freeze_remaining > 0.0

    @property
    def armor_intact(self):
        return sum(not plate.destroyed for plate in self.armor)

    def hp_multiplier(self):
        multiplier = 1.5 if self.stagger_remaining > 0.0 else 1.0
        if self.preset == "colossus" and self.phase == 2:
            multiplier *= 1.18
        for buff in self.buffs:
            multiplier *= buff.hp_multiplier
        return multiplier

    def poise_multiplier(self):
        multiplier = 1.0
        if self.preset == "colossus" and self.phase == 2:
            multiplier *= 1.12
        for buff in self.buffs:
            multiplier *= buff.poise_multiplier
        return multiplier

    def apply_hp_damage(self, amount):
        amount = max(0.0, float(amount))
        if not self.alive or amount <= 0.0:
            return 0.0
        applied = min(self.hp, amount * self.hp_multiplier())
        self.hp -= applied
        self.last_hit = applied
        if self.preset == "thrall" and not self.severed and applied > 0.0:
            self.severed = True
            self.bleed_per_second = 12.0
        if self.hp <= 1e-6:
            self.hp = 0.0
            self.dead = True
            self.last_event = "defeated"
        return applied

    def register_adaptation(self, skill_key, *, kind="", exposure=None):
        family = adaptation.phenomenon_for(skill_key, kind)
        if self.preset != "mahoraga" or not family or not self.alive:
            return 1.0, 0, False
        mult = adaptation.hit_multiplier(self, family)
        turns = self.adaptation_stacks.get(family, 0)
        if mult == 0.0:
            self.last_event = f"immune:{family}"
            return 0.0, adaptation.MAX_TURNS, False
        if exposure is not None and not exposure.take(self.identifier, family):
            return mult, turns, False
        turns += 1
        self.adaptation_stacks[family] = turns
        self.adaptation_wheel_angle = (self.adaptation_wheel_angle + math.pi * 0.25) % math.tau
        self.adaptation_turn_count += 1
        self.adaptation_last_family = family
        newly_immune = turns == adaptation.MAX_TURNS
        if newly_immune:
            self.adaptation_immune.add(family)
            adaptation.begin_limb_repair(self)
            self.last_event = f"adapted:{family}"
        else:
            self.last_event = f"adapting:{family}:{turns}/{adaptation.MAX_TURNS}"
        return mult, turns, newly_immune

    def commit_wheel_contact(self, result, skill_id, skill_group, exposure):
        """Only settled contacts generate wheel and counter events, once per cast."""
        before = self.adaptation_turn_count
        mult, turns, newly = self.register_adaptation(skill_id, kind=skill_group, exposure=exposure)
        if newly:
            result["events"].append(f"mahoraga-adapted:{skill_id}")
        elif mult == 0.:
            family = adaptation.phenomenon_for(skill_id, skill_group)
            if exposure is None or exposure.take(self.identifier, family):
                result["events"].append(f"mahoraga-immune:{skill_id}")
        elif self.adaptation_turn_count > before:
            result["events"].append(f"mahoraga-wheel:{turns}/{adaptation.MAX_TURNS}")

    def resolve_skill_interaction(
        self, skill_id, skill_group, base_damage, *,
        force_pressure=0.0, ignore_armor=False, hit_parts=(), is_domain=False,
        adaptation_exposure=None, defer_adaptation=False,
    ):
        controller = getattr(self, "combat_controller", None)
        if controller is not None:
            result = controller.resolve_incoming_skill(
                skill_id,
                skill_group,
                base_damage,
                is_domain=is_domain,
                hit_parts=hit_parts,
                force_pressure=force_pressure,
                ignore_armor=ignore_armor,
            )
            result.setdefault("absorbed", 0.0)
            result.setdefault("severed_parts", [])
            result.setdefault("armor_broken", [])
            result.setdefault("stance", self.stance)
            return result
        dmg = max(0.0, float(base_damage)) if self.alive else 0.0
        res = {"effective_damage": dmg, "absorbed": 0.0, "events": [], "severed_parts": [], "armor_broken": [], "stance": self.stance}
        if not self.alive:
            return res

        if self.preset == "mahoraga" and dmg > 0.0:
            family = adaptation.phenomenon_for(skill_id, skill_group)
            mult = adaptation.hit_multiplier(self, family)
            res["effective_damage"] *= mult
            res["adaptation_blocked"] = mult == 0.0
        elif self.preset == "abyss_seraph":
            if skill_group == "magic_arcane" and self.armor_intact > 0 and not ignore_armor:
                self.hp = min(self.max_hp, self.hp + res["effective_damage"] * 0.35)
                self.magic_absorbed_total += res["effective_damage"]
                self.stance = self.last_event = "magic-overcharged"
                res.update(absorbed=res["effective_damage"], effective_damage=0.0, stance=self.stance)
                res["events"].append("magic-absorbed")
                return res
            if (is_domain or ignore_armor) and self.armor_intact > 0:
                idxs = {i for i, p in enumerate(self.armor) if not p.destroyed} if is_domain else {next(i for i, p in enumerate(self.armor) if not p.destroyed)}
                broken = self.destroy_armor(idxs)
                if broken:
                    res["armor_broken"].extend(p.identifier for p in broken)
                    res["events"].append("halo-shattered")
        elif self.preset == "colossus":
            if skill_group == "slash_spatial" and self.armor_intact > 0 and not ignore_armor:
                res["effective_damage"] *= 0.45
                res["events"].append("heavy-armor-resisted-slash")
            elif skill_group == "force_gravity" or skill_id == "starfall_meteor":
                res["effective_damage"] *= 1.25
                force_pressure = max(force_pressure, 45.0)
        elif self.preset == "sukuna_vessel":
            if skill_group == "slash_spatial" and not ignore_armor:
                res["effective_damage"] *= 0.75
            if is_domain:
                self.domain_clashed = True
                self.stance = self.last_event = "domain-clashed"
                self.stagger_remaining = max(self.stagger_remaining, 3.5)
                res["effective_damage"] *= 1.4
                res["events"].append("domain-clash")
        elif self.preset == "mirror_phantom":
            if skill_group == "magic_arcane" and self.stance == "normal" and skill_id not in ("arcane_impact", "starfall_meteor"):
                res["effective_damage"] *= 0.25
                res["events"].append("mirror-refracted")
            if skill_group == "slash_spatial":
                self.mirror_echoes = min(4, self.mirror_echoes + 1)
                res["events"].append(f"mirror-split:{self.mirror_echoes}")
            if self.mirror_echoes > 0 and skill_id in ("arcane_impact", "reversal_red", "hollow_purple", "starfall_meteor"):
                res["effective_damage"] += self.mirror_echoes * 35.0
                self.mirror_echoes = 0
                res["events"].append("mirror-echoes-shattered")

        if force_pressure > 0.0:
            self.field_pressure += float(force_pressure)
            if self.preset == "mirror_phantom" and self.field_pressure >= 60.0 and self.stance != "refraction-broken":
                self.stance = self.last_event = "refraction-broken"
                res["effective_damage"] *= 1.5
                res["events"].append("refraction-broken")
            elif self.preset == "abyss_seraph" and self.field_pressure >= 90.0 and self.stance != "grounded":
                self.stance = self.last_event = "grounded"
                self.speed = max(0.5, self.speed * 0.65)
                res["events"].append("seraph-grounded")
            elif self.preset == "colossus" and self.field_pressure >= 90.0 and self.armor_intact > 0:
                broken = self.destroy_armor({next(i for i, p in enumerate(self.armor) if not p.destroyed)})
                if broken:
                    self.field_pressure, self.stance = 0.0, "armor-cracked"
                    res["armor_broken"].extend(p.identifier for p in broken)
                    res["events"].append("force-shattered-armor")

        if skill_group == "slash_spatial" and hit_parts and res["effective_damage"] > 0.0:
            thresh = 35.0 if ignore_armor else 70.0
            for part in hit_parts:
                if part not in self.severed_parts and any(t in part for t in ("arm", "wing", "blade", "shard", "leg", "armor", "halo")):
                    self.part_damage[part] = self.part_damage.get(part, 0.0) + res["effective_damage"]
                    if self.part_damage[part] >= thresh:
                        self.severed_parts.add(part)
                        res["severed_parts"].append(part)
                        previous_speed = self.speed
                        self.speed = max(0.45, self.speed * 0.92)
                        if self.preset == "mahoraga":
                            if self.limb_repair is None:
                                self.limb_repair = adaptation.LimbRepair()
                            self.limb_repair.speed_loss[part] = previous_speed - self.speed
                        res["events"].append(f"limb-severed:{part}")
                        for i, plate in enumerate(self.armor):
                            if not plate.destroyed and plate.identifier == part:
                                self.destroy_armor({i})
                                res["armor_broken"].append(plate.identifier)
        # Direct callers settle a contact here. Combat runtimes with HP
        # arbitration must wait for an actual, non-lethal damage receipt.
        if (self.preset == "mahoraga" and dmg > 0.
                and (not defer_adaptation or res["adaptation_blocked"])):
            self.commit_wheel_contact(res, skill_id, skill_group, adaptation_exposure)
        res["stance"] = self.stance
        return res

    def apply_poise_damage(self, amount):
        if not self.alive or self.max_poise <= 0.0:
            return 0.0
        if self.stagger_remaining > 0.0:
            return 0.0
        applied = min(self.poise, max(0.0, float(amount)) * self.poise_multiplier())
        self.poise -= applied
        if self.poise <= 1e-6:
            self.poise = 0.0
            self.stagger_remaining = 4.0
            self.last_event = "stagger"
        return applied

    def apply_control(self, seconds, source, payload):
        if not self.alive:
            return 0.0
        requested = max(0.0, float(seconds))
        if self.preset == "colossus":
            requested *= 0.5
            if payload.get("core_charge"):
                requested = max(requested, 4.0)
                self.stagger_remaining = max(self.stagger_remaining, 4.0)
                self.last_event = "interrupted"
        if source == "golden-chain" and requested > 0.0:
            self.freeze_remaining = max(self.freeze_remaining, requested)
            self.vector_control_remaining = max(
                self.vector_control_remaining,
                requested,
            )
            self.vector_mode = str(payload.get("vector_mode", ""))
            self.vector_strength = max(
                0.0,
                float(payload.get("vector_strength", 0.0)),
            )
            self.vector_anchor = self.center()
            self.last_event = "controlled"
        return min(seconds, requested)

    def add_buff(self, modifier):
        if multiplier_positive(modifier):
            self.buffs.append(modifier)

    def destroy_armor(self, indexes=None):
        destroyed = []
        for index, plate in enumerate(self.armor):
            if plate.destroyed:
                continue
            if indexes is not None and index not in indexes:
                continue
            plate.destroyed = True
            destroyed.append(plate)
        if self.phase == 1 and all(plate.destroyed for plate in self.armor):
            self.phase = 2
            self.last_event = "phase-two"
        return destroyed

    def reset(self):
        self.hp = self.max_hp
        self.poise = self.max_poise
        self.freeze_remaining = 0.0
        self.vector_mode = ""
        self.vector_strength = 0.0
        self.vector_anchor = (0.0, 0.0, 0.0)
        self.vector_control_remaining = 0.0
        self.time_lock_remaining = 0.0
        self.dead = False
        self.bleed_per_second = 0.0
        self.severed = False
        self.phase = 1
        self.stagger_remaining = 0.0
        self.last_event = ""
        self.severed_parts.clear()
        self.body_breaks.clear()
        self.arm_rct_zone, self.arm_rct_remaining = "", 0.
        self.link_damage.clear()
        self.detached_glyphs.clear()
        self.cut_offsets.clear()
        self.adaptation_stacks.clear()
        self.adaptation_immune.clear()
        self.adaptation_wheel_angle = 0.0
        self.adaptation_last_family = ""
        self.adaptation_turn_count = 0
        if self.limb_repair is not None:
            self.speed += sum(self.limb_repair.speed_loss.values())
            self.limb_repair = None
        self.domain_clashed = False
        self.mirror_echoes = 0
        self.field_pressure = 0.0
        self.stance = "normal"
        self.part_damage.clear()
        self.magic_absorbed_total = 0.0
        self.severed_drop.clear()
        for plate in self.armor:
            plate.destroyed = False

    def center(self):
        return (
            self.anchor[0],
            self.base_y + self.center_height,
            self.anchor[1],
        )


def multiplier_positive(modifier):
    return all(
        value > 0.0
        for value in (
            modifier.hp_multiplier,
            modifier.poise_multiplier,
            modifier.defense_multiplier,
            modifier.speed_multiplier,
        )
    )


@dataclass(frozen=True)
class BossWarning:
    kind: str
    origin: tuple[float, float, float]
    direction: tuple[float, float, float]
    radius: float
    duration: float
    age: float = 0.0
    gate: tuple[float, float] = (0.0, 0.0)
    gate_radius: float = 0.0

    @property
    def progress(self):
        return min(1.0, self.age / max(1e-6, self.duration))


@dataclass
class Shockwave:
    center: tuple[float, float]
    radius: float = 0.0
    speed: float = 13.5
    max_radius: float = 22.0
    hit_player: bool = False


class BossController:
    """Phase-aware boss AI. Geometry remains in the shared glyph rasterizer."""

    def __init__(self, actor, rng=None):
        self.actor = actor
        self.rng = rng or random.Random(7351)
        self.attack_cooldown = 0.35
        self.warning = None
        self.charging_core = False
        self.charge_timer = 0.0
        self.shockwaves = []
        self.flash = 0.0
        self.challenge_active = False
        self.combat_elapsed = 0.0

    @property
    def phase(self):
        return self.actor.phase

    @property
    def hp(self):
        return self.actor.hp

    @property
    def poise(self):
        return self.actor.poise

    @property
    def stagger_remaining(self):
        return self.actor.stagger_remaining

    @property
    def dead(self):
        return self.actor.dead

    def reset(self, *, challenge=False):
        self.actor.reset()
        self.attack_cooldown = 0.35
        self.warning = None
        self.charging_core = False
        self.charge_timer = 0.0
        self.shockwaves.clear()
        self.flash = 0.0
        self.challenge_active = challenge
        self.combat_elapsed = 0.0

    def start_challenge(self):
        self.reset(challenge=True)

    def interrupt_charge(self):
        if not self.charging_core:
            return False
        self.charging_core = False
        self.charge_timer = 0.0
        self.warning = None
        self.actor.stagger_remaining = max(4.0, self.actor.stagger_remaining)
        self.actor.last_event = "interrupted"
        return True

    def update(
        self,
        dt,
        *,
        player_position,
        ground_fn,
        damage_player,
        in_arena,
        rasterizer=None,
    ):
        events = []
        if not self.actor.alive:
            return events
        dt = max(0.0, min(float(dt), 0.08))
        if self.actor.time_lock_remaining > 0.0:
            self.actor.time_lock_remaining = max(
                0.0,
                self.actor.time_lock_remaining - dt,
            )
            return events
        self._apply_motion(rasterizer)
        self.flash = max(0.0, self.flash - dt)
        if self.actor.vector_control_remaining > 0.0:
            self.actor.vector_control_remaining = max(
                0.0,
                self.actor.vector_control_remaining - dt,
            )
            if self.actor.vector_control_remaining <= 0.0:
                self.actor.vector_mode = ""
                self.actor.vector_strength = 0.0
        if self.actor.freeze_remaining > 0.0:
            self.actor.freeze_remaining = max(
                0.0,
                self.actor.freeze_remaining - dt,
            )
            if self.actor.freeze_remaining <= 0.0:
                self.actor.vector_mode = ""
                self.actor.vector_strength = 0.0
            if self.actor.last_event == "interrupted":
                events.append("The core charge collapses in golden chains.")
            return events
        if self.actor.stagger_remaining > 0.0:
            self.actor.stagger_remaining = max(
                0.0,
                self.actor.stagger_remaining - dt,
            )
            if self.actor.stagger_remaining <= 0.0:
                self.actor.poise = self.actor.max_poise
                events.append("The colossus regains its footing.")
            return events
        if not self.challenge_active or not in_arena:
            return events

        self.combat_elapsed += dt
        px, py, pz = player_position
        if self.warning is not None:
            warning = self.warning
            age = min(warning.duration, warning.age + dt)
            self.warning = BossWarning(
                warning.kind,
                warning.origin,
                warning.direction,
                warning.radius,
                warning.duration,
                age,
                warning.gate,
                warning.gate_radius,
            )
            if age >= warning.duration:
                hit, message = self._resolve_warning(
                    warning,
                    player_position,
                    ground_fn,
                )
                if hit:
                    damage_player(
                        self._attack_damage(warning.kind),
                        warning.origin,
                    )
                if message:
                    events.append(message)
                self.warning = None
                self.attack_cooldown = (
                    0.9 if self.phase == 2 else 1.45
                )

        if self.charging_core:
            self.charge_timer = max(0.0, self.charge_timer - dt)
            if self.charge_timer <= 0.0:
                self.charging_core = False
                self.warning = BossWarning(
                    kind="core-burst",
                    origin=self.actor.center(),
                    direction=(0.0, 0.0, 0.0),
                    radius=ARENA_RADIUS * 0.66,
                    duration=1.15,
                )
                events.append("The exposed core detonates.")

        for wave in list(self.shockwaves):
            previous = wave.radius
            wave.radius = min(
                wave.max_radius,
                wave.radius + wave.speed * dt,
            )
            distance = math.hypot(px - wave.center[0], pz - wave.center[1])
            if (
                not wave.hit_player
                and previous - 0.7 <= distance <= wave.radius + 0.7
            ):
                jump_height = py - ground_fn(px, pz)
                if jump_height < 0.92:
                    wave.hit_player = True
                    damage_player(18.0, (wave.center[0], 0.0, wave.center[1]))
                    events.append("The quake ring breaks your guard.")
            if wave.radius >= wave.max_radius:
                self.shockwaves.remove(wave)

        self.attack_cooldown = max(0.0, self.attack_cooldown - dt)
        if (
            self.warning is None
            and not self.charging_core
            and self.attack_cooldown <= 0.0
        ):
            if self.actor.hp <= self.actor.max_hp * 0.30:
                self.charging_core = True
                self.charge_timer = 4.0
                events.append("CORE CONVERGES — bind the colossus!")
            else:
                self._choose_attack(player_position)

        return events

    def _apply_motion(self, rasterizer):
        if rasterizer is None:
            return
        indexes = np.asarray(self.actor.glyph_indexes, dtype=np.intp)
        if not len(indexes):
            return
        breathe = 0.05 * math.sin(self.combat_elapsed * 1.8)
        positions = rasterizer.positions[indexes]
        scale = self.actor.size - 1.0
        rasterizer.offsets[indexes, 0] = (
            (positions[:, 0] - self.actor.anchor[0]) * scale
        )
        rasterizer.offsets[indexes, 1] = (
            breathe + (positions[:, 1] - self.actor.base_y) * scale
        )
        rasterizer.offsets[indexes, 2] = (
            (positions[:, 2] - self.actor.anchor[1]) * scale
        )
        if self.actor.vector_mode == "bind":
            center = np.asarray(self.actor.center(), dtype=np.float32)
            world_positions = positions + rasterizer.offsets[indexes]
            rasterizer.offsets[indexes] += (
                center[None, :] - world_positions
            ) * self.actor.vector_strength
        elif self.actor.vector_mode in ("attract", "attract_bind"):
            center = np.asarray(self.actor.vector_anchor, dtype=np.float32)
            world_positions = positions + rasterizer.offsets[indexes]
            rasterizer.offsets[indexes] += (
                center[None, :] - world_positions
            ) * self.actor.vector_strength
        for plate in self.actor.armor:
            if not plate.destroyed:
                continue
            plate_indexes = np.asarray(plate.glyph_indexes, dtype=np.intp)
            rasterizer.offsets[plate_indexes, 1] = -2.2
            rasterizer.offsets[plate_indexes, 0] = (
                2.4 if plate_indexes[0] % 2 else -2.4
            )

    def _choose_attack(self, player_position):
        cx, _cy, cz = self.actor.center()
        px, _py, pz = player_position
        distance = math.hypot(px - cx, pz - cz)
        roll = self.rng.random()
        if distance < 9.5 and roll < 0.72:
            direction = _normalize((px - cx, 0.0, pz - cz))
            self.warning = BossWarning(
                "sweep",
                self.actor.center(),
                direction,
                radius=10.5,
                duration=0.82 if self.phase == 2 else 1.05,
            )
        elif roll < 0.48:
            self.warning = BossWarning(
                "quake",
                (cx, self.actor.base_y, cz),
                (0.0, 0.0, 0.0),
                radius=22.0,
                duration=0.95,
            )
        else:
            self.warning = BossWarning(
                "rocks",
                self.actor.center(),
                (0.0, 0.0, 0.0),
                radius=3.2,
                duration=1.15 if self.phase == 2 else 1.38,
                gate=(px, pz),
                gate_radius=3.2,
            )

    def _attack_damage(self, kind):
        damage = {
            "sweep": 24.0,
            "quake": 18.0,
            "rocks": 20.0,
            "core-burst": 42.0,
        }.get(kind, 16.0)
        return damage * (1.16 if self.phase == 2 else 1.0)

    def _resolve_warning(self, warning, player_position, ground_fn):
        px, py, pz = player_position
        ox, _oy, oz = warning.origin
        if warning.kind == "sweep":
            dx, dz = px - ox, pz - oz
            distance = math.hypot(dx, dz)
            if distance > warning.radius:
                return False, ""
            if distance > 1e-6:
                dot = (
                    dx / distance * warning.direction[0]
                    + dz / distance * warning.direction[2]
                )
                if dot < math.cos(math.radians(58.0)):
                    return False, ""
            return True, "The stone arm tears across the arena."
        if warning.kind == "quake":
            jump_height = py - ground_fn(px, pz)
            if jump_height >= 0.92:
                return False, "You clear the first quake."
            self.shockwaves.append(Shockwave(
                center=(warning.origin[0], warning.origin[2]),
            ))
            return False, "The arena floor buckles outward."
        if warning.kind == "rocks":
            gx, gz = warning.gate
            if math.hypot(px - gx, pz - gz) <= warning.gate_radius:
                return True, "The falling stones strike true."
            return False, "Falling stones miss the marked ground."
        if warning.kind == "core-burst":
            distance = math.hypot(px - ox, pz - oz)
            return (
                distance <= warning.radius,
                "The core burst floods the stone ring.",
            )
        return False, ""

    def _sync_visibility(self, rasterizer):
        if rasterizer is None:
            return
        indexes = list(self.actor.glyph_indexes)
        visible = self.actor.roster_visible and self.actor.alive
        rasterizer.active[indexes] = visible
        if self.actor.core_indexes:
            core_visible = (
                visible
                and self.actor.phase == 2
                and all(plate.destroyed for plate in self.actor.armor)
            )
            rasterizer.active[list(self.actor.core_indexes)] = core_visible




def add_colossus(builder, ground_fn, x=ARENA_CENTER[0], z=ARENA_CENTER[1]):
    start = len(builder.glyphs)
    base = ground_fn(x, z)
    part_indexes = defaultdict(list)

    def add(position, normal, char, color, part):
        index = len(builder.glyphs)
        builder.add(position, normal, char, color, part)
        part_indexes[part].append(index)

    def ellipsoid(spec):
        cx, cy, cz, rx, ry, rz, part, char, color, lat, lon = spec
        for latitude in range(lat):
            phi = math.pi * (latitude + 0.5) / lat
            for longitude in range(lon):
                theta = math.tau * (
                    longitude + (0.5 if latitude % 2 else 0.0)
                ) / lon
                normal = _normalize((
                    math.sin(phi) * math.cos(theta) / rx,
                    math.cos(phi) / ry,
                    math.sin(phi) * math.sin(theta) / rz,
                ))
                add(
                    (
                        x + cx + rx * math.sin(phi) * math.cos(theta),
                        base + cy + ry * math.cos(phi),
                        z + cz + rz * math.sin(phi) * math.sin(theta),
                    ),
                    normal,
                    char,
                    color,
                    part,
                )

    # Core mass and silhouette.
    ellipsoid((0.0, 9.2, 0.0, 4.6, 6.3, 3.8, "boss-torso", "▓", "#555950", 10, 36))
    ellipsoid((0.0, 13.6, 0.1, 4.6, 2.1, 3.3, "boss-chest", "▒", "#67685b", 7, 30))
    ellipsoid((0.0, 4.5, 0.0, 3.6, 2.8, 3.0, "boss-pelvis", "▓", "#4c504a", 6, 28))
    ellipsoid((0.0, 15.9, 0.7, 1.65, 1.45, 1.45, "boss-head", "◆", "#747367", 5, 16))
    ellipsoid((0.0, 8.2, 3.55, 1.25, 1.55, 0.65, "boss-core", "*", "#ff9d42", 7, 22))

    # Heavy shoulders and long asymmetric arms.
    for side, suffix in ((-1.0, "left"), (1.0, "right")):
        ellipsoid((
            side * 4.4, 13.1, 0.2, 2.25, 2.0, 2.1,
            f"boss-shoulder-{suffix}", "▒", "#77705f", 5, 20,
        ))
        ellipsoid((
            side * 5.7, 10.0, 0.45, 1.55, 3.1, 1.55,
            f"boss-upper-arm-{suffix}", "▒", "#686758", 6, 18,
        ))
        ellipsoid((
            side * 6.7, 5.8, 1.5, 1.35, 2.8, 1.45,
            f"boss-forearm-{suffix}", "=", "#5e6154", 6, 16,
        ))
        ellipsoid((
            side * 7.0, 2.1, 2.2, 1.65, 1.15, 1.8,
            f"boss-fist-{suffix}", "o", "#7b7460", 4, 14,
        ))
        ellipsoid((
            side * 2.1, 2.5, 0.0, 1.65, 2.9, 1.7,
            f"boss-thigh-{suffix}", "▓", "#4e534d", 7, 18,
        ))
        ellipsoid((
            side * 2.3, -2.5, 0.7, 1.45, 2.7, 1.55,
            f"boss-shin-{suffix}", "▒", "#464d48", 6, 16,
        ))
        ellipsoid((
            side * 2.5, -4.9, 1.5, 1.8, 0.75, 2.3,
            f"boss-foot-{suffix}", "=", "#55554e", 3, 12,
        ))

    # Three separately addressable armor shells.
    armor_specs = (
        ("boss-armor-heart", 0.0, -0.4, 4.25),
        ("boss-armor-left", -2.5, 0.45, 3.5),
        ("boss-armor-right", 2.5, 0.45, 3.5),
    )
    plates = []
    for identifier, ox, oz, radius in armor_specs:
        plate_start = len(builder.glyphs)
        for row in range(10):
            phi = math.radians(22.0 + row * 12.0)
            for column in range(11):
                theta = math.radians(-32.0 + column * 6.4)
                px = x + ox + radius * math.cos(phi) * math.sin(theta)
                py = base + 9.0 + radius * math.sin(phi) * 1.15
                pz = z + oz + radius * math.cos(phi) * math.cos(theta)
                normal = _normalize((px - x - ox, py - base - 9.0, pz - z - oz))
                edge = row in (0, 9) or column in (0, 10)
                add(
                    (px, py, pz),
                    normal,
                    "#" if edge else "▓",
                    "#77725f" if edge else "#686856",
                    identifier,
                )
        plates.append(ArmorPlate(
            identifier,
            tuple(range(plate_start, len(builder.glyphs))),
        ))

    # Moss, fissures and crown fragments break the large rocky silhouette.
    rng = random.Random(99173)
    for _ in range(150):
        phi = rng.uniform(0.2, math.pi - 0.2)
        theta = rng.uniform(0.0, math.tau)
        add(
            (
                x + 4.75 * math.sin(phi) * math.cos(theta),
                base + 9.2 + 6.4 * math.cos(phi),
                z + 3.9 * math.sin(phi) * math.sin(theta),
            ),
            (math.sin(phi) * math.cos(theta), math.cos(phi), math.sin(phi) * math.sin(theta)),
            "," if rng.random() < 0.62 else "'",
            "#476b43" if rng.random() < 0.7 else "#789252",
            "boss-moss",
        )
    for strand in range(12):
        angle = math.tau * strand / 12.0
        for level in range(16):
            ratio = level / 15.0
            add(
                (
                    x + (2.5 + ratio * 1.5) * math.cos(angle + ratio * 0.5),
                    base + 13.8 - ratio * 9.7,
                    z + 3.85 + 0.18 * math.sin(level),
                ),
                (math.cos(angle), 0.0, math.sin(angle)),
                "\\" if level % 2 else "/",
                "#d77c4a" if level % 3 else "#ffb35f",
                "boss-crack",
            )
    for horn_side in (-1.0, 1.0):
        for level in range(8):
            add(
                (
                    x + horn_side * (0.85 + level * 0.22),
                    base + 16.0 + level * 0.18,
                    z + 0.7 + level * 0.08,
                ),
                (horn_side, 0.3, 0.2),
                "/" if horn_side > 0 else "\\",
                "#8b8774",
                "boss-crown",
            )

    glyph_indexes = tuple(range(start, len(builder.glyphs)))
    center_height = 8.6
    upper_cut = base + 9.0
    upper = tuple(
        index
        for index in glyph_indexes
        if builder.glyphs[index].position[1] >= upper_cut
    )
    lower = tuple(
        index
        for index in glyph_indexes
        if builder.glyphs[index].position[1] < upper_cut
    )
    actor = MonsterActor(
        identifier="sunfall-colossus",
        preset="colossus",
        anchor=(x, z),
        glyph_indexes=glyph_indexes,
        base_y=base,
        max_hp=BOSS_MAX_HP,
        hp=BOSS_MAX_HP,
        speed=1.0,
        size=1.0,
        max_poise=BOSS_MAX_POISE,
        poise=BOSS_MAX_POISE,
        armor=tuple(plates),
        core_indexes=tuple(part_indexes["boss-core"]),
        center_height=center_height,
        upper_glyphs=upper,
        lower_glyphs=lower,
        part_glyphs={key: tuple(value) for key, value in part_indexes.items()},
    )
    builder.colliders.append(BossCollider(x, z, 3.8))
    return actor


def add_thrall(
    builder,
    ground_fn,
    x,
    z,
    *,
    identifier,
    roster_visible=True,
):
    start = len(builder.glyphs)
    base = ground_fn(x, z)

    def ellipsoid(cx, cy, cz, rx, ry, rz, part, char, color):
        for latitude in range(1, 6):
            phi = math.pi * latitude / 6.0
            for longitude in range(12):
                theta = math.tau * longitude / 12.0
                builder.add(
                    (
                        x + cx + rx * math.sin(phi) * math.cos(theta),
                        base + cy + ry * math.cos(phi),
                        z + cz + rz * math.sin(phi) * math.sin(theta),
                    ),
                    _normalize((
                        math.sin(phi) * math.cos(theta) / rx,
                        math.cos(phi) / ry,
                        math.sin(phi) * math.sin(theta) / rz,
                    )),
                    char,
                    color,
                    part,
                )

    ellipsoid(0.0, 0.92, 0.0, 0.8, 0.62, 0.64, "mist-thrall-body", "▒", "#665875")
    ellipsoid(0.72, 1.35, 0.0, 0.48, 0.5, 0.5, "mist-thrall-head", "▓", "#8b789d")
    for side in (-0.42, 0.42):
        for level in range(4):
            builder.add(
                (x + side, base + 0.08 + level * 0.2, z),
                (0.0, 0.0, 1.0),
                "|",
                "#4b405a",
                "mist-thrall-leg",
            )
    indexes = tuple(range(start, len(builder.glyphs)))
    upper_cut = base + 0.95
    return MonsterActor(
        identifier=identifier,
        preset="thrall",
        anchor=(x, z),
        glyph_indexes=indexes,
        base_y=base,
        max_hp=24.0,
        hp=24.0,
        speed=1.25,
        size=1.0,
        move_axis=(0.0, 1.0),
        move_span=2.2,
        roster_visible=roster_visible,
        center_height=1.0,
        upper_glyphs=tuple(
            index
            for index in indexes
            if builder.glyphs[index].position[1] > upper_cut
        ),
        lower_glyphs=tuple(
            index
            for index in indexes
            if builder.glyphs[index].position[1] <= upper_cut
        ),
        part_glyphs={
            part: tuple(
                index
                for index in indexes
                if builder.glyphs[index].part == part
            )
            for part in {
                builder.glyphs[index].part
                for index in indexes
            }
        },
    )


def add_arena(builder, ground_fn, center=ARENA_CENTER, radius=ARENA_RADIUS):
    cx, cz = center
    gate_angle = math.pi * 0.5

    # Rune floor and concentric battle boundary.
    for ring_radius, count, char in (
        (radius - 1.2, 96, "="),
        (radius * 0.72, 64, "."),
        (radius * 0.33, 42, "·"),
    ):
        for index in range(count):
            angle = math.tau * index / count
            x = cx + ring_radius * math.cos(angle)
            z = cz + ring_radius * math.sin(angle)
            builder.add(
                (x, ground_fn(x, z) + 0.08, z),
                (0.0, 1.0, 0.0),
                char,
                "#766e58" if index % 4 else "#d1a354",
                "arena-rune",
            )

    randomizer = random.Random(20261207)
    for index in range(28):
        angle = math.tau * index / 28.0
        delta = abs((angle - gate_angle + math.pi) % math.tau - math.pi)
        if delta < math.radians(9.5):
            continue
        px = cx + radius * math.cos(angle)
        pz = cz + radius * math.sin(angle)
        pillar_base = ground_fn(px, pz)
        height = randomizer.uniform(2.8, 7.6)
        broken = randomizer.random() < 0.52
        for level in range(6):
            ratio = level / 5.0
            builder.add(
                (
                    px + math.sin(level * 1.7 + index) * 0.16,
                    pillar_base + height * ratio,
                    pz + math.cos(level * 1.3 + index) * 0.16,
                ),
                _normalize((math.cos(angle), 0.0, math.sin(angle))),
                "|" if not broken else "\\" if level > 3 else "|",
                "#5d5d56" if level < 4 else "#83806f",
                "arena-pillar",
            )
    gate_x = cx + radius * math.cos(gate_angle)
    gate_z = cz + radius * math.sin(gate_angle)
    gate_base = ground_fn(gate_x, gate_z)
    for side in (-1.0, 1.0):
        tx = gate_x + side * 3.2
        tz = gate_z
        for level in range(8):
            builder.add(
                (
                    tx,
                    gate_base + level * 0.85,
                    tz,
                ),
                (0.0, 0.0, 1.0),
                "|",
                "#7b5a43",
                "arena-gate",
            )
    monument_x = gate_x - 5.2
    monument_z = gate_z + 1.5
    monument_base = ground_fn(monument_x, monument_z)
    for level in range(7):
        for width in range(-1, 2):
            builder.add(
                (
                    monument_x + width * 0.38,
                    monument_base + level * 0.55,
                    monument_z,
                ),
                (0.0, 0.0, 1.0),
                "|" if level < 5 else "=",
                "#777060" if width else "#a78d62",
                "arena-monument",
            )
    for width in range(-3, 4):
        builder.add(
            (monument_x + width * 0.42, monument_base + 3.95, monument_z),
            (0.0, 1.0, 0.0),
            "◆" if width == 0 else "=",
            "#d5aa62",
            "arena-monument",
        )
    collider = ArenaRingCollider(
        x=cx,
        z=cz,
        radius=radius,
        gate_angle=gate_angle,
    )
    builder.colliders.append(collider)
    return collider


BOSS_PRESET_CATALOG = {
    "colossus": {"name": "日光谷巨像", "max_hp": BOSS_MAX_HP, "max_poise": BOSS_MAX_POISE},
    "mahoraga": {"name": "八握剑异戒神将·魔虚罗", "max_hp": 1200.0, "max_poise": 420.0},
    "sukuna_vessel": {"name": "诅咒之王·宿傩幻影", "max_hp": 980.0, "max_poise": 340.0},
    "mirror_phantom": {"name": "镜界吞噬者·虚数棱镜", "max_hp": 640.0, "max_poise": 240.0},
    "abyss_seraph": {"name": "星骸炽天使（世界Boss）", "max_hp": 1600.0, "max_poise": 520.0},
}


def _add_glyph(builder, parts, pos, normal, char, color, part):
    idx = len(builder.glyphs)
    builder.add(pos, normal, char, color, part)
    parts[part].append(idx)


def _add_ellipsoids(builder, parts, x, base, z, specs):
    for cx, cy, cz, rx, ry, rz, part, char, color, lat, lon in specs:
        for la in range(lat):
            phi = math.pi * (la + 0.5) / lat
            sp, cp = math.sin(phi), math.cos(phi)
            for lo in range(lon):
                th = math.tau * (lo + (0.5 if la % 2 else 0.0)) / lon
                ct, st = math.cos(th), math.sin(th)
                _add_glyph(
                    builder, parts,
                    (x + cx + rx * sp * ct, base + cy + ry * cp, z + cz + rz * sp * st),
                    _normalize((sp * ct / rx, cp / ry, sp * st / rz)), char, color, part,
                )


def _make_boss_actor(builder, start, base, x, z, preset, identifier, hp, poise, speed, center_h, axis, span, parts, armor=(), core=()):
    indexes = tuple(range(start, len(builder.glyphs)))
    split_y = base + center_h - 0.5
    return MonsterActor(
        identifier=identifier, preset=preset, anchor=(x, z), glyph_indexes=indexes, base_y=base,
        max_hp=hp, hp=hp, speed=speed, max_poise=poise, poise=poise, armor=tuple(armor), core_indexes=tuple(core),
        part_glyphs={k: tuple(v) for k, v in parts.items()},
        upper_glyphs=tuple(i for i in indexes if builder.glyphs[i].position[1] >= split_y),
        lower_glyphs=tuple(i for i in indexes if builder.glyphs[i].position[1] < split_y),
        center_height=center_h, move_axis=axis, move_span=span,
    )


def _shade_hex(hex_color: str, factor: float) -> str:
    h = hex_color.lstrip("#")
    r = min(255, max(0, int(int(h[0:2], 16) * factor)))
    g = min(255, max(0, int(int(h[2:4], 16) * factor)))
    b = min(255, max(0, int(int(h[4:6], 16) * factor)))
    return f"#{r:02x}{g:02x}{b:02x}"


def _add_lofted_tube(builder, parts, p0, p1, r0, r1, part, base_color, *, slices=14, rings=18, ridge_power=1.0, aspect_z=0.72, chars=("▓", "▒", "#")):
    """Sculpt an anatomical, tapered, directionally-shaded 3D limb/torso between p0 and p1."""
    dx, dy, dz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    ax_len = max(1e-4, math.sqrt(dx * dx + dy * dy + dz * dz))
    ux, uy, uz = dx / ax_len, dy / ax_len, dz / ax_len
    # Orthonormal basis perpendicular to bone axis
    ref = (0.0, 0.0, 1.0) if abs(uz) < 0.9 else (1.0, 0.0, 0.0)
    rx, ry, rz = uy * ref[2] - uz * ref[1], uz * ref[0] - ux * ref[2], ux * ref[1] - uy * ref[0]
    rl = max(1e-4, math.sqrt(rx * rx + ry * ry + rz * rz))
    rx, ry, rz = rx / rl, ry / rl, rz / rl
    bx, by, bz = uy * rz - uz * ry, uz * rx - ux * rz, ux * ry - uy * rx

    for s in range(slices):
        t = s / max(1, slices - 1)
        cx, cy, cz = p0[0] + dx * t, p0[1] + dy * t, p0[2] + dz * t
        r = r0 + (r1 - r0) * (t ** ridge_power)
        for i in range(rings):
            a = math.tau * i / rings
            ca, sa = math.cos(a), math.sin(a) * aspect_z
            nx, ny, nz = rx * ca + bx * sa, ry * ca + by * sa, rz * ca + bz * sa
            nl = max(1e-4, math.sqrt(nx * nx + ny * ny + nz * nz))
            nx, ny, nz = nx / nl, ny / nl, nz / nl
            # Dramatic top-front directional rim lighting + deep underside shadow
            lit = 0.62 + 0.32 * max(-0.4, ny * 0.6 + nz * 0.7)
            col = _shade_hex(base_color, lit)
            ch = chars[0] if lit > 0.78 else (chars[1] if lit > 0.56 else chars[2])
            _add_glyph(builder, parts, (cx + nx * r, cy + ny * r, cz + nz * r), (nx, ny, nz), ch, col, part)


def _add_blade_arc(builder, parts, p0, p1, width_base, width_tip, part, edge_color, core_color, *, steps=28):
    """Sculpt a sharp, wide, double-edged greatsword / energy blade with fuller & glowing edge."""
    dx, dy, dz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    for st in range(steps):
        t = st / max(1, steps - 1)
        taper = (1.0 - t) * width_base + t * width_tip * (1.0 - 0.85 * (t ** 3))
        cx, cy, cz = p0[0] + dx * t, p0[1] + dy * t, p0[2] + dz * t
        for w in (-1.0, -0.5, 0.0, 0.5, 1.0):
            off = w * taper
            is_edge = abs(w) > 0.8
            _add_glyph(
                builder, parts,
                (cx + off * 0.7, cy + off * 0.25, cz + off * 0.45),
                (0.0, 0.4, 0.9),
                "/" if is_edge else "|",
                edge_color if is_edge else core_color,
                part,
            )


def _add_feathered_wing(builder, parts, shoulder, side, span, height, arch_y, part, primary_col, tip_col):
    """Sculpt a sharp, multi-layered angelic/demonic wing with primary & secondary flight feathers."""
    sx, sy, sz = shoulder
    # Leading edge bone arch
    for st in range(26):
        t = st / 25.0
        bx = sx + side * (t * span)
        by = sy + math.sin(t * math.pi * 0.82) * arch_y - (t ** 2.2) * (height * 0.25)
        bz = sz - t * 2.2
        _add_glyph(builder, parts, (bx, by, bz), (0, 0, 1), "=" if t < 0.5 else "/", tip_col, part)
        # Hanging sharp primary flight feathers from the wing arch
        feather_len = (1.0 - 0.45 * t) * height * (0.55 + 0.55 * math.sin(t * math.pi))
        f_steps = max(4, int(feather_len * 2.2))
        for fs in range(1, f_steps):
            ft = fs / f_steps
            fx = bx + side * (ft * 0.8)
            fy = by - ft * feather_len
            fz = bz - ft * 0.5
            col = _shade_hex(primary_col, 1.05 - 0.45 * ft) if ft < 0.75 else tip_col
            _add_glyph(builder, parts, (fx, fy, fz), (0, 0, 1), "/" if side < 0 else "\\", col, part)


def add_mahoraga(builder, ground_fn, x=ARENA_CENTER[0], z=ARENA_CENTER[1], identifier="mahoraga"):
    """Anatomical dark-fantasy Divine General Mahoraga: V-taper muscular frame, sweeping twin head-wings, jagged Extermination Blade & Dharmachakra."""
    start, base, parts = len(builder.glyphs), ground_fn(x, z), defaultdict(list)
    # 1) Aggressive V-taper torso, narrow armored waist & muscular thighs/shins
    _add_lofted_tube(builder, parts, (x, base + 7.2, z), (x, base + 14.0, z + 0.3), 1.75, 3.6, "mahoraga-torso", "#d8e2f0", slices=16, rings=26, ridge_power=0.85)
    _add_lofted_tube(builder, parts, (x, base + 5.6, z), (x, base + 7.4, z), 2.1, 1.7, "mahoraga-pelvis", "#272e3d", slices=6, rings=20)
    # Gauntlet head with dark visor & four sweeping angular cheek-wings
    _add_lofted_tube(builder, parts, (x, base + 14.0, z + 0.4), (x, base + 16.4, z + 0.5), 1.05, 0.85, "mahoraga-head", "#e6eef9", slices=8, rings=18)
    for side, tag in ((-1.0, "left"), (1.0, "right")):
        # Sweeping sharp facial wing-fins (2 tiers)
        _add_blade_arc(builder, parts, (x + side * 0.9, base + 15.2, z + 0.3), (x + side * 4.2, base + 16.6, z - 1.0), 0.55, 0.08, f"mahoraga-wing-{tag}", "#ffffff", "#b8c7de", steps=14)
        _add_blade_arc(builder, parts, (x + side * 0.9, base + 14.6, z + 0.3), (x + side * 3.5, base + 14.9, z - 0.8), 0.45, 0.06, f"mahoraga-wing-{tag}", "#e6f0ff", "#98abc7", steps=12)
        # Broad angular deltoid -> muscular forearm
        _add_lofted_tube(builder, parts, (x + side * 3.5, base + 13.6, z + 0.2), (x + side * 4.8, base + 9.8, z + 0.5), 1.45, 0.95, f"mahoraga-arm-{tag}", "#cdd9eb", slices=10, rings=16)
        _add_lofted_tube(builder, parts, (x + side * 4.8, base + 9.8, z + 0.5), (x + side * 5.2, base + 6.4, z + 1.4), 1.05, 0.78, f"mahoraga-arm-{tag}", "#dfe8f5", slices=10, rings=16)
        # Athletic planted stance legs
        _add_lofted_tube(builder, parts, (x + side * 1.5, base + 5.8, z), (x + side * 2.1, base + 2.6, z + 0.3), 1.25, 0.85, f"mahoraga-leg-{tag}", "#2e3647", slices=9, rings=16)
        _add_lofted_tube(builder, parts, (x + side * 2.1, base + 2.6, z + 0.3), (x + side * 2.3, base - 0.2, z + 0.6), 0.85, 0.65, f"mahoraga-leg-{tag}", "#b4c2d6", slices=9, rings=14)
    # Tattered dark-indigo battle waist-cloth billowing behind
    _add_blade_arc(builder, parts, (x, base + 6.2, z - 0.8), (x - 1.5, base + 1.2, z - 2.6), 1.8, 2.4, "mahoraga-cloth", "#4a556e", "#1e2433", steps=14)

    # 2) Massive curved Sword of Extermination extending from right forearm
    _add_blade_arc(builder, parts, (x + 5.2, base + 6.8, z + 1.4), (x + 10.6, base + 1.8, z + 3.2), 0.75, 0.15, "mahoraga-blade", "#fff5c0", "#ffd15c", steps=30)

    # 3) Tilted, sculpted Golden Eight-Handled Dharmachakra Wheel floating behind crown
    wy, wz = base + 18.6, z - 1.2
    for r in (3.0, 3.35):
        for i in range(64):
            a = math.tau * i / 64.0
            _add_glyph(builder, parts, (x + r * math.cos(a), wy + 0.85 * math.sin(a), wz + r * math.sin(a) * 0.75), (0, 1, 0), "O" if i % 8 == 0 else "=", "#ffd86b", "mahoraga-wheel")
    for sp in range(8):
        a = math.tau * sp / 8.0
        for st in (0.3, 0.65, 1.0, 1.28):
            _add_glyph(builder, parts, (x + 3.35 * st * math.cos(a), wy + 0.85 * st * math.sin(a), wz + 3.35 * st * math.sin(a) * 0.75), (0, 1, 0), "@" if st > 1.15 else "+", "#fff0a8", "mahoraga-wheel")
    return _make_boss_actor(builder, start, base, x, z, "mahoraga", identifier, 1200.0, 420.0, 1.25, 9.0, (1.0, 0.0), 3.2, parts)


def add_sukuna_vessel(builder, ground_fn, x=ARENA_CENTER[0], z=ARENA_CENTER[1], identifier="sukuna-vessel"):
    """Anatomical King of Curses (Ryomen Sukuna): flared hakama/kimono, 4 sharp arms, cursed markings & crimson aura."""
    start, base, parts = len(builder.glyphs), ground_fn(x, z), defaultdict(list)
    _add_lofted_tube(builder, parts, (x, base + 6.4, z), (x, base + 12.2, z + 0.2), 1.45, 2.8, "sukuna-torso", "#e8c4c8", slices=14, rings=24)
    _add_lofted_tube(builder, parts, (x, base + 0.2, z), (x, base + 6.6, z), 3.6, 1.6, "sukuna-kimono", "#24111a", slices=14, rings=26, chars=("#", "▓", ":"))
    _add_lofted_tube(builder, parts, (x, base + 12.2, z + 0.2), (x, base + 14.3, z + 0.3), 0.95, 0.82, "sukuna-head", "#f2cfd4", slices=8, rings=18)
    # Glowing crimson eyes + spiky hair silhouette
    for sx in (-0.35, 0.35):
        _add_glyph(builder, parts, (x + sx, base + 13.4, z + 1.15), (0, 0, 1), "@", "#ff2a3c", "sukuna-head")
    for side, tag in ((-1.0, "left"), (1.0, "right")):
        _add_lofted_tube(builder, parts, (x + side * 2.7, base + 11.8, z + 0.1), (x + side * 4.5, base + 8.6, z + 0.8), 0.95, 0.65, f"sukuna-upper-arm-{tag}", "#e6b8be", slices=10, rings=14)
        _add_lofted_tube(builder, parts, (x + side * 2.1, base + 9.2, z + 0.4), (x + side * 3.4, base + 6.4, z + 1.6), 0.85, 0.58, f"sukuna-lower-arm-{tag}", "#d99ea6", slices=9, rings=14)
    for i in range(56):
        a = math.tau * i / 56.0
        _add_glyph(builder, parts, (x + 4.4 * math.cos(a), base + 9.5 + 1.4 * math.sin(a * 3), z + 4.4 * math.sin(a)), (0, 1, 0), "/" if i % 4 == 0 else "*", "#ff2a3c", "sukuna-aura")
    return _make_boss_actor(builder, start, base, x, z, "sukuna_vessel", identifier, 980.0, 340.0, 1.4, 7.5, (0.0, 1.0), 4.0, parts)


def add_mirror_phantom(builder, ground_fn, x=ARENA_CENTER[0], z=ARENA_CENTER[1], identifier="mirror-phantom"):
    """Sharp crystalline Mirror Prism Leviathan: angular diamond bipyramid + 6 floating razor crystal shards."""
    start, base, parts, core_y = len(builder.glyphs), ground_fn(x, z), defaultdict(list), ground_fn(x, z) + 9.2
    _add_lofted_tube(builder, parts, (x, core_y, z), (x, core_y + 6.2, z), 3.8, 0.15, "prism-core", "#78f0ff", slices=14, rings=6, chars=("◇", "/", "#"))
    _add_lofted_tube(builder, parts, (x, core_y, z), (x, core_y - 6.2, z), 3.8, 0.15, "prism-core", "#b88cff", slices=14, rings=6, chars=("◇", "\\", "#"))
    for sh in range(6):
        a = math.tau * sh / 6.0
        sx, sy, sz = x + 6.2 * math.cos(a), core_y + 1.8 * math.sin(a * 2), z + 6.2 * math.sin(a)
        _add_blade_arc(builder, parts, (sx, sy - 2.0, sz), (sx, sy + 2.2, sz), 0.7, 0.05, f"prism-shard-{sh}", "#ffffff", "#78f0ff", steps=12)
    return _make_boss_actor(builder, start, base, x, z, "mirror_phantom", identifier, 640.0, 240.0, 1.55, 8.5, (0.707, 0.707), 4.5, parts)


def add_abyss_seraph(builder, ground_fn, x=ARENA_CENTER[0], z=ARENA_CENTER[1], identifier="abyss-seraph"):
    """Dark-Fantasy Archangel World Boss: armored V-taper knight frame, sweeping 6 feathered wings, greatspear & radiant runic crown."""
    start, base, parts = len(builder.glyphs), ground_fn(x, z), defaultdict(list)
    # 1) Tall armored seraphic knight silhouette (narrow waist, flaring armored skirt, glowing astral core)
    _add_lofted_tube(builder, parts, (x, base + 8.8, z), (x, base + 14.8, z), 1.45, 2.8, "seraph-torso", "#cfc4f7", slices=14, rings=22)
    _add_lofted_tube(builder, parts, (x, base + 2.5, z), (x, base + 8.8, z), 3.4, 1.45, "seraph-skirt", "#362b5c", slices=14, rings=24, chars=("▓", "#", ":"))
    _add_lofted_tube(builder, parts, (x, base + 14.8, z + 0.1), (x, base + 17.2, z + 0.1), 0.95, 0.75, "seraph-head", "#ffffff", slices=8, rings=16)
    _add_lofted_tube(builder, parts, (x, base + 11.8, z + 1.5), (x, base + 13.2, z + 1.6), 0.85, 0.85, "seraph-core", "#5ef2ff", slices=5, rings=14, chars=("@", "*", "+"))
    for side, tag in ((-1.0, "left"), (1.0, "right")):
        _add_lofted_tube(builder, parts, (x + side * 2.8, base + 14.2, z + 0.1), (x + side * 3.8, base + 9.2, z + 0.8), 0.9, 0.65, f"seraph-arm-{tag}", "#dfd4ff", slices=10, rings=14)
    # Sweeping astral lance in right hand
    _add_blade_arc(builder, parts, (x + 3.8, base + 4.5, z + 0.6), (x + 5.2, base + 19.5, z + 1.4), 0.45, 0.08, "seraph-lance", "#ffffff", "#78f6ff", steps=28)

    # 2) Six sweeping feathered wings (upper pair soaring high, middle wide, lower sweeping down)
    for tier, sy_off, span, h_len, arch, col1, col2 in (
        (1, 14.6, 10.5, 4.6, 4.2, "#c8b2ff", "#ffffff"),
        (2, 12.6, 12.0, 4.8, 2.6, "#9e88e6", "#e6dcff"),
        (3, 10.2, 8.8, 4.4, 1.0, "#6d58b5", "#bfa8ff"),
    ):
        for side, tag in ((-1.0, "left"), (1.0, "right")):
            _add_feathered_wing(builder, parts, (x + side * 2.1, base + sy_off, z - 0.8), side, span, h_len, arch, f"seraph-wing-{tier}-{tag}", col1, col2)

    # 3) Tilted Runic Halo + Angular Obsidian Breastplate (ArmorPlates)
    halo_s = len(builder.glyphs)
    for r in (4.0, 4.45):
        for i in range(60):
            a = math.tau * i / 60.0
            _add_glyph(builder, parts, (x + r * math.cos(a), base + 19.2 + 0.7 * math.sin(a), z - 0.5 + r * math.sin(a) * 0.8), (0, 1, 0), "O" if i % 6 == 0 else "=", "#78f6ff", "seraph-halo")
    plates = [ArmorPlate("seraph-halo", tuple(range(halo_s, len(builder.glyphs))))]
    chest_s = len(builder.glyphs)
    _add_lofted_tube(builder, parts, (x, base + 9.8, z + 0.5), (x, base + 14.2, z + 0.6), 1.65, 3.05, "seraph-armor-chest", "#261f3d", slices=9, rings=18, chars=("#", "▓", "="))
    plates.append(ArmorPlate("seraph-armor-chest", tuple(range(chest_s, len(builder.glyphs)))))
    return _make_boss_actor(builder, start, base, x, z, "abyss_seraph", identifier, 1600.0, 520.0, 1.35, 11.5, (1.0, 0.0), 5.0, parts, armor=plates, core=parts["seraph-core"])


@dataclass(frozen=True)
class BossBlueprint:
    """Declarative Boss creation baseline: pure data -> validated 3D ASCII MonsterActor."""
    preset: str
    name: str
    max_hp: float
    max_poise: float
    speed: float = 1.2
    center_height: float = 8.5
    move_axis: tuple[float, float] = (1.0, 0.0)
    move_span: float = 3.5
    ellipsoids: tuple[tuple, ...] = ()
    rings: tuple[tuple, ...] = ()      # (cx, cy, cz, radius, count, part, char, color)
    beams: tuple[tuple, ...] = ()      # (start_xyz, end_xyz, steps, part, char, color)
    armor_parts: tuple[str, ...] = ()
    core_part: str = ""


def validate_boss_blueprint(bp: BossBlueprint):
    if not bp.preset or not bp.name:
        raise ValueError("boss blueprint requires preset and name")
    if bp.max_hp <= 0.0 or bp.max_poise <= 0.0 or bp.center_height <= 0.0:
        raise ValueError("boss blueprint hp, poise, and center_height must be positive")
    if not (bp.ellipsoids or bp.rings or bp.beams):
        raise ValueError("boss blueprint must define at least one geometry primitive")
    all_parts = (
        {e[6] for e in bp.ellipsoids}
        | {r[5] for r in bp.rings}
        | {b[3] for b in bp.beams}
    )
    if not any(any(t in part for t in ("arm", "wing", "blade", "shard", "leg", "armor", "halo")) for part in all_parts):
        raise ValueError("boss blueprint must include at least one severable or breakable part")
    return bp


def build_boss_from_blueprint(bp: BossBlueprint, builder, ground_fn, x=ARENA_CENTER[0], z=ARENA_CENTER[1], identifier=None):
    validate_boss_blueprint(bp)
    start, base, parts = len(builder.glyphs), ground_fn(x, z), defaultdict(list)
    _add_ellipsoids(builder, parts, x, base, z, bp.ellipsoids)
    for cx, cy, cz, r, cnt, part, ch, col in bp.rings:
        for i in range(cnt):
            a = math.tau * i / cnt
            _add_glyph(builder, parts, (x + cx + r * math.cos(a), base + cy, z + cz + r * math.sin(a)), (0, 1, 0), ch, col, part)
    for s_xyz, e_xyz, steps, part, ch, col in bp.beams:
        n = max(2, int(steps))
        for i in range(n):
            t = i / (n - 1)
            _add_glyph(builder, parts, (x + s_xyz[0] + (e_xyz[0] - s_xyz[0]) * t, base + s_xyz[1] + (e_xyz[1] - s_xyz[1]) * t, z + s_xyz[2] + (e_xyz[2] - s_xyz[2]) * t), (0, 1, 0), ch, col, part)
    plates = [ArmorPlate(p, tuple(parts[p])) for p in bp.armor_parts if parts.get(p)]
    core = tuple(parts.get(bp.core_part, ())) if bp.core_part else ()
    return _make_boss_actor(builder, start, base, x, z, bp.preset, identifier or bp.preset, bp.max_hp, bp.max_poise, bp.speed, bp.center_height, bp.move_axis, bp.move_span, parts, armor=plates, core=core)


CUSTOM_BOSS_BLUEPRINTS: dict[str, BossBlueprint] = {}


def register_boss_blueprint(bp: BossBlueprint) -> BossBlueprint:
    validate_boss_blueprint(bp)
    CUSTOM_BOSS_BLUEPRINTS[bp.preset] = bp
    BOSS_PRESET_CATALOG[bp.preset] = {"name": bp.name, "max_hp": bp.max_hp, "max_poise": bp.max_poise}
    return bp
