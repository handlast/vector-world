"""FastAPI/WebSocket bridge for the anime Three.js arena.

The browser owns presentation only. World simulation, combat adjudication,
destruction, skill composition and boss AI remain in the existing Python core.
"""

from __future__ import annotations

import asyncio
import argparse
import math
import os
import struct
import tempfile
import threading
import time
import webbrowser
from collections import deque
from pathlib import Path

import numpy as np
import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import anime_director
import blue_field
import boss_ai
import combat_feel
import domain_engine
import prompt_rule_compiler
import scene_destruction
import shinjuku_duel
import skill_ab
import slash_charge
import tactical_combat
import vector_loadout
import vector_rules_100
import llm_vector_compiler
import web_movement
import vertical_traversal
import melee_combos
import world_game
import world_runtime
from vector_scale import ENV_MAX_SCALE


ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"
ALLOWED_SCENES = frozenset({"shibuya_crossing", "shinjuku_ruins", "skill_test_range"})
DOMAIN_SKILLS = frozenset({"unlimited_void", "malevolent_shrine"})
PLAYER_CAST_SKILLS = {
    "1": "lapse_blue",
    "2": "reversal_red",
    "3": "unlimited_purple",
    "4": "black_flash",
    "5": "unlimited_void",
}
RULE_LLM_PROVIDER = None
VEC1_MAGIC = 0x31434556
ACTOR_MAX_SCALE = 1.25


def set_rule_llm_provider(provider):
    """Register an optional model-backed rule compiler without coupling transport."""
    global RULE_LLM_PROVIDER
    RULE_LLM_PROVIDER = provider


def _finite(value, default=0.0):
    try:
        result = float(value)
    except (TypeError, ValueError):
        return float(default)
    return result if math.isfinite(result) else float(default)


def _distance(a, b) -> float:
    return math.hypot(float(a[0]) - float(b[0]), float(a[1]) - float(b[1]))


class ArenaBridge:
    """Own one authoritative duel simulation and serialize its render state."""

    def __init__(self, scene_id: str = "shibuya_crossing"):
        if scene_id not in ALLOWED_SCENES:
            raise ValueError(f"unsupported scene: {scene_id}")
        self.scene_id = scene_id
        self._runtime = None
        self.game = None
        self.tick = 0
        self.server_fps = 60.0
        self.invincible_until: dict[str, float] = {}
        self.previous_positions: dict[str, tuple[float, float]] = {}
        self.event_feed: deque[dict] = deque(maxlen=12)
        self._last_message = ""
        self.director = anime_director.AnimeBattleDirector()
        self.vector_compiler = llm_vector_compiler.LiveVectorRuleCompiler()
        self._buildings = []
        self._building_geometry = []
        self._vector_env_count = 0
        self._vector_base_scale = np.zeros(0, dtype=np.uint8)
        self._last_sent_env_pos = np.zeros((0, 3), dtype=np.float32)
        self._last_sent_env_active = np.zeros(0, dtype=bool)
        self._vector_needs_full_env = True
        self._vector_env_destroyed = 0
        self._vector_actor_points = 0
        self.skill_ab = None
        self._skill_ab_sequence = 0
        self._slash_holds = {}
        self._slash_ready_at = {}
        self._start_game(scene_id)

    def _start_game(self, scene_id: str, *, scene_path=None):
        domain_sequence = self.game.domain_manager.event_sequence if self.game is not None else 0
        self.close()
        self._slash_holds.clear()
        self._slash_ready_at.clear()
        self.skill_ab = None
        self.scene_id = scene_id
        runtime_root = ROOT / "tmp"
        runtime_root.mkdir(exist_ok=True)
        self._runtime = tempfile.TemporaryDirectory(
            prefix="anime-threejs-",
            dir=str(runtime_root),
        )
        self.game = world_game.WorldGame(
            120,
            40,
            backend="raster",
            runtime_dir=Path(self._runtime.name),
            scene_id=scene_id,
            scene_path=scene_path,
            duel_preset="shinjuku" if scene_path is None else None,
            solid_web_roofs=True,
        )
        if scene_id == skill_ab.SCENE_ID:
            self.game.spawn_duel_preset("shinjuku")
            for preset, start in (
                (shinjuku_duel.GOJO_PRESET, skill_ab.CASTER_START),
                (shinjuku_duel.SUKUNA_PRESET, skill_ab.TARGET_START),
            ):
                actor = self._duelist(preset)
                if actor is not None:
                    boss_ai._move_actor(
                        self.game, actor,
                        start[0] - actor.anchor[0], start[1] - actor.anchor[1],
                        allow_wall_pass=True,
                    )
                    actor.base_y = self.game.collision.ground_height(*actor.anchor)
        self.game.domain_manager.event_sequence = domain_sequence
        self.game.battle_phase = 1
        self.game.battle_phase_label = "PHASE 1: OPENING CLASH"
        self.game.time_scale = 1.0
        self.game._set_message("ANIME ARENA ONLINE", 3.0)
        self.tick = 0
        self.invincible_until.clear()
        self.previous_positions.clear()
        self.event_feed.clear()
        self._last_message = ""
        self._prepare_buildings()
        self.game.vector_rule_engine = vector_rules_100.VectorRuleEngine100()
        self._prepare_vector_stream()
        if self.game.rasterizer is not None:
            self.game.collision.vector_buildings = web_movement.VectorBuildings(
                self.game, self._building_geometry, self._vector_half_sizes,
            )
        self.director.reset()
        self.vector_compiler.reset()
        if scene_id == "skill_test_range":
            self._configure_test_range_actors()


    def _configure_test_range_actors(self):
        """Free-roam a standard-body range; no actor can become a combat target."""
        start_x, start_z = self.game.scene_blueprint.start
        self.game.battle_phase = 0
        self.game.battle_phase_label = "STANDARD BODY RANGE · AUTO-LOCK"
        self.game._set_message("标准体靶场 · 软/中/硬各 100m³ · 自动锁定 · 场内无对战", 5.0)
        gojo = self._duelist(shinjuku_duel.GOJO_PRESET)
        sukuna = self._duelist(shinjuku_duel.SUKUNA_PRESET)
        if gojo is not None:
            boss_ai._move_actor(self.game, gojo, start_x - gojo.anchor[0], start_z - gojo.anchor[1], allow_wall_pass=True)
            gojo.base_y = self.game.collision.ground_height(*gojo.anchor)
            gojo._player_controlled = True
            gojo._test_dummy = False
            gojo.faction = "training"
            gojo._last_player_input_at = float(self.game.elapsed)
        if sukuna is not None:
            boss_ai._move_actor(self.game, sukuna, start_x + 8.0 - sukuna.anchor[0], start_z - sukuna.anchor[1], allow_wall_pass=True)
            sukuna.base_y = self.game.collision.ground_height(*sukuna.anchor)
            sukuna._player_controlled = True
            sukuna._test_dummy = True
            sukuna.faction = "training"
            sukuna.ai_telegraph = 0.0
            sukuna.ai_pending_skill = ""

    def close(self):
        if self.game is not None:
            try:
                self.game.close()
            finally:
                self.game = None
        if self._runtime is not None:
            self._runtime.cleanup()
            self._runtime = None

    def reset(self, scene_id: str | None = None):
        if self.skill_ab is not None and scene_id in (None, skill_ab.SCENE_ID):
            return self._setup_skill_ab(self.skill_ab.variant)
        self._start_game(scene_id or self.scene_id)
        return {"ok": True, "scene_id": self.scene_id}

    def _setup_skill_ab(self, variant):
        command = "skill_ab_setup"
        if not isinstance(variant, str) or variant not in skill_ab.VARIANTS:
            return {"ok": False, "command": command, "reason": "invalid_variant"}
        previous = self.skill_ab.return_scene_id if self.skill_ab is not None else self.scene_id
        self._start_game(skill_ab.SCENE_ID, scene_path=skill_ab.SCENE_PATH)
        self.skill_ab = skill_ab.SkillAB(self, variant, previous)
        self.game.battle_phase_label = "SKILL RANGE"
        self.game._set_message("VECTOR WORLD · SKILL RANGE", 3.0)
        return {"ok": True, "command": command, "scene_id": self.scene_id, "variant": variant}

    def _prepare_buildings(self):
        self._buildings = []
        self._building_geometry = []
        if self.game.rasterizer is None:
            return
        for geometry in self.game.world.prop_geometry:
            index, box = geometry.prop_index, geometry.collider
            prop = self.game.scene_blueprint.props[index]
            if box.label not in ("skyscraper", "midrise", "pillar", "vector_block_soft", "vector_block_medium", "vector_block_hard"):
                continue
            self._building_geometry.append((box, np.arange(geometry.start, geometry.stop, dtype=np.intp)))
            self._buildings.append(
                {
                    "id": f"building-{index}",
                    "kind": box.label,
                    "pos": [round(box.x, 3), 0.0, round(box.z, 3)],
                    "size": [round(box.half_width * 2.0, 3), round(box.height, 3), round(box.half_depth * 2.0, 3)],
                    "base_color": str(prop.get("wall_color", "#29354b")),
                    "glass_color": str(prop.get("glass_color", "#315f89")),
                    "seed": int(prop.get("seed", index * 977 + 31)),
                    "hardness": str(prop.get("hardness", "")),
                    "label": str(prop.get("label", "")),
                    "target_role": str(prop.get("target_role", "")),
                }
            )
            if box.label.startswith("vector_block_"):
                hardness = str(prop.get("hardness", "medium")).lower()
                material = {"soft": "glass", "hard": "steel"}.get(hardness, "concrete")
                block_size = float(prop.get(
                    "block_size", scene_destruction.MATERIAL_PROFILES[material]["block_size"],
                ))
                self._buildings[-1].update({
                    "unit_block_size": [round(block_size, 3)] * 3,
                    "unit_block_volume_m3": round(block_size ** 3, 3),
                    "block_counts": [
                        max(1, round(box.half_width * 2.0 / block_size)),
                        max(1, round(box.height / block_size)),
                        max(1, round(box.half_depth * 2.0 / block_size)),
                    ],
                })

    def _prepare_vector_stream(self):
        rasterizer = self.game.rasterizer
        if rasterizer is None:
            self._vector_env_count = 0
            self._vector_solid = np.zeros(0, dtype=bool)
            self._vector_half_sizes = np.zeros(0, dtype=np.float32)
            self._vector_base_scale = np.zeros(0, dtype=np.uint8)
            self._last_sent_env_pos = np.zeros((0, 3), dtype=np.float32)
            self._last_sent_env_active = np.zeros(0, dtype=bool)
            self._vector_needs_full_env = True
            self._vector_env_destroyed = 0
            self._vector_actor_points = 0
            return
        env_n = min(len(self.game.world.entity.glyphs), len(rasterizer.positions))
        self._vector_env_count = env_n
        base_pos = rasterizer.positions[:env_n]
        y = base_pos[:, 1]
        is_shinjuku = self.scene_id == "shinjuku_ruins"
        scales = np.full(env_n, 2.15 if is_shinjuku else 2.05, dtype=np.float32)
        scales[y <= 0.5] = 2.45
        # Solid cel-shaded architectural vector cubes for monumental skyscrapers (y > 1.8m)
        scales[y > 1.8] = 3.68
        if self.scene_id == skill_ab.SCENE_ID:
            for _, indexes in self._building_geometry:
                scales[np.asarray(indexes, dtype=np.intp)] = 1.41
        # Standard-body cells must fill their authored lattice pitch. A shared
        # 3.68m render size made concrete/steel targets look sparse even though
        # the ablation reports larger rigid-cell sizes for those materials.
        for box, indexes in self._building_geometry:
            if not str(getattr(box, "label", "")).startswith("vector_block_"):
                continue
            valid = np.asarray(indexes, dtype=np.intp)
            valid = valid[valid < env_n]
            if not len(valid):
                continue
            points = base_pos[valid]
            pitch = max(
                (float(np.diff(axis).max()) for axis in (np.unique(points[:, dim]) for dim in range(3)) if len(axis) > 1),
                default=3.68,
            )
            scales[valid] = pitch
        self._vector_base_scale = np.clip(
            np.round((scales / ENV_MAX_SCALE) * 255.0), 1, 255
        ).astype(np.uint8)
        # Match the quantized widths sent to VEC1. The ground remains
        # walkable support rather than an extruded wall, and actor glyphs
        # are not static obstacles.
        self._vector_half_sizes = self._vector_base_scale.astype(np.float32) * (ENV_MAX_SCALE / 510.0)
        self._vector_solid = np.fromiter(
            (glyph.part not in scene_destruction.PROTECTED_PARTS
             for glyph in self.game.world.entity.glyphs[:env_n]),
            dtype=np.bool_, count=env_n,
        )
        for actor in self.game.roster.base_actors.values():
            i = np.asarray(actor.glyph_indexes, dtype=np.intp)
            self._vector_solid[i[i < env_n]] = False
        self._last_sent_env_pos = (
            rasterizer.positions[:env_n] + rasterizer.offsets[:env_n]
        ).astype(np.float32, copy=True)
        self._last_sent_env_active = rasterizer.active[:env_n].copy()
        self._vector_needs_full_env = True
        self._vector_env_destroyed = 0
        self._vector_actor_points = 0

    def vector_frame(self, force_full: bool = False, include_actors: bool = True) -> bytes:
        rasterizer = self.game.rasterizer if self.game is not None else None
        if rasterizer is None or self._vector_env_count <= 0:
            return struct.pack("<6I", VEC1_MAGIC, 0, 0, 0, 0, 0)

        env_n = self._vector_env_count
        env_pos = (rasterizer.positions[:env_n] + rasterizer.offsets[:env_n]).astype(
            np.float32, copy=False
        )
        env_active = rasterizer.active[:env_n]
        env_colors = rasterizer.colors[:env_n]

        full_env = bool(force_full or self._vector_needs_full_env)
        if full_env:
            self._vector_needs_full_env = False
            self._last_sent_env_pos = env_pos.copy()
            self._last_sent_env_active = env_active.copy()
            env_delta_count = env_n
            env_scale_byte = np.where(env_active, self._vector_base_scale, 0).astype(np.uint32)
            env_rgba = (env_colors.astype(np.uint32) & 0x00FFFFFF) | (env_scale_byte << 24)
            offset_sq = np.einsum("ij,ij->i", rasterizer.offsets[:env_n], rasterizer.offsets[:env_n])
            self._vector_env_destroyed = int((~env_active | (offset_sq > 0.04)).sum())
            env_payload = env_pos.astype("<f4", copy=False).tobytes() + env_rgba.astype(
                "<u4", copy=False
            ).tobytes()
        else:
            diff_pos = np.abs(env_pos - self._last_sent_env_pos).max(axis=1) > 0.02
            diff_active = env_active != self._last_sent_env_active
            changed_idx = np.flatnonzero(diff_pos | diff_active).astype(np.uint32)
            env_delta_count = int(len(changed_idx))
            if env_delta_count > 0:
                self._last_sent_env_pos[changed_idx] = env_pos[changed_idx]
                self._last_sent_env_active[changed_idx] = env_active[changed_idx]
                c_active = env_active[changed_idx]
                c_scale = np.where(c_active, self._vector_base_scale[changed_idx], 0).astype(np.uint32)
                c_rgba = (env_colors[changed_idx].astype(np.uint32) & 0x00FFFFFF) | (c_scale << 24)
                offset_sq = np.einsum("ij,ij->i", rasterizer.offsets[:env_n], rasterizer.offsets[:env_n])
                self._vector_env_destroyed = int((~env_active | (offset_sq > 0.04)).sum())
                env_payload = (
                    changed_idx.astype("<u4", copy=False).tobytes()
                    + env_pos[changed_idx].astype("<f4", copy=False).tobytes()
                    + c_rgba.astype("<u4", copy=False).tobytes()
                )
            else:
                env_payload = b""

        env_destroyed = self._vector_env_destroyed

        # Fast-path: when hybrid 3D rigs render actors and no env vector moved, skip sending empty frames!
        if not include_actors and not full_env and env_delta_count == 0:
            return b""

        # Gather active visible actor vector points only when requested
        actor_count = 0
        actor_payload = b""
        if include_actors:
            actor_idx_chunks = []
            actor_scale_chunks = []
            total_pts = len(rasterizer.positions)
            for actor in self.game.roster.actors.values():
                if not actor.roster_visible or not actor.alive:
                    continue
                raw_idx = getattr(actor, "glyph_indexes", None)
                if raw_idx is None or len(raw_idx) == 0:
                    continue
                idx = np.asarray(raw_idx, dtype=np.int64)
                idx = idx[(idx >= 0) & (idx < total_pts)]
                if len(idx) == 0:
                    continue
                idx = idx[rasterizer.active[idx]]
                if len(idx) == 0:
                    continue
                actor_idx_chunks.append(idx)
                actor_size = max(0.5, min(2.6, float(getattr(actor, "size", 1.0))))
                voxel_size = 0.27 * actor_size
                scale_u8 = int(max(1, min(255, round((voxel_size / ACTOR_MAX_SCALE) * 255.0))))
                actor_scale_chunks.append(np.full(len(idx), scale_u8, dtype=np.uint32))

            if actor_idx_chunks:
                all_idx = np.concatenate(actor_idx_chunks)
                all_scales = np.concatenate(actor_scale_chunks)
                actor_pos = (
                    rasterizer.positions[all_idx] + rasterizer.offsets[all_idx]
                ).astype("<f4", copy=False)
                actor_rgba = (
                    (rasterizer.colors[all_idx].astype(np.uint32) & 0x00FFFFFF)
                    | (all_scales << 24)
                ).astype("<u4", copy=False)
                actor_count = int(len(all_idx))
                actor_payload = actor_pos.tobytes() + actor_rgba.tobytes()

        self._vector_actor_points = actor_count
        flags = (1 if full_env else 0) | (2 if include_actors else 0)
        header = struct.pack(
            "<6I",
            VEC1_MAGIC,
            flags,
            env_n,
            env_delta_count,
            actor_count,
            env_destroyed,
        )
        return header + env_payload + actor_payload

    def _actor_pose(self, actor) -> str:
        if actor.time_lock_remaining > 0.0 or actor.freeze_remaining > 0.0:
            return "stun"
        if getattr(actor, "_tactical_state", "") == "evade_lateral" and float(getattr(actor, "_tactical_active_timer", 0.0)) > 0.0:
            return "dash"
        if actor.stagger_remaining > 0.0 or float(getattr(actor, "_recoil_timer", 0.0)) > 0.0:
            return "hit"
        knockback = getattr(actor, "knockback_vel", None) or (0.0, 0.0)
        if math.hypot(float(knockback[0]), float(knockback[1])) > 1.0:
            return "launched"
        if getattr(actor, "_traverse_in_air", False):
            return str(getattr(actor, "_traverse_mode", "air_step") or "air_step")
        if actor.ai_telegraph > 0.0:
            return "windup"
        if float(getattr(actor, "_jump_vy", 0.0)) > 0.0:
            return "jump"
        if float(getattr(actor, "_dodge_timer", 0.0)) > 0.0:
            return "dash"
        if float(getattr(actor, "_strike_timer", 0.0)) > 0.0:
            step = int(getattr(actor, "_combo_step", 0))
            return "combo_launch" if step >= 3 else f"combo_{step % 3}"
        previous = self.previous_positions.get(actor.identifier)
        if previous is not None and _distance(previous, actor.anchor) > 0.012:
            return "run"
        return "idle"

    def _show_player_whiff(self, actor) -> None:
        kit = melee_combos.get_melee_kit(getattr(actor, "preset", ""))
        if not kit:
            return
        actor._combo_step = int(getattr(actor, "_player_combo_idx", 0)) % len(kit)
        actor._strike_timer = max(float(getattr(actor, "_strike_timer", 0.0)), 0.30)

    def _traverse_telemetry(self, actor) -> dict | None:
        mode = str(getattr(actor, "_traverse_mode", "") or "")
        support = getattr(actor, "_traverse_support", None)
        if not mode and support is None:
            return None
        return {
            "mode": mode,
            "active": bool(getattr(actor, "_traverse_in_air", False)),
            "steps": int(getattr(actor, "_traverse_steps", 0)),
            "drive": round(float(getattr(actor, "_traverse_drive", 0.0)), 3),
            "support": support,
            "landed": getattr(actor, "_traverse_landed", None),
        }

    def _combat_telemetry(self, actor) -> dict:
        start = getattr(actor, "_knockback_start", None)
        velocity = getattr(actor, "knockback_vel", None) or (0.0, 0.0)
        landing = getattr(actor, "_knockback_landing", None)
        end_xy = (
            (landing["pos"][0], landing["pos"][2])
            if isinstance(landing, dict) and landing.get("pos")
            else (float(actor.anchor[0]), float(actor.anchor[1]))
        )
        crossings = []
        distance = 0.0
        if start is not None:
            x0, z0 = float(start[0]), float(start[2])
            x1, z1 = float(end_xy[0]), float(end_xy[1])
            distance = math.dist((x0, z0), (x1, z1))
            dx, dz = x1 - x0, z1 - z0
            for crossing in getattr(self.game.scene_blueprint, "crosswalks", ()):
                cx, cz = float(crossing.get("x", 0.0)), float(crossing.get("z", 0.0))
                hw = float(crossing.get("width", 0.0)) * 0.5
                hd = float(crossing.get("depth", 0.0)) * 0.5
                low, high = 0.0, 1.0
                hit = True
                for origin, delta, minimum, maximum in (
                    (x0, dx, cx - hw, cx + hw),
                    (z0, dz, cz - hd, cz + hd),
                ):
                    if abs(delta) < 1e-9:
                        if origin < minimum or origin > maximum:
                            hit = False
                            break
                        continue
                    enter, leave = (minimum - origin) / delta, (maximum - origin) / delta
                    if enter > leave:
                        enter, leave = leave, enter
                    low, high = max(low, enter), min(high, leave)
                    if low > high:
                        hit = False
                        break
                if hit and high >= 0.0 and low <= 1.0:
                    crossings.append({
                        "center": [round(cx, 3), round(cz, 3)],
                        "axis": str(crossing.get("axis", "")),
                    })
        return {
            "knockback_speed": round(math.hypot(float(velocity[0]), float(velocity[1])), 3),
            "start": start,
            "current_or_landing": [round(float(end_xy[0]), 3), round(float(end_xy[1]), 3)],
            "distance": round(distance, 3),
            "first_wall_impact": getattr(actor, "_first_wall_impact", None),
            "landing": landing,
            "crossed_intersections": crossings,
        }

    def _actor_yaw(self, actor, opponent) -> float:
        if opponent is None:
            return 0.0
        dx = opponent.anchor[0] - actor.anchor[0]
        dz = opponent.anchor[1] - actor.anchor[1]
        return math.atan2(dx, dz)

    def _player_direction(self, actor, command, forward, strafe):
        camera_relative = command.get("yaw") is not None
        yaw = (_finite(command["yaw"]) if camera_relative
               else self._actor_yaw(actor, self._opponent(actor)))
        sign = -1.0 if camera_relative else 1.0
        sin, cos = math.sin(yaw), math.cos(yaw)
        return sign * sin * forward + cos * strafe, sign * cos * forward - sin * strafe

    def _player_sweep(self, actor):
        return web_movement.PlayerSweep(
            self.game, actor, self._vector_solid, self._vector_half_sizes,
            world_game.PLAYER_RADIUS * max(1.0, float(actor.size)),
        )

    def _move_player(self, actor, dx, dz, *, slide=False):
        start = tuple(map(float, actor.anchor))
        bound = float(getattr(self.game.scene_blueprint, "extent", 110.0))
        end = (max(-bound, min(bound, start[0] + dx)),
               max(-bound, min(bound, start[1] + dz)))
        landing, blocked = self._player_sweep(actor).resolve(start, end, slide=slide)
        if math.dist(start, landing) > 1e-6:
            actor.anchor = landing
            rasterizer = self.game.rasterizer
            if rasterizer is not None and len(actor.glyph_indexes):
                idx = np.asarray(actor.glyph_indexes, dtype=np.intp)
                idx = idx[idx < len(rasterizer.offsets)]
                rasterizer.offsets[idx, 0] += landing[0] - start[0]
                rasterizer.offsets[idx, 2] += landing[1] - start[1]
        return blocked

    def _player_blink(self, actor, command, forward, strafe):
        mag = math.hypot(forward, strafe)
        if mag < 0.01:
            forward, strafe, mag = 1.0, 0.0, 1.0
        vx, vz = self._player_direction(actor, command, forward / mag, strafe / mag)
        old_pos = (float(actor.anchor[0]), float(actor.base_y) + 1.8, float(actor.anchor[1]))
        blocked = self._move_player(actor, vx * 11.5, vz * 11.5)
        new_pos = (float(actor.anchor[0]), float(actor.base_y) + 1.8, float(actor.anchor[1]))
        if math.dist(old_pos, new_pos) > 0.05:
            self.director._set_action(actor.identifier, "dash_in", 0.28, dashing=True)
            self.director._spawn_dash_trail(actor, old_pos, new_pos)
            self.director._emit_cue("shunpo", preset=actor.preset)
        return blocked

    def _opponent(self, actor):
        candidates = [
            other
            for other in self.game.roster.actors.values()
            if other is not actor
            and other.alive
            and other.roster_visible
            and boss_ai.are_factions_hostile(actor.faction, other.faction)
        ]
        return min(
            candidates,
            key=lambda other: _distance(actor.anchor, other.anchor),
            default=None,
        )

    def _actor_tags(self, actor) -> list[str]:
        tags = []
        if actor.preset == shinjuku_duel.GOJO_PRESET:
            tags.append("INFINITY")
            if getattr(actor, "_domain_rct_active", False):
                tags.append("RCT")
        if actor.preset == "mahoraga":
            stacks = max(actor.adaptation_stacks.values(), default=0)
            tags.append(f"WHEEL {stacks}/4")
        if actor.domain_clashed:
            tags.append("CLASH")
        if actor.preset == shinjuku_duel.SUKUNA_PRESET and getattr(actor, "_world_slash_unlocked", False):
            tags.append("WORLD SLASH")
        if actor.ai_pending_skill:
            tags.append(actor.ai_pending_skill.upper().replace("_", " "))
        if domain_engine.void_controlled(actor) or actor.time_lock_remaining > 0.0 or actor.freeze_remaining > 0.0:
            tags.append("VOID FROZEN")
        if float(getattr(actor, "domain_burnout", 0.0)) > 0.0:
            tags.append(f"术式熔断 {float(actor.domain_burnout):.1f}s")
        t_tag = str(getattr(actor, "_tactical_tag", "") or "")
        if t_tag and (float(getattr(actor, "_tactical_active_timer", 0.0)) > 0.0 or float(getattr(actor, "_tactical_recovery_open", 0.0)) > 0.0):
            tags.append(t_tag)
        if self.invincible_until.get(actor.identifier, 0.0) > self.game.elapsed:
            tags.append("INVINCIBLE")
        return tags

    def _serialize_actors(self):
        actors = []
        for actor in self.game.roster.actors.values():
            if not actor.roster_visible or not actor.alive:
                continue
            opponent = self._opponent(actor)
            player_controlled = bool(getattr(actor, "_player_controlled", False))
            pending_skill = str(getattr(actor, "ai_pending_skill", "") or "")
            windup_remaining = _finite(getattr(actor, "ai_telegraph", 0.0))
            # Per-actor observation only; the director's shared cinematic
            # chant may show the opponent when both are casting.
            skill_windup = None
            if not player_controlled and pending_skill and windup_remaining > 0.0:
                cast_count = int(getattr(actor, "ai_cast_count", 0))
                skill_windup = {
                    "id": f"{actor.identifier}:{cast_count}:{pending_skill}",
                    "skill": pending_skill,
                    "remaining": windup_remaining,
                }
            actors.append(
                {
                    "id": actor.identifier,
                    "preset": actor.preset,
                    "faction": actor.faction,
                    "hp": round(float(actor.hp), 2),
                    "max_hp": round(float(actor.max_hp), 2),
                    "pos": [
                        round(float(actor.anchor[0]), 3),
                        round(float(actor.base_y), 3),
                        round(float(actor.anchor[1]), 3),
                    ],
                    "yaw": round(self._actor_yaw(actor, opponent), 4),
                    "scale": round(float(actor.size), 3),
                    "pose": self._actor_pose(actor),
                    "tags": self._actor_tags(actor),
                    "void_controlled": domain_engine.void_controlled(actor),
                    "player_controlled": player_controlled,
                    "skill_windup": skill_windup,
                    "slash_charge": self._slash_hold_state(actor),
                    "domain_burnout": round(float(getattr(actor, "domain_burnout", 0.0)), 2),
                    "tactical_state": str(getattr(actor, "_tactical_state", "neutral") or "neutral"),
                    "tactical_tag": str(getattr(actor, "_tactical_tag", "") or ""),
                    "power_scale": tactical_combat.actor_power_scale(actor),
                    "target": opponent.identifier if opponent is not None else "",
                    "combat_telemetry": self._combat_telemetry(actor),
                    "traverse": self._traverse_telemetry(actor),
                }
            )
            self.previous_positions[actor.identifier] = actor.anchor
        return actors

    def _building_integrity(self, indexes):
        raster = self.game.rasterizer
        if raster is None or not len(indexes):
            return 1.0
        attached = raster.active[indexes] & ~(np.abs(raster.offsets[indexes]) > 0.35).any(axis=1)
        if self.game._destruction_claimed is not None:
            attached &= ~self.game._destruction_claimed[indexes]
        return float(attached.mean())

    def _serialize_buildings(self):
        return [
            {**definition, "integrity": round(self._building_integrity(indexes), 3)}
            for definition, (_, indexes) in zip(self._buildings, self._building_geometry)
        ]

    def _serialize_rigid_blocks(self):
        blocks = []
        for chunk_index, chunk in enumerate(self.game.debris_chunks):
            for block_index, block in enumerate(getattr(chunk, "blocks", ())):
                local = block.local_pts
                if not len(local):
                    continue
                extent = local.max(axis=0) - local.min(axis=0)
                blocks.append(
                    {
                        "id": f"debris-{chunk_index}-{block_index}",
                        "pos": [round(float(v), 3) for v in block.centroid],
                        "size": [round(max(0.2, float(v)), 3) for v in extent],
                        "velocity": [round(float(v), 3) for v in block.velocity],
                        "spin": [round(float(v), 3) for v in block.omega],
                        "settled": bool(block.settled),
                        "color": "#ff7c63" if chunk.mode in ("blast", "shred") else "#b99cff",
                    }
                )
        return blocks[:256]

    def _serialize_projectiles(self):
        projectiles = []
        for projectile in self.game.combat_feel.projectiles:
            projectiles.append(
                {
                    "id": projectile.identifier,
                    "pos": [round(float(v), 3) for v in projectile.position],
                    "velocity": [round(float(v), 3) for v in projectile.velocity],
                    "origin": [round(float(v), 3) for v in projectile.origin],
                    "target": [round(float(v), 3) for v in projectile.target],
                    "first_contact": (
                        [round(float(v), 3) for v in projectile.first_contact]
                        if projectile.first_contact is not None else None
                    ),
                    "first_contact_kind": projectile.first_contact_kind,
                    "destruction_center": (
                        [round(float(v), 3) for v in projectile.destruction_center]
                        if projectile.destruction_center is not None else None
                    ),
                    "destroyed_units": int(projectile.destroyed_units),
                    "trail": [
                        [round(float(axis), 3) for axis in point]
                        for point in projectile.trail
                    ],
                    "skill": projectile.skill_name,
                    "surface_profile": projectile.surface_profile,
                    "color": projectile.color,
                    "radius": round(float(projectile.radius), 3),
                    "loadout": projectile.cast_plan.wire() if projectile.cast_plan else None,
                    "loadout_cast_id": projectile.loadout_cast_id,
                    "power_scale": round(float(projectile.power_scale), 6),
                    **({"world_slash_lock": projectile.slash_lock} if projectile.slash_lock else {}),
                }
            )
        return projectiles

    def _world_slash_windup(self):
        actor = self._duelist(shinjuku_duel.SUKUNA_PRESET)
        if actor is None:
            return None
        manual = float(getattr(actor, "_duel_manual_slash_until", 0.0)) - self.game.elapsed
        ai = actor.ai_telegraph if actor.ai_pending_skill == "world_cutting_slash" else 0.0
        aim_delta = getattr(actor, "_duel_slash_vector", None)
        remaining = max(manual, ai)
        if aim_delta is None or remaining <= 0:
            return None
        origin = boss_ai._actor_pos(actor)
        return {"owner": actor.identifier, "target": actor._duel_slash_target_id,
                "origin": origin, "aim": tuple(a + d for a, d in zip(origin, aim_delta))}

    def _serialize_domains(self):
        manager = self.game.domain_manager
        percent = 50
        if manager.clash is not None:
            percent = int(max(0, min(100, round((manager.clash.balance + 1.0) * 50.0))))
        domains = []
        for instance in manager.active.values():
            side = ""
            if manager.clash is not None:
                if manager.clash.domain_a_owner == instance.owner_id:
                    side = "A"
                elif manager.clash.domain_b_owner == instance.owner_id:
                    side = "B"
            clash_percent = percent if side != "B" else 100 - percent
            domains.append(
                {
                    "id": instance.spec.domain_id,
                    "type": instance.spec.domain_type,
                    "owner": instance.owner_id,
                    "center": [round(float(v), 3) for v in instance.center],
                    "radius": round(float(instance.spec.radius), 2),
                    "remaining": round(float(instance.remaining), 3),
                    "opened_at": instance.opened_at,
                    "age": round(max(0.0, self.game.elapsed - instance.opened_at), 3),
                    "clash_percent": clash_percent if side else 100,
                    "barrier_hp": round(float(instance.barrier_hp), 3),
                    "max_barrier_hp": round(float(instance.max_barrier_hp), 3),
                    "maintain_hp": round(float(instance.maintain_hp), 3),
                    "max_maintain_hp": round(float(instance.max_maintain_hp), 3),
                    "clashing": instance.clashing,
                    "form": instance.spec.form,
                    "side": side,
                    "dust_fuel": round(float(instance.dust_fuel), 1),
                    "terrain_slashes": ({
                        "scheduled": instance.shred_batch.scheduled,
                        "applied": instance.shred_batch.applied,
                        "detached": instance.shred_batch.detached,
                    } if instance.shred_batch is not None else None),
                    **({"environment_cut": instance.shred_batch.visual_cut}
                       if instance.shred_batch is not None and instance.shred_batch.visual_cut else {}),
                }
            )
        return domains

    def _impact_flash(self):
        feel = self.game.combat_feel
        hitstop = float(feel.hitstop_remaining)
        if hitstop <= 0.0:
            return None
        return {
            "seq": feel.hitstop_sequence,
            "kind": feel.hitstop_kind,
            "remaining": round(hitstop, 3),
            "duration": 0.12 if feel.hitstop_kind == "black_flash" else 0.08,
            "intensity": min(1.0, hitstop / 0.08),
        }

    def _winner(self):
        duelists = {
            actor.preset: actor
            for actor in self.game.roster.actors.values()
            if actor.preset in (shinjuku_duel.GOJO_PRESET, shinjuku_duel.SUKUNA_PRESET)
        }
        gojo = duelists.get(shinjuku_duel.GOJO_PRESET)
        sukuna = duelists.get(shinjuku_duel.SUKUNA_PRESET)
        if gojo is None or sukuna is None:
            return ""
        if not gojo.alive and not sukuna.alive:
            return "DRAW"
        if not gojo.alive:
            return "RYOMEN SUKUNA"
        if not sukuna.alive:
            return "GOJO SATORU"
        return ""

    def public_state(self):
        if self.game is None:
            raise RuntimeError("bridge is closed")
        self.tick += 1
        phase = int(getattr(self.game, "battle_phase", 1) or 1)
        label = str(
            getattr(self.game, "battle_phase_label", f"PHASE {phase}")
            or f"PHASE {phase}"
        )
        manager = self.game.domain_manager
        buildings = self._serialize_buildings()
        shrine_controlled_gojo = any(
            instance.spec.domain_id == "malevolent_shrine"
            and any(
                actor.preset == shinjuku_duel.GOJO_PRESET
                and actor.time_lock_remaining > 0.0
                for actor in self.game.roster.actors.values()
            )
            for instance in manager.active.values()
        )
        return {
            "server_time": round(time.time(), 3),
            "tick": self.tick,
            "scene_id": self.scene_id,
            "battle_phase": phase,
            "battle_phase_label": label,
            "time_scale": round(float(self.game.time_scale), 3),
            "gravity_scale": round(float(getattr(self.game, "gravity_scale", 1.0)), 3),
            "message": str(self.game.message),
            "winner": self._winner(),
            "actors": self._serialize_actors(),
            "skill_ab": self.skill_ab.serialize(self) if self.skill_ab is not None else None,
            "buildings": buildings,
            "target_lock": self._test_range_lock(self._test_player()),
            "rigid_blocks": self._serialize_rigid_blocks(),
            "projectiles": self._serialize_projectiles(),
            "projectile_events": list(self.game.combat_feel.projectile_events),
            "surface_cuts": combat_feel.surface_cut.visible_marks(self.game.combat_feel.surface_cuts, self.game),
            "loadout_impacts": list(self.game.combat_feel.loadout_impacts),
            "loadout_terminals": list(self.game.combat_feel.loadout_terminals),
            "loadout_catalog": vector_loadout.catalog(),
            "vector_loadouts": {
                actor.identifier: actor._vector_loadout.wire()
                for actor in self.game.roster.actors.values()
                if getattr(actor, "_vector_loadout", None) is not None
            },
            "world_slash_windup": self._world_slash_windup(),
            "world_slash_events": list(self.game.combat_feel.world_slash_events),
            "black_holes": [
                {
                    "center": [round(float(v), 3) for v in field.center],
                    "radius": round(float(field.radius), 3),
                    "strength": round(float(field.strength), 3),
                    "remaining": round(float(field.remaining), 3),
                }
                for field in self.game.black_holes
            ],
            "skill_contacts": list(self.game.combat_feel.skill_contacts),
            "slash_arcs": [
                {
                    "origin": [round(float(v), 3) for v in arc.origin],
                    "target": [round(float(v), 3) for v in arc.target],
                    "color": arc.color,
                    "combo": arc.combo_step,
                    "remaining": round(float(arc.remaining), 3),
                    "duration": round(float(arc.duration), 3),
                }
                for arc in self.game.combat_feel.slash_arcs
            ],
            "domains": self._serialize_domains(),
            "domain_events": list(manager.domain_events),
            "shock_rings": [
                {
                    "center": [round(float(v), 3) for v in ring.center],
                    "max_radius": round(float(ring.max_radius), 3),
                    "color": ring.color,
                    "remaining": round(float(ring.remaining), 3),
                    "duration": round(float(ring.duration), 3),
                }
                for ring in self.game.combat_feel.shock_rings
            ],
            "impact_flash": self._impact_flash(),
            "floating_texts": [
                {
                    "pos": [round(float(v), 3) for v in text.position],
                    "text": text.text,
                    "color": text.color,
                    "remaining": round(float(text.remaining), 3),
                }
                for text in self.game.combat_feel.floating_texts
            ],
            "events": list(self.event_feed),
            "tactical_log": list(getattr(self.game, "_tactical_log", []))[-8:],
            "vector_rules": (
                self.game.vector_rule_engine.summary()
                if getattr(self.game, "vector_rule_engine", None) is not None
                else {"total_rules": 100, "clashes_resolved": 0}
            ),
            "director": self.director.serialize(),
            "vector_stats": {
                "env_total": self._vector_env_count,
                "env_destroyed": self._vector_env_destroyed,
                "actor_points": self._vector_actor_points,
            },
            "audit": {
                "colossus_present": any(
                    actor.preset == "colossus" and actor.alive
                    for actor in self.game.roster.actors.values()
                ),
                "shrine_hard_control_on_gojo": shrine_controlled_gojo,
                "void_stun_seconds": domain_engine.VOID_CLASH_STUN_SECONDS,
            },
        }

    def advance(self, dt: float):
        if self.skill_ab is not None:
            self.skill_ab.step(self, max(0.0, min(0.08, float(dt))))
            return
        before = {
            actor.identifier: (actor.hp, actor.dead)
            for actor in self.game.roster.actors.values()
        }
        effective_dt = max(0.0, min(0.08, float(dt) * float(self.game.time_scale)))
        if effective_dt > 0.0:
            # Renewed movement input is an intent, not a browser-frame timer.
            # Server time alone controls chaining and every kick still checks
            # live facade, ledge, ceiling, cooldown and caster commitment.
            now=float(self.game.elapsed)
            for actor in self.game.roster.actors.values():
                due=max(getattr(actor,"_traverse_ready_at",0.),
                        getattr(actor,"_wall_hold_next",0.))
                if not getattr(actor,"_player_controlled",False) or now>=getattr(actor,"_wall_hold_until",-1.) or now+1e-6<due:
                    continue
                if ((self.director.active_chant and self.director.active_chant.caster_id==actor.identifier)
                        or getattr(actor,"_duel_manual_slash_until",0.)>now):
                    continue
                actor._wall_hold_next=now+.12
                vertical_traversal.launch(self.game,actor,actor._wall_hold_axis,wall_only=True)
        self.game.update(effective_dt)
        for actor_id, (_, start) in tuple(self._slash_holds.items()):
            actor = self._actor(actor_id)
            if self._slash_unavailable(actor) or self.game.elapsed - start > slash_charge.EXPIRES_SECONDS:
                self._slash_holds.pop(actor_id, None)
        self.director.step(self, effective_dt)
        self.vector_compiler.step(self, effective_dt)
        if self.scene_id == "skill_test_range":
            for a in self.game.roster.actors.values():
                if getattr(a, "_test_dummy", False):
                    a._player_controlled = True
                    a.ai_telegraph = 0.0
                    a.ai_pending_skill = ""
                    if a.dead or float(a.hp) < float(a.max_hp) * 0.25:
                        a.dead = False
                        a.hp = float(a.max_hp)
        for identifier, until in tuple(self.invincible_until.items()):
            actor = self.game.roster.actors.get(identifier)
            if actor is None:
                continue
            if self.game.elapsed >= until:
                self.invincible_until.pop(identifier, None)
                continue
            hp_before, dead_before = before.get(identifier, (actor.hp, actor.dead))
            actor.hp = max(float(actor.hp), float(hp_before))
            actor.dead = bool(dead_before)
        message = str(self.game.message)
        if message != self._last_message:
            upper = message.upper()
            kind = "impact"
            if "BLACK FLASH" in upper:
                kind = "black_flash"
            elif "DOMAIN" in upper or "领域" in message:
                kind = "domain"
            elif "PIERCE" in upper or "COLLAPSE" in upper:
                kind = "collapse"
            self.event_feed.append(
                {
                    "kind": kind,
                    "text": message,
                    "at": round(float(self.game.elapsed), 3),
                }
            )
            self._last_message = message

    def _actor(self, identifier: str):
        if not identifier:
            return None
        actor = self.game.roster.actors.get(identifier)
        if actor is not None:
            return actor
        return next(
            (
                actor
                for actor in self.game.roster.actors.values()
                if actor.preset == identifier
            ),
            None,
        )

    def _duelist(self, preset: str):
        return next(
            (
                actor
                for actor in self.game.roster.actors.values()
                if actor.preset == preset and actor.alive
            ),
            None,
        )

    def _clear_domains(self):
        manager = self.game.domain_manager
        manager.reset()
        self.game.active_domains.clear()
        for actor in self.game.roster.actors.values():
            actor.domain_burnout = 0.0
            actor.domain_clashed = False

    def _open_domain(self, actor, skill: str, timing_edge=0.0, *, form="standard"):
        # timing_edge remains a compatible argument for old animation producers.
        spec = domain_engine.get_actor_domain_spec(actor) if actor is not None else None
        if spec is None or spec.domain_id != skill:
            return None
        return self.game.domain_manager.expand(self.game, actor, spec, form=form)

    def _cast_domain_war(self, *, form="standard", restage=False):
        gojo = self._duelist(shinjuku_duel.GOJO_PRESET)
        sukuna = self._duelist(shinjuku_duel.SUKUNA_PRESET)
        if gojo is None or sukuna is None:
            return False
        closed = domain_engine.with_barrier_form(domain_engine.get_actor_domain_spec(gojo), form)
        opened = domain_engine.get_actor_domain_spec(sukuna)
        if math.dist(domain_engine._actor_point(gojo), domain_engine._actor_point(sukuna)) >= closed.radius + opened.radius:
            if not restage:
                return False
            # A deliberate demo can stage contestants, without faking a rule
            # outcome, erasing terrain damage or resetting their actual HP.
            cx, cz = self.game.world.shrine
            for actor, ax in ((gojo, cx - 7.0), (sukuna, cx + 7.0)):
                boss_ai._move_actor(self.game, actor, ax - actor.anchor[0], cz - actor.anchor[1],
                                    allow_wall_pass=True)
                actor.base_y = self.game.collision.ground_height(*actor.anchor)
                actor._jump_vy = 0.0
                actor._rooftop_box_id = None
                actor._rooftop_cd = max(float(getattr(actor, "_rooftop_cd", 0.0)), 2.0)
        self._clear_domains()
        # This is a scripted round start, not an advantage: both casts share
        # the actual game elapsed time; insertion order is not a tie breaker.
        shrine = self._open_domain(sukuna, "malevolent_shrine")
        void = self._open_domain(gojo, "unlimited_void", form=form)
        return bool(shrine and void)

    def _nearest_building(self):
        center = self.game.world.shrine
        buildings = self._serialize_buildings()
        towers = [item for item in buildings if item["kind"] == "skyscraper" and item["integrity"] >= 0.55]
        standing = [item for item in buildings if item["integrity"] > 0.05]
        candidates = towers or standing or buildings
        return min(candidates, key=lambda item: _distance((item["pos"][0], item["pos"][2]), center),
                   default={"id": "scene-center", "pos": [0.0, 0.0, -64.0], "size": [34.0, 132.0, 24.0]})

    def _test_player(self):
        controlled = [
            actor
            for actor in self.game.roster.actors.values()
            if getattr(actor, "_player_controlled", False)
        ]
        return next(
            (actor for actor in controlled if not getattr(actor, "_test_dummy", False)),
            controlled[0] if controlled else None,
        )

    def _test_range_ray_entry(self, indexes, origin, direction):
        rasterizer = self.game.rasterizer
        if rasterizer is None:
            return None
        valid_indexes = np.asarray(indexes, dtype=np.intp)
        valid_indexes = valid_indexes[
            (valid_indexes >= 0) & (valid_indexes < len(rasterizer.positions))
        ]
        if not len(valid_indexes):
            return None
        active = rasterizer.active[valid_indexes] & self._vector_solid[valid_indexes]
        valid_indexes = valid_indexes[active]
        if not len(valid_indexes):
            return None
        centers = rasterizer.positions[valid_indexes] + rasterizer.offsets[valid_indexes]
        halves = np.repeat(self._vector_half_sizes[valid_indexes, None], 3, axis=1)
        origin_vec = np.asarray(origin, dtype=np.float64)
        direction_vec = np.asarray(direction, dtype=np.float64)
        near = np.full(len(valid_indexes), -np.inf, dtype=np.float64)
        far = np.full(len(valid_indexes), np.inf, dtype=np.float64)
        axis_ok = np.ones(len(valid_indexes), dtype=bool)
        for axis in range(3):
            delta = centers[:, axis] - origin_vec[axis]
            component = direction_vec[axis]
            if abs(component) < 1e-9:
                axis_ok &= np.abs(delta) <= halves[:, axis] + 1e-6
                continue
            t0 = (delta - halves[:, axis]) / component
            t1 = (delta + halves[:, axis]) / component
            near = np.maximum(near, np.minimum(t0, t1))
            far = np.minimum(far, np.maximum(t0, t1))
        distance = np.maximum(near, 0.0)
        hits = axis_ok & (far >= distance)
        if not np.any(hits):
            return None
        hit_indexes = np.flatnonzero(hits)
        best = hit_indexes[int(np.argmin(distance[hit_indexes]))]
        return (
            float(distance[best]),
            tuple(float(origin_vec[i] + direction_vec[i] * distance[best]) for i in range(3)),
            int(valid_indexes[best]),
            tuple(float(v) for v in centers[best]),
        )

    def _test_range_lock(self, actor=None, view_yaw=None, view_pitch=None):
        if self.scene_id != "skill_test_range":
            return None
        targets = [
            item for item in self._serialize_buildings()
            if str(item.get("kind", "")).startswith("vector_block_")
            and float(item.get("integrity", 0.0)) > 0.02
        ]
        if not targets:
            return None
        direction = (0.0, 0.0, -1.0)
        vector_index = None
        vector_center = None

        if actor is not None:
            if view_yaw is None:
                view_yaw = getattr(actor, "_test_view_yaw", None)
            if view_pitch is None:
                view_pitch = getattr(actor, "_test_view_pitch", None)

        if actor is not None and view_yaw is not None and view_pitch is not None:
            ax, az = actor.anchor
            ray_origin = (float(ax), max(2.6, float(actor.base_y) + 0.85), float(az))
            cos_pitch = math.cos(view_pitch)
            direction = (
                -math.sin(view_yaw) * cos_pitch,
                math.sin(view_pitch),
                -math.cos(view_yaw) * cos_pitch,
            )

            geometry_by_id = {
                item["id"]: indexes
                for item, (_, indexes) in zip(self._buildings, self._building_geometry)
            }
            target_hits = []
            for item in targets:
                hit = self._test_range_ray_entry(
                    geometry_by_id.get(item["id"], ()), ray_origin, direction,
                )
                if hit is not None:
                    target_hits.append((hit[0], item, hit[1], hit[2], hit[3]))
            if not target_hits:
                return None
            distance, target, impact, vector_index, vector_center = min(
                target_hits, key=lambda item: item[0],
            )
        else:
            ax, az = actor.anchor if actor is not None else self.game.world.shrine
            ray_origin = (float(ax), 2.6, float(az))
            target = min(
                targets,
                key=lambda item: math.hypot(float(item["pos"][0]) - ax, float(item["pos"][2]) - az),
            )
            impact = None
        x, _, z = (float(v) for v in target["pos"])
        _, height, _ = (float(v) for v in target["size"])
        aim = (x, height * 0.45, z)
        if impact is None:
            impact = aim
        if vector_center is None:
            vector_center = aim
        ray_delta = tuple(float(impact[i]) - float(ray_origin[i]) for i in range(3))
        ray_length = math.sqrt(sum(value * value for value in ray_delta))
        if ray_length > 1e-6:
            direction = tuple(value / ray_length for value in ray_delta)
        return {
            "id": target["id"],
            "kind": target["kind"],
            "hardness": target["hardness"],
            "label": target["label"],
            "aim": [round(v, 3) for v in aim],
            "impact": [round(v, 3) for v in impact],
            "origin": [round(v, 3) for v in ray_origin],
            "ray_origin": [round(v, 3) for v in ray_origin],
            "ray_direction": [round(v, 6) for v in direction],
            "first_contact": [round(v, 3) for v in impact],
            "destruction_center": [round(v, 3) for v in impact],
            "vector_index": vector_index,
            "vector_center": [round(v, 3) for v in vector_center],
            "integrity": target["integrity"],
        }

    def _cast_building_black_hole(self, radius=13.0):
        building = self._nearest_building()
        x, _, z = building["pos"]
        width, height, depth = building["size"]
        # Put the core at the foundation and size it to the real footprint
        # so a large hollow tower is not outside a hole at its own center.
        radius = min(48.0, max(float(radius), math.hypot(width, depth) * (0.5 / 0.85) + 2.5))
        self.game.cast_black_hole((x, min(5.0, height * 0.35), z), environment_radius=radius)
        return building["id"]

    def _world_slash_ready(self, actor):
        return (
            actor is not None
            and actor.preset == shinjuku_duel.SUKUNA_PRESET
            and shinjuku_duel.world_slash_ready(actor, self._opponent(actor))
        )

    def _spawn_skill(self, actor, skill: str, *, aim=None):
        if actor is None:
            return False
        training_range = self.scene_id == "skill_test_range"
        opponent = self._opponent(actor)
        training_lock = self._test_range_lock(actor) if training_range else None
        if training_range and aim is None and training_lock is not None:
            aim = tuple(
                training_lock["impact"]
                if skill in combat_feel.PROJECTILE_VISUALS
                else training_lock["aim"]
            )
        if opponent is None and not training_range:
            return False
        if training_range and aim is None:
            return False
        if skill == "world_cutting_slash" and self.scene_id != "skill_test_range" and not self._world_slash_ready(actor):
            return False
        profile = boss_ai.SKILL_DAMAGE_PROFILE.get(
            skill,
            (55.0, "impact", "blast", 6.0, 1.2),
        )
        base_damage, _damage_type, mode, radius, strength = profile
        if skill in combat_feel.PROJECTILE_VISUALS:
            target_pt = aim if aim is not None else boss_ai._actor_pos(opponent)
            origin = (
                tuple(training_lock["origin"])
                if training_range and training_lock is not None
                else boss_ai._actor_pos(actor)
            )
            if skill == "dismantle" and not training_range:
                origin = boss_ai.slash_release_point(actor)
                if aim is None:
                    target_pt = boss_ai.slash_release_point(opponent)
            dest_radius = (
                scene_destruction.CITY_BLOCK_CENTER_TO_CORNER_M
                if training_range and skill == "fuga_flame" else radius
            )
            self.game.combat_feel.spawn_projectile(
                actor.identifier,
                actor.faction,
                skill,
                origin,
                target_pt,
                power=base_damage,
                dest_mode=mode,
                dest_radius=dest_radius,
                strength=strength,
            )
            if opponent is not None:
                shinjuku_duel.record_completed_duel_skill(actor, opponent, skill)
            return True
        if training_range:
            scene_destruction.destroy(
                self.game,
                mode,
                aim,
                radius,
                strength=strength,
                check_collapse=True,
            )
            return True
        if opponent is None:
            return False
        boss_ai._apply_damage_to_actor(
            self.game,
            actor,
            opponent,
            skill,
            boss_ai.resolve_profile(actor),
        )
        shinjuku_duel.record_completed_duel_skill(actor, opponent, skill)
        return True

    def _cast_loadout_slot(self, actor, slot, *, request_id=""):
        loadout = getattr(actor, "_vector_loadout", None)
        plan = loadout.get(slot) if loadout is not None else None
        if plan is None:
            return {"ok": False, "reason": "empty_slot"}
        opponent = self._opponent(actor)
        training = self.scene_id == "skill_test_range"
        if not actor.alive or (opponent is None and not training):
            return {"ok": False, "reason": "no_target"}
        if float(getattr(actor, "domain_burnout", 0.0)) > 0.0:
            return {"ok": False, "reason": "ct_burnout"}
        damage, _, mode, radius, strength = boss_ai.SKILL_DAMAGE_PROFILE[plan.carrier_id]
        if not loadout.reserve(plan, float(self.game.elapsed)):
            return {"ok": False, "reason": "loadout_resource_or_cooldown"}
        origin = boss_ai._actor_pos(actor)
        if training:
            yaw, pitch = getattr(actor, "_test_view_yaw", 0.0), getattr(actor, "_test_view_pitch", 0.0)
            lock = self._test_range_lock(actor, yaw, pitch)
            if lock is None:
                direction = (-math.sin(yaw)*math.cos(pitch), math.sin(pitch), -math.cos(yaw)*math.cos(pitch))
                aim = tuple(x + d*100.0 for x,d in zip(origin,direction))
            else:
                origin, aim = tuple(lock["ray_origin"]), tuple(lock["impact"])
        else:
            aim = boss_ai._actor_pos(opponent)
            if plan.carrier_id == "dismantle":
                origin, aim = boss_ai.slash_release_point(actor), boss_ai.slash_release_point(opponent)
        self.game.combat_feel.spawn_cast_plan(
            actor, plan, origin, aim,
            power=damage, dest_mode=mode, dest_radius=radius, strength=strength,
            request_id=request_id,
        )
        return {"ok": True, "actor": actor.identifier, "skill": plan.carrier_id, "slot": slot}

    def _slash_unavailable(self, actor):
        if actor is None or not actor.alive or actor.preset != shinjuku_duel.SUKUNA_PRESET:
            return "wrong_caster"
        if not getattr(actor, "_player_controlled", False):
            return "not_player_controlled"
        if float(getattr(actor, "domain_burnout", 0.0)) > 0.0:
            return "ct_burnout"
        if (domain_engine.void_controlled(actor) or actor.time_lock_remaining > 0.0
                or actor.freeze_remaining > 0.0 or actor.stagger_remaining > 0.0):
            return "interrupted"
        chant = self.director.active_chant
        if chant is not None and chant.caster_id == actor.identifier:
            return "cast_busy"
        return None

    def _slash_hold_state(self, actor):
        hold = self._slash_holds.get(actor.identifier)
        if hold is None:
            return None
        skill, started = hold
        return {"skill": skill, "progress": round(slash_charge.fraction(self.game.elapsed-started), 4),
                "max_seconds": slash_charge.MAX_SECONDS}

    def _handle_slash_charge(self, command):
        skill, phase = command.get("skill", ""), command.get("phase", "")
        result = {"ok": False, "command": "slash_charge", "skill": skill, "phase": phase}
        if not isinstance(skill, str) or skill not in slash_charge.SKILLS or phase not in ("start","release","cancel"):
            return {**result, "reason": "invalid_slash_charge"}
        actor_id = str(command.get("actor_id", ""))
        actor = self.game.roster.actors.get(actor_id)
        hold = self._slash_holds.get(actor_id)
        if phase == "cancel":
            if hold is not None and hold[0] == skill:
                self._slash_holds.pop(actor_id, None)
            return {**result, "ok": True}
        blocked = self._slash_unavailable(actor)
        if blocked:
            self._slash_holds.pop(actor_id, None)
            return {**result, "reason": blocked}
        now = float(self.game.elapsed)
        actor._last_player_input_at = now
        if phase == "start":
            if hold is not None:
                return {**result, "reason": "cast_busy"}
            if now < self._slash_ready_at.get(actor_id, -1.):
                return {**result, "reason": "cooldown"}
            self._slash_holds[actor_id] = (skill, now)
            return {**result, "ok": True, "max_seconds": slash_charge.MAX_SECONDS}
        if hold is None or hold[0] != skill:
            return {**result, "reason": "not_charging"}
        self._slash_holds.pop(actor_id)
        elapsed = now - hold[1]
        if elapsed > slash_charge.EXPIRES_SECONDS:
            return {**result, "reason": "charge_expired"}
        charge = slash_charge.fraction(elapsed)
        self._slash_ready_at[actor_id] = now + slash_charge.COOLDOWN
        origin = boss_ai.slash_release_point(actor)
        if command.get("yaw") is not None:
            heading = slash_charge.direction(_finite(command["yaw"]), _finite(command.get("pitch")))
        else:
            opponent = self._opponent(actor)
            if opponent is None:
                return {**result, "reason": "no_target", "charge": charge}
            aim = boss_ai.slash_release_point(opponent)
            d = math.dist(origin, aim)
            heading = tuple((b-a)/d for a,b in zip(origin, aim)) if d > .001 else (0.,0.,-1.)
        feel = self.game.combat_feel
        base, _, mode, radius, strength = boss_ai.SKILL_DAMAGE_PROFILE[skill]
        reply = {**result, "ok": True, "charge": round(charge,4),
                 "direction": [round(v, 4) for v in heading]}
        opponent = self._opponent(actor)
        if opponent is not None:
            shinjuku_duel.record_completed_duel_skill(actor, opponent, skill)
        if skill == "dismantle":
            reach = 38. + 26. * charge
            shot = feel.spawn_projectile(
                actor_id, actor.faction, skill, origin, slash_charge.along(origin,heading,reach),
                power=base*(1.+.85*charge), dest_mode=mode, dest_radius=radius*(1.+.55*charge), strength=strength,
            )
            shot.slash_charge = charge
            lanes, shot.slash_width, shot.slash_height = slash_charge.net_lanes(heading, charge)
            shot.slash_lanes = [offset for offset in lanes if not any(offset) or slash_charge.first_solid(
                self.game.collision, origin, tuple(v+o for v,o in zip(origin,offset)),
            ) is None]
            shot.slash_density = len(shot.slash_lanes)
            shot.radius = 1.5 + .9 * charge
            shot.power_scale = 1. + .85 * charge
            shot.remaining = reach / math.sqrt(sum(v*v for v in shot.velocity))
            return {**reply, "outcome": "launched", "projectile_ids": [shot.identifier],
                    "density": shot.slash_density}
        if charge + 1e-8 >= slash_charge.SPIDERWEB_MIN:
            point = slash_charge.spiderweb_contact(self.game.collision, actor, origin, heading)
            if point is None:
                return {**reply, "outcome": "miss", "reason": "no_ground_contact"}
            reach = 9.0 + 3.0 * charge
            segments = slash_charge.spiderweb_segments(self.game.collision, point, heading, reach)
            if not segments:
                return {**reply, "outcome": "miss", "reason": "no_supported_web"}
            feel.resolve_spiderweb(self.game, actor, point, heading, reach, segments, charge)
            import cleave_body_marks
            cleave_body_marks.emit_spiderweb_marks(
                self.game, actor, segments, feel.skill_contacts[-1]["seq"], charge, boss_ai.are_factions_hostile,
            )
            return {**reply, "outcome": "spiderweb", "radius": reach}
        outcome, target = feel.resolve_charged_slash(
            self.game, actor, skill, origin, slash_charge.along(origin, heading, 3.5 + 1.3*charge), charge,
        )
        return {**reply, "outcome": outcome, "target": target}

    def apply_command(self, command: dict):
        if not isinstance(command, dict):
            raise ValueError("command must be an object")
        kind = str(command.get("type") or command.get("command") or "").strip()
        if kind == "slash_charge":
            return self._handle_slash_charge(command)
        if kind == "skill_ab_setup":
            return self._setup_skill_ab(command.get("variant"))
        if kind == "skill_ab_cast":
            if self.skill_ab is None:
                return {"ok": False, "command": kind, "reason": "range_inactive"}
            cast_id = f"ab-{self._skill_ab_sequence + 1}"
            if not self.skill_ab.begin(cast_id):
                return {"ok": False, "command": kind, "reason": "trial_not_ready"}
            self._skill_ab_sequence += 1
            return {"ok": True, "command": kind, "cast_id": cast_id}
        if kind == "skill_ab_exit":
            if self.skill_ab is None:
                return {"ok": False, "command": kind, "reason": "range_inactive"}
            return {**self.reset(self.skill_ab.return_scene_id), "command": kind}
        if kind == "toggle_slowmo":
            value = self.game.toggle_slow_motion()
            return {"ok": True, "time_scale": value}
        if kind == "reset":
            return self.reset()
        if kind == "switch_scene":
            scene_id = str(command.get("scene_id", ""))
            if scene_id not in ALLOWED_SCENES and not (
                self.skill_ab is not None and scene_id == skill_ab.SCENE_ID
            ):
                raise ValueError("unsupported scene_id")
            return self.reset(scene_id)
        if self.skill_ab is not None:
            return {"ok": False, "command": kind, "reason": "range_uses_locked_cast"}
        if kind == "set_loadout":
            actor = self._actor(str(command.get("actor_id", "")))
            if actor is None:
                return {"ok": False, "reason": "actor_unavailable"}
            slot = str(command.get("slot", ""))
            loadout = getattr(actor, "_vector_loadout", None) or vector_loadout.Loadout()
            try:
                loadout.set_slot(slot, command.get("components"))
            except (TypeError, ValueError) as exc:
                return {"ok": False, "reason": str(exc)}
            actor._vector_loadout = loadout
            return {"ok": True, "command": kind, "slot": slot, "actor": actor.identifier}
        if kind == "cast_loadout":
            actor = self._actor(str(command.get("actor_id", "")))
            if actor is None:
                return {"ok": False, "reason": "actor_unavailable"}
            slot = str(command.get("slot", ""))
            if slot not in vector_loadout.SLOTS:
                return {"ok": False, "reason": "unknown_slot"}
            request_id = str(command.get("request_id", ""))
            if len(request_id) > 48 or (request_id and not request_id.replace("-", "").isalnum()):
                return {"ok": False, "reason": "invalid_request_id"}
            return {
                **self._cast_loadout_slot(actor, slot, request_id=request_id),
                "command": kind,
            }
        if kind == "domain_clash":
            form = str(command.get("form", "standard"))
            ok = self._cast_domain_war(form=form, restage=command.get("restage") is True)
            return {"ok": ok, "form": form, **({} if ok else {"reason": "no_domain_overlap"})}
        if kind == "blue_focus":
            return blue_field.request(
                self,
                str(command.get("actor_id", "")),
                str(command.get("field_id", "")),
                str(command.get("mode", "")),
            )
        if kind == "cast_skill":
            skill = str(command.get("skill", ""))
            owner_id = str(command.get("actor_id", ""))
            sukuna_skill = skill in ("malevolent_shrine", "dismantle", "cleave", "world_cutting_slash")
            preset = shinjuku_duel.SUKUNA_PRESET if sukuna_skill else shinjuku_duel.GOJO_PRESET
            actor = self._actor(owner_id) if owner_id else self._duelist(preset)
            if skill in ("dismantle", "cleave", "world_cutting_slash") and (
                actor is None or actor.preset != shinjuku_duel.SUKUNA_PRESET
            ):
                return {"ok": False, "skill": skill, "reason": "wrong_caster"}
            if skill == "world_cutting_slash":
                if not self._world_slash_ready(actor):
                    return {"ok": False, "skill": skill, "reason": "world_slash_locked"}
                return {"ok": self.director.start_chant(self, actor, skill), "skill": skill}
            if skill in DOMAIN_SKILLS:
                instance = self._open_domain(actor, skill, form=str(command.get("form", "standard")))
                return {"ok": instance is not None, "skill": skill}
            if skill == "black_hole":
                return {"ok": True, "skill": skill, "target": self._cast_building_black_hole()}
            if skill not in boss_ai.SKILL_DAMAGE_PROFILE:
                raise ValueError("unsupported skill")
            return {"ok": self._spawn_skill(actor, skill), "skill": skill}
        if kind == "prompt_rule":
            return self.apply_prompt(str(command.get("prompt", "")))
        if kind == "player_control":
            actor = self._actor(str(command.get("actor_id", ""))) or self._duelist(
                shinjuku_duel.GOJO_PRESET
            )
            if actor is None:
                raise ValueError("player actor unavailable")
            is_active = bool(command.get("active", True))
            if is_active:
                # Ensure ONLY the selected fighter is player-controlled so the other remains Boss AI!
                for other_a in self.game.roster.actors.values():
                    if other_a is not actor and not getattr(other_a, "_test_dummy", False):
                        other_a._player_controlled = False
                        self._slash_holds.pop(other_a.identifier, None)
            actor._player_controlled = is_active
            if not is_active:
                self._slash_holds.pop(actor.identifier, None)
            if actor._player_controlled:
                actor._last_player_input_at = float(self.game.elapsed)
            if command.get("yaw") is not None:
                actor._test_view_yaw = _finite(command["yaw"])
            if command.get("pitch") is not None:
                actor._test_view_pitch = max(-1.05, min(1.05, _finite(command["pitch"])))
            forward = max(-1.0, min(1.0, _finite(command.get("forward", 0.0))))
            strafe = max(-1.0, min(1.0, _finite(command.get("strafe", 0.0))))
            if not is_active or command.get("skill_key") or command.get("wall_hold") is False:
                actor._wall_hold_until=-1.0
            elif command.get("wall_hold") is True and (forward or strafe):
                actor._wall_hold_axis=self._player_direction(actor,command,forward,strafe)
                actor._wall_hold_until=float(self.game.elapsed)+1.25
            dash_now = bool(command.get("dash", False))
            blocked = False
            if getattr(actor, "_traverse_in_air", False):
                blocked = True
            elif dash_now:
                blocked = self._player_blink(actor, command, forward, strafe)
            elif forward or strafe:
                vx, vz = self._player_direction(actor, command, forward, strafe)
                blocked = self._move_player(actor, vx * 9.0 / 60.0, vz * 9.0 / 60.0, slide=True)
            skill_result = None
            if skill_key := str(command.get("skill_key", "")):
                if actor.identifier in self._slash_holds:
                    return {"ok": False, "reason": "cast_busy"}
                loadout = getattr(actor, "_vector_loadout", None)
                if loadout is not None and skill_key in vector_loadout.SLOTS and loadout.get(skill_key):
                    return {
                        **self._cast_loadout_slot(actor, skill_key),
                        "blocked": blocked,
                        "pos": list(actor.anchor),
                    }
                preset_skills = (
                    {
                        "1": "dismantle",
                        "2": "cleave",
                        "3": "fuga_flame",
                        "4": "black_flash",
                        "5": "malevolent_shrine",
                        "6": "world_cutting_slash",
                    }
                    if actor.preset == shinjuku_duel.SUKUNA_PRESET
                    else {
                        "1": "lapse_blue",
                        "2": "reversal_red",
                        "3": "hollow_purple",
                        "4": "black_flash",
                        "5": "unlimited_void",
                        "6": "unlimited_purple",
                    }
                )
                skill = preset_skills.get(skill_key) or PLAYER_CAST_SKILLS.get(skill_key)
                if skill is not None:
                    skill_result = {"skill": skill, "ok": False, "lock": None}
                    burnout_left = float(getattr(actor, "domain_burnout", 0.0))
                    if burnout_left > 0.0 and skill in shinjuku_duel.INNATE_CT_SKILLS:
                        self.event_feed.append({"t": round(float(self.game.elapsed), 2), "text": f"⚠ 术式熔断中（剩余 {burnout_left:.1f}s）！无法发动固有术式 — 可用体术/黑闪，或按 [R] 反转术式强行修复！"})
                        return {
                            "ok": False,
                            "reason": "ct_burnout",
                            "burnout_remaining": round(burnout_left, 2),
                        }
                    if skill == "world_cutting_slash" and self.scene_id != "skill_test_range" and not self._world_slash_ready(actor):
                        return {"ok": False, "reason": "world_slash_locked"}
                    locked_aim = None
                    lock = None
                    if self.scene_id == "skill_test_range":
                        lock = self._test_range_lock(actor)
                        skill_result["lock"] = lock
                        locked_aim = tuple(
                            lock["impact"]
                            if skill in combat_feel.PROJECTILE_VISUALS
                            else lock["aim"]
                        ) if lock is not None else None
                    if skill in DOMAIN_SKILLS:
                        skill_result["ok"] = self._open_domain(actor, skill) is not None
                    elif skill in anime_director.CHANT_LIBRARY and self.scene_id != "skill_test_range":
                        skill_result["ok"] = bool(self.director.start_chant(self, actor, skill))
                        if skill_result["ok"]:
                            skill_result["chant_started"] = True
                        if not skill_result["ok"] and (
                            self.director.active_chant is not None
                            and self.director.active_chant.caster_id == actor.identifier
                        ):
                            skill_result["reason"] = "cast_busy"
                    elif skill == "black_flash" and self.scene_id != "skill_test_range":
                        opponent = self._opponent(actor)
                        if opponent is not None:
                            self.director._set_action(actor.identifier, "combo_kick", 0.34, dashing=True)
                            self.director._set_action(opponent.identifier, "hit_heavy", 0.45, hit_flash=0.35)
                        skill_result["ok"] = bool(self._spawn_skill(actor, skill, aim=locked_aim))
                    else:
                        before_ids = {shot.identifier for shot in self.game.combat_feel.projectiles}
                        skill_result["ok"] = bool(self._spawn_skill(actor, skill, aim=locked_aim))
                        spawned = [
                            shot.identifier for shot in self.game.combat_feel.projectiles
                            if shot.identifier not in before_ids
                        ]
                        skill_result["projectile_ids"] = spawned
                    if self.scene_id == "skill_test_range" and lock is None:
                        skill_result["reason"] = "training_lock_miss"
            response = {
                "ok": True,
                "actor": actor.identifier,
                "pos": [actor.anchor[0], actor.anchor[1]],
                "blocked": blocked,
            }
            if skill_result is not None:
                response["skill_result"] = skill_result
                if skill_result.get("reason"):
                    response["reason"] = skill_result["reason"]
            return response
        if kind == "player_traverse":
            actor = self._actor(str(command.get("actor_id", "")))
            if actor is None or not getattr(actor, "_player_controlled", False):
                return {"ok": False, "command": kind, "reason": "not_controlled"}
            if (
                self.director.active_chant
                and self.director.active_chant.caster_id == actor.identifier
            ) or float(getattr(actor, "_duel_manual_slash_until", 0.0)) > self.game.elapsed:
                return {"ok": False, "command": kind, "reason": "committed"}
            forward = max(-1.0, min(1.0, _finite(command.get("forward", 0.0))))
            strafe = max(-1.0, min(1.0, _finite(command.get("strafe", 0.0))))
            direction = self._player_direction(
                actor, command, forward if forward or strafe else 1.0, strafe,
            )
            actor._last_player_input_at = float(self.game.elapsed)
            mode, reason = vertical_traversal.launch(
                self.game, actor, direction, wall_only=command.get("wall_only") is True,
            )
            ready=max(0.,float(getattr(actor,"_traverse_ready_at",0.))-float(self.game.elapsed))
            if mode is None:
                return {
                    "ok": False,
                    "command": kind,
                    "actor": actor.identifier,
                    "reason": reason,
                    "cooldown_remaining": ready,
                }
            return {
                "ok": True,
                "command": kind,
                "actor": actor.identifier,
                "mode": mode,
                "cooldown_remaining": ready,
                "traverse": self._traverse_telemetry(actor),
            }
        if kind == "rct_ct_recovery":
            actor = self._actor(str(command.get("actor_id", ""))) or self._duelist(
                shinjuku_duel.GOJO_PRESET
            )
            if actor is None:
                raise ValueError("player actor unavailable")
            burnout_left = float(getattr(actor, "domain_burnout", 0.0))
            if burnout_left <= 0.0:
                return {"ok": False, "reason": "no_burnout"}
            actor.domain_burnout = 0.0
            actor.hp = max(1.0, float(actor.hp) - 55.0)
            self.director._emit_cue("rct_heal", preset=actor.preset)
            self.event_feed.append({"t": round(float(self.game.elapsed), 2), "text": "反转术式·大脑烧毁修复！五条悟强行解除术式熔断（代价 -55 HP）！"})
            return {"ok": True, "actor": actor.identifier, "burnout_cleared": True}
        if kind == "set_replay_dummy":
            actor = self._duelist(shinjuku_duel.SUKUNA_PRESET)
            if actor is None:
                return {"ok": False, "reason": "target_unavailable"}
            player = self._duelist(shinjuku_duel.GOJO_PRESET)
            active = bool(command.get("active", False))
            if active:
                for frozen in (player, actor):
                    if frozen is None:
                        continue
                    if not hasattr(frozen, "_replay_saved_controller"):
                        frozen._replay_saved_controller = getattr(frozen, "combat_controller", None)
                    frozen.combat_controller = None
                    frozen.ai_telegraph = 0.0
                    frozen.ai_pending_skill = ""
                    frozen._player_attack_cd = 0.0
                    frozen._replay_frozen = True
                actor._player_controlled = True
                actor._test_dummy = True
                if player is not None:
                    player._player_controlled = True
                    player._last_player_input_at = 1.0e9
            else:
                actor.combat_controller = getattr(actor, "_replay_saved_controller", None)
                actor._replay_saved_controller = None
                actor._player_controlled = False
                actor._test_dummy = False
                actor._replay_frozen = False
            return {"ok": True, "actor": actor.identifier, "dummy": active}
        if kind == "destroy_replay_facade":
            if not any(getattr(a, "_replay_frozen", False) for a in self.game.roster.actors.values()):
                return {"ok": False, "reason": "replay_only"}
            radius_limit = 10.0 if self.scene_id == "skill_test_range" else 3.0
            radius = max(0.2, min(radius_limit, _finite(command.get("radius", 1.0))))
            destroyed = 0
            points = []
            for raw in list(command.get("points", ()))[:12]:
                if not isinstance(raw, (list, tuple)) or len(raw) != 3:
                    continue
                point = tuple(_finite(value) for value in raw)
                points.append([round(value, 3) for value in point])
                destroyed += scene_destruction.destroy(
                    self.game, "erase", point, radius,
                    deform_ground=False, check_collapse=False,
                )
            return {
                "ok": bool(points),
                "points": points,
                "destroyed": int(destroyed),
                "replay_only": True,
            }
        if kind == "player_attack":
            if self.scene_id == "skill_test_range":
                return {"ok": False, "reason": "training_range_no_combat"}
            actor = self._actor(str(command.get("actor_id", ""))) or self._duelist(
                shinjuku_duel.GOJO_PRESET
            )
            if actor is None:
                raise ValueError("player actor unavailable")
            actor._last_player_input_at = float(self.game.elapsed)
            if actor.identifier in self._slash_holds:
                return {"ok": False, "reason": "cast_busy"}
            loadout = getattr(actor, "_vector_loadout", None)
            if loadout is not None and loadout.get("LMB"):
                return self._cast_loadout_slot(actor, "LMB")
            opponent = self._opponent(actor)
            if opponent is None:
                self._show_player_whiff(actor)
                return {"ok": False, "reason": "no target"}
            approach_start = [
                float(actor.anchor[0]), float(actor.base_y), float(actor.anchor[1]),
            ]
            target_before = [
                float(opponent.anchor[0]), float(opponent.base_y), float(opponent.anchor[1]),
            ]
            dx = opponent.anchor[0] - actor.anchor[0]
            dz = opponent.anchor[1] - actor.anchor[1]
            dist = math.hypot(dx, dz)
            if command.get("yaw") is not None:
                attack_x, attack_z = self._player_direction(actor, command, 1.0, 0.0)
            else:
                attack_x, attack_z = dx, dz
            attack_length = math.hypot(attack_x, attack_z)
            if attack_length < 1e-5:
                self._show_player_whiff(actor)
                return {"ok": False, "reason": "invalid_attack_direction"}
            attack_dir = (attack_x / attack_length, attack_z / attack_length)
            pitch = _finite(command.get("pitch", 0.0)) if command.get("yaw") is not None else 0.0
            eye_y = float(actor.base_y) + 0.85
            dy_to_target = float(opponent.base_y) - eye_y
            dy = abs(float(actor.base_y) - float(opponent.base_y))
            if dy > 3.0:
                self._show_player_whiff(actor)
                return {"ok": False, "reason": "target_out_of_reach"}
            target_distance_3d = math.sqrt(dx * dx + dy_to_target * dy_to_target + dz * dz)
            aim_y = math.sin(pitch)
            horizontal_cos = math.cos(pitch)
            facing_cos = (
                (dx * attack_dir[0] * horizontal_cos + dy_to_target * aim_y
                 + dz * attack_dir[1] * horizontal_cos) / target_distance_3d
                if target_distance_3d > 1e-5 else 1.0
            )
            if facing_cos < math.cos(math.radians(55.0)):
                self._show_player_whiff(actor)
                return {
                    "ok": False,
                    "reason": "miss",
                    "attack_dir": [round(attack_dir[0], 6), round(attack_dir[1], 6)],
                    "target": opponent.identifier,
                }
            dash_blocked = False
            # The normal attack can close horizontal distance, not teleport
            # through a wall or to an opponent on a different floor.
            if command.get("view") != "first_person" and 3.5 < dist <= 18.0:
                old_p = (float(actor.anchor[0]), float(actor.base_y) + 1.8, float(actor.anchor[1]))
                ratio = (dist - 2.4) / dist
                dash_blocked = self._move_player(actor, dx * ratio, dz * ratio)
                new_p = (float(actor.anchor[0]), float(actor.base_y) + 1.8, float(actor.anchor[1]))
                if math.dist(old_p, new_p) > 0.05:
                    self.director._spawn_dash_trail(actor, old_p, new_p)
                    self.director._emit_cue("shunpo", preset=actor.preset)
            if _distance(actor.anchor, opponent.anchor) > 3.5:
                self._show_player_whiff(actor)
                return {"ok": False, "reason": "path_blocked" if dash_blocked else "target_out_of_reach"}
            # A close opponent can still be separated by a thin wall.
            _, obstructed = self._player_sweep(actor).resolve(actor.anchor, opponent.anchor)
            if obstructed:
                self._show_player_whiff(actor)
                return {"ok": False, "reason": "path_blocked"}

            target_radius = world_game.PLAYER_RADIUS * max(1.0, float(opponent.size))
            hit_pos = (
                float(opponent.anchor[0]) - attack_dir[0] * target_radius,
                float(opponent.base_y) + 2.2,
                float(opponent.anchor[1]) - attack_dir[1] * target_radius,
            )
            result = melee_combos.execute_melee_attack(
                self,
                actor,
                opponent,
                hit_pos,
                attack_dir=attack_dir,
            )
            result.update({
                "approach_start": [round(value, 3) for value in approach_start],
                "punch_origin": [
                    round(float(actor.anchor[0]), 3),
                    round(float(actor.base_y), 3),
                    round(float(actor.anchor[1]), 3),
                ],
                "target_before": [round(value, 3) for value in target_before],
                "facing_cos": round(float(facing_cos), 4),
                "dash_blocked": dash_blocked,
            })
            self.director._emit_cue(
                "chant_beat", beat=int(result["combo_step"]) - 1, total=4, color="#5cf4ff",
            )
            return result
        if kind == "player_dash":
            actor = self._actor(str(command.get("actor_id", ""))) or self._duelist(
                shinjuku_duel.GOJO_PRESET
            )
            if actor is None:
                raise ValueError("player actor unavailable")
            forward = max(-1.0, min(1.0, _finite(command.get("forward", 1.0))))
            strafe = max(-1.0, min(1.0, _finite(command.get("strafe", 0.0))))
            blocked = self._player_blink(actor, command, forward, strafe)
            return {"ok": True, "pos": [actor.anchor[0], actor.anchor[1]], "blocked": blocked}
        raise ValueError("unknown command")

    def apply_prompt(self, prompt: str):
        text = prompt.lower()
        explicit_domain = ("domain clash" in text
                           or ("领域" in text and any(word in text for word in ("对拼", "对冲", "对波"))))
        explicit_building_hole = (any(word in text for word in ("黑洞", "black hole", "black-hole"))
                                  and any(word in text for word in ("楼", "建筑", "building", "skyscraper", "tower")))
        # Named building singularities use the same physical path as the cast
        # button, and explicit domain rules belong to DomainManager.
        live_compiled = (None if explicit_domain or explicit_building_hole
                         else self.vector_compiler.compile_and_dispatch(self, prompt))
        if live_compiled is not None and live_compiled.get("handled"):
            return {
                "ok": True,
                "provider": "ASCAI-SIMD-VECTOR",
                "summary": live_compiled["compiled"].get("title", prompt),
                "program": live_compiled["compiled"],
                "effects": [live_compiled["compiled"]],
            }
        compiled = prompt_rule_compiler.compile_prompt(
            f"{prompt} domain clash" if explicit_domain and "对波" not in text and "domain clash" not in text else prompt,
            llm_provider=RULE_LLM_PROVIDER,
        )
        default_actor = self._duelist(shinjuku_duel.GOJO_PRESET)
        effects = []
        for action in compiled.program["actions"]:
            kind = action["type"]
            if kind == "domain_clash":
                ok = self._cast_domain_war()
                if default_actor is not None:
                    self.director.start_chant(self, default_actor, "unlimited_void")
                effects.append({"type": kind, "ok": ok})
                continue
            actor = self._duelist(shinjuku_duel.SUKUNA_PRESET) if action.get("actor") == "sukuna" else default_actor
            if action.get("actor") == "mahoraga":
                actor = self._actor("mahoraga") or actor
            if actor is None:
                effects.append({"type": kind, "ok": False, "reason": "actor unavailable"})
                continue
            if kind == "set_actor_scale":
                actor.size = float(action["scale"])
                effects.append({"type": kind, "actor": actor.identifier, "scale": actor.size})
            elif kind == "set_gravity":
                scale = float(action["scale"])
                self.game.gravity_scale = scale
                actor.vector_mode = "gravity_crush" if scale < 1.0 else "vortex_lift"
                actor.vector_strength = max(0.25, min(8.0, abs(scale) or 0.25))
                actor.vector_anchor = actor.center()
                actor.vector_control_remaining = 2.4
                effects.append({"type": kind, "actor": actor.identifier, "scale": scale})
            elif kind == "set_time_scale":
                self.game.time_scale = float(action["scale"])
                effects.append({"type": kind, "scale": self.game.time_scale})
            elif kind == "set_invincible":
                seconds = float(action["seconds"])
                self.invincible_until[actor.identifier] = self.game.elapsed + seconds
                effects.append({"type": kind, "actor": actor.identifier, "seconds": seconds})
            elif kind == "heal":
                before = actor.hp
                actor.hp = min(actor.max_hp, actor.hp + actor.max_hp * float(action["fraction"]))
                effects.append(
                    {
                        "type": kind,
                        "actor": actor.identifier,
                        "healed": round(actor.hp - before, 2),
                    }
                )
            elif kind == "spawn_black_hole":
                effects.append({"type": kind, "target": self._cast_building_black_hole(action["radius"])})
            elif kind == "spawn_actor":
                spawned = self._spawn_rule_actor(action["preset"], action.get("faction", "sukuna"))
                effects.append(
                    {
                        "type": kind,
                        "preset": action["preset"],
                        "ok": spawned is not None,
                    }
                )
            elif kind == "cast_skill":
                skill = action["skill"]
                if skill in DOMAIN_SKILLS:
                    ok = self._open_domain(actor, skill) is not None
                elif skill == "world_cutting_slash" and not self._world_slash_ready(actor):
                    ok = False
                elif skill in anime_director.CHANT_LIBRARY:
                    ok = self.director.start_chant(self, actor, skill)
                else:
                    ok = self._spawn_skill(actor, skill)
                effects.append({"type": kind, "skill": skill, "ok": ok})
            elif kind == "force_phase":
                phase = int(action["phase"])
                target = self._duelist(shinjuku_duel.SUKUNA_PRESET)
                if target is not None:
                    target.hp = min(
                        target.hp,
                        target.max_hp * (0.60 if phase == 3 else 0.34),
                    )
                self.game.battle_phase = phase
                effects.append({"type": kind, "phase": phase})
        self.game._set_message(compiled.summary, 4.0)
        return {
            "ok": True,
            "rule": compiled.program,
            "provider": compiled.provider,
            "message": compiled.summary,
            "effects": effects,
        }

    def _spawn_rule_actor(self, preset: str, faction: str):
        if any(
            actor.preset == preset
            and actor.alive
            and actor.roster_visible
            and actor.faction == ("team_b" if faction == "sukuna" else "team_a")
            for actor in self.game.roster.actors.values()
        ):
            return None
        ax, az = self.game.world.shrine
        spawn = world_runtime.basic_spawn(
            preset,
            anchor=(ax + 5.0, az + 5.0),
            faction="team_b" if faction == "sukuna" else "team_a",
        )
        actor = self.game.roster._create_dynamic_actor(spawn)
        if actor is None:
            return None
        self.game.roster._apply_spawn_stats(actor, spawn)
        self.game.roster.actors[actor.identifier] = actor
        return actor


app = FastAPI(title="Anime Arena", docs_url=None, redoc_url=None)

_active_server: uvicorn.Server | None = None
_auto_shutdown_enabled: bool = False
_auto_shutdown_grace_sec: float = 2.5
_active_ws_count: int = 0
_shutdown_task: asyncio.Task | None = None


def _cancel_scheduled_shutdown():
    global _shutdown_task
    if _shutdown_task is not None and not _shutdown_task.done():
        _shutdown_task.cancel()
    _shutdown_task = None


def _schedule_auto_shutdown(delay: float | None = None):
    global _shutdown_task
    if not _auto_shutdown_enabled or _active_server is None:
        return
    if _active_ws_count > 0:
        return
    _cancel_scheduled_shutdown()
    wait_s = _auto_shutdown_grace_sec if delay is None else max(0.05, float(delay))

    async def _delayed_exit():
        await asyncio.sleep(wait_s)
        if _active_ws_count == 0 and _active_server is not None:
            print("Frontend closed — shutting down Vector World backend...", flush=True)
            _active_server.should_exit = True
            # Windows failsafe: guarantee port release if uvicorn loop stalls on exit
            def _force_exit():
                time.sleep(1.5)
                if _active_ws_count == 0 and _active_server is not None and _active_server.should_exit:
                    os._exit(0)
            threading.Thread(target=_force_exit, daemon=True).start()

    try:
        loop = asyncio.get_running_loop()
        _shutdown_task = loop.create_task(_delayed_exit())
    except RuntimeError:
        pass


@app.get("/")
async def index():
    return FileResponse(WEB_DIR / "index.html")


@app.post("/api/client-closing")
async def client_closing():
    _schedule_auto_shutdown(delay=1.2)
    return {"ok": True}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    global _active_ws_count
    await websocket.accept()
    _active_ws_count += 1
    _cancel_scheduled_shutdown()
    vector_stream = str(websocket.query_params.get("vector", "")).lower() in (
        "1",
        "true",
        "yes",
    )
    requested_scene = str(websocket.query_params.get("scene", "")).strip()
    scene_id = requested_scene if requested_scene in ALLOWED_SCENES else "shibuya_crossing"
    bridge = ArenaBridge(scene_id)
    try:
        previous = time.perf_counter()
        while True:
            now = time.perf_counter()
            delay = max(0.002, 1.0 / 60.0 - (now - previous))
            try:
                command = await asyncio.wait_for(websocket.receive_json(), timeout=delay)
            except asyncio.TimeoutError:
                command = None
            if command is not None:
                try:
                    response = bridge.apply_command(command)
                    motion_id = command.get("motion_request_id") if isinstance(command, dict) else None
                    if (isinstance(motion_id, str) and motion_id.startswith("fps-")
                            and 5 <= len(motion_id) <= 24 and motion_id[4:].isascii()
                            and motion_id[4:].isdigit()):
                        response = {**response, "motion_request_id": motion_id}
                    await websocket.send_json({"type": "ack", **response})
                except (TypeError, ValueError) as exc:
                    await websocket.send_json(
                        {"type": "error", "message": str(exc)}
                    )
            current = time.perf_counter()
            frame_dt = max(1.0 / 240.0, min(0.08, current - previous))
            previous = current
            bridge.advance(frame_dt)
            if vector_stream:
                vec_bytes = bridge.vector_frame(include_actors=False)
                await websocket.send_json(bridge.public_state())
                if vec_bytes:
                    await websocket.send_bytes(vec_bytes)
            else:
                await websocket.send_json(bridge.public_state())
            await asyncio.sleep(max(0.0, 1.0 / 60.0 - (time.perf_counter() - current)))
    except WebSocketDisconnect:
        pass
    finally:
        bridge.close()
        _active_ws_count = max(0, _active_ws_count - 1)
        if _active_ws_count == 0:
            _schedule_auto_shutdown()


app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")


def _open_arena_page(host: str, port: int):
    if host in ("0.0.0.0", "::"):
        host = "127.0.0.1" if host == "0.0.0.0" else "::1"
    if ":" in host:
        host = f"[{host}]"
    url = f"http://{host}:{port}/"
    try:
        if webbrowser.open(url, new=2):
            return
    except (OSError, webbrowser.Error):
        pass
    print(f"Open this address in your browser: {url}", flush=True)


class _BrowserLaunchServer(uvicorn.Server):
    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        # Open only after this process owns the bound socket. A busy port
        # must not send the user to a different checkout's running server.
        if self.started:
            port = self.servers[0].sockets[0].getsockname()[1]
            threading.Thread(
                target=_open_arena_page, args=(self.config.host, port), daemon=True,
            ).start()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Serve the anime Three.js arena")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open-browser", action="store_true",
                        help="Open the Three.js game after this server has started.")
    parser.add_argument("--no-auto-shutdown", action="store_true",
                        help="Keep backend running after all browser tabs close.")
    args = parser.parse_args(argv)
    config = uvicorn.Config(
        app,
        host=args.host,
        port=args.port,
        log_level="info",
        access_log=False,
    )
    server_class = _BrowserLaunchServer if args.open_browser else uvicorn.Server
    global _active_server, _auto_shutdown_enabled
    _auto_shutdown_enabled = not args.no_auto_shutdown
    server = server_class(config)
    _active_server = server
    try:
        server.run()
    finally:
        _cancel_scheduled_shutdown()
        _active_server = None
        _auto_shutdown_enabled = False


if __name__ == "__main__":
    main()
