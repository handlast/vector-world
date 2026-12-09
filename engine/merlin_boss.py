"""Grand Archmage Merlin (大魔法师梅林) — standalone boss module inspired by Mashle's Wahlberg vs Innocent Zero."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

import numpy as np

import skill_runtime
import world_boss
import world_runtime


MERLIN_PRESET = "merlin_archmage"
MERLIN_MAX_HP = 1800.0
MERLIN_MAX_POISE = 560.0


def add_merlin(builder, ground_fn, x=world_boss.ARENA_CENTER[0], z=world_boss.ARENA_CENTER[1], identifier="merlin-archmage"):
    """Sculpted Grand Archmage Merlin: tall flowing coat, sharp wizard hat, ornate staff, spinning triple rings & looming hooded Thirds Deity."""
    start, base, parts = len(builder.glyphs), ground_fn(x, z), defaultdict(list)
    # 1) Tall, lean archmage silhouette with dramatic flared coat & layered mantle
    world_boss._add_lofted_tube(builder, parts, (x, base + 0.2, z), (x, base + 7.2, z), 3.4, 1.25, "merlin-robe", "#1a2240", slices=14, rings=24, chars=("#", "▓", ":"))
    world_boss._add_lofted_tube(builder, parts, (x, base + 7.2, z), (x, base + 11.8, z), 1.25, 2.35, "merlin-torso", "#2d3d73", slices=12, rings=22)
    world_boss._add_lofted_tube(builder, parts, (x, base + 11.8, z + 0.1), (x, base + 13.7, z + 0.1), 0.85, 0.72, "merlin-head", "#eef4ff", slices=7, rings=16)
    for sx in (-0.3, 0.3):
        world_boss._add_glyph(builder, parts, (x + sx, base + 12.9, z + 0.85), (0, 0, 1), "@", "#78e8ff", "merlin-head")
    # Sharp wide-brimmed pointed wizard hat
    world_boss._add_lofted_tube(builder, parts, (x, base + 13.6, z + 0.1), (x, base + 14.0, z + 0.1), 2.7, 2.4, "merlin-hat", "#ffd86b", slices=3, rings=24, chars=("=", "-", "#"))
    world_boss._add_lofted_tube(builder, parts, (x, base + 13.9, z + 0.1), (x - 0.5, base + 17.4, z - 0.6), 1.35, 0.12, "merlin-hat", "#4259a8", slices=10, rings=16, chars=("^", "/", "#"))
    for side, tag in ((-1.0, "left"), (1.0, "right")):
        world_boss._add_lofted_tube(builder, parts, (x + side * 2.3, base + 11.4, z + 0.1), (x + side * 3.4, base + 8.4, z + 1.0), 0.75, 0.5, f"merlin-arm-{tag}", "#4a63bd", slices=8, rings=14)

    # 2) Breakable Ornate Staff of All-Magic (crescent finial + crystal core)
    staff_start = len(builder.glyphs)
    world_boss._add_blade_arc(builder, parts, (x + 3.4, base + 0.6, z + 1.0), (x + 3.8, base + 14.2, z + 1.2), 0.25, 0.12, "merlin-staff", "#ffe57f", "#c7a35e", steps=24)
    for i in range(16):
        a = math.tau * i / 16.0
        world_boss._add_glyph(builder, parts, (x + 3.8 + 0.9 * math.cos(a), base + 15.0 + 0.9 * math.sin(a), z + 1.2), (0, 0, 1), "*" if i % 2 == 0 else "O", "#78e8ff", "merlin-staff")
    staff_plate = world_boss.ArmorPlate("merlin-staff", tuple(range(staff_start, len(builder.glyphs))))

    # 3) Triple Concentric Arcane Sigil Rings behind Merlin
    ring_start = len(builder.glyphs)
    for r, y_off, cnt, ch, col in ((4.0, 10.2, 36, "o", "#78e8ff"), (5.8, 10.2, 48, "*", "#b68cff"), (7.6, 10.2, 56, "+", "#ffe066")):
        for i in range(cnt):
            a = math.tau * i / cnt
            world_boss._add_glyph(builder, parts, (x + r * math.cos(a), base + y_off + 0.35 * math.sin(a * 4.0), z - 1.8 + r * math.sin(a) * 0.35), (0, 0, 1), ch, col, "merlin-sigil-ring")
    ring_plate = world_boss.ArmorPlate("merlin-sigil-ring", tuple(range(ring_start, len(builder.glyphs))))

    # 4) Looming Towering Hooded Deity Avatar behind Merlin (Thirds: Sovereign of Space — NOT a ball!)
    world_boss._add_lofted_tube(builder, parts, (x, base + 9.0, z - 4.8), (x, base + 19.5, z - 4.4), 2.4, 5.2, "merlin-thirds-deity", "#62c4eb", slices=16, rings=26, chars=("◇", "▒", "#"))
    world_boss._add_lofted_tube(builder, parts, (x, base + 19.5, z - 4.4), (x, base + 23.6, z - 3.8), 2.4, 0.35, "merlin-thirds-deity", "#9ef0ff", slices=10, rings=20, chars=("^", "/", "#"))
    for side in (-1.0, 1.0):
        world_boss._add_lofted_tube(builder, parts, (x + side * 5.0, base + 18.8, z - 4.4), (x + side * 7.2, base + 11.5, z - 2.2), 1.4, 0.85, "merlin-thirds-deity", "#7ce2ff", slices=12, rings=16)
    for i in range(44):
        a = math.tau * i / 44.0
        world_boss._add_glyph(builder, parts, (x + 6.4 * math.cos(a), base + 21.5 + 6.4 * math.sin(a) * 0.75, z - 5.2), (0, 0, 1), "O" if i % 4 == 0 else "=", "#ffe88a", "merlin-thirds-halo")

    return world_boss._make_boss_actor(
        builder, start, base, x, z, MERLIN_PRESET, identifier,
        MERLIN_MAX_HP, MERLIN_MAX_POISE, 1.3, 10.5, (1.0, 0.0), 4.2,
        parts, armor=(ring_plate, staff_plate), core=parts["merlin-head"],
    )


@dataclass
class MerlinSpellCast:
    kind: str  # spaces_erase | spatial_blink | arcane_barrage | thirds_sovereign
    center: tuple[float, float, float]
    radius: float
    remaining: float
    damage: float
    interrupted: bool = False


class MerlinCombatController:
    """Two-phase Wahlberg-vs-Innocent-Zero style Grand Archmage combat AI."""

    def __init__(self, actor: world_boss.MonsterActor):
        self.actor = actor
        self.attack_cooldown = 1.8
        self.blink_cooldown = 0.0
        self.arcane_charge = 0.0
        self.thirds_awakened = False
        self.active_cast: MerlinSpellCast | None = None
        self.blink_pending = False
        self.ring_angle = 0.0
        self.cast_index = 0
        self.events: list[str] = []

    def reset(self):
        self.attack_cooldown = 1.8
        self.blink_cooldown = 0.0
        self.arcane_charge = 0.0
        self.thirds_awakened = False
        self.active_cast = None
        self.blink_pending = False
        self.ring_angle = 0.0
        self.cast_index = 0
        self.events.clear()

    def resolve_incoming_skill(
        self, skill_id: str, skill_group: str, base_damage: float,
        *, combo_size: int = 1, is_domain: bool = False, hit_parts=(),
        force_pressure: float = 0.0, ignore_armor: bool = False,
    ) -> dict:
        """Pinnacle of Magic defense & counterplay rules:
        - Single basic magic spells are refracted by Merlin's sigil rings (35% dmg + charges his gauge)
        - 3+ skill combos, Domains, Space/Time skills, or shattering his sigil ring/staff breaks his defense
        - Interrupting Thirds channeling triggers a stagger window
        """
        res = {
            "effective_damage": max(0.0, float(base_damage)),
            "absorbed": 0.0,
            "events": [],
            "severed_parts": [],
            "armor_broken": [],
            "stance": self.actor.stance,
            "triggered_blink": False,
        }
        if not self.actor.alive:
            res["effective_damage"] = 0.0
            return res

        # 1) Pinnacle of Magic: single basic magic resisted while sigil ring intact
        if skill_group == "magic_arcane" and self.actor.armor_intact > 0 and combo_size < 3:
            res["effective_damage"] *= 0.35
            self.arcane_charge = min(100.0, self.arcane_charge + 25.0)
            res["events"].append("merlin-arcane-deflect")
        elif (
            combo_size >= 3
            or is_domain
            or ignore_armor
            or force_pressure >= 45.0
            or skill_id in ("world_cutting_slash", "hollow_purple", "time_rewind")
        ):
            # Overwhelming composite magic / Space-Time pierces Merlin's rings
            res["effective_damage"] *= 1.25
            if self.actor.armor_intact > 0:
                next_i = next(i for i, p in enumerate(self.actor.armor) if not p.destroyed)
                plate = self.actor.armor[next_i]
                self.actor.destroy_armor({next_i})
                res["armor_broken"].append(plate.identifier)
                res["events"].append("merlin-ring-shattered")
            if self.active_cast is not None and self.active_cast.kind == "thirds_sovereign":
                self.active_cast.interrupted = True
                self.active_cast = None
                self.actor.stagger_remaining = max(self.actor.stagger_remaining, 3.8)
                self.actor.stance = "thirds-interrupted"
                res["events"].append("merlin-thirds-interrupted")

        # 2) Severing staff / arms weakens magic output
        if skill_group == "slash_spatial" and hit_parts:
            for part in hit_parts:
                if part in ("merlin-staff", "merlin-arm-right", "merlin-arm-left") and part not in self.actor.severed_parts:
                    self.actor.part_damage[part] = self.actor.part_damage.get(part, 0.0) + res["effective_damage"]
                    if self.actor.part_damage[part] >= 75.0:
                        self.actor.severed_parts.add(part)
                        res["severed_parts"].append(part)
                        res["events"].append(f"merlin-severed:{part}")
                        if part == "merlin-staff":
                            for i, pl in enumerate(self.actor.armor):
                                if pl.identifier == "merlin-staff" and not pl.destroyed:
                                    self.actor.destroy_armor({i})
                                    res["armor_broken"].append(pl.identifier)

        # 3) Spatial Blink counter-evasion when heavily hit
        if res["effective_damage"] >= 90.0 and self.blink_cooldown <= 0.0 and self.actor.stagger_remaining <= 0.0:
            self.blink_cooldown = 4.5
            self.blink_pending = True
            res["triggered_blink"] = True
            res["events"].append("merlin-spatial-blink")

        res["stance"] = self.actor.stance
        return res

    def update(self, game, dt: float):
        if not self.actor.alive:
            return
        self.ring_angle = (self.ring_angle + dt * (2.4 if self.thirds_awakened else 1.1)) % math.tau
        self.blink_cooldown = max(0.0, self.blink_cooldown - dt)
        if self.actor.freeze_remaining > 0.0 or self.actor.time_lock_remaining > 0.0 or self.actor.stagger_remaining > 0.0:
            return
        if self.blink_pending:
            self.blink_pending = False
            self._perform_blink(game)
            return

        # Rotate triple arcane sigil rings visually in rasterizer (tiny vectorized slice, <0.02ms)
        if game.rasterizer is not None and "merlin-sigil-ring" in self.actor.part_glyphs:
            r_idx = np.asarray(self.actor.part_glyphs["merlin-sigil-ring"], dtype=np.intp)
            r_pos = game.rasterizer.positions[r_idx]
            cx, cz = self.actor.anchor[0], self.actor.anchor[1] - 1.6
            ca, sa = math.cos(self.ring_angle), math.sin(self.ring_angle)
            rx, rz = r_pos[:, 0] - cx, r_pos[:, 2] - cz
            game.rasterizer.offsets[r_idx, 0] = (rx * ca - rz * sa) - rx
            game.rasterizer.offsets[r_idx, 2] = (rx * sa + rz * ca) - rz

        # Phase 2 Awakening at <55% HP: Thirds — Sovereign of Space!
        if not self.thirds_awakened and self.actor.hp <= self.actor.max_hp * 0.55:
            self.thirds_awakened = True
            self.actor.phase = 2
            self.actor.stance = "thirds-sovereign"
            self.active_cast = MerlinSpellCast(
                "thirds_sovereign", self.actor.center(), radius=18.0, remaining=2.2, damage=42.0
            )
            self.events.append("thirds-awakened")
            game._set_message("MERLIN AWAKENS THIRDS: SOVEREIGN OF SPACE!")
            return

        # Resolve active channeled spell
        if self.active_cast is not None:
            self.active_cast.remaining -= dt
            if self.active_cast.remaining <= 0.0:
                cast = self.active_cast
                self.active_cast = None
                self._detonate_cast(game, cast)
            return

        # Cycle spells: Spaces Erase -> Arcane Barrage -> Spatial Blink
        self.attack_cooldown -= dt
        if self.attack_cooldown <= 0.0:
            self.attack_cooldown = 2.4 if self.thirds_awakened else 3.2
            player_pos = (game.player_x, game.player_y + 1.0, game.player_z)
            seq = ("spaces_erase", "arcane_barrage", "spatial_blink")
            kind = seq[self.cast_index % len(seq)]
            self.cast_index += 1
            if kind == "spatial_blink":
                self._perform_blink(game)
            else:
                self.active_cast = MerlinSpellCast(
                    kind, player_pos,
                    radius=8.5 if kind == "spaces_erase" else 11.0,
                    remaining=0.85,
                    damage=28.0 if kind == "spaces_erase" else 22.0,
                )
                game._set_message(f"Merlin casts {kind.replace('_', ' ').upper()}!")

    def _perform_blink(self, game):
        # Teleport across the arena relative to player and leave a blast at old anchor
        old_center = self.actor.center()
        skill_runtime.destruct_environment(game, "blast", old_center, 6.0, strength=0.9)
        angle = self.ring_angle + math.pi
        new_x = world_boss.ARENA_CENTER[0] + math.cos(angle) * 14.0
        new_z = world_boss.ARENA_CENTER[1] + math.sin(angle) * 14.0
        dx, dz = new_x - self.actor.anchor[0], new_z - self.actor.anchor[1]
        self.actor.anchor = (new_x, new_z)
        if game.rasterizer is not None and self.actor.glyph_indexes:
            idx = np.asarray(self.actor.glyph_indexes, dtype=np.intp)
            game.rasterizer.positions[idx, 0] += dx
            game.rasterizer.positions[idx, 2] += dz
        self.events.append("blink-executed")

    def _detonate_cast(self, game, cast: MerlinSpellCast):
        # Real environment destruction on Spaces Erase / Thirds!
        if cast.kind in ("spaces_erase", "thirds_sovereign"):
            skill_runtime.destruct_environment(game, "erase", cast.center, min(cast.radius, 9.0), strength=1.2)
        else:
            skill_runtime.destruct_environment(game, "blast", cast.center, min(cast.radius, 8.0), strength=1.0)
        dist = math.hypot(game.player_x - cast.center[0], game.player_z - cast.center[2])
        if dist <= cast.radius and game.invulnerable_remaining <= 0.0 and game.player_infinity_remaining <= 0.0:
            game.player_hp = max(0.0, game.player_hp - cast.damage)
            game.invulnerable_remaining = 0.72
            self.events.append(f"hit-player:{cast.kind}")


def register_merlin():
    """Register Merlin into world_boss and world_runtime in one call."""
    world_boss.BOSS_PRESET_CATALOG[MERLIN_PRESET] = {
        "name": "大魔法师·梅林（魔导巅峰 / 三线神之召唤）",
        "max_hp": MERLIN_MAX_HP,
        "max_poise": MERLIN_MAX_POISE,
    }
    world_runtime.register_boss_preset(MERLIN_PRESET, MERLIN_MAX_HP)
    if not hasattr(world_boss, "add_merlin_archmage"):
        world_boss.add_merlin_archmage = add_merlin
