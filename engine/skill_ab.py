"""One deterministic, actor-owned A/B cast on the real Vector World simulation."""

from dataclasses import dataclass
from pathlib import Path

import boss_ai
import scene_destruction
import shinjuku_duel
import skill_composition
import skill_effects
import skill_runtime
from world_game import ActorSlashHit, FlyCamera


SCENE_ID = "skill_ab_range"
SCENE_PATH = Path(__file__).resolve().parent / "data" / "demo" / f"{SCENE_ID}.json"
VARIANTS = {
    "basic": ("spatial_slash",),
    "spread": ("spatial_slash", "multicast_split"),
}
WINDUP = 1.2
HALF_WIDTH = 0.92
CASTER_START = (0.0, 8.0)
TARGET_START = (6.32, -14.0)
VIEW = {"eye": (10.5, 23.0, 21.0), "target": (0.0, 0.3, -4.2), "ground_y": 0.018}


@dataclass(frozen=True)
class Lane:
    identifier: str
    curve: skill_effects.SpatialCurve


class SkillAB:
    def __init__(self, bridge, variant: str, return_scene_id: str):
        self.variant = variant
        self.components = VARIANTS[variant]
        self.composite = skill_composition.compose_skills(self.components)
        self.return_scene_id = return_scene_id
        self.phase = "ready"
        self.cast_id = None
        self.elapsed = 0.0
        self.result = None
        self.caster = bridge._duelist(shinjuku_duel.GOJO_PRESET)
        self.target = bridge._duelist(shinjuku_duel.SUKUNA_PRESET)
        game = bridge.game
        for actor in (self.caster, self.target):
            actor.move_span = 0.0
            actor.base_y = game.collision.ground_height(*actor.anchor)
        self.caster._player_controlled = True

        # Deliberately point down the range rather than auto-aim at the target.
        # The same immutable curves are previewed, locked, then used to resolve.
        x, z = self.caster.anchor
        aim = FlyCamera(position=(x, self.caster.base_y + 4.2, z), yaw=0.0, pitch=0.0)
        curves = skill_runtime.plan_composite_slash_lanes(
            self.composite, game._make_slash_curve, 125.0, [(0.0, 0.0)], aim,
        )
        names = ("left", "center", "right") if len(curves) == 3 else ("center",)
        self.lanes = tuple(Lane(identifier, curve) for identifier, curve in zip(names, curves))

    def begin(self, cast_id: str) -> bool:
        if self.phase != "ready":
            return False
        self.cast_id = cast_id
        self.phase = "windup"
        return True

    def step(self, bridge, dt: float):
        game = bridge.game
        # Keep the same world/actors/physics, but don't run autonomous combat
        # or the duel story director while taking a controlled comparison.
        game.elapsed += dt
        game.roster.update(dt, game.elapsed)
        for actor in (self.caster, self.target):
            for timer in ("_strike_timer", "_recoil_timer"):
                setattr(actor, timer, max(0.0, float(getattr(actor, timer, 0.0)) - dt))
        if self.phase == "windup":
            self.elapsed = min(WINDUP, self.elapsed + dt)
            if self.elapsed >= WINDUP - 1e-9:
                self._resolve(bridge)
        game.roster.apply_cut_offsets()
        scene_destruction.update(game, dt)

    def _resolve(self, bridge):
        game = bridge.game
        structures = game.collision.vector_buildings
        outcomes = {}
        targets = {}
        self.caster._strike_timer = 0.27

        for lane in self.lanes:
            hits = tuple(
                hit for hit in game.roster.hit_curve(lane.curve, half_width=HALF_WIDTH)
                if hit.actor is not self.caster
                and boss_ai.are_factions_hostile(self.caster.faction, hit.actor.faction)
            )
            for hit in hits:
                targets.setdefault(hit.actor.identifier, []).append((lane.curve, hit))
            cut_ids = scene_destruction.shred_curve(
                game, lane.curve, HALF_WIDTH, strength=self.composite.power_multiplier,
            )
            props = sorted({
                bridge._buildings[int(structures.owner[index])]["id"]
                for index in cut_ids if structures.owner[index] >= 0
            })
            outcomes[lane.identifier] = {
                "target_hit": any(hit.actor is self.target for hit in hits),
                "damaged_props": props,
                "cut_vectors": len(cut_ids),
            }

        before_hp = float(self.target.hp)
        bp = skill_composition.SKILL_BLUEPRINTS["spatial_slash"]
        for actor_hits in targets.values():
            curve, primary = actor_hits[0]
            # A cast deals one damage packet to an actor even at crossing
            # lanes. Combine exact contact parts/armor before resolving it.
            hit = ActorSlashHit(
                primary.actor,
                tuple(sorted({p for _, item in actor_hits for p in item.parts})),
                tuple(sorted({i for _, item in actor_hits for i in item.armor_indexes})),
                tuple(sorted({i for _, item in actor_hits for i in item.glyph_indexes})),
            )
            game._apply_slash_hits(
                curve, (hit,), caster=self.caster,
                power_multiplier=self.composite.power_multiplier, skill_key=bp.skill_id,
                freeze_seconds=bp.freeze_seconds, ignore_armor=bp.ignore_armor, split_gap=bp.split_gap,
            )

        damage = max(0.0, before_hp - float(self.target.hp))
        if damage > 0.0:
            self.target._recoil_timer = 0.27
        self.result = {
            "target": "hit" if any(lane["target_hit"] for lane in outcomes.values()) else "miss",
            "hit_lanes": [key for key, lane in outcomes.items() if lane["target_hit"]],
            "damaged_props": [
                prop["id"] for prop in self._props(bridge) if prop["state"] == "damaged"
            ],
            "damage": round(damage, 2),
            "lane_outcomes": outcomes,
        }
        self.phase = "resolved"

    @staticmethod
    def _props(bridge):
        return [
            {
                "id": metadata["id"],
                "pos": metadata["pos"],
                "state": "intact" if bridge._building_integrity(indices) >= 1.0 else "damaged",
            }
            for metadata, (_, indices) in zip(bridge._buildings, bridge._building_geometry)
        ]

    def serialize(self, bridge):
        return {
            "variant": self.variant,
            "components": self.components,
            "phase": self.phase,
            "cast_id": self.cast_id,
            "progress": (1.0 if self.phase == "resolved" else min(1.0, self.elapsed / WINDUP)),
            "caster_id": self.caster.identifier,
            "target_id": self.target.identifier,
            "lanes": [
                {"id": lane.identifier, "points": lane.curve.points, "radius": HALF_WIDTH}
                for lane in self.lanes
            ],
            "props": self._props(bridge),
            "view": VIEW,
            "result": self.result,
        }
