"""Universal Combat Feel (Hitstop, Distance-Attenuated Camera Shake, 3D Floating Text)
and Physical 3D Projectiles (Building-Piercing Flight & Mid-Air Beam Clashes).

Completely scene- and franchise-agnostic: works identically for Gojo, Sukuna, Mahoraga,
Merlin, custom BossBlueprints, external .obj/.glb Bosses, and player skills on any map.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

import numpy as np

from mahoraga_adaptation import AdaptationExposure
import scene_destruction
import skill_scene_interactions as scene_skills
import skeleton_rig
import sound_fx
import slash_charge
import web_fps_aim
import surface_cut


SPIDERWEB_BURST_DELAY = .30

_RED_BREACH_MAT_BY_MIN_STR = {
    0.2: "glass",
    0.33: "brick",
    0.35: "neon",
    0.45: "wood",
    1.25: "steel",
}


def _summarize_red_breach(game, proj, impact, radius):
    """Build read-only breach metadata for a confirmed Reversal Red structure hit."""
    acct = getattr(game, "_last_destruction_accounting", None)
    if not isinstance(acct, dict):
        return None
    if int(acct.get("direct_destroyed_count", 0)) <= 0:
        return None
    raw_ids = acct.get("direct_destroyed_ids")
    if not raw_ids:
        return None
    raster = getattr(game, "rasterizer", None)
    if raster is None:
        return None

    pos = raster.positions
    off = raster.offsets
    n = len(pos)
    src_col = getattr(game, "_scorched_colors", None)
    colors = getattr(raster, "colors", None)
    min_str = getattr(game, "_material_min_strength", None)
    glyphs = getattr(getattr(getattr(game, "world", None), "entity", None), "glyphs", None)

    total = glass = wall = steel = neon = 0
    glass_items = []
    wall_items = []
    wall_color_counts: dict[int, int] = {}

    for raw_i in raw_ids:
        i = int(raw_i)
        if i < 0 or i >= n:
            continue
        if min_str is not None and i < len(min_str):
            mat = _RED_BREACH_MAT_BY_MIN_STR.get(round(float(min_str[i]), 2), "concrete")
        elif glyphs is not None and i < len(glyphs):
            mat = scene_destruction.classify_material(glyphs[i].part)
        else:
            mat = "concrete"

        if src_col is not None and i < len(src_col):
            c = int(src_col[i])
            r = c & 0xFF
            g = (c >> 8) & 0xFF
            b = (c >> 16) & 0xFF
            hex_int = (r << 16) | (g << 8) | b
        elif colors is not None and i < len(colors):
            c = int(colors[i])
            r = c & 0xFF
            g = (c >> 8) & 0xFF
            b = (c >> 16) & 0xFF
            hex_int = (r << 16) | (g << 8) | b
        else:
            hex_int = 0x8E8880

        total += 1
        if mat == "glass":
            glass += 1
            glass_items.append((i, hex_int))
        elif mat == "steel":
            steel += 1
        elif mat == "neon":
            neon += 1
        else:
            wall += 1
            wall_items.append((i, hex_int))
            wall_color_counts[hex_int] = wall_color_counts.get(hex_int, 0) + 1

    if total <= 0:
        return None

    def _sample(items, limit):
        m = len(items)
        if m == 0:
            return []
        if m <= limit:
            chosen = items
        else:
            chosen = [items[(j * (m - 1)) // (limit - 1)] for j in range(limit)]
        out = []
        for idx, hex_int in chosen:
            x = float(pos[idx][0]) + float(off[idx][0])
            y = float(pos[idx][1]) + float(off[idx][1])
            z = float(pos[idx][2]) + float(off[idx][2])
            out.append([round(x, 2), round(y, 2), round(z, 2), hex_int])
        return out

    dominant_color = max(wall_color_counts, key=wall_color_counts.get) if wall_color_counts else 0x8E8880

    vel = getattr(proj, "velocity", None)
    unit_dir = [0.0, 0.0, -1.0]
    if vel is not None and len(vel) >= 3:
        vx, vy, vz = float(vel[0]), float(vel[1]), float(vel[2])
        mag = math.sqrt(vx * vx + vy * vy + vz * vz)
        if mag > 1e-6 and math.isfinite(mag):
            unit_dir = [round(vx / mag, 4), round(vy / mag, 4), round(vz / mag, 4)]

    floor_y = round(float(scene_destruction._ground_height_fn(game)(float(impact[0]), float(impact[2]))), 3)

    return {
        "total": total,
        "glass": glass,
        "wall": wall,
        "steel": steel,
        "neon": neon,
        "dir": unit_dir,
        "floor_y": floor_y,
        "radius": round(float(radius), 3),
        "color": dominant_color,
        "glass_samples": _sample(glass_items, 10),
        "wall_samples": _sample(wall_items, 12),
    }


def confirm_player_hit(
    attacker,
    target,
    damage,
    *,
    critical=False,
    guarded=False,
    guard_broken=False,
    game=None,
    hit_pos=None,
):
    """One sequenced feedback cue per player, independent of victim visibility.

    Distinguishes miss (returns without emitting) from guarded block, guard break,
    light/heavy/critical HP hits, and knockdown/KO.
    """
    if not getattr(attacker, "_player_controlled", False) or attacker is target:
        return
    if isinstance(damage, (bool, np.bool_)) or not isinstance(damage, (float, int, np.integer, np.floating)) or not math.isfinite(damage):
        return
    if any(type(flag) not in (bool, np.bool_) and flag is not None for flag in (critical, guarded, guard_broken)):
        return
    if damage < 0 or (damage == 0 and not guarded and not guard_broken):
        return
    seq = getattr(attacker, "_fps_hit", {}).get("seq", 0) + 1
    if not target.alive:
        tier = "kill"
    elif guard_broken:
        tier = "guard_break"
    elif critical:
        tier = "crit"
    elif guarded:
        tier = "guarded"
    elif damage >= 38:
        tier = "heavy"
    else:
        tier = "light"
    attacker._fps_hit = {"seq": seq, "tier": tier}
    # Same contact and same producer sequence; do not join sparks or HP deltas by time.
    attacker._fps_contact_target = (seq, getattr(target, "identifier", None))
    if game is not None:
        pos = hit_pos
        if pos is None and hasattr(target, "anchor"):
            pos = (float(target.anchor[0]), float(getattr(target, "base_y", 0.0)) + 1.35, float(target.anchor[1]))
        if pos is not None:
            import procedural_noise as pnoise
            buf = getattr(game, "_hit_spark_events", None)
            if buf is None:
                buf = deque(maxlen=12)
                game._hit_spark_events = buf
            s_seq = int(getattr(game, "_hit_spark_seq", 0)) + 1
            game._hit_spark_seq = s_seq
            buf.append({
                "seq": s_seq,
                "tier": tier,
                "pos": [round(float(pos[0]), 3), round(float(pos[1]), 3), round(float(pos[2]), 3)],
                "seed": pnoise.organic_seed_from_point(pos, s_seq),
            })


@dataclass(frozen=True)
class SpiderwebFracture:
    at: float
    web_seq: int
    cast_id: str
    actor_id: str
    point: tuple
    direction: tuple
    radius: float
    segments: tuple
    charge: float


@dataclass
class SlashArc:
    origin: tuple[float, float, float]
    target: tuple[float, float, float]
    color: str
    combo_step: int
    remaining: float
    duration: float
    skill: str = ""


@dataclass
class ShockRing:
    center: tuple[float, float, float]
    max_radius: float
    color: str
    remaining: float
    duration: float


@dataclass
class Afterimage:
    position: tuple[float, float, float]
    height: float
    color: str
    remaining: float
    duration: float


@dataclass
class FloatingText:
    position: list[float]        # [x, y, z] in 3D world space
    text: str
    color: str
    remaining: float
    duration: float
    rise_speed: float = 3.2
    sequence: int = 0
    origin: tuple[float, float, float] = (0., 0., 0.)
    target_id: str = ""
    damage: float = 0.0


@dataclass
class CombatProjectile:
    identifier: str
    owner_id: str
    faction: str
    skill_name: str
    position: list[float]        # [x, y, z]
    velocity: list[float]        # [vx, vy, vz]
    radius: float
    power: float                 # Used to resolve mid-air Beam Clashes
    dest_mode: str               # "erase" | "blast" | "shred" | "uproot"
    dest_radius: float
    strength: float
    color: str
    glyph: str
    remaining: float
    pierce_buildings: bool = True
    pierce_budget: int = 3       # How many buildings it can bore through before detonating
    trail: list[tuple[float, float, float]] = field(default_factory=list)
    _last_pierce_pos: tuple[float, float] | None = None
    slash_lock: tuple[tuple[float, float, float], tuple[float, float, float]] | None = None
    slash_passed: bool = False
    hit_actor_id: str = ""
    adaptation_exposure: AdaptationExposure = field(default_factory=AdaptationExposure, repr=False)
    cast_plan: object | None = None
    power_scale: float = 1.0
    loadout_cast_id: str = ""
    loadout_resolved: bool = False
    first_contact: tuple[float, float, float] | None = None
    first_contact_kind: str = ""
    slash_charge: float | None = None
    slash_lanes: list[tuple[float, float, float]] = field(default_factory=list)
    slash_density: int = 1
    slash_width: float = 0.0
    slash_height: float = 0.0
    slash_victims: set[str] = field(default_factory=set)
    slash_contact_reported: bool = False
    # Server-owned launch profile; do not infer this later from who has control.
    fps_metric_height: float | None = None


PROJECTILE_VISUALS = {
    "hollow_purple":       ("#d68cff", "@", 2.4, 58.0, True,  5),
    "unlimited_purple":    ("#e8a8ff", "@", 3.2, 52.0, True,  6),
    "reversal_red":        ("#ff5252", "O", 1.8, 64.0, True,  3),
    "lapse_blue":          ("#48c6ff", "O", 2.0, 48.0, True,  2),
    "dismantle":           ("#ff7888", "/", 1.5, 76.0, True,  2),
    "world_cutting_slash": ("#ffffff", "=", 2.6, 86.0, True,  6),
    "fuga_flame":          ("#ff9b38", "*", 2.4, 56.0, False, 1),
    "starfall_meteor":     ("#ffaa44", "@", 2.5, 50.0, False, 1),
    "agito_nue_lightning": ("#72eeff", "Z", 1.7, 72.0, True,  2),
    "black_hole":          ("#9b6bff", "@", 2.3, 40.0, True,  3),
}


# Native round-ending imaginary-mass radius; independent of shot body radius.
# Keep the prepared two-field fusion (24 m / 320) the highest payout.
PURPLE_TERMINAL_RADIUS = {"hollow_purple": 16., "unlimited_purple": 19.}
PURPLE_DIRECT_SCALE = {"hollow_purple": 1.5, "unlimited_purple": 1.65}


@dataclass
class PurpleFront:
    """One actor pass at the actual erasure front, not another direct hit."""
    shot: CombatProjectile
    resolved: set[str] = field(default_factory=set)

    def __call__(self, game, wave, previous):
        import boss_ai

        shot = self.shot
        actors = getattr(getattr(game, "roster", None), "actors", {})
        attacker = actors.get(shot.owner_id)
        if attacker is None:
            return
        for target in tuple(actors.values()):
            if (not target.alive or not target.roster_visible or target.identifier in self.resolved
                    or target.identifier in (shot.owner_id, shot.hit_actor_id)
                    or not boss_ai.are_factions_hostile(shot.faction, target.faction)):
                continue
            _, height, _ = web_fps_aim.dims(target, metric_height=shot.fps_metric_height)
            q = (float(target.anchor[0]), float(target.base_y)+height*.5, float(target.anchor[1]))
            distance = math.dist(wave.center, q)
            if not previous <= distance <= wave.current_radius:
                continue
            self.resolved.add(target.identifier)
            vectors = getattr(getattr(game, "collision", None), "vector_buildings", None)
            if vectors is not None and surface_cut.first_face(vectors, wave.center, q) is not None:
                continue
            if not scene_skills.clear_segment(game, wave.center, q, reach=wave.current_radius):
                continue
            # Secondary exposure fades to a quarter hit at the boundary.
            # Preserve the normal counter, resistance and adaptation path.
            direction = tuple(a-b for a,b in zip(q, wave.center))
            boss_ai._resolve_skill_hit(game, attacker, target, shot.skill_name,
                boss_ai.resolve_profile(attacker), adaptation_exposure=shot.adaptation_exposure,
                impact=(q, direction), power_scale=.85-.60*distance/wave.max_radius)


class CombatFeelEngine:
    """Universal hitstop, screen shake, 3D floating combat callouts, and physical projectiles."""

    def __init__(self):
        self.hitstop_remaining: float = 0.0
        self.hitstop_sequence: int = 0
        self.hitstop_kind: str = "impact"
        self.shake_intensity: float = 0.0
        self.shake_remaining: float = 0.0
        self.shake_phase: float = 0.0
        self.floating_texts: list[FloatingText] = []
        self._floating_text_seq = 0
        self.projectiles: list[CombatProjectile] = []
        self.blue_releases = deque(maxlen=24)
        self.afterimages: list[Afterimage] = []
        self.slash_arcs: list[SlashArc] = []
        self.shock_rings: list[ShockRing] = []
        self._seq: int = 0
        self.clash_events: list[str] = []
        self.world_slash_events = deque(maxlen=16)
        self._world_slash_seq = 0
        self.skill_contacts = deque(maxlen=24)
        self._spiderweb_fractures = deque()
        self.surface_cuts = deque(maxlen=surface_cut.MAX_MARKS)
        self.projectile_events = deque(maxlen=32)
        self._projectile_event_seq = 0
        self.loadout_impacts = deque(maxlen=24)
        self.loadout_terminals = deque(maxlen=32)
        self._skill_contact_seq = 0
        self.loadout_impact_seq = 0

    def observe_world_slash(self, game, kind, *, owner, **data):
        self._world_slash_seq += 1
        self.world_slash_events.append({
            "seq": self._world_slash_seq,
            "kind": kind,
            "at": round(float(getattr(game, "elapsed", 0.0)), 4),
            "owner": owner,
            **data,
        })

    @staticmethod
    def _blue_contact(game, kind, point):
        # AI and directed casts have a physical carrier AND a lingering field.
        # Its impact is not a manual detonation. Keep the independent anchor
        # alive for steering/fusion, and never infer a hit from its removal.
        record = getattr(getattr(game, "_anime_director", None), "record_blue_resolution", None)
        if record is not None:
            record(kind, point, None, radius=scene_skills.rule("lapse_blue").radius)

    def record_projectile_event(self, proj, kind: str, point, **extra):
        self._record_projectile_receipt(proj.identifier, proj.owner_id, proj.skill_name, kind, point, **extra)

    def _record_projectile_receipt(self, shot_id, owner_id, skill, kind, point, **extra):
        self._projectile_event_seq += 1
        entry = {
            "seq": self._projectile_event_seq,
            "id": shot_id,
            "owner_id": owner_id,
            "skill": skill,
            "kind": kind,
            "point": [round(float(v), 3) for v in point],
        }
        if extra:
            entry.update(extra)
        self.projectile_events.append(entry)

    def resolve_purple_burst(self, game, point, *, burst_id, owner_id, skill, radius, reason, front=None):
        """Start both the bounded ruin wave and its one visual receipt."""
        import scene_destruction
        speed = 32.0
        if getattr(game, "rasterizer", None) is not None:
            scene_destruction.queue_wave(game, "erase", point, radius, strength=2.6,
                                         edge_strength=1.9, speed=speed, on_front=front)
        self._record_projectile_receipt(burst_id, owner_id, skill, "purple_burst", point,
                                        at=round(float(getattr(game, "elapsed", 0.0)), 6),
                                        radius=radius, speed=speed, target_kind=reason)

    def _finish_native_purple(self, game, proj, point, reason):
        radius = PURPLE_TERMINAL_RADIUS.get(proj.skill_name)
        if radius is not None and proj.cast_plan is None:
            self.resolve_purple_burst(game, point, burst_id=proj.identifier, owner_id=proj.owner_id,
                                      skill=proj.skill_name, radius=radius, reason=reason,
                                      front=PurpleFront(proj))

    def observe_skill_contact(self, skill, kind, *, point, direction, actor_id, target_id=None, damage=0.0, variant=None, charge=0.0, **shape):
        if skill not in ("dismantle", "cleave"):
            return
        length = math.sqrt(sum(float(v) ** 2 for v in direction))
        direction = tuple(round(float(v) / length, 4) for v in direction) if length > 1e-9 else (0.0, 0.0, 1.0)
        self._skill_contact_seq += 1
        allow_variant = (variant == "point_blank" and skill == "dismantle") or (variant == "spiderweb" and skill == "cleave")
        self.skill_contacts.append(dict(
            seq=self._skill_contact_seq, skill=skill, kind=kind,
            point=tuple(round(float(v), 3) for v in point), direction=direction,
            actor_id=actor_id, damage=round(float(damage), 4), charge=round(float(charge), 4),
            **({"target_id": target_id} if target_id is not None else {}),
            **({"variant": variant} if allow_variant else {}),
            **shape,
        ))

    def reset(self):
        self.hitstop_remaining = 0.0
        self.hitstop_kind = "impact"
        self.shake_intensity = 0.0
        self.shake_remaining = 0.0
        self.floating_texts.clear()
        self.projectiles.clear()
        self.blue_releases.clear()
        self.afterimages.clear()
        self.clash_events.clear()
        self.world_slash_events.clear()
        self.skill_contacts.clear()
        self._spiderweb_fractures.clear()
        self.surface_cuts.clear()
        self.projectile_events.clear()
        self.loadout_impacts.clear()
        self.loadout_terminals.clear()

    # ------------------------------------------------------------------
    # 1. Hitstop, Screen Shake & 3D Floating Text
    # ------------------------------------------------------------------

    def trigger_hitstop(self, duration: float, *, kind: str = "impact"):
        duration = min(0.16, float(duration))
        if duration <= 0.0:
            return
        self.hitstop_remaining = max(self.hitstop_remaining, duration)
        self.hitstop_sequence += 1
        self.hitstop_kind = kind

    def trigger_shake(self, intensity: float, duration: float = 0.28, *, origin=None, cam_pos=None):
        scale = 1.0
        if origin is not None and cam_pos is not None:
            dist = math.hypot(float(origin[0]) - float(cam_pos[0]), float(origin[2]) - float(cam_pos[2]))
            scale = max(0.18, min(1.0, 1.0 - dist / 95.0))
        eff = float(intensity) * scale
        if eff > self.shake_intensity or self.shake_remaining <= 0.02:
            self.shake_intensity = min(1.6, max(self.shake_intensity, eff))
            self.shake_remaining = max(self.shake_remaining, float(duration))

    def spawn_afterimage(self, position, height: float = 12.0, color: str = "#75e8ff", duration: float = 0.42):
        if len(self.afterimages) >= 24:
            self.afterimages.pop(0)
        self.afterimages.append(
            Afterimage(
                position=(float(position[0]), float(position[1]), float(position[2])),
                height=float(height),
                color=str(color),
                remaining=float(duration),
                duration=float(duration),
            )
        )

    def spawn_slash_arc(self, origin, target, color: str = "#00f5ff", combo_step: int = 0, duration: float = 0.14, *, skill: str = ""):
        if len(self.slash_arcs) >= 2:
            self.slash_arcs.pop(0)
        self.slash_arcs.append(
            SlashArc(
                origin=(float(origin[0]), float(origin[1]), float(origin[2])),
                target=(float(target[0]), float(target[1]), float(target[2])),
                color=str(color),
                combo_step=int(combo_step) % 3,
                skill=skill,
                remaining=float(duration),
                duration=float(duration),
            )
        )

    def spawn_shock_ring(self, center, max_radius: float = 14.0, color: str = "#ffe082", duration: float = 0.55):
        if len(self.shock_rings) >= 6:
            self.shock_rings.pop(0)
        self.shock_rings.append(
            ShockRing(
                center=(float(center[0]), float(center[1]), float(center[2])),
                max_radius=float(max_radius),
                color=str(color),
                remaining=float(duration),
                duration=float(duration),
            )
        )

    def spawn_text(self, position, text: str, color: str = "#ffe896", duration: float = 0.95,
                   rise_speed: float = 3.6, *, target_id: str = "", damage: float = 0.0):
        label = str(text).strip()
        if not label:
            return
        if label.startswith("-") and label[1:].isdigit() and int(label[1:]) < 30:
            return
        if "_" in label and len(label) > 16:
            parts = label.split()
            if len(parts) >= 2 and parts[-1].startswith("-") and parts[-1][1:].isdigit() and int(parts[-1][1:]) < 45:
                return
            label = label.replace("_", " ")[:18]
        for existing in self.floating_texts:
            if (not damage and existing.text == label and existing.target_id == target_id
                    and existing.remaining > 0.35):
                return
        if len(self.floating_texts) >= 4:
            self.floating_texts.pop(0)
        self._floating_text_seq += 1
        origin = tuple(float(position[i]) for i in range(3))
        self.floating_texts.append(
            FloatingText(
                position=list(origin),
                origin=origin,
                sequence=self._floating_text_seq,
                target_id=target_id,
                damage=max(0.0, float(damage)),
                text=label,
                color=str(color),
                remaining=float(min(duration, 1.0)),
                duration=float(min(duration, 1.0)),
                rise_speed=float(rise_speed),
            )
        )

    def current_camera_shake_offset(self) -> tuple[float, float, float]:
        if self.shake_remaining <= 0.0 or self.shake_intensity <= 1e-4:
            return (0.0, 0.0, 0.0)
        amp = self.shake_intensity * min(1.0, self.shake_remaining / 0.25)
        ox = math.sin(self.shake_phase * 53.0) * amp * 0.45
        oy = math.cos(self.shake_phase * 67.0) * amp * 0.55
        oz = math.sin(self.shake_phase * 41.0 + 1.2) * amp * 0.30
        return (ox, oy, oz)

    # ------------------------------------------------------------------
    # 2. Physical 3D Projectiles (Building-Piercing & Beam Clashes)
    # ------------------------------------------------------------------

    def spawn_projectile(
        self,
        owner_id: str,
        faction: str,
        skill_name: str,
        origin: tuple[float, float, float],
        target_pos: tuple[float, float, float],
        *,
        power: float,
        dest_mode: str,
        dest_radius: float,
        strength: float,
        fps_metric_height=None,
    ) -> CombatProjectile:
        color, glyph, radius, speed, pierce, budget = PROJECTILE_VISUALS.get(
            skill_name, ("#ffdd77", "*", 1.6, 58.0, True, 2)
        )
        dx = float(target_pos[0]) - float(origin[0])
        dy = float(target_pos[1]) - float(origin[1])
        dz = float(target_pos[2]) - float(origin[2])
        dist = max(0.25, math.sqrt(dx * dx + dy * dy + dz * dz))
        vx, vy, vz = dx / dist * speed, dy / dist * speed, dz / dist * speed
        self._seq += 1
        proj = CombatProjectile(
            identifier=f"proj-{self._seq}",
            owner_id=owner_id,
            faction=faction,
            skill_name=skill_name,
            position=[float(origin[0]), float(origin[1]), float(origin[2])],
            velocity=[vx, vy, vz],
            radius=radius,
            power=float(power),
            dest_mode=dest_mode,
            dest_radius=float(dest_radius),
            strength=float(strength),
            color=color,
            glyph=glyph,
            remaining=max(1.2, min(3.2, (dist + 28.0) / max(10.0, speed))),
            pierce_buildings=pierce,
            pierce_budget=budget,
            fps_metric_height=fps_metric_height,
        )
        if skill_name == "world_cutting_slash":
            proj.slash_lock = (tuple(origin), tuple(target_pos))
        if len(self.projectiles) >= 24:
            self.projectiles.pop(0)
        self.projectiles.append(proj)
        if skill_name == "lapse_blue":
            self.blue_releases.append((proj, tuple(origin), tuple(target_pos)))
        return proj

    def spawn_cast_plan(self, actor, plan, origin, aim, *, power, dest_mode, dest_radius, strength, request_id="", fps_metric_height=None):
        """Compile-time bounded lanes share a cast exposure, not a damage multiplier."""
        points = plan.aim_points(origin, aim)
        exposure = AdaptationExposure()
        cast_id = request_id or f"loadout-{self._seq + 1}"
        for point in points:
            shot = self.spawn_projectile(actor.identifier, actor.faction, plan.carrier_id, origin, point,
                                         power=plan.per_projectile_power(power), dest_mode=dest_mode,
                                         dest_radius=dest_radius, strength=strength / len(points),
                                         fps_metric_height=fps_metric_height)
            shot.cast_plan = plan
            shot.loadout_cast_id = cast_id
            shot.power_scale = 1.0 / len(points)
            shot.adaptation_exposure = exposure

    def step_feel_timers(self, dt: float) -> bool:
        """Advance hitstop, shake, and floating text. Returns True if combat simulation is in hitstop freeze."""
        self.shake_phase += dt
        if self.shake_remaining > 0.0:
            self.shake_remaining = max(0.0, self.shake_remaining - dt)
            if self.shake_remaining <= 0.0:
                self.shake_intensity = 0.0

        kept_txt = []
        for ft in self.floating_texts:
            ft.remaining -= dt
            ft.position[1] += ft.rise_speed * dt
            if ft.remaining > 0.0:
                kept_txt.append(ft)
        self.floating_texts = kept_txt
        if self.afterimages:
            kept_ai = []
            for ai in self.afterimages:
                ai.remaining -= dt
                if ai.remaining > 0.0:
                    kept_ai.append(ai)
            self.afterimages = kept_ai
        if self.slash_arcs:
            self.slash_arcs = [sa for sa in self.slash_arcs if (setattr(sa, "remaining", sa.remaining - dt) or True) and sa.remaining > 0.0]
        if self.shock_rings:
            self.shock_rings = [sr for sr in self.shock_rings if (setattr(sr, "remaining", sr.remaining - dt) or True) and sr.remaining > 0.0]

        if self.hitstop_remaining > 0.0:
            self.hitstop_remaining = max(0.0, self.hitstop_remaining - dt)
            return self.hitstop_remaining > 0.0
        return False

    def _resolve_loadout_terminal(self, game, shot, event, point, *, target=None, reason=""):
        """Exactly one terminal event per lane; effects cannot spawn further casts."""
        plan = shot.cast_plan
        if plan is None or not plan.terminals or shot.loadout_resolved:
            return
        shot.loadout_resolved = True
        point = tuple(float(x) for x in point)
        effect = next((effect for effect in plan.terminals if effect.event == event), None)
        action = None
        changed = 0
        if effect is not None:
            if effect.action == "impulse" and target is not None and target.alive:
                vx, _, vz = shot.velocity
                length = math.hypot(vx, vz)
                if length > 1e-8:
                    x, z = getattr(target, "knockback_vel", None) or (0.0, 0.0)
                    force = effect.strength * shot.power_scale
                    target.knockback_vel = [x + vx / length * force, z + vz / length * force]
                    action = effect.action
            elif effect.action == "surface_chip" and reason == "terrain":
                changed = scene_destruction.destroy(game, "shred", point, 2.0,
                                                   strength=effect.strength * shot.power_scale, deform_ground=False)
                action = effect.action
            elif effect.action == "signal":
                self.spawn_shock_ring(point, max_radius=effect.strength, color="#75c9df", duration=0.33)
                action = effect.action
        self.loadout_terminals.append({
            "cast_id": shot.loadout_cast_id, "shot": shot.identifier, "caster": shot.owner_id,
            "event": event, "reason": reason, "point": point, "action": action, "changed": changed,
        })

    def resolve_spiderweb(self, game, attacker, point, heading, radius, segments, charge):
        vectors = getattr(game.collision, "vector_buildings", None)
        for cuts in surface_cut.spiderweb_floor(vectors, segments, point, radius):
            self._projectile_event_seq += 1
            self.surface_cuts.append((self._projectile_event_seq, [0., 1., 0.], cuts, "spiderweb"))
        wire_segments = tuple(tuple(tuple(round(float(v), 4) for v in p) for p in pair)
                              for pair in segments)
        now = float(game.elapsed)
        deadline = now + SPIDERWEB_BURST_DELAY
        cast_id = f"{attacker.identifier}:{round(now, 4)}:spiderweb:{self._skill_contact_seq + 1}"
        self.observe_skill_contact(
            "cleave", "spiderweb", point=point, direction=heading, actor_id=attacker.identifier,
            charge=charge, variant="spiderweb", cast_id=cast_id, radius=round(radius, 4),
            normal=[0., 1., 0.], segments=wire_segments, burst_delay=SPIDERWEB_BURST_DELAY,
            burst_at=round(deadline, 4),
        )
        self._spiderweb_fractures.append(SpiderwebFracture(
            deadline, self._skill_contact_seq, cast_id, attacker.identifier, tuple(point),
            tuple(heading), radius, wire_segments, charge,
        ))

    def step_spiderweb_fractures(self, game):
        """Resolve on authoritative simulation time, even with no projectiles."""
        now = float(game.elapsed)
        while self._spiderweb_fractures and self._spiderweb_fractures[0].at <= now + 1e-8:
            job = self._spiderweb_fractures.popleft()
            roof, terrain = scene_destruction.fracture_floor_lines(
                game, job.point, job.segments, job.radius,
            )
            if terrain:
                moved = set(terrain)
                for k, (mark_id, normal, pieces, profile) in enumerate(self.surface_cuts):
                    if profile == "spiderweb":
                        self.surface_cuts[k] = (mark_id, normal,
                            [(i, poly) for i, poly in pieces if i not in moved], profile)
            self.observe_skill_contact(
                "cleave", "spiderweb_burst", point=job.point, direction=job.direction,
                actor_id=job.actor_id, charge=job.charge, variant="spiderweb",
                cast_id=job.cast_id, web_seq=job.web_seq, radius=round(job.radius, 4),
                normal=[0., 1., 0.], segments=job.segments, at=round(now, 4),
                scheduled_at=round(job.at, 4), affected_count=len(roof) + len(terrain),
                fractured_cells=len(roof), deformed_cells=len(terrain),
                detached_count=len(roof), debris_burst=bool(roof),
                affected_cells=[*roof, *terrain],
            )

    def _observe_slash_net(self, shot, point, offset):
        if shot is None or shot.slash_density <= 1 or shot.slash_contact_reported:
            return
        shot.slash_contact_reported = True
        center = tuple(p - o for p, o in zip(point, offset))
        self.observe_skill_contact(
            "dismantle", "net_contact", point=center, direction=shot.velocity,
            actor_id=shot.owner_id, charge=shot.slash_charge,
            width=round(shot.slash_width, 4), height=round(shot.slash_height, 4), density=shot.slash_density,
        )

    @staticmethod
    def _dismantle_body_attachment(game, attacker, victim, start, end, shot, width):
        import boss_ai
        import cleave_body_marks

        limit = slash_charge.along(end, shot.velocity, max(0., shot.remaining))
        return cleave_body_marks.dismantle_attachment(
            game, attacker, victim, start, limit, width, boss_ai.are_factions_hostile,
        )

    def resolve_charged_slash(self, game, attacker, skill, start, end, charge, *, shot=None, offset=(0., 0., 0.)):
        """Adjudicate the first actual contact, sharing it with the visual receipt."""
        import boss_ai

        metric_height = getattr(game, "_metric_height", None)
        body_attachment = None
        if skill == "cleave":
            import cleave_body_marks
            width = .12 + .58 * charge
            exact = cleave_body_marks.first_ordinary_body(
                game, attacker, start, end, width, boss_ai.are_factions_hostile,
            )
            target = exact[:3] if exact else None
            body_attachment = exact[3] if exact else None
        else:
            width = .31 + .29 * charge if (shot is not None and shot.slash_density > 1) else .65 + .95 * charge
            target = slash_charge.first_body(
                start, end, game.roster.actors.values(), width=width,
                allowed=lambda other: other.identifier != attacker.identifier and boss_ai.are_factions_hostile(
                    attacker.faction, getattr(other, "faction", "hostile")),
                metric_height=metric_height,
            )
        collision = game.collision
        vectors = getattr(collision, "vector_buildings", None)
        heading = tuple(b - a for a, b in zip(start, end))
        limit = target[2] if target is not None else end
        cut = surface_cut.trace(vectors, start, limit, "blade", scale=1. + .55 * charge) if vectors is not None else None
        block_point = slash_charge.first_solid(collision, start, limit)
        surface = cut[0] if cut and (block_point is None or math.dist(start, cut[0]) < math.dist(start, block_point) + .25) else block_point
        if surface is not None:
            self._observe_slash_net(shot, surface, offset)
            if shot is not None:
                shot.first_contact, shot.first_contact_kind = tuple(surface), "surface_cut"
                self.record_projectile_event(shot, "surface_cut", surface)
            if cut and surface is cut[0] and cut[2]:
                if shot is None:
                    self._projectile_event_seq += 1
                if metric_height is not None:
                    # Metric cities have cuttable stairs and load-bearing walls.
                    # The legacy arenas keep their authored shallow slash marks.
                    removed = scene_skills.cut_surface(game, skill, start, limit, cut[2], charge, normal=cut[1])
                    for normal, edges in surface_cut.section_edges(vectors, removed, cut[1]):
                        surface_cut.record(self.surface_cuts, self._projectile_event_seq, normal, edges, "section")
                surface_cut.record(self.surface_cuts, self._projectile_event_seq, cut[1], cut[2], "blade")
            elif shot is None or shot.slash_density <= 1:
                self.observe_skill_contact(skill, "terrain_hit", point=surface, direction=heading,
                                           actor_id=attacker.identifier, charge=charge)
            return "terrain_hit", None
        if target is None:
            return "miss", None
        _, victim, point = target
        x, z = victim.anchor
        if slash_charge.first_solid(collision, point, (float(x), point[1], float(z))) is not None:
            return "terrain_hit", None
        if shot is not None:
            if victim.identifier in shot.slash_victims:
                return "body_stop", None
            shot.slash_victims.add(victim.identifier)
            self.record_projectile_event(shot, "actor", point)
            if skill == "dismantle":
                body_attachment = self._dismantle_body_attachment(game, attacker, victim, start, end, shot, width)
        scale = 1. + .65 * charge if skill == "cleave" else (shot.power_scale if shot is not None else 1.0)
        damage = boss_ai._resolve_skill_hit(
            game, attacker, victim, skill, boss_ai.resolve_profile(attacker),
            impact=(point, heading), power_scale=scale, slash_charge=charge, body_attachment=body_attachment,
        )
        if damage > 0.:
            self._observe_slash_net(shot, point, offset)
        return ("actor_hit" if damage > 0. else "blocked"), victim.identifier

    def step_projectiles(self, game, dt: float) -> list[str]:
        """Advance all 3D projectiles: mid-air beam clashes, building piercing, and actor impacts."""
        if not self.projectiles or dt <= 0.0:
            return []
        import boss_ai

        events: list[str] = []
        actors = list(game.roster.actors.values()) if (game is not None and hasattr(game, "roster")) else []
        by_id = {a.identifier: a for a in actors}
        cam_pos = getattr(getattr(game, "camera", None), "position", None)
        collision = getattr(game, "collision", None)

        # 1) Advance flight & record trail + building piercing!
        dead_ids: set[str] = set()
        expirations: list[CombatProjectile] = []
        fps_contacts = {}
        for proj in self.projectiles:
            flight_dt = dt
            scene_rule = scene_skills.rule(proj.skill_name)
            if proj.slash_charge is not None:
                flight_dt = min(dt, max(0., proj.remaining))
                proj.remaining -= dt
                previous = tuple(proj.position)
                proj.position = [a + v * flight_dt for a, v in zip(previous, proj.velocity)]
                attacker = by_id.get(proj.owner_id)
                survivors = []
                if attacker is not None:
                    for offset in proj.slash_lanes:
                        start = tuple(v + o for v, o in zip(previous, offset))
                        end = tuple(v + o for v, o in zip(proj.position, offset))
                        result, target = self.resolve_charged_slash(
                            game, attacker, proj.skill_name, start, end, proj.slash_charge, shot=proj, offset=offset,
                        )
                        if result == "miss":
                            survivors.append(offset)
                        elif result != "body_stop":
                            events.append(f"proj_{result}:{proj.skill_name}:{target or 'terrain'}")
                proj.slash_lanes = survivors
                if not survivors or proj.remaining <= 0.:
                    if proj.remaining <= 0.0 and not proj.slash_victims and proj.first_contact is None:
                        self.record_projectile_event(proj, "miss", proj.position)
                    dead_ids.add(proj.identifier)
                continue
            if proj.remaining <= dt:
                # Native techniques and loadout carriers both own the live
                # fraction of their last tick. Stop at its end, not at its start.
                flight_dt = max(0.0, proj.remaining)
                expirations.append(proj)
            proj.remaining -= dt
            proj.trail.append((proj.position[0], proj.position[1], proj.position[2]))
            if len(proj.trail) > 6:
                proj.trail.pop(0)
            proj.position[0] += proj.velocity[0] * flight_dt
            proj.position[1] += proj.velocity[1] * flight_dt
            proj.position[2] += proj.velocity[2] * flight_dt

            street = None
            if (proj.fps_metric_height is not None and proj.cast_plan is None
                    and (proj.skill_name == "reversal_red" or proj.skill_name in PURPLE_TERMINAL_RADIUS)):
                street = surface_cut.first_street_contact(collision, proj.trail[-1], proj.position)
                if street is not None:
                    proj.position[:] = street

            if proj.fps_metric_height is not None:
                # Only travel as far as the first exposed body. A wall before
                # that point still resolves first, a wall behind it cannot eat
                # the shot. Clashes/defences still precede any damage.
                contact = web_fps_aim.first_projectile_body(game, proj, actors)
                if contact is not None:
                    victim, point = contact
                    proj.position[:] = point
                    fps_contacts[proj.identifier] = victim

            # Web projectile flight is 3-D: a shot above a surviving roof
            # doesn't hit, and a shot through a real opening doesn't consume
            # its pierce budget on the old building footprint.
            vectors = getattr(collision, "vector_buildings", None)
            planar = scene_rule is not None and scene_rule.contact == "plane"
            if planar:
                # Full travelling width can graze a wall while its centerline misses.
                structure_hit = scene_skills.terrain_contact(
                    game, proj.skill_name, proj.trail[-1], proj.position, proj.position,
                    scale=proj.power_scale) > 0
                point = proj.position
            elif vectors is None:
                structure_hit = collision is not None and collision.blocked(proj.position[0], proj.position[2])
            elif scene_rule is not None and scene_rule.contact == "pressure":
                # Consume one pierce for a real wall, not one per frame for
                # the same detached rubble still moving away from the breach.
                face = surface_cut.pressure_face(vectors, proj.trail[-1], proj.position)
                structure_hit = face is not None
                if structure_hit:
                    point, face_id = face
            else:
                x, y, z = proj.position
                x0, y0, z0 = proj.trail[-1]
                steps = max(1, math.ceil(math.dist((x, y, z), (x0, y0, z0)) / 1.4))
                structure_hit = False
                for i in range(1, steps + 1):
                    fraction = i / steps
                    point = (x0 + (x - x0) * fraction, y0 + (y - y0) * fraction, z0 + (z - z0) * fraction)
                    if vectors.blocked(point[0], point[1] - 0.2, point[2], radius=0.35, height=0.4):
                        structure_hit = True
                        break
            # Re-sweep pressure over the live remainder. The previous 3.2 m
            # horizontal suppression skipped adjacent/stacked intact faces;
            # claimed rubble is already filtered by pressure_face. Each pass
            # spends one bounded pierce or terminates, even in a long tick.
            pressure = vectors is not None and scene_rule is not None and scene_rule.contact == "pressure"
            while structure_hit:
                impact = point if vectors is not None else proj.position
                lane_cut = scene_rule is not None and scene_rule.contact in ("sweep","plane")
                if lane_cut and not planar:
                    scene_skills.terrain_contact(game, proj.skill_name, proj.trail[-1], proj.position,
                                                 impact, scale=proj.power_scale)
                lp = proj._last_pierce_pos
                if pressure or lp is None or math.hypot(impact[0] - lp[0], impact[2] - lp[1]) >= 3.2:
                    proj._last_pierce_pos = (impact[0], impact[2])
                    red_breach = None
                    if not lane_cut:
                        if proj.skill_name == "reversal_red":
                            game._last_destruction_accounting = None
                        scene_skills.terrain_contact(game, proj.skill_name, proj.trail[-1],
                                                    proj.position, impact, scale=proj.power_scale)
                        if proj.skill_name == "reversal_red":
                            red_breach = _summarize_red_breach(game, proj, impact, scene_rule.radius)
                    self.trigger_shake(0.55, 0.22, origin=proj.position, cam_pos=cam_pos)
                    self.observe_skill_contact(proj.skill_name, "terrain_hit", point=impact,
                                               direction=proj.velocity, actor_id=proj.owner_id)
                    if proj.skill_name == "world_cutting_slash":
                        self.record_projectile_event(proj, "surface_cut", impact)
                    elif proj.skill_name == "fuga_flame":
                        self.record_projectile_event(
                            proj, "fuga_impact", impact,
                            radius=round(float(proj.dest_radius), 3),
                            target_kind="terrain",
                        )
                    events.append(f"pierce:{proj.skill_name}")
                    proj.pierce_budget -= 1
                    stop_on_terrain = proj.cast_plan and any(
                        effect.event == "on_block" and effect.action == "surface_chip"
                        for effect in proj.cast_plan.terminals
                    )
                    stopped_by_material = (scene_rule is None or scene_rule.contact == "loose" or (
                        scene_rule.contact == "pressure" and vectors is not None
                        and not game.slash_system.claimed[face_id]))
                    stopped = stop_on_terrain or stopped_by_material or not proj.pierce_buildings or proj.pierce_budget <= 0
                    if proj.skill_name == "reversal_red":
                        # A breached wall vents pressure, but the carrier can still hit a body.
                        self.record_projectile_event(
                            proj, "red_impact" if stopped else "red_pierce",
                            impact, target_kind="terrain",
                            **({"breach": red_breach} if red_breach else {}),
                        )
                    elif proj.skill_name == "lapse_blue":
                        self._blue_contact(game, "impact" if stopped else "pierce", impact)
                    if stopped:
                        proj.position[:] = impact
                        self._resolve_loadout_terminal(game, proj, "on_block", impact, reason="terrain")
                        self._finish_native_purple(game, proj, impact, "terrain")
                        self.spawn_text(proj.position, "IMPACT!", proj.color, duration=0.8)
                        dead_ids.add(proj.identifier)

                if not pressure or proj.identifier in dead_ids:
                    break
                if proj.fps_metric_height is not None:
                    # A breach can expose a previously shielded body in this
                    # very step. Don't rewind to the far side of open cover.
                    contact = web_fps_aim.first_projectile_body(game, proj, actors, start=impact)
                    if contact is not None:
                        victim, body = contact
                        proj.position[:] = body
                        fps_contacts[proj.identifier] = victim
                face = surface_cut.pressure_face(vectors, impact, proj.position)
                structure_hit = face is not None
                if structure_hit:
                    point, face_id = face

            if street is not None and proj.identifier not in dead_ids and proj.identifier not in fps_contacts:
                if proj.skill_name == "reversal_red":
                    # A real ground stop, not a horizontal wall breach. Use the
                    # shared deformer so both footing and relief move together.
                    game._last_destruction_accounting = None
                    scene_destruction.destroy(game, "blast", street, scene_rule.radius,
                                              strength=scene_rule.strength, bound_outer=True)
                    red_breach = _summarize_red_breach(game, proj, street, scene_rule.radius)
                    self.record_projectile_event(
                        proj, "red_impact", street, target_kind="terrain",
                        **({"breach": red_breach} if red_breach else {}),
                    )
                else:
                    self._finish_native_purple(game, proj, street, "terrain")
                dead_ids.add(proj.identifier)
                events.append(f"ground_hit:{proj.skill_name}")

            # Ground responds only to the part of the directed carrier which
            # has already travelled; stopping at cover truncates this frame.
            scene_skills.step_flight_scene(game, proj, proj.trail[-1], proj.position)
            if proj.skill_name == "lapse_blue":
                from blue_field import RADII as BLUE_RADII
                tier = max(1, min(3, int(getattr(proj, "blue_level", 1))))
                pull_radius = float(BLUE_RADII[tier])
                px, py, pz = proj.position
                for t_act in actors:
                    if t_act.identifier == proj.owner_id or not t_act.alive:
                        continue
                    if not boss_ai.are_factions_hostile(proj.faction, getattr(t_act, "faction", "hostile")):
                        continue
                    dx_b = px - float(t_act.anchor[0])
                    dz_b = pz - float(t_act.anchor[1])
                    d_b = math.hypot(dx_b, dz_b)
                    if 0.8 < d_b <= pull_radius:
                        torso = (float(t_act.anchor[0]), float(t_act.base_y) + 3.4, float(t_act.anchor[1]))
                        if not scene_skills.clear_segment(game, (px, py, pz), torso, reach=pull_radius):
                            continue
                        pull_b = min(d_b - 0.6, 15.0 * dt)
                        boss_ai._move_actor(game, t_act, (dx_b / d_b) * pull_b, (dz_b / d_b) * pull_b, allow_wall_pass=False)

        # 2) Mid-air Projectile-vs-Projectile Beam Clashes!
        n_p = len(self.projectiles)
        for i in range(n_p):
            p1 = self.projectiles[i]
            if p1.identifier in dead_ids or p1.slash_charge is not None:
                continue
            for j in range(i + 1, n_p):
                p2 = self.projectiles[j]
                if p2.identifier in dead_ids or p2.slash_charge is not None:
                    continue
                # Same-owner Lapse Blue + Reversal Red mid-air collision -> UNLIMITED HOLLOW PURPLE FUSION!!
                if (
                    p1.owner_id == p2.owner_id
                    and {p1.skill_name, p2.skill_name} == {"lapse_blue", "reversal_red"}
                ):
                    f_dist = math.sqrt(
                        (p1.position[0] - p2.position[0]) ** 2
                        + (p1.position[1] - p2.position[1]) ** 2
                        + (p1.position[2] - p2.position[2]) ** 2
                    )
                    rel_approach = (
                        (p2.position[0] - p1.position[0]) * (p1.velocity[0] - p2.velocity[0])
                        + (p2.position[1] - p1.position[1]) * (p1.velocity[1] - p2.velocity[1])
                        + (p2.position[2] - p1.position[2]) * (p1.velocity[2] - p2.velocity[2])
                    )
                    if f_dist <= (p1.radius + p2.radius + 1.2) and (rel_approach > 0.0 or f_dist <= 1.2):
                        mid = (
                            (p1.position[0] + p2.position[0]) * 0.5,
                            (p1.position[1] + p2.position[1]) * 0.5,
                            (p1.position[2] + p2.position[2]) * 0.5,
                        )
                        dead_ids.add(p1.identifier)
                        dead_ids.add(p2.identifier)
                        if hasattr(game, "destruct_environment"):
                            try:
                                game.destruct_environment("erase", mid, 24.0, strength=2.6)
                            except Exception:
                                pass
                        self.trigger_hitstop(0.11, kind="black_flash")
                        self.trigger_shake(1.35, 0.48, origin=mid, cam_pos=cam_pos)
                        sound_fx.play("fuga")
                        self.spawn_shock_ring(mid, max_radius=18.5, color="#c864ff", duration=0.72)
                        self.spawn_shock_ring(mid, max_radius=12.5, color="#ffffff", duration=0.45)
                        self.spawn_text((mid[0], mid[1] + 2.8, mid[2]), "苍 × 赫 融合 · 虚式『茈』!!", "#e27cff", duration=1.6)
                        # Spawn visual Unlimited Purple singularity orb if director is attached
                        director = getattr(game, "_anime_director", None)
                        if director is not None and hasattr(director, "limitless_orbs"):
                            director._seq_id = int(getattr(director, "_seq_id", 0)) + 1
                            director.limitless_orbs.append({
                                "id": f"unlim-purple-fuse-{director._seq_id}",
                                "kind": "unlimited_purple",
                                "pos": [mid[0], mid[1], mid[2]],
                                "vel": [0.0, 0.0, 0.0],
                                "radius": 3.4,
                                "remaining": 2.6,
                                "duration": 2.6,
                                "color": "#c864ff",
                                "accent": "#ffffff",
                            })
                        # AoE Hollow Purple blast damage to hostile actors within 22m
                        caster_a = by_id.get(p1.owner_id)
                        for tgt in actors:
                            if not tgt.alive or tgt.identifier == p1.owner_id:
                                continue
                            if not boss_ai.are_factions_hostile(p1.faction, getattr(tgt, "faction", "hostile")):
                                continue
                            tx, ty, tz = boss_ai._actor_pos(tgt)
                            if math.dist((tx, ty, tz), mid) <= 22.0:
                                if caster_a is not None:
                                    boss_ai._apply_damage_to_actor(
                                        game, caster_a, tgt, "unlimited_purple", boss_ai.resolve_profile(caster_a)
                                    )
                                else:
                                    tgt.hp = max(1.0, float(tgt.hp) - 180.0)
                                    tgt._hit_flash = 0.45
                                    tgt._recoil_timer = 0.50
                        msg = "苍 × 赫 空中融合 · 无限制虚式『茈』爆发!!"
                        self.clash_events.append(msg)
                        events.append("purple_fusion:lapse_blue:reversal_red")
                        if hasattr(game, "_set_message"):
                            game._set_message(msg)
                        continue
                if not boss_ai.are_factions_hostile(p1.faction, p2.faction):
                    continue
                if p1.identifier in dead_ids:
                    break
                dist = math.sqrt(
                    (p1.position[0] - p2.position[0]) ** 2
                    + (p1.position[1] - p2.position[1]) ** 2
                    + (p1.position[2] - p2.position[2]) ** 2
                )
                if dist <= (p1.radius + p2.radius + 1.8):
                    mid = (
                        (p1.position[0] + p2.position[0]) * 0.5,
                        (p1.position[1] + p2.position[1]) * 0.5,
                        (p1.position[2] + p2.position[2]) * 0.5,
                    )
                    import numpy as _np
                    import vector_rules_100 as _vr
                    imp1 = _vr.VectorImpulse(
                        origin=_np.asarray(p1.position, dtype=_np.float32),
                        velocity=_np.asarray(p1.velocity, dtype=_np.float32),
                        magnitude=float(p1.power),
                        attr=_np.asarray(p1.cast_plan.attributes, dtype=_np.float32) if p1.cast_plan else _vr.skill_attr_vector(p1.skill_name),
                        scale=1.0,
                        skill=p1.skill_name,
                        owner_id=p1.owner_id,
                    )
                    imp2 = _vr.VectorImpulse(
                        origin=_np.asarray(p2.position, dtype=_np.float32),
                        velocity=_np.asarray(p2.velocity, dtype=_np.float32),
                        magnitude=float(p2.power),
                        attr=_np.asarray(p2.cast_plan.attributes, dtype=_np.float32) if p2.cast_plan else _vr.skill_attr_vector(p2.skill_name),
                        scale=1.0,
                        skill=p2.skill_name,
                        owner_id=p2.owner_id,
                    )
                    cres = _vr.resolve_vector_clash(imp1, imp2)
                    vre = getattr(game, "vector_rule_engine", None)
                    if vre is not None:
                        vre.record_clash(cres, float(getattr(game, "elapsed", 0.0)))
                    # The vector clash is not a second, free demolition spell.
                    scene_skills.move_loose(game, mid, radius=6., impulse=4.)
                    self.trigger_hitstop(0.09)
                    sound_fx.play("black_flash")
                    self.trigger_shake(1.15, 0.40, origin=mid, cam_pos=cam_pos)
                    if cres.outcome in ("cancelled", "fused_singularity"):
                        dead_ids.add(p1.identifier)
                        dead_ids.add(p2.identifier)
                        banner = "VECTOR CANCEL!!" if cres.outcome == "cancelled" else "VECTOR FUSION!!"
                        self.spawn_text(mid, banner, "#ffffff", duration=1.35)
                    elif cres.outcome == "deflected":
                        p1.power = cres.a_remaining_power
                        p2.power = cres.b_remaining_power
                        nlen = float(_np.linalg.norm(cres.net_vector)) or 1.0
                        sp1 = math.sqrt(p1.velocity[0]**2 + p1.velocity[1]**2 + p1.velocity[2]**2) or 20.0
                        p1.velocity = [float(cres.net_vector[0] / nlen * sp1), float(cres.net_vector[1] / nlen * sp1), float(cres.net_vector[2] / nlen * sp1)]
                        self.spawn_text(mid, "VECTOR DEFLECT!", "#5cf4ff", duration=1.15)
                    elif cres.outcome == "a_wins":
                        dead_ids.add(p2.identifier)
                        p1.power = cres.a_remaining_power
                        self.spawn_text(mid, f"{p1.skill_name.upper()} DOMINATES!", p1.color, duration=1.25)
                    else:
                        dead_ids.add(p1.identifier)
                        p2.power = cres.b_remaining_power
                        self.spawn_text(mid, f"{p2.skill_name.upper()} DOMINATES!", p2.color, duration=1.25)
                    for stopped in (p1, p2):
                        if stopped.identifier in dead_ids:
                            self._resolve_loadout_terminal(game, stopped, "on_block", mid, reason="clash")
                    msg = cres.summary
                    self.clash_events.append(msg)
                    events.append(f"beam_clash:{p1.skill_name}:{p2.skill_name}")
                    if hasattr(game, "_set_message"):
                        game._set_message(msg)

        # 3) Actor Direct Hit Detection
        for proj in self.projectiles:
            if proj.identifier in dead_ids or proj.slash_charge is not None:
                continue
            attacker = by_id.get(proj.owner_id)
            metric_fps = proj.fps_metric_height is not None
            if metric_fps and proj.identifier not in fps_contacts:
                continue
            for target in ((fps_contacts[proj.identifier],) if metric_fps else actors):
                if target.identifier == proj.owner_id or not target.alive:
                    continue
                if not boss_ai.are_factions_hostile(proj.faction, getattr(target, "faction", "hostile")):
                    continue
                if metric_fps:
                    tx, ty, tz = cx, cy, cz = proj.position
                else:
                    tx, ty, tz = boss_ai._actor_pos(target)
                    hit_r = proj.radius + 3.2 * float(getattr(target, "size", 1.0))
                    # Swept segment from previous frame to current frame prevents fast skills from tunneling
                    p0 = proj.trail[-1] if proj.trail else proj.position
                    p1 = proj.position
                    sx, sy, sz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
                    seg_len_sq = sx * sx + sy * sy + sz * sz
                    if seg_len_sq > 1e-6:
                        t_seg = ((tx - p0[0]) * sx + (ty - p0[1]) * sy + (tz - p0[2]) * sz) / seg_len_sq
                        t_seg = max(0.0, min(1.0, t_seg))
                    else:
                        t_seg = 1.0
                    cx = p0[0] + sx * t_seg
                    cy = p0[1] + sy * t_seg
                    cz = p0[2] + sz * t_seg
                    if proj.skill_name == "fuga_flame":
                        # The flame arrow needs both horizontal contact and body
                        # height; an overflight must not hit the same XZ column.
                        ty = boss_ai.furnace_cast_point(target)[1]
                        height_r = 2.0 * float(getattr(target, "size", 1.0)) + proj.radius
                        if abs(cy - ty) > height_r:
                            continue
                    elif abs(cy - ty) > hit_r:
                        continue
                    if math.hypot(cx - tx, cz - tz) > hit_r:
                        continue
                proj.hit_actor_id = target.identifier
                actual = 0.0
                if attacker is not None:
                    prof = boss_ai.resolve_profile(attacker)
                    hp_before = target.hp if proj.slash_lock else None
                    cut_receipt = {}
                    if proj.skill_name == "dismantle" and proj.trail:
                        cut_receipt["body_attachment"] = self._dismantle_body_attachment(
                            game, attacker, target, proj.trail[-1], proj.position, proj, .65,
                        )
                    actual = boss_ai._resolve_skill_hit(
                        game, attacker, target, proj.skill_name, prof,
                        adaptation_exposure=proj.adaptation_exposure,
                        impact=(proj.position, proj.velocity),
                        cast_plan=proj.cast_plan,
                        power_scale=(min(proj.power_scale, max(0.0, proj.power) /
                                         max(1e-6, boss_ai.SKILL_DAMAGE_PROFILE[proj.skill_name][0]))
                                     if proj.cast_plan else PURPLE_DIRECT_SCALE.get(proj.skill_name, 1.0)),
                        loadout_cast_id=proj.loadout_cast_id,
                        **cut_receipt,
                    )
                    if proj.slash_lock:
                        self.observe_world_slash(
                            game, "hit", owner=proj.owner_id, shot=proj.identifier,
                            target=target.identifier, point=(tx, ty, tz),
                            damage=round(max(0.0, hp_before - target.hp), 2),
                        )
                    if actual > 0.0:
                        self._finish_native_purple(game, proj, (cx, cy, cz), "actor")
                    if proj.skill_name == "lapse_blue" and actual > 0.0:
                        self._blue_contact(game, "impact", (cx, cy, cz))
                    if proj.skill_name == "reversal_red" and actual > 0.0:
                        self.record_projectile_event(proj, "red_impact", (cx, cy, cz),
                                                     target_kind="actor", target_id=target.identifier)
                    if proj.skill_name == "fuga_flame" and actual > 0.0:
                        self.record_projectile_event(
                            proj, "fuga_impact", (cx, cy, cz),
                            radius=round(float(proj.dest_radius), 3),
                            target_kind="actor",
                            target_id=target.identifier,
                        )
                if proj.cast_plan and proj.cast_plan.terminals:
                    did_damage = actual > 0.0
                    self._resolve_loadout_terminal(
                        game, proj, "on_hit" if did_damage else "on_block", proj.position,
                        target=target, reason="actor_damage" if did_damage else "actor_defense",
                    )
                dead_ids.add(proj.identifier)
                result = "proj_blocked" if metric_fps and actual <= 0. else "proj_hit"
                events.append(f"{result}:{proj.skill_name}:{target.identifier}")
                break

        for proj in expirations:
            if proj.identifier not in dead_ids:
                self._resolve_loadout_terminal(game, proj, "on_expire", proj.position, reason="lifetime")
                self._finish_native_purple(game, proj, proj.position, "lifetime")
                # Only a genuine timeout: last-segment hits, clashes and fusions already own their end.
                if proj.skill_name == "reversal_red":
                    self.record_projectile_event(proj, "red_expire", proj.position, target_kind="lifetime")
                if proj.slash_passed:
                    self.observe_world_slash(game, "miss", owner=proj.owner_id, shot=proj.identifier,
                                             point=proj.slash_lock[1])
                dead_ids.add(proj.identifier)
        self.projectiles = [p for p in self.projectiles if p.identifier not in dead_ids]
        for proj in self.projectiles:
            if proj.slash_lock is None or proj.slash_passed or not proj.trail:
                continue
            origin, aim = proj.slash_lock
            previous = proj.trail[-1]
            before = sum((pos - end) * (end - start) for pos, end, start in zip(previous, aim, origin))
            after = sum((pos - end) * (end - start) for pos, end, start in zip(proj.position, aim, origin))
            if before < 0.0 <= after:
                ratio = -before / (after - before)
                point = tuple(a + ratio * (b - a) for a, b in zip(previous, proj.position))
                if math.dist(point, aim) <= proj.radius:
                    proj.slash_passed = True
                    self.observe_world_slash(game, "passed", owner=proj.owner_id, shot=proj.identifier,
                                             point=point)
        return events

    @staticmethod
    def _set_cell_bg_dark(grid, cols: int, x: int, y: int, packed_bgr: int = 0x100A08):
        bgs = getattr(grid, "_bg_colors", None)
        if bgs is not None:
            idx = y * cols + x
            if 0 <= idx < len(bgs):
                bgs[idx] = packed_bgr

    def draw(self, game):
        """Render active 3D projectiles (with dark contrast halo + white-hot core) & high-contrast 3D callouts."""
        grid = getattr(game, "grid", None)
        proj_fn = getattr(game, "_project_world", None)
        if grid is None or proj_fn is None:
            return
        cols, rows = int(game.columns), int(game.rows)

        # Draw projectiles with 3-layer anime figure-ground separation:
        # Outer dark halo (prevents mushing into neon buildings) -> Saturated ring -> Pure white core!
        for p in self.projectiles:
            for ti, tpos in enumerate(p.trail):
                sc = proj_fn(tpos)
                if sc is not None:
                    cx, cy = int(sc[0]), int(sc[1])
                    if 0 <= cx < cols and 0 <= cy < rows:
                        self._set_cell_bg_dark(grid, cols, cx, cy, 0x140C0A)
                        grid.put(cx, cy, "-" if ti < 3 else "*", p.color)
            sc = proj_fn(tuple(p.position))
            if sc is not None:
                cx, cy = int(sc[0]), int(sc[1])
                rad_px = 2 if p.radius >= 2.2 else 1
                halo_r = rad_px + 1
                for dy in range(-halo_r, halo_r + 1):
                    for dx in range(-halo_r, halo_r + 1):
                        xx, yy = cx + dx, cy + dy
                        if not (0 <= xx < cols and 0 <= yy < rows):
                            continue
                        d2 = dx * dx + dy * dy
                        if d2 <= rad_px * rad_px + 1:
                            self._set_cell_bg_dark(grid, cols, xx, yy, 0x160D12)
                            if d2 <= 1:
                                grid.put(xx, yy, p.glyph if d2 == 0 else "@", "#ffffff")
                            else:
                                grid.put(xx, yy, "#", p.color)
                        elif d2 <= halo_r * halo_r + 1:
                            # 1-cell dark outline halo separating the beam from bright skyscrapers behind it
                            self._set_cell_bg_dark(grid, cols, xx, yy, 0x0C0808)

        # Draw at most 4 non-overlapping 3D floating callouts cleanly separated vertically
        used_rows: set[int] = set()
        for ft in self.floating_texts[-4:]:
            sc = proj_fn(tuple(ft.position))
            if sc is not None:
                txt = ft.text[: max(0, cols - 4)]
                cx, cy = int(sc[0]) - len(txt) // 2, int(sc[1])
                while cy in used_rows or (cy - 1) in used_rows or (cy + 1) in used_rows:
                    cy -= 2
                if 5 <= cy < rows - 5:
                    used_rows.add(cy)
                    cx = max(1, min(cols - len(txt) - 2, cx))
                    for px in range(max(0, cx - 1), min(cols, cx + len(txt) + 1)):
                        self._set_cell_bg_dark(grid, cols, px, cy, 0x18100C)
                    grid.text(cx, cy, txt, ft.color)


# ---------------------------------------------------------------------------
# 3. Universal Procedural Limb & Body Combat Animation (Zero Extra Voxels!)
# ---------------------------------------------------------------------------

def _classify_anim_zone(part_name: str) -> str:
    low = str(part_name or "").lower()
    if any(k in low for k in ("wheel", "halo", "aura", "orb", "ring")):
        return "aura"
    if any(k in low for k in ("wing", "feather")):
        return "wing"
    if any(k in low for k in ("arm", "hand", "blade", "sword", "claw", "staff", "weapon")):
        return "arm"
    if any(k in low for k in ("head", "hair", "crown", "antler", "horn", "face")):
        return "head"
    if any(k in low for k in ("leg", "shin", "foot", "pants", "hakama", "tail")):
        return "leg"
    return "torso"


def step_actor_animations(game, dt: float, elapsed: float):
    """Delegate to universal 6-joint 3D articulated skeleton rig (facing, run gait, slash arc, dodge lean, jump)."""
    skeleton_rig.step_articulated_rig(game, dt, elapsed)
    return
    rasterizer = getattr(game, "rasterizer", None)
    roster = getattr(game, "roster", None)
    if rasterizer is None or roster is None or dt <= 0.0:
        return

    n_off = len(rasterizer.offsets)
    actors = list(roster.actors.values())
    by_id = {a.identifier: a for a in actors}

    for actor in actors:
        if not actor.part_glyphs:
            continue
        # Decay short pose timers
        actor._strike_timer = max(0.0, float(getattr(actor, "_strike_timer", 0.0)) - dt)
        actor._recoil_timer = max(0.0, float(getattr(actor, "_recoil_timer", 0.0)) - dt)

        # Undo previous frame's animation delta so anchor movement & cut_offsets NEVER drift!
        prev_deltas: dict[str, tuple[float, float, float]] = getattr(actor, "_anim_prev_deltas", None) or {}
        if prev_deltas:
            for pname, (pdx, pdy, pdz) in prev_deltas.items():
                idxs = actor.part_glyphs.get(pname)
                if idxs and (abs(pdx) > 1e-5 or abs(pdy) > 1e-5 or abs(pdz) > 1e-5):
                    arr = np.asarray(idxs, dtype=np.intp)
                    arr = arr[arr < n_off]
                    if len(arr):
                        rasterizer.offsets[arr, 0] -= pdx
                        rasterizer.offsets[arr, 1] -= pdy
                        rasterizer.offsets[arr, 2] -= pdz
        actor._anim_prev_deltas = {}

        if not actor.alive or not getattr(actor, "roster_visible", True):
            continue

        # Determine facing vector toward current target (defaults to +Z)
        fx, fz = 0.0, 1.0
        tid = getattr(actor, "ai_target_id", "")
        if tid and tid in by_id:
            tx, tz = by_id[tid].anchor
            ax, az = actor.anchor
            d = math.hypot(tx - ax, tz - az)
            if d > 0.1:
                fx, fz = (tx - ax) / d, (tz - az) / d

        tele = float(getattr(actor, "ai_telegraph", 0.0))
        strike = float(getattr(actor, "_strike_timer", 0.0))
        recoil = float(getattr(actor, "_recoil_timer", 0.0))
        h_scale = max(1.15, float(getattr(actor, "center_height", 6.5)) / 4.2)
        phase = elapsed * 3.8 + (hash(actor.identifier) % 13) * 0.45
        breathe = math.sin(phase) * 0.48 * h_scale
        arm_sway = math.sin(phase * 1.35) * 0.62 * h_scale
        stride = math.sin(elapsed * 10.5 + (hash(actor.identifier) % 7)) * 0.58 * h_scale

        new_deltas: dict[str, tuple[float, float, float]] = {}
        for pname, idxs in actor.part_glyphs.items():
            if not idxs or pname in getattr(actor, "severed_parts", ()):
                continue
            zone = _classify_anim_zone(pname)
            dx = dy = dz = 0.0
            side_sign = 1.0 if ("left" in pname.lower() or (hash(pname) & 1)) else -1.0

            # 1) Bold rhythmic battle stance breathing, arm guard sway & aura hover
            if zone in ("torso", "head"):
                dy += breathe
            elif zone == "arm":
                dy += breathe * 0.8 + arm_sway * side_sign * 0.55
                dx += fx * arm_sway * side_sign * 0.45
                dz += fz * arm_sway * side_sign * 0.45
            elif zone == "aura":
                dy += math.sin(phase * 2.0) * 0.72 * h_scale
            elif zone == "wing":
                dy += math.sin(phase * 2.4) * 0.95 * h_scale
            elif zone == "leg":
                dy += max(0.0, stride * side_sign)
                dx += fx * stride * side_sign * 0.45
                dz += fz * stride * side_sign * 0.45

            # 2) Telegraph Wind-Up: arms shoot up high overhead & pull back!
            if tele > 0.0:
                w = min(1.0, tele / 0.35)
                if zone == "arm":
                    dy += 2.15 * h_scale * w
                    dx -= fx * 1.15 * h_scale * w
                    dz -= fz * 1.15 * h_scale * w
                elif zone in ("torso", "head"):
                    dx -= fx * 0.70 * h_scale * w
                    dz -= fz * 0.70 * h_scale * w
                elif zone == "aura":
                    dy += 1.10 * h_scale * w

            # 3) Strike Follow-Through Lunge: body & arms snap forward aggressively!
            if strike > 0.0:
                s = min(1.0, strike / 0.28)
                if zone == "arm":
                    dx += fx * 2.80 * h_scale * s
                    dz += fz * 2.80 * h_scale * s
                    dy -= 0.95 * h_scale * s
                elif zone in ("torso", "head"):
                    dx += fx * 1.45 * h_scale * s
                    dz += fz * 1.45 * h_scale * s

            # 4) Hit Recoil Flinch: head & torso snap back with crisp impact jitter!
            if recoil > 0.0:
                r = min(1.0, recoil / 0.22)
                jitter = math.sin(elapsed * 65.0) * 0.42 * h_scale * r
                if zone in ("head", "torso", "arm"):
                    dx += (-fx * 1.55 * h_scale + jitter) * r
                    dz += (-fz * 1.55 * h_scale - jitter) * r
                    dy += 0.35 * h_scale * r

            if abs(dx) > 1e-4 or abs(dy) > 1e-4 or abs(dz) > 1e-4:
                arr = np.asarray(idxs, dtype=np.intp)
                arr = arr[arr < n_off]
                if len(arr):
                    rasterizer.offsets[arr, 0] += dx
                    rasterizer.offsets[arr, 1] += dy
                    rasterizer.offsets[arr, 2] += dz
                    new_deltas[pname] = (dx, dy, dz)

        actor._anim_prev_deltas = new_deltas


# ---------------------------------------------------------------------------
# 4. Fighting-Game Top VS Health Bars (with Delayed Damage Trail) + 3D Overhead Bars
# ---------------------------------------------------------------------------

def _actor_status_tag(actor) -> str:
    tags = []
    if actor.preset == "gojo_satoru":
        tags.append("INFINITY")
    if float(getattr(actor, "domain_burnout", 0.0)) > 0.0:
        tags.append("BURNOUT")
    if actor.preset == "mahoraga":
        if actor.adaptation_immune:
            tags.append(f"IMMUNE:{len(actor.adaptation_immune)}")
        elif actor.adaptation_stacks:
            top = max(actor.adaptation_stacks.values())
            tags.append(f"WHEEL {top}/4")
    if actor.preset == "merged_beast_agito":
        tags.append("RCT")
    if float(getattr(actor, "time_lock_remaining", 0.0)) > 0.0:
        tags.append("STUN")
    return f" [{' '.join(tags)}]" if tags else ""


def _build_bar_segments(hp: float, trail_hp: float, max_hp: float, width: int) -> tuple[str, str, str]:
    m = max(1.0, float(max_hp))
    fill_n = max(0, min(width, int(round((max(0.0, hp) / m) * width))))
    trail_n = max(fill_n, min(width, int(round((max(hp, trail_hp) / m) * width))))
    return ("█" * fill_n, "▒" * (trail_n - fill_n), "░" * (width - trail_n))


def draw_boss_health_bars(game, dt: float = 0.033):
    """Draw polished fighting-game VS health bars (with damage trail & status badges) + 3D overhead bars."""
    grid = getattr(game, "grid", None)
    roster = getattr(game, "roster", None)
    if grid is None or roster is None:
        return
    cols, rows = int(game.columns), int(game.rows)
    if cols < 48 or rows < 18:
        return

    alive_bosses = [
        a for a in roster.actors.values()
        if a.alive and getattr(a, "roster_visible", True) and a.max_hp >= 300.0
    ]
    if not alive_bosses:
        return

    # Smoothly drain delayed damage trail (`_display_hp`) toward actual `hp`
    for a in alive_bosses:
        dhp = float(getattr(a, "_display_hp", a.hp))
        if dhp < a.hp:
            dhp = a.hp
        elif dhp > a.hp:
            dhp = max(a.hp, dhp - max(60.0, a.max_hp * 0.35) * dt)
        a._display_hp = dhp

    import boss_ai
    duel = boss_ai.active_duel_pair(game)

    # 1) Top Fighting-Game Split VS Health Bars when two opposing Bosses are fighting!
    if duel is not None:
        left_a, right_a = duel
        bar_w = max(12, min(32, (cols - 30) // 2))
        mid_x = cols // 2

        # Left fighter (Team A - Cyan/Ice)
        l_name = f"{left_a.preset.upper()}{_actor_status_tag(left_a)} {left_a.hp:.0f}/{left_a.max_hp:.0f}"
        l_fill, l_trail, l_empty = _build_bar_segments(left_a.hp, getattr(left_a, "_display_hp", left_a.hp), left_a.max_hp, bar_w)
        lx = max(2, mid_x - 4 - bar_w)
        grid.text(lx, 2, l_name[: bar_w + 10], "#75e8ff")
        grid.text(lx, 3, l_fill, "#48d6ff")
        grid.text(lx + len(l_fill), 3, l_trail, "#ffe066")
        grid.text(lx + len(l_fill) + len(l_trail), 3, l_empty, "#263448")

        # Center VS badge
        grid.text(mid_x - 2, 3, " VS ", "#ffdd66")

        # Right fighter (Team B - Crimson/Gold)
        r_name = f"{right_a.preset.upper()}{_actor_status_tag(right_a)} {right_a.hp:.0f}/{right_a.max_hp:.0f}"
        r_fill, r_trail, r_empty = _build_bar_segments(right_a.hp, getattr(right_a, "_display_hp", right_a.hp), right_a.max_hp, bar_w)
        rx = min(cols - bar_w - 2, mid_x + 3)
        grid.text(rx, 2, r_name[: max(8, cols - rx - 1)], "#ff7b8a")
        grid.text(rx, 3, r_fill, "#ff4f64")
        grid.text(rx + len(r_fill), 3, r_trail, "#ffd24d")
        grid.text(rx + len(r_fill) + len(r_trail), 3, r_empty, "#3a222c")

    # 2) Clean single-word head markers (no bulky bars blocking fighter silhouettes; top VS bar shows exact HP)
    proj_fn = getattr(game, "_project_world", None)
    if proj_fn is None:
        return
    used_tag_rows: list[tuple[int, int]] = []
    for actor in alive_bosses:
        ax, az = actor.anchor
        head_y = float(getattr(actor, "base_y", 0.0)) + float(getattr(actor, "center_height", 6.0)) * 2.35 + 2.8
        sc = proj_fn((ax, head_y, az))
        if sc is None:
            continue
        cx, cy = int(sc[0]), int(sc[1])
        if not (7 <= cy < rows - 6 and 6 <= cx < cols - 6):
            continue
        short_name = actor.preset.split("_")[-1].upper()[:8]
        for ox, oy in used_tag_rows:
            if abs(oy - cy) <= 1 and abs(ox - cx) < 12:
                cy = max(7, cy - 2)
        used_tag_rows.append((cx, cy))
        tx0 = max(2, min(cols - len(short_name) - 2, cx - len(short_name) // 2))
        col_main = "#75e8ff" if getattr(actor, "faction", "") == "team_a" else "#ff7888"
        grid.text(tx0, cy, short_name, col_main)
