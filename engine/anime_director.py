"""Kinetic Japanese Anime Action Combat & Chanting Director.

Drives authentic fighting-game choreography instead of TABS-style bobbing:
- High-speed physical dash-ins & flanking zips (55 m/s with 3D full-body afterimages)
- 4-hit martial arts basic-attack (平A) combos: Jab -> Cross/Hook -> 360 Roundhouse Kick -> Launcher / Air-Chase Slam
- Real defender reactions: Guard, Hit Flinch, Airborne Launch, Wall-Slam through destructible buildings
- Hand-synced signature skill casting poses (Hollow Purple clap, Fuga flame bow draw, Domain hand seals, World Slash sweep)
"""

from __future__ import annotations
import boss_ai
import blue_field
from domain_engine import void_controlled
import web_fps_aim
import scene_destruction

import math
from collections import deque
from dataclasses import dataclass

import shinjuku_duel


FUSION_DAMAGE = 320.0
FUSION_START_RADIUS = 5.5
FUSION_END_RADIUS = 20.0
UNLIMITED_PURPLE_IMPLODE_RATIO = 0.35
UNLIMITED_PURPLE_UPROOT_RADIUS = 11.5
UNLIMITED_PURPLE_UPROOT_STRENGTH = 1.75
UNLIMITED_PURPLE_PULL_RADIUS = 22.0
UNLIMITED_PURPLE_PULL_SPEED = 16.0


@dataclass(frozen=True)
class ChantSpec:
    skill: str
    cast_action: str
    title_cn: str
    title_jp: str
    beats: tuple[str, ...]
    beat_interval: float
    color: str
    accent: str
    vfx_kind: str
    levitate_height: float
    slowmo_scale: float
    destroy_ray: bool = False
    destroy_radius: float = 10.0
    destroy_strength: float = 2.6


CHANT_LIBRARY: dict[str, ChantSpec] = {
    "unlimited_purple": ChantSpec(
        skill="unlimited_purple",
        cast_action="cast_purple",
        title_cn="虚式「茈」",
        title_jp="虚式「茈」",
        beats=("九纲", "偏光", "乌与声明", "表里之间", "虚式「茈」"),
        beat_interval=0.64,
        color="#c47dff",
        accent="#5cf4ff",
        vfx_kind="purple_beam",
        levitate_height=5.2,
        slowmo_scale=0.24,
        destroy_ray=True,
        destroy_radius=13.0,
        destroy_strength=3.4,
    ),
    "hollow_purple": ChantSpec(
        skill="hollow_purple",
        cast_action="cast_purple",
        title_cn="虚式「茈」",
        title_jp="虚式「茈」",
        beats=("九纲", "偏光", "乌与声明", "表里之间", "虚式「茈」"),
        beat_interval=0.60,
        color="#c47dff",
        accent="#5cf4ff",
        vfx_kind="purple_beam",
        levitate_height=4.8,
        slowmo_scale=0.26,
        destroy_ray=True,
        destroy_radius=12.0,
        destroy_strength=3.2,
    ),
    "reversal_red": ChantSpec(
        skill="reversal_red",
        cast_action="cast_red",
        title_cn="术式反转「赫」",
        title_jp="術式反転「赫」",
        beats=("位相", "波罗蜜", "光之柱", "术式反转「赫」"),
        beat_interval=0.56,
        color="#ff3b6b",
        accent="#ffd45c",
        vfx_kind="red_blast",
        levitate_height=3.2,
        slowmo_scale=0.24,
        destroy_ray=True,
        destroy_radius=10.0,
        destroy_strength=2.6,
    ),
    "lapse_blue": ChantSpec(
        skill="lapse_blue",
        cast_action="cast_blue",
        title_cn="术式顺转「苍」",
        title_jp="術式順転「蒼」",
        beats=("位相", "黄昏", "智慧之瞳", "术式顺转「苍」"),
        beat_interval=0.56,
        color="#4de8ff",
        accent="#b8fbff",
        vfx_kind="blue_vortex",
        levitate_height=3.6,
        slowmo_scale=0.25,
        destroy_ray=False,
        destroy_radius=10.5,
        destroy_strength=2.4,
    ),
    "unlimited_void": ChantSpec(
        skill="unlimited_void",
        cast_action="cast_void_seal",
        title_cn="领域展开 · 无量空处",
        title_jp="領域展開・無量空処",
        beats=("领域展开", "无量空处"),
        beat_interval=1.15,
        color="#7df9ff",
        accent="#ffffff",
        vfx_kind="void_domain",
        levitate_height=5.6,
        slowmo_scale=0.28,
        destroy_ray=False,
        destroy_radius=14.0,
        destroy_strength=2.0,
    ),
    "world_cutting_slash": ChantSpec(
        skill="world_cutting_slash",
        cast_action="cast_world_slash",
        title_cn="解 · 世界斩",
        title_jp="解・世界を断つ斬撃",
        beats=("龙鳞", "反发", "成双流星", "解 · 世界斩"),
        beat_interval=0.62,
        color="#ff2957",
        accent="#ffd1dc",
        vfx_kind="world_slash",
        levitate_height=4.0,
        slowmo_scale=0.34,
        destroy_ray=True,
        destroy_radius=13.0,
        destroy_strength=3.5,
    ),
    "malevolent_shrine": ChantSpec(
        skill="malevolent_shrine",
        cast_action="cast_shrine_seal",
        title_cn="领域展开 · 伏魔御厨子",
        title_jp="領域展開・伏魔御廚子",
        beats=("领域展开", "伏魔御厨子"),
        beat_interval=1.15,
        color="#ff254a",
        accent="#ffb84d",
        vfx_kind="shrine_domain",
        levitate_height=4.4,
        slowmo_scale=0.30,
        destroy_ray=False,
        destroy_radius=18.0,
        destroy_strength=3.2,
    ),
    "fuga_flame": ChantSpec(
        skill="fuga_flame",
        cast_action="cast_fuga_bow",
        title_cn="灶 · 「开」",
        title_jp="竈・開",
        beats=("灶", "「开」"),
        beat_interval=1.10,
        color="#ff7a29",
        accent="#ffe37d",
        vfx_kind="fuga_flame",
        levitate_height=4.0,
        slowmo_scale=0.36,
        destroy_ray=True,
        destroy_radius=15.0,
        destroy_strength=3.4,
    ),
    "summon_mahoraga": ChantSpec(
        skill="summon_mahoraga",
        cast_action="cast_shrine_seal",
        title_cn="八握剑异戒神将 · 魔虚罗",
        title_jp="布瑠部由良由良・魔虚羅",
        beats=("布瑠部", "由良由良", "八握剑异戒神将 · 魔虚罗"),
        beat_interval=0.78,
        color="#ffd45c",
        accent="#fff2b8",
        vfx_kind="mahoraga_wheel",
        levitate_height=3.2,
        slowmo_scale=0.42,
        destroy_ray=False,
        destroy_radius=10.0,
        destroy_strength=2.0,
    ),
}


@dataclass
class ActorActionState:
    action: str = "idle"
    elapsed: float = 0.0
    duration: float = 0.4
    dashing: bool = False
    airborne: bool = False
    hit_flash: float = 0.0
    dash_start: tuple[float, float, float] = (0.0, 0.0, 0.0)
    dash_end: tuple[float, float, float] = (0.0, 0.0, 0.0)


@dataclass
class ActiveChant:
    chant_id: int
    spec: ChantSpec
    caster_id: str
    caster_preset: str
    caster_name: str
    target_id: str
    elapsed: float = 0.0
    beat_index: int = 0
    released: bool = False
    release_hold: float = 0.80
    origin: tuple[float, float, float] = (0.0, 3.0, 0.0)
    target_pos: tuple[float, float, float] = (0.0, 3.0, 0.0)
    base_y_saved: float = 0.0
    aim_delta: tuple[float, float, float] | None = None
    fps_direction: tuple[float, float, float] | None = None


@dataclass
class ActiveCombo:
    attacker_id: str
    defender_id: str
    step_index: int = 0
    step_elapsed: float = 0.0
    hit_applied: bool = False
    dash_origin: tuple[float, float, float] = (0.0, 0.0, 0.0)
    dash_target: tuple[float, float, float] = (0.0, 0.0, 0.0)


@dataclass
class DashTrail:
    trail_id: int
    actor_id: str
    preset: str
    origin: tuple[float, float, float]
    target: tuple[float, float, float]
    color: str
    remaining: float
    duration: float


@dataclass
class SignatureBeam:
    beam_id: int
    kind: str
    origin: tuple[float, float, float]
    target: tuple[float, float, float]
    color: str
    accent: str
    radius: float
    remaining: float
    duration: float


# 6-beat martial arts sequence:
# 0: High-speed rush-in dash (0.26s)
# 1: 平A-1 Right Jab (0.24s)
# 2: 平A-2 Left Hook / Cleave (0.26s)
# 3: 平A-3 360° Spinning Roundhouse Kick (0.32s)
# 4: 平A-4 Uppercut Air Launch (0.30s) -> defender launches upward
# 5: Air-Chase Dash + Axe-Kick Slam (0.38s) -> slams defender into ground/building!
COMBO_SCRIPT = [
    ("dash_in", 0.26, 0.0, "guard"),
    ("combo_jab", 0.24, 24.0, "hit_flinch"),
    ("combo_hook", 0.26, 28.0, "hit_flinch"),
    ("combo_kick", 0.32, 38.0, "hit_heavy"),
    ("combo_launch", 0.30, 34.0, "launched"),
    ("air_slam", 0.38, 52.0, "slammed"),
]


class AnimeBattleDirector:
    """Choreographs real martial-arts 平A combos, high-speed dashes, and chanted signature skills."""

    def __init__(self):
        self.active_chant: ActiveChant | None = None
        self.active_combo: ActiveCombo | None = None
        self.actor_actions: dict[str, ActorActionState] = {}
        self.dash_trails: list[DashTrail] = []
        self.signature_beams: list[SignatureBeam] = []
        self.limitless_orbs: list[dict] = []
        self.audio_cues: list[dict] = []
        self._seq_id = 0
        self._cue_id = 0
        self._exchange_cooldown = 0.45
        self._observed_chant: dict | None = None
        self._observed_key: tuple | None = None
        self._observed_total = 0.0
        self._hud_clock = 0.0
        self._hud_seq = 0
        self._hud_cast_seq = 0
        self._hud_events: deque = deque(maxlen=24)
        self._hud_ai: dict = {}

    def reset(self):
        self.active_chant = None
        self.active_combo = None
        self.actor_actions.clear()
        self.dash_trails.clear()
        self.signature_beams.clear()
        self.limitless_orbs.clear()
        self.audio_cues.clear()
        self._exchange_cooldown = 0.45
        self._observed_chant = None
        self._observed_key = None
        self._observed_total = 0.0
        self._hud_clock = 0.0
        self._hud_events.clear()
        self._hud_ai.clear()

    def _hud_event(self, actor_id, preset, cast_id, spec, step, phase, text):
        self._hud_seq += 1
        expires = self._hud_clock + (1.45 if phase == "line" else 1.9)
        self._hud_events.append((expires, {
            "id": self._hud_seq, "actor_id": actor_id, "caster_preset": preset,
            "cast_id": cast_id, "skill": spec.skill, "step": step,
            "phase": phase, "text": text,
        }))

    def _hud_manual(self, chant, step, phase, text):
        self._hud_event(chant.caster_id, chant.caster_preset, f"manual:{chant.chant_id}",
                        chant.spec, step, phase, text)

    @staticmethod
    def _chant_status_blocked(actor, skill):
        return (
            actor is None or not actor.alive
            or void_controlled(actor)
            or float(getattr(actor, "freeze_remaining", 0.0)) > 0.0
            or float(getattr(actor, "time_lock_remaining", 0.0)) > 0.0
            or (skill in shinjuku_duel.INNATE_CT_SKILLS
                and float(getattr(actor, "domain_burnout", 0.0)) > 0.0)
        )

    def _interrupt_chant(self, chant, actor):
        self._hud_manual(chant, len(chant.spec.beats) - 1, "interrupted", "咏唱中断")
        if actor is not None:
            if chant.spec.skill == "world_cutting_slash":
                actor._duel_manual_slash_until = 0.0
            if actor.alive:
                self._set_action(actor.identifier, "idle", 0.3)
        self.active_chant = None
        self._exchange_cooldown = 0.85

    def _state_for(self, actor_id: str) -> ActorActionState:
        st = self.actor_actions.get(actor_id)
        if st is None:
            st = ActorActionState()
            self.actor_actions[actor_id] = st
        return st

    def _set_action(
        self,
        actor_id: str,
        action: str,
        duration: float,
        *,
        dashing: bool = False,
        airborne: bool = False,
        hit_flash: float = 0.0,
    ):
        st = self._state_for(actor_id)
        st.action = action
        st.elapsed = 0.0
        st.duration = max(0.08, float(duration))
        st.dashing = dashing
        st.airborne = airborne
        if hit_flash > 0.0:
            st.hit_flash = max(st.hit_flash, hit_flash)

    def _emit_cue(self, kind: str, **extra):
        self._cue_id += 1
        self.audio_cues.append({"id": self._cue_id, "kind": kind, **extra})
        if len(self.audio_cues) > 16:
            self.audio_cues = self.audio_cues[-16:]

    def _actor_name(self, preset: str) -> str:
        return {
            shinjuku_duel.GOJO_PRESET: "五条悟",
            shinjuku_duel.SUKUNA_PRESET: "两面宿傩",
            "mahoraga": "魔虚罗",
            "agito": "嵌合兽颚吐",
        }.get(preset, preset.upper())

    def _actor_color(self, preset: str) -> str:
        return {
            shinjuku_duel.GOJO_PRESET: "#5cf4ff",
            shinjuku_duel.SUKUNA_PRESET: "#ff2e5b",
            "mahoraga": "#ffd45c",
            "agito": "#b78cff",
        }.get(preset, "#ffffff")

    def _ground_y(self, actor) -> float:
        return 0.0 if actor is None else float(getattr(actor, "_ground_y", 0.0))

    def start_chant(self, bridge, actor, skill: str, target=None, *, sight=None) -> bool:
        spec = CHANT_LIBRARY.get(skill)
        if spec is None or self._chant_status_blocked(actor, skill):
            return False
        if target is None:
            target = bridge._opponent(actor)
        if skill == "summon_mahoraga":
            status = shinjuku_duel.ten_shadows_status(actor, int(getattr(bridge.game, "battle_phase", 2)), bridge.game)
            if not status or not status["mahoraga"]["ready"] or status["emergency"] or target is None:
                return False
        if skill == "world_cutting_slash" and (
            target is None or not target.alive or not shinjuku_duel.world_slash_ready(actor, target)
        ):
            return False
        self.active_combo = None

        # Rapid backstep dash to clean chanting distance (18m) if too close
        if sight is None and target is not None and skill != "world_cutting_slash":
            dx = actor.anchor[0] - target.anchor[0]
            dz = actor.anchor[1] - target.anchor[1]
            dist = math.hypot(dx, dz) or 1.0
            if dist < 16.0:
                old_pos = (float(actor.anchor[0]), float(actor.base_y) + 2.0, float(actor.anchor[1]))
                nx, nz = dx / dist, dz / dist
                bound = float(getattr(bridge.game.scene_blueprint, "extent", 110.0)) * 0.68
                nx_pos = max(-bound, min(bound, target.anchor[0] + nx * 18.0))
                nz_pos = max(-bound, min(bound, target.anchor[1] + nz * 18.0))
                boss_ai.resolve_actor_motion(bridge.game, actor, nx_pos, nz_pos, allow_wall_pass=False)
                self._spawn_dash_trail(actor, old_pos, (nx_pos, float(actor.base_y) + 2.0, nz_pos))

        origin = (float(actor.anchor[0]), float(actor.base_y) + 2.2, float(actor.anchor[1]))
        tpos = (
            (float(target.anchor[0]), float(target.base_y) + 2.2, float(target.anchor[1]))
            if target is not None
            else (origin[0], origin[1], origin[2] - 26.0)
        )

        if sight is not None:
            origin, tpos = sight.origin, sight.point(100.)
            if skill in ("unlimited_void", "malevolent_shrine"):
                tpos = origin  # a barrier is centered on its caster, never on a sighted opponent
        self._seq_id += 1
        total_time = spec.beat_interval * len(spec.beats)
        aim_delta = None
        if skill == "world_cutting_slash":
            aim_delta = tuple(b - a for a, b in zip(boss_ai._actor_pos(actor), boss_ai._actor_pos(target)))
            if sight is not None:
                aim_delta = tuple(100.*v for v in sight.direction)
            actor._duel_slash_target_id = target.identifier
            actor._duel_slash_vector = aim_delta
            actor._duel_manual_slash_until = float(getattr(bridge.game, "elapsed", 0.0)) + total_time
        self.active_chant = ActiveChant(
            chant_id=self._seq_id,
            spec=spec,
            caster_id=actor.identifier,
            caster_preset=actor.preset,
            caster_name=self._actor_name(actor.preset),
            target_id=(target.identifier if target is not None and (sight is None or skill in ("world_cutting_slash", "summon_mahoraga")) else ""),
            elapsed=0.0,
            beat_index=0,
            released=False,
            release_hold=0.80,
            origin=origin,
            target_pos=tpos,
            base_y_saved=float(actor.base_y),
            aim_delta=aim_delta,
            fps_direction=sight.direction if sight is not None else None,
        )
        self._set_action(actor.identifier, spec.cast_action, total_time + 0.8, airborne=sight is None)
        if sight is None and target is not None:
            self._set_action(target.identifier, "guard", total_time)
        bridge.game._set_message(f"{self._actor_name(actor.preset)}：{spec.beats[0]}", 1.8)
        self._emit_cue("chant_beat", beat=0, total=len(spec.beats), color=spec.color, skill=skill)
        if len(spec.beats) > 1:
            self._hud_manual(self.active_chant, 0, "line", spec.beats[0])
        return True

    def _spawn_dash_trail(self, actor, origin, target):
        self._seq_id += 1
        self.dash_trails.append(
            DashTrail(
                trail_id=self._seq_id,
                actor_id=actor.identifier,
                preset=actor.preset,
                origin=origin,
                target=target,
                color=self._actor_color(actor.preset),
                remaining=0.38,
                duration=0.38,
            )
        )

    def _start_combo_exchange(self, bridge, attacker, defender):
        if attacker is None or defender is None or not attacker.alive or not defender.alive:
            return
        if void_controlled(attacker):
            return
        dx = defender.anchor[0] - attacker.anchor[0]
        dz = defender.anchor[1] - attacker.anchor[1]
        dist = math.hypot(dx, dz) or 1.0
        nx, nz = dx / dist, dz / dist
        # Target strike point: 2.35m in front of defender (clean martial-arts striking range!)
        strike_x = defender.anchor[0] - nx * 2.35
        strike_z = defender.anchor[1] - nz * 2.35
        origin = (float(attacker.anchor[0]), float(attacker.base_y), float(attacker.anchor[1]))
        target = (float(strike_x), float(defender.base_y), float(strike_z))
        self.active_combo = ActiveCombo(
            attacker_id=attacker.identifier,
            defender_id=defender.identifier,
            step_index=0,
            step_elapsed=0.0,
            hit_applied=False,
            dash_origin=origin,
            dash_target=target,
        )
        self._set_action(attacker.identifier, "dash_in", COMBO_SCRIPT[0][1], dashing=True)
        self._set_action(defender.identifier, "guard", COMBO_SCRIPT[0][1])
        self._spawn_dash_trail(
            attacker,
            (origin[0], origin[1] + 1.8, origin[2]),
            (target[0], target[1] + 1.8, target[2]),
        )
        self._emit_cue("shunpo", preset=attacker.preset)

    def _step_combo(self, bridge, dt: float):
        combo = self.active_combo
        if combo is None:
            return
        attacker = bridge._actor(combo.attacker_id)
        defender = bridge._actor(combo.defender_id)
        if attacker is None or defender is None or not attacker.alive or not defender.alive:
            self.active_combo = None
            return
        if void_controlled(attacker):
            self._set_action(attacker.identifier, "idle", 0.3)
            self.active_combo = None
            return

        action_name, step_dur, dmg, def_react = COMBO_SCRIPT[combo.step_index]
        combo.step_elapsed += dt
        t = min(1.0, combo.step_elapsed / max(0.05, step_dur))

        # Step 0: High-speed physical rush-in spline (visible 55 m/s zip across the arena!)
        if action_name == "dash_in":
            ease = 1.0 - (1.0 - t) * (1.0 - t)
            ox, oy, oz = combo.dash_origin
            tx, ty, tz = combo.dash_target
            boss_ai.resolve_actor_motion(bridge.game, attacker, ox + (tx - ox) * ease, oz + (tz - oz) * ease, allow_wall_pass=False)
            attacker.base_y = oy + (ty - oy) * ease + math.sin(t * math.pi) * 1.4
        elif action_name == "combo_launch":
            # Launch defender smoothly upward into the air (Mahoraga stays strictly grounded!)
            if t >= 0.35 and getattr(defender, "preset", "") != "mahoraga":
                lift_t = (t - 0.35) / 0.65
                defender.base_y = 3.4 + math.sin(lift_t * math.pi * 0.5) * 9.5
        elif action_name == "air_slam":
            # Attacker slams defender straight into the nearest skyscraper!
            if t < 0.45:
                up_t = t / 0.45
                if getattr(attacker, "preset", "") != "mahoraga":
                    attacker.base_y = 3.4 + up_t * 9.2
                if getattr(defender, "preset", "") != "mahoraga":
                    defender.base_y = 12.9
            else:
                down_t = (t - 0.45) / 0.55
                if getattr(attacker, "preset", "") != "mahoraga":
                    attacker.base_y = 12.6 - down_t * 9.2
                if getattr(defender, "preset", "") != "mahoraga":
                    defender.base_y = 12.9 - down_t * 9.5
                # V21: Aim slam directly toward nearest skyscraper so defender visibly crashes through buildings!
                dx = defender.anchor[0] - attacker.anchor[0]
                dz = defender.anchor[1] - attacker.anchor[1]
                best_b_dir = None
                best_b_d = 95.0
                col = getattr(bridge.game, "collision", None)
                if col is not None:
                    for bx in getattr(col, "colliders", ()):
                        if getattr(bx, "label", "") in ("skyscraper", "midrise", "pillar") and id(bx) not in getattr(col, "breached_colliders", set()):
                            bdx = float(bx.x) - float(defender.anchor[0])
                            bdz = float(bx.z) - float(defender.anchor[1])
                            bd = math.hypot(bdx, bdz)
                            if 6.0 < bd < best_b_d:
                                best_b_d = bd
                                best_b_dir = (bdx / bd, bdz / bd)
                if best_b_dir is not None:
                    nx, nz = best_b_dir
                else:
                    dist = math.hypot(dx, dz) or 1.0
                    nx, nz = dx / dist, dz / dist
                bound = float(getattr(bridge.game.scene_blueprint, "extent", 110.0)) * 0.88
                boss_ai.resolve_actor_motion(
                    bridge.game,
                    defender,
                    max(-bound, min(bound, defender.anchor[0] + nx * 64.0 * dt)),
                    max(-bound, min(bound, defender.anchor[1] + nz * 64.0 * dt)),
                    allow_wall_pass=True,
                )
                # Impart lasting knockback velocity into building + carve building on impact
                defender._kb_vx = nx * 58.0
                defender._kb_vz = nz * 58.0
                defender._kb_timer = max(float(getattr(defender, "_kb_timer", 0.0)), 0.65)
                defender._kb_from = attacker.identifier

        # Trigger hit impact at apex of each martial-arts strike
        if dmg > 0.0 and not combo.hit_applied and t >= 0.48:
            combo.hit_applied = True
            defender.hp = max(1.0, float(defender.hp) - dmg)
            self._set_action(
                defender.identifier,
                def_react,
                step_dur * 0.9,
                airborne=(action_name in ("combo_launch", "air_slam")),
                hit_flash=0.22,
            )
            hit_pos = (
                float(defender.anchor[0]),
                float(defender.base_y) + 2.2,
                float(defender.anchor[1]),
            )
            color = self._actor_color(attacker.preset)
            bridge.game.combat_feel.spawn_slash_arc(
                (float(attacker.anchor[0]), float(attacker.base_y) + 2.2, float(attacker.anchor[1])),
                hit_pos,
                color=color,
                combo_step=combo.step_index,
                duration=0.26,
            )
            if action_name in ("combo_kick", "air_slam"):
                bridge.game.combat_feel.spawn_shock_ring(
                    hit_pos,
                    max_radius=10.5 if action_name == "air_slam" else 6.0,
                    color=color,
                    duration=0.42,
                )
                self._emit_cue("technique_release", vfx=action_name, color=color)
                # V21: Air-slam crashes defender through skyscraper + hurls concrete debris!
                if action_name == "air_slam" and hasattr(bridge.game, "destruct_environment"):
                    try:
                        bridge.game.destruct_environment(
                            "blast", hit_pos, 15.0,
                            strength=2.8,
                        )
                        vre = getattr(bridge.game, "vector_rule_engine", None)
                        if vre is not None and hasattr(vre, "record_rule"):
                            vre.record_rule("R28", f"建筑撞穿击飞 · {attacker.preset[:8]} 将对手轰入摩天楼", outcome="collapse", dom=2.5, elapsed=float(getattr(bridge.game, "elapsed", 0.0)), cooldown=0.8)
                        # Spawn visible concrete debris projectile thrown from the shattered building!
                        bridge.game.combat_feel.spawn_projectile(
                            owner_id=attacker.identifier,
                            faction=getattr(attacker, "faction", "hostile"),
                            skill_name="debris_throw",
                            origin=(float(attacker.anchor[0]), 4.5, float(attacker.anchor[1])),
                            target_pos=(float(defender.anchor[0]), 2.5, float(defender.anchor[1])),
                            power=30.0,
                            dest_mode="crater",
                            dest_radius=7.5,
                            strength=1.7,
                        )
                        if vre is not None and hasattr(vre, "record_rule"):
                            vre.record_rule("R26", f"场景建筑投掷 · {attacker.preset[:8]} 掀飞摩天楼残骸砸击", outcome="collapse", dom=2.0, elapsed=float(getattr(bridge.game, "elapsed", 0.0)), cooldown=0.8)
                    except Exception:
                        pass
            else:
                self._emit_cue("chant_beat", beat=combo.step_index, total=5, color=color)

            # Small pushback on each strike so fighters never clip inside each other
            if action_name in ("combo_jab", "combo_hook", "combo_kick"):
                dx = defender.anchor[0] - attacker.anchor[0]
                dz = defender.anchor[1] - attacker.anchor[1]
                dist = math.hypot(dx, dz) or 1.0
                nx, nz = dx / dist, dz / dist
                step_push = 1.6 if action_name == "combo_kick" else 0.7
                bound = float(getattr(bridge.game.scene_blueprint, "extent", 110.0)) * 0.68
                boss_ai.resolve_actor_motion(
                    bridge.game,
                    defender,
                    max(-bound, min(bound, defender.anchor[0] + nx * step_push)),
                    max(-bound, min(bound, defender.anchor[1] + nz * step_push)),
                    allow_wall_pass=False,
                )
                boss_ai.resolve_actor_motion(
                    bridge.game,
                    attacker,
                    max(-bound, min(bound, attacker.anchor[0] + nx * (step_push * 0.65))),
                    max(-bound, min(bound, attacker.anchor[1] + nz * (step_push * 0.65))),
                    allow_wall_pass=False,
                )

        if combo.step_elapsed >= step_dur:
            combo.step_index += 1
            combo.step_elapsed = 0.0
            combo.hit_applied = False
            if combo.step_index >= len(COMBO_SCRIPT):
                # Cleanly finish combo & snap grounded (Mahoraga strictly 0.0)
                coll = getattr(bridge.game, "collision", None)
                for _fa in (attacker, defender):
                    if getattr(_fa, "preset", "") == "mahoraga":
                        _fa.base_y = 0.0
                    elif coll is not None and hasattr(coll, "support_height"):
                        _fa.base_y = max(0.0, float(coll.support_height(float(_fa.anchor[0]), float(_fa.base_y), float(_fa.anchor[1]))))
                    else:
                        _fa.base_y = 0.0
                self._set_action(attacker.identifier, "idle", 0.4)
                self._set_action(defender.identifier, "idle", 0.4)
                self.active_combo = None
                self._exchange_cooldown = 0.75
            else:
                next_act, next_dur, _, _ = COMBO_SCRIPT[combo.step_index]
                self._set_action(
                    attacker.identifier,
                    next_act,
                    next_dur,
                    dashing=(next_act == "air_slam"),
                    airborne=(next_act == "air_slam"),
                )

    @staticmethod
    def _release_sight(actor, chant):
        # Intent locks angles at the button press, not the actor or a world
        # coordinate. The real eye follows any subsequent legal player motion.
        eye = (actor.anchor[0], float(actor.base_y)+web_fps_aim.dims(actor)[0], actor.anchor[1])
        return web_fps_aim.Sight(eye, chant.fps_direction)

    @staticmethod
    def _aim_from_hand(bridge, actor, sight):
        # Geometric parallax: converge the hand's physical shot on the nearest
        # surface on the eye ray, or a distant point if the crosshair sees sky.
        distance, _, _ = bridge._fps_trace(actor, sight, 100.)
        point = sight.point(max(.01, distance))
        dx,_,dz = sight.direction
        h = max(1.e-6, math.hypot(dx,dz))
        side = .08 * actor.size
        offset = (-dz/h * side, -.10 * actor.size, dx/h * side)
        shift = math.hypot(*offset)
        # If the emitting hand would clip the wall, use the eye-side of it;
        # the ensuing swept physical flight still owns impact and penetration.
        hand_ray = web_fps_aim.Sight(sight.origin,tuple(c/shift for c in offset))
        room, _, _ = bridge._fps_trace(actor, hand_ray, shift)
        origin = hand_ray.point(min(shift,max(0.,room-.02)))
        return origin, point, distance

    def _release_chant(self, bridge, chant: ActiveChant):
        actor = bridge._actor(chant.caster_id)
        spec = chant.spec
        if self._chant_status_blocked(actor, spec.skill):
            self._interrupt_chant(chant, actor)
            return
        target = bridge._actor(chant.target_id) or bridge._opponent(actor)
        locked_slash = spec.skill == "world_cutting_slash"
        is_domain = spec.skill in ("unlimited_void", "malevolent_shrine")
        is_summon = spec.skill == "summon_mahoraga"
        is_flame_projectile = spec.skill == "fuga_flame"
        fps = self._release_sight(actor, chant) if chant.fps_direction is not None else None
        sight_range = None
        domain = None
        if fps is not None and not (is_domain or is_summon):
            chant.origin, chant.target_pos, sight_range = self._aim_from_hand(bridge,actor,fps)
        if locked_slash:
            actor._duel_manual_slash_until = 0.0
            if (chant.aim_delta is None or target is None or not target.alive
                    or target.identifier != chant.target_id or not shinjuku_duel.world_slash_ready(actor, target)):
                self._interrupt_chant(chant, actor)
                return
            if fps is None:
                chant.origin = boss_ai._actor_pos(actor)
                chant.target_pos = tuple(a + d for a, d in zip(chant.origin, chant.aim_delta))
                released = bridge._spawn_skill(actor, spec.skill, aim=chant.target_pos)
            else:
                released = bridge._spawn_skill(actor, spec.skill, aim=chant.target_pos, origin=chant.origin)
        elif is_domain:
            domain = bridge._open_domain(actor, spec.skill)
            released = domain is not None
        elif is_summon:
            released = shinjuku_duel.release_shadow(bridge.game, actor, "mahoraga", target) is not None
        elif fps is not None:
            released = bridge._spawn_skill(actor, spec.skill, aim=chant.target_pos, origin=chant.origin)
        else:
            released = bridge._spawn_skill(actor, spec.skill)
        if not released:
            self._interrupt_chant(chant, actor)
            return  # a rejected cast has no beam, damage, or release cue
        chant.released = True
        self._hud_manual(chant, len(spec.beats) - 1, "release", spec.title_cn)

        if actor is not None:
            if not locked_slash and fps is None:
                chant.origin = (float(actor.anchor[0]), float(actor.base_y) + 2.4, float(actor.anchor[1]))
            self._set_action(actor.identifier, f"{spec.cast_action}_release", 1.35, airborne=fps is None)
        if is_summon:
            self._emit_cue("wheel_clank", color=spec.color)
            bridge.game._set_message(f"{chant.caster_name} · {spec.title_cn}", 2.8)
            return  # an ally entered; the enemy was never hit
        if is_flame_projectile:
            # The projectile already exists. Its actual swept collision, not
            # this release cue, owns victim reactions and scenery destruction.
            self._emit_cue("technique_release", vfx=spec.vfx_kind, color=spec.color)
            bridge.game._set_message(f"{chant.caster_name} · {spec.title_cn}!", 2.8)
            return
        if is_domain and fps is not None:
            chant.origin = chant.target_pos = tuple(getattr(domain, "center", boss_ai._actor_pos(actor)))
        elif target is not None and not locked_slash and fps is None:
            chant.target_pos = (float(target.anchor[0]), float(target.base_y) + 2.4, float(target.anchor[1]))
            # A cast announcement is not a confirmed injury. The physical hit
            # drives recoil or stagger after travel, not from this target lock.

        self._seq_id += 1
        cue_end = chant.target_pos
        if spec.skill in ("hollow_purple", "unlimited_purple") or (fps is not None and not (is_domain or locked_slash)):
            # The travelling mass is rendered from its live projectile. Keep
            # only the short muzzle signature, not a second map-spanning beam.
            delta = tuple(y-x for x,y in zip(chant.origin, chant.target_pos))
            f = min(1., 2. / max(.001, math.dist(chant.origin, chant.target_pos)))
            cue_end = tuple(x+f*d for x,d in zip(chant.origin, delta))
        self.signature_beams.append(
            SignatureBeam(
                beam_id=self._seq_id,
                kind=spec.vfx_kind,
                origin=chant.origin,
                target=cue_end,
                color=spec.color,
                accent=spec.accent,
                radius=4.2 if spec.vfx_kind == "purple_beam" else 3.0,
                remaining=.18 if spec.vfx_kind == "purple_beam" else (2.10 if spec.vfx_kind == "world_slash" else 1.75),
                duration=.18 if spec.vfx_kind == "purple_beam" else (2.10 if spec.vfx_kind == "world_slash" else 1.75),
            )
        )

        if is_domain:
            if hasattr(bridge.game, "destruct_environment"):
                try:
                    bridge.game.destruct_environment(
                        "shred" if spec.skill == "malevolent_shrine" else "blast", chant.origin, spec.destroy_radius,
                        strength=spec.destroy_strength,
                    )
                except Exception:
                    pass
            self._emit_cue("domain_release", skill=spec.skill, color=spec.color)
        else:
            if actor.preset == shinjuku_duel.GOJO_PRESET and spec.skill in ("lapse_blue", "reversal_red"):
                self._spawn_limitless_orb(bridge, actor, target, spec.skill, sight=fps, reach=sight_range)
            # The physical carrier owns impact and scene contacts. Do not
            # carve a target lock, slam a distant victim or damage benched summons.
            self._emit_cue("technique_release", vfx=spec.vfx_kind, color=spec.color)

        if is_domain:
            bridge.game.combat_feel.spawn_shock_ring(
                chant.target_pos,
                max_radius=spec.destroy_radius * 1.3,
                color=spec.color,
                duration=0.60,
            )
        bridge.game._set_message(f"{chant.caster_name} · {spec.title_cn}!", 2.8)

    def _spawn_limitless_orb(self, bridge, actor, target, skill: str, *, sight=None, reach=None):
        """Canon Ch. 234-235 Limitless orbs: persistent Blue, Red homing into Blue -> Unlimited Purple fusion, & traveling Hollow Purple!"""
        ax, az = float(actor.anchor[0]), float(actor.anchor[1])
        tx, tz = (float(target.anchor[0]), float(target.anchor[1])) if target is not None else (ax + 12.0, az)
        dx, dz = tx - ax, tz - az
        dist = max(0.5, math.hypot(dx, dz))
        ux, uz = dx / dist, dz / dist
        self._seq_id += 1

        if skill == "lapse_blue":
            # This path follows a confirmed manual release (or an isolated
            # rehearsal). Consume its native shot ticket so the simulation
            # observer cannot create a second copy on the following step.
            feel = bridge.game.combat_feel
            for receipt in reversed(tuple(feel.blue_releases)):
                if receipt[0].owner_id == actor.identifier and not receipt[0].loadout_cast_id:
                    feel.blue_releases.remove(receipt)
                    break
            ground = float(actor.base_y)
            if self.active_chant and self.active_chant.caster_id == actor.identifier:
                ground = float(self.active_chant.base_y_saved)
            if sight is None:
                blue_field.create(self, bridge, actor, (tx, ground + 3.4, tz), origin=(ax, ground + 3.4, az))
            else:
                placement = sight.point(min(9., max(0., reach-.30)))
                blue_field.create(self, bridge, actor, placement, origin=sight.origin, placement=placement)
            bridge.game._set_message("五条悟 · 术式顺转「苍」滞空展开! (发射「赫」可融合无限制虚式茈)", 3.0)
        elif skill == "reversal_red":
            # Check if a persistent Blue orb is hovering in the sky -> HOME STRAIGHT INTO IT FOR UNLIMITED PURPLE FUSION!
            hovering_blue = next((o for o in self.limitless_orbs if o["kind"] == "blue_persistent"
                                   and o.get("owner") == actor.identifier and o["remaining"] > 0), None)
            if sight is not None:
                # FPS Red only fuses if its actual flight crosses the live Blue.
                # Aiming elsewhere leaves a normal Red. Never draw a second
                # traveling orb or auto-home toward an offscreen anchor.
                if hovering_blue is not None:
                    proj = next((p for p in reversed(bridge.game.combat_feel.projectiles)
                                 if p.owner_id == actor.identifier and p.skill_name == "reversal_red"),None)
                    if proj is not None:
                        self.limitless_orbs.append(dict(id=f"red-link-{self._seq_id}", kind="red_homing",
                            target_orb_id=hovering_blue["id"], _carrier_id=proj.identifier,
                            pos=list(proj.position),vel=list(proj.velocity), remaining=proj.remaining))
                return
            if hovering_blue is not None:
                bx, by, bz = hovering_blue["pos"]
                rdx, rdy, rdz = bx - ax, by - 4.2, bz - az
                rdist = max(0.5, math.sqrt(rdx * rdx + rdy * rdy + rdz * rdz))
                self.limitless_orbs.append({
                    "id": f"red-{self._seq_id}",
                    "kind": "red_homing",
                    "target_orb_id": hovering_blue["id"],
                    "pos": [ax + (rdx / rdist) * 2.0, 4.2, az + (rdz / rdist) * 2.0],
                    "vel": [(rdx / rdist) * 34.0, (rdy / rdist) * 34.0, (rdz / rdist) * 34.0],
                    "radius": 1.1,
                    "remaining": 2.4,
                    "duration": 2.4,
                    "color": "#ff2448",
                    "accent": "#ff9e7d",
                })
                bridge.game._set_message("五条悟 · 术式反转「赫」锁定滞空「苍」— 准备融合!!", 2.4)
            else:
                self.limitless_orbs.append({
                    "id": f"red-{self._seq_id}",
                    "kind": "red_blast",
                    "pos": [ax + ux * 2.0, 3.8, az + uz * 2.0],
                    "vel": [ux * 38.0, 0.0, uz * 38.0],
                    "radius": 1.3,
                    "remaining": 1.8,
                    "duration": 1.8,
                    "color": "#ff2448",
                    "accent": "#ffd166",
                })
    def _apply_limitless_fusion_hits(self, bridge, orb, caster):
        if caster is None:
            return
        x, y, z = orb["pos"]
        radius_sq = orb["radius"] ** 2
        hit_ids = orb.setdefault("_hit_actor_ids", set())
        for actor in bridge.game.roster.actors.values():
            if (not actor.alive or not actor.roster_visible or actor.identifier == caster.identifier
                    or actor.identifier in hit_ids
                    or not boss_ai.are_factions_hostile(caster.faction, actor.faction)):
                continue
            ax, ay, az = boss_ai._actor_pos(actor)
            foot_y = float(actor.base_y)
            # Test the standing body's vertical span, not just its ground
            # point or a high Boss's pivot. Adjacent floors remain distinct.
            top_y = max(foot_y, 2.0 * ay - foot_y)
            dy = y - min(top_y, max(foot_y, y))
            if (x - ax) ** 2 + dy ** 2 + (z - az) ** 2 > radius_sq:
                continue
            hit_ids.add(actor.identifier)
            # Retain the original damage and nonlethal rule, but only once per
            # hostile inside this exact expanding orb. Terrain carving is separate.
            hp = float(actor.hp)
            actor.hp = max(min(1.0, hp), hp - FUSION_DAMAGE)
            self._set_action(actor.identifier, "hit_heavy", 1.1, hit_flash=0.45)

    def _step_limitless_orbs(self, bridge, dt: float):
        if dt <= 0 or not self.limitless_orbs:
            return
        gojo = bridge._duelist(shinjuku_duel.GOJO_PRESET)
        survivors = []
        spawned_fusion = []

        for orb in self.limitless_orbs:
            orb["remaining"] -= dt
            kind = orb["kind"]
            if orb["remaining"] <= 0.0 and kind != "unlimited_purple":
                continue

            pos = orb["pos"]
            vel = orb["vel"]

            if kind == "blue_persistent":
                if blue_field.step(bridge, orb, dt):
                    # Lapse Blue devours everything in its gravity well: actors, enemy projectiles, and surrounding rubble
                    bx, by, bz = float(pos[0]), float(pos[1]), float(pos[2])
                    owner_id = str(orb.get("owner_id", "") or (gojo.identifier if gojo is not None else ""))
                    owner_actor = bridge.game.roster.actors.get(owner_id) or gojo
                    owner_faction = getattr(owner_actor, "faction", "ally")
                    pull_r = max(14.5, float(orb.get("radius", 2.2)) * 5.2)
                    for target in bridge.game.roster.actors.values():
                        if not target.alive or not target.roster_visible or target.identifier == owner_id:
                            continue
                        if not boss_ai.are_factions_hostile(owner_faction, target.faction):
                            continue
                        dx = bx - float(target.anchor[0])
                        dz = bz - float(target.anchor[1])
                        d_xz = math.hypot(dx, dz)
                        if 0.6 < d_xz <= pull_r:
                            pull_step = min(d_xz - 0.5, (14.5 * (1.0 - 0.45 * (d_xz / pull_r))) * dt)
                            boss_ai._move_actor(
                                bridge.game,
                                target,
                                (dx / d_xz) * pull_step,
                                (dz / d_xz) * pull_step,
                                allow_wall_pass=False,
                            )
                        if d_xz <= 4.4 and abs(by - (float(target.base_y) + 1.8)) <= 5.5:
                            tick_dmg = 22.0 * dt
                            target.hp = max(1.0, float(target.hp) - tick_dmg)
                            target._hit_flash = max(float(getattr(target, "_hit_flash", 0.0)), 0.14)
                    # Swallow hostile non-world-slash projectiles drawn into Blue's event horizon
                    swallow_r = max(4.2, float(orb.get("radius", 2.2)) * 2.1)
                    kept_projs = []
                    for proj in bridge.game.combat_feel.projectiles:
                        if (proj.skill_name != "world_cutting_slash"
                                and boss_ai.are_factions_hostile(owner_faction, proj.faction)
                                and math.dist(proj.position, (bx, by, bz)) <= swallow_r):
                            bridge.game.combat_feel.spawn_text((bx, by + 2.2, bz), "苍 · 吞噬!", "#4de2ff", duration=0.75)
                            bridge.game.combat_feel.spawn_shock_ring((bx, by, bz), max_radius=5.5, color="#4de2ff", duration=0.32)
                            continue
                        kept_projs.append(proj)
                    bridge.game.combat_feel.projectiles = kept_projs
                    # Periodic structural uproot so Blue visibly tears apart nearby buildings/debris
                    orb["_devour_cd"] = float(orb.get("_devour_cd", 0.0)) - dt
                    if orb["_devour_cd"] <= 0.0:
                        orb["_devour_cd"] = 0.42
                        if hasattr(bridge.game, "destruct_environment"):
                            try:
                                bridge.game.destruct_environment("uproot", (bx, by, bz), 8.2, strength=1.45)
                            except Exception:
                                pass
                    survivors.append(orb)

            elif kind == "red_homing":
                # Home toward the hovering Blue orb; on contact -> UNLIMITED HOLLOW PURPLE FUSION!
                blue = next((o for o in self.limitless_orbs if o["id"] == orb.get("target_orb_id") and o["remaining"] > 0), None)
                if blue is not None:
                    dx = blue["pos"][0] - pos[0]
                    dy = blue["pos"][1] - pos[1]
                    dz = blue["pos"][2] - pos[2]
                    d = math.sqrt(dx * dx + dy * dy + dz * dz)
                    if "_carrier_id" in orb:
                        shots = bridge.game.combat_feel.projectiles
                        shot = next((p for p in shots if p.identifier == orb["_carrier_id"]), None)
                        if shot is None: continue  # stopped by a wall, ward, or another shot
                        delta = tuple(b-a for a,b in zip(pos,shot.position))
                        ll = sum(v*v for v in delta)
                        fraction = max(0.,min(1.,sum(v*n for v,n in zip(delta,(dx,dy,dz)))/ll)) if ll else 0.
                        closest = tuple(a+v*fraction for a,v in zip(pos,delta))
                        if math.dist(blue["pos"],closest) >= 2.35 or ll < 1.e-9:
                            pos[:] = shot.position
                            survivors.append(orb)
                            continue
                        from skill_scene_interactions import clear_segment
                        if not clear_segment(bridge.game,closest,blue["pos"],reach=2.35): continue
                        shots.remove(shot)
                        d = 0.
                    if d < 3.2:
                        # FUSION! Consume both orbs and detonate Unlimited Hollow Purple!
                        blue["remaining"] = 0.0
                        self._seq_id += 1
                        # Real Python Vector Physics: Unlimited Hollow Purple obliterates skyscrapers & triggers structural collapse!
                        scene_destruction.destroy(
                            bridge.game, "erase", (blue["pos"][0], blue["pos"][1], blue["pos"][2]),
                            radius=24.0, strength=2.6, check_collapse=True,
                        )
                        fusion = {
                            "id": f"unlim-purple-{self._seq_id}",
                            "kind": "unlimited_purple",
                            "pos": [blue["pos"][0], blue["pos"][1], blue["pos"][2]],
                            "vel": [0.0, 0.0, 0.0],
                            "radius": FUSION_START_RADIUS,
                            "remaining": 2.8,
                            "duration": 2.8,
                            "color": "#c864ff",
                            "accent": "#ffffff",
                        }
                        self._apply_limitless_fusion_hits(bridge, fusion, gojo)
                        spawned_fusion.append(fusion)
                        bridge.game._set_message("九纲·偏光·乌与声明·表里之间 — 无限制虚式「茈」引爆!!", 3.8)
                        self._emit_cue("technique_release", vfx="purple_beam", color="#c864ff")
                        continue
                    spd = 36.0
                    pos[0] += (dx / d) * spd * dt
                    pos[1] += (dy / d) * spd * dt
                    pos[2] += (dz / d) * spd * dt
                    survivors.append(orb)
                elif "_carrier_id" not in orb:
                    pos[0] += vel[0] * dt
                    pos[2] += vel[2] * dt
                    survivors.append(orb)

            elif kind == "unlimited_purple":
                prog = 1.0 - (max(0.0, orb["remaining"]) / max(0.01, orb["duration"]))
                if prog < UNLIMITED_PURPLE_IMPLODE_RATIO:
                    implode_t = prog / UNLIMITED_PURPLE_IMPLODE_RATIO
                    orb["radius"] = max(2.2, FUSION_START_RADIUS * (1.0 - UNLIMITED_PURPLE_IMPLODE_RATIO * implode_t))
                    orb["stage"] = "implode"
                    self._pull_into_singularity(bridge, orb, gojo, dt)
                else:
                    exp_t = (prog - UNLIMITED_PURPLE_IMPLODE_RATIO) / (1.0 - UNLIMITED_PURPLE_IMPLODE_RATIO)
                    orb["radius"] = FUSION_START_RADIUS + exp_t * (FUSION_END_RADIUS - FUSION_START_RADIUS)
                    orb["stage"] = "detonate"
                    if not orb.get("_detonated"):
                        orb["_detonated"] = True
                        bridge.game.combat_feel.spawn_shock_ring(
                            (pos[0], pos[1], pos[2]), max_radius=FUSION_END_RADIUS * 1.25, color="#d56bff", duration=0.65
                        )
                    self._apply_limitless_fusion_hits(bridge, orb, gojo)
                if orb["remaining"] > 0.0:
                    survivors.append(orb)

            else:
                pos[0] += vel[0] * dt
                pos[2] += vel[2] * dt
                survivors.append(orb)

        self.limitless_orbs = [o for o in survivors if o["remaining"] > 0.0] + spawned_fusion

    def _pull_into_singularity(self, bridge, orb: dict, caster, dt: float) -> None:
        pos = orb["pos"]
        if hasattr(bridge.game, "destruct_environment") and not orb.get("_uprooted"):
            orb["_uprooted"] = True
            try:
                bridge.game.destruct_environment(
                    "uproot", (pos[0], pos[1], pos[2]),
                    UNLIMITED_PURPLE_UPROOT_RADIUS, strength=UNLIMITED_PURPLE_UPROOT_STRENGTH,
                )
            except Exception:
                pass
        if caster is None:
            return
        for actor in bridge.game.roster.actors.values():
            if not actor.alive or actor.identifier == caster.identifier:
                continue
            if not boss_ai.are_factions_hostile(caster.faction, actor.faction):
                continue
            dx, dz = pos[0] - float(actor.anchor[0]), pos[2] - float(actor.anchor[1])
            dist = math.hypot(dx, dz)
            if 0.5 < dist <= UNLIMITED_PURPLE_PULL_RADIUS:
                pull = min(dist - 0.5, UNLIMITED_PURPLE_PULL_SPEED * dt)
                actor.anchor = (
                    float(actor.anchor[0]) + (dx / dist) * pull,
                    float(actor.anchor[1]) + (dz / dist) * pull,
                )

    def _observe_engine_windup(self, bridge):
        """Mirror an announced AI action; do not cast, move, or award a hit."""
        chosen = None
        actors = bridge.game.roster.actors.values()
        for actor in actors:
            if not actor.alive or not actor.roster_visible or getattr(actor, "_player_controlled", False):
                continue
            skill = str(getattr(actor, "ai_pending_skill", ""))
            spec = CHANT_LIBRARY.get(skill)
            remaining = float(getattr(actor, "ai_telegraph", 0.0))
            if spec is None or remaining <= 0.0:
                continue
            key = (actor.identifier, skill, int(getattr(actor, "ai_cast_count", 0)))
            # Keep the visible wind-up stable when both players wind up at once.
            if chosen is None or key == self._observed_key:
                chosen = (actor, spec, remaining, key)
        if chosen is None:
            self._observed_chant = None
            self._observed_key = None
            return
        actor, spec, remaining, key = chosen
        if key != self._observed_key:
            self._observed_key = key
            self._observed_total = max(0.01, remaining)
            self._emit_cue("chant_beat", beat=0, total=len(spec.beats), color=spec.color, skill=spec.skill)
        progress = min(1.0, max(0.0, 1.0 - remaining / self._observed_total))
        beat = min(len(spec.beats) - 1, int(progress * len(spec.beats)))
        target = bridge._actor(getattr(actor, "ai_target_id", "")) or bridge._opponent(actor)
        origin = [round(v, 3) for v in boss_ai._actor_pos(actor)]
        target_pos = [round(v, 3) for v in boss_ai._actor_pos(target)] if target is not None else origin
        self._observed_chant = {
            "id": f"ai-windup:{key[0]}:{key[2]}:{spec.skill}",
            "skill": spec.skill,
            "cast_action": spec.cast_action,
            "caster_id": actor.identifier,
            "caster_preset": actor.preset,
            "caster_name": self._actor_name(actor.preset),
            "title_cn": spec.title_cn,
            "title_jp": spec.title_jp,
            "beats": list(spec.beats),
            "beat_index": beat,
            "current_beat": spec.beats[beat],
            "progress": round(progress, 3),
            "released": False,
            "color": spec.color,
            "accent": spec.accent,
            "vfx_kind": spec.vfx_kind,
            "origin": origin,
            "target_pos": target_pos,
            "target": target_pos,
        }

    def _observe_hud_windups(self, bridge):
        """Track each distinct engine tell; only a matching dispatch is a release."""
        actors = {a.identifier: a for a in bridge.game.roster.actors.values()}
        announced = {}
        for actor_id, actor in actors.items():
            if (not actor.alive or not actor.roster_visible or getattr(actor, "_player_controlled", False)
                    or (self.active_chant and self.active_chant.caster_id == actor_id)):
                continue
            skill = str(getattr(actor, "ai_pending_skill", ""))
            spec = CHANT_LIBRARY.get(skill)
            remaining = float(getattr(actor, "ai_telegraph", 0.0))
            if spec is not None and remaining > 0.0:
                announced[actor_id] = (spec, int(getattr(actor, "ai_cast_count", 0)), remaining)

        for actor_id, old in list(self._hud_ai.items()):
            spec, count, cast_id, preset, _, _ = old
            new = announced.get(actor_id)
            if new is not None and new[:2] == (spec, count):
                continue
            actor = actors.get(actor_id)
            committed = getattr(actor, "_chant_hud_release", None) == (spec.skill, count + 1)
            self._hud_event(actor_id, preset, cast_id, spec, len(spec.beats) - 1,
                            "release" if committed else "interrupted",
                            spec.title_cn if committed else "咏唱中断")
            del self._hud_ai[actor_id]

        for actor_id, (spec, count, remaining) in announced.items():
            old = self._hud_ai.get(actor_id)
            if old is None:
                self._hud_cast_seq += 1
                old = (spec, count, f"ai:{self._hud_cast_seq}", actors[actor_id].preset, remaining, -1)
            _, _, cast_id, preset, total, last = old
            progress = max(0.0, 1.0 - remaining / total)
            step = min(len(spec.beats) - 2, int(progress * max(1, len(spec.beats) - 1)))
            for next_step in range(last + 1, step + 1):
                self._hud_event(actor_id, preset, cast_id, spec, next_step, "line", spec.beats[next_step])
            self._hud_ai[actor_id] = (spec, count, cast_id, preset, total, max(last, step))

    def _step_gojo_limitless_and_rct(self, bridge, dt: float):
        """Canon Gojo survivability: Full-Output RCT under Shrine, 3v1 Infinity mitigation,
        and auto-releasing manual control lock after 2.5s idle so Gojo never stands idle."""
        gojo = bridge._duelist(shinjuku_duel.GOJO_PRESET)
        if gojo is None or not gojo.alive:
            return
        now = float(getattr(bridge.game, "elapsed", 0.0))
        last_input = float(getattr(gojo, "_last_player_input_at", -99.0))
        if getattr(gojo, "_player_controlled", False) and (now - last_input) > 2.5:
            gojo._player_controlled = False

        # Detect active hostile domain (Malevolent Shrine) & hostile count (3v1 Ten Shadows)
        shrine_active = any(
            inst.spec.domain_id == "malevolent_shrine"
            for inst in bridge.game.domain_manager.active.values()
        )
        hostiles = [
            a for a in bridge.game.roster.actors.values()
            if a.alive and a.roster_visible and a.faction != gojo.faction
        ]
        hp_ratio = float(gojo.hp) / max(1.0, float(gojo.max_hp))

        # V21 Balanced Reverse Cursed Technique (防止五条悟满血碾压，双雄拉锯)
        rct_rate = 0.0
        if shrine_active:
            rct_rate += 16.0
            gojo._domain_rct_active = True
        else:
            gojo._domain_rct_active = False
        if len(hostiles) >= 2:
            rct_rate += 7.0 * (len(hostiles) - 1)
        if hp_ratio < 0.45:
            rct_rate += 12.0
        if hp_ratio < 0.25:
            rct_rate += 18.0
        if rct_rate > 0.0 and gojo.hp < gojo.max_hp:
            gojo.hp = min(float(gojo.max_hp), float(gojo.hp) + rct_rate * dt)

        # Sukuna canonical RCT so both sides trade dramatic back-and-forth damage
        sukuna = next(
            (a for a in bridge.game.roster.actors.values() if a.alive and getattr(a, "preset", "") == "ryomen_sukuna"),
            None,
        )
        if sukuna is not None and sukuna.hp < sukuna.max_hp:
            s_ratio = float(sukuna.hp) / max(1.0, float(sukuna.max_hp))
            s_rct = (14.0 if s_ratio < 0.60 else 0.0) + (20.0 if s_ratio < 0.30 else 0.0)
            if s_rct > 0.0:
                sukuna.hp = min(float(sukuna.max_hp), float(sukuna.hp) + s_rct * dt)

    def step(self, bridge, dt: float):
        self._hud_clock += max(0.0, dt)
        for _ma in bridge.game.roster.actors.values():
            if getattr(_ma, "preset", "") == "mahoraga":
                _ma.base_y = 0.0
                _ma._jump_vy = 0.0
        self._step_gojo_limitless_and_rct(bridge, dt)
        if dt > 0:
            blue_field.observe_casts(bridge)
        self._step_limitless_orbs(bridge, dt)
        self._observe_engine_windup(bridge)
        self._observe_hud_windups(bridge)
        # Advance per-actor action timers
        for st in self.actor_actions.values():
            st.elapsed += dt
            if st.hit_flash > 0.0:
                st.hit_flash = max(0.0, st.hit_flash - dt)
            if st.elapsed >= st.duration and st.action not in ("idle",):
                if self.active_chant is None and self.active_combo is None:
                    st.action = "idle"
                    st.dashing = False
                    st.airborne = False

        for trail in self.dash_trails:
            trail.remaining -= dt
        self.dash_trails = [t for t in self.dash_trails if t.remaining > 0.0]

        for beam in self.signature_beams:
            beam.remaining -= dt
        self.signature_beams = [b for b in self.signature_beams if b.remaining > 0.0]

        # 1. Active chanting sequence takes priority
        if self.active_chant is not None:
            chant = self.active_chant
            spec = chant.spec
            actor = bridge._actor(chant.caster_id)
            target = bridge._actor(chant.target_id)
            if actor is None or not actor.alive:
                if not chant.released:
                    self._interrupt_chant(chant, actor)
                else:
                    self.active_chant = None
                return
            if not chant.released and self._chant_status_blocked(actor, spec.skill):
                self._interrupt_chant(chant, actor)
                return
            if chant.released and void_controlled(actor):
                # The released projectile still exists; drop only the cinematic
                # recovery so it cannot override the caster's physical height.
                self._set_action(actor.identifier, "idle", 0.3)
                self.active_chant = None
                self._exchange_cooldown = 0.85
                return

            chant.elapsed += dt
            if chant.fps_direction is None:
                chant.origin = (float(actor.anchor[0]), float(actor.base_y) + 2.4, float(actor.anchor[1]))
            if chant.fps_direction is not None:
                if not chant.released:
                    sight = self._release_sight(actor,chant)
                    chant.origin = sight.origin
                    chant.target_pos = sight.origin if spec.skill in ("unlimited_void","malevolent_shrine") else sight.point(100.)
            elif chant.aim_delta is not None:
                chant.origin = boss_ai._actor_pos(actor)
                chant.target_pos = tuple(a + d for a, d in zip(chant.origin, chant.aim_delta))
            elif target is not None and target.alive:
                chant.target_pos = (float(target.anchor[0]), float(target.base_y) + 2.4, float(target.anchor[1]))

            if not chant.released:
                total_chant_time = spec.beat_interval * len(spec.beats)
                progress = min(1.0, chant.elapsed / max(0.2, total_chant_time))
                if chant.fps_direction is not None:
                    pass  # voluntary movement and support physics own elevation
                elif getattr(actor, "preset", "") == "mahoraga":
                    actor.base_y = 0.0
                else:
                    target_y = chant.base_y_saved + spec.levitate_height * math.sin(progress * math.pi * 0.5)
                    actor.base_y += (target_y - actor.base_y) * min(1.0, dt * 8.5)

                next_beat = min(len(spec.beats) - 1, int(chant.elapsed / spec.beat_interval))
                if next_beat > chant.beat_index:
                    for line_index in range(chant.beat_index + 1, min(next_beat + 1, len(spec.beats) - 1)):
                        self._hud_manual(chant, line_index, "line", spec.beats[line_index])
                    chant.beat_index = next_beat
                    if next_beat < len(spec.beats) - 1:
                        bridge.game._set_message(f"{chant.caster_name}：{spec.beats[next_beat]}", 1.6)
                    self._emit_cue(
                        "chant_beat",
                        beat=next_beat,
                        total=len(spec.beats),
                        color=spec.color,
                        skill=spec.skill,
                    )

                if chant.elapsed >= total_chant_time:
                    self._release_chant(bridge, chant)
            else:
                chant.release_hold -= dt
                if chant.fps_direction is None:
                    actor.base_y += (chant.base_y_saved - actor.base_y) * min(1.0, dt * 5.0)
                if chant.release_hold <= 0.0:
                    if chant.fps_direction is None:
                        actor.base_y = chant.base_y_saved
                    self._set_action(actor.identifier, "idle", 0.3)
                    self.active_chant = None
                    self._exchange_cooldown = 0.85
            return

        # 2. Active martial-arts 平A combo exchange
        if self.active_combo is not None:
            self._step_combo(bridge, dt)
            return

        # Autonomous action selection belongs to the combat engine. The browser
        # director observes real wind-ups rather than scheduling a second fight.

    def serialize(self) -> dict:
        chant_data = self._observed_chant
        if self.active_chant is not None:
            c = self.active_chant
            s = c.spec
            total_t = s.beat_interval * len(s.beats)
            chant_data = {
                "id": c.chant_id,
                "skill": s.skill,
                "cast_action": s.cast_action,
                "caster_id": c.caster_id,
                "caster_preset": c.caster_preset,
                "caster_name": c.caster_name,
                "title_cn": s.title_cn,
                "title_jp": s.title_jp,
                "beats": list(s.beats),
                "beat_index": c.beat_index,
                "current_beat": s.beats[c.beat_index],
                "progress": round(min(1.0, c.elapsed / max(0.1, total_t)), 3),
                "released": c.released,
                "color": s.color,
                "accent": s.accent,
                "vfx_kind": s.vfx_kind,
                "origin": [round(v, 3) for v in c.origin],
                "target_pos": [round(v, 3) for v in c.target_pos],
                "target": [round(v, 3) for v in c.target_pos],
            }
        return {
            "chant": chant_data,
            "hud_chants": [{**event, "remaining": round(expiry - self._hud_clock, 3)}
                           for expiry, event in self._hud_events if expiry > self._hud_clock],
            "actor_actions": {
                actor_id: {
                    "action": st.action,
                    "progress": round(min(1.0, st.elapsed / max(0.05, st.duration)), 3),
                    "dashing": st.dashing,
                    "airborne": st.airborne,
                    "hit_flash": round(st.hit_flash, 3),
                }
                for actor_id, st in self.actor_actions.items()
            },
            "dash_trails": [
                {
                    "id": t.trail_id,
                    "origin": [round(v, 3) for v in t.origin],
                    "target": [round(v, 3) for v in t.target],
                    "color": t.color,
                    "remaining": round(t.remaining, 3),
                    "duration": round(t.duration, 3),
                }
                for t in self.dash_trails
            ],
            "limitless_orbs": [
                {
                    "id": o["id"],
                    "kind": o["kind"],
                    "pos": [round(float(v), 2) for v in o["pos"]],
                    "radius": round(float(o["radius"]), 2),
                    "remaining": round(float(o["remaining"]), 2),
                    "duration": round(float(o["duration"]), 2),
                    "color": o["color"],
                    "accent": o["accent"],
                    **(blue_field.field_packet(o) if o["kind"] == "blue_persistent" else {}),
                }
                for o in self.limitless_orbs if "_carrier_id" not in o
            ],
            "signature_beams": [
                {
                    "id": b.beam_id,
                    "kind": b.kind,
                    "origin": [round(v, 3) for v in b.origin],
                    "target": [round(v, 3) for v in b.target],
                    "color": b.color,
                    "accent": b.accent,
                    "radius": round(b.radius, 2),
                    "remaining": round(b.remaining, 3),
                    "duration": round(b.duration, 3),
                }
                for b in self.signature_beams
            ],
            "audio_cues": list(self.audio_cues),
        }
