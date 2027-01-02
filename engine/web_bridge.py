"""FastAPI/WebSocket bridge for the anime Three.js arena.

The browser owns presentation only. World simulation, combat adjudication,
destruction, skill composition and boss AI remain in the existing Python core.
"""

from __future__ import annotations
from functools import lru_cache

import asyncio
import argparse
from functools import lru_cache
import math
import body_links
import arm_recovery
import os
import struct
import tempfile
import threading
import time
import webbrowser
from collections import deque
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import uvicorn
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import anime_director
import actor_cues
import yuta_combat
import sweep_course
import boss_ai
import combat_feel
import domain_engine
import prompt_rule_compiler
import scene_blueprint
import shibuya_surfaces as surfaces
import scene_destruction
import sound_fx
import vector_surface_relief
import structural_support_rules
import debris_batch
import vec1_environment_delta
from terrain_substrate import TerrainSubstrate
from shibuya_materials_128 import (
    MAT16_CRACK_SHIFT,
    VEC1_FLAG_MAT16,
    classify_shibuya_128_material,
)
from shrine_vector_field import prepare_shrine_index
import scene_blueprint
import skill_scene_interactions as scene_skills
import shinjuku_duel
import skill_ab
import slash_charge
import vector_loadout
import tactical_combat
import vector_rules_100
import llm_vector_compiler
from manual_blue_control import CAST_SECONDS, ManualBlueControl
import shibuya_scramble_battle as scramble
import actor_body_contact
import shibuya_ward_battle as shibuya_ward
from spatial_cells import PackedSpatialCells
from freeze_diag import BackendFreezeDiag
import macro_proxy_promoter
from city_building_registry import (
    BuildingTier,
    CityBuildingRegistry,
    NonDestructibleReason,
)
import web_movement
from vertical_traversal import shift_dash_remaining
import fps_street_parkour as parkour
import web_fps_aim
import world_game
import world_runtime
from domain_engine import void_controlled


ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"
ALLOWED_SCENES = frozenset({sweep_course.SCENE, shibuya_ward.SCENE, scramble.SCENE, "shibuya_crossing", "shibuya_open", "shinjuku_ruins", "shibuya_metropolis", scene_blueprint.TOKYO_SCENE_ID, "tokyo_10km"})
DOMAIN_SKILLS = frozenset({"unlimited_void", "malevolent_shrine"})
PLAYER_CAST_SKILLS = {
    "1": "lapse_blue",
    "2": "reversal_red",
    "3": "unlimited_purple",
    "5": "unlimited_void",
}
RULE_LLM_PROVIDER = None
VEC1_MAGIC = 0x31434556
ENV_MAX_SCALE = 6.0
ACTOR_MAX_SCALE = 1.25
CLEAVE_PLAYER_WINDUP = 0.40


def _void_control_ack(actor, command, **extra):
    return {"ok": False, "reason": "void_control", "command": command,
            "actor": actor.identifier, **extra}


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


_MAT_RULES = (
    (2, ("neon", "sign", "lamp-accent")), (5, ("lit-window",)), (1, ("glass", "window")),
    (6, ("train", "vehicle", "car", "bus")), (7, ("tree", "trunk", "wood", "foliage")),
    (3, ("steel", "girder", "rail", "iron", "lamp-pole")),
)


def _classify_render_material(part: str) -> int:
    low = str(part or "").lower()
    if low in ("road", "path", "ground", "arena-floor"):
        return 4
    return next((mid for mid, keys in _MAT_RULES if any(k in low for k in keys)), 0)


# 12-material urban PBR sweet spot (0..11, 1 byte/voxel on full_env only):
# 0=concrete 1=glass 2=neon/led 3=steel/hvac 4=wet_asphalt 5=storefront
# 6=vehicle 7=foliage 8=ceramic_tile 9=brick 10=granite_sidewalk 11=timber
_TOKYO_MAT_RULES = (
    (10, ("sidewalk", "paver", "curb", "plaza")),
    (4,  ("road", "asphalt", "crosswalk", "arena-floor")),
    (2,  ("neon", "sign", "signal", "lamp-accent", "beacon")),
    (5,  ("lit-window", "storefront", "kiosk", "shop")),
    (1,  ("glass", "window")),
    (6,  ("train", "vehicle", "car", "bus")),
    (11, ("timber", "louver", "cedar", "plank")),
    (7,  ("tree", "trunk", "foliage", "park-grass", "wood")),
    (8,  ("ceramic", "tile", "porcelain")),
    (9,  ("brick", "terracotta", "masonry")),
    (3,  ("steel", "girder", "rail", "iron", "hvac", "gantry", "lamp-pole")),
)


@lru_cache(maxsize=256)
def _classify_tokyo_material(part: str) -> int:
    low = str(part or "").lower()
    if low in ("path", "ground"):
        return 10 if low == "path" else 4
    return next((mid for mid, keys in _TOKYO_MAT_RULES if any(k in low for k in keys)), 0)
# 64-material Tokyo urban PBR palette (0..63 in low 6 bits + 2-bit crack in high bits 6..7 = 1 byte/voxel):
# 0..7   Concrete & Structural     | 8..15  Glass & Water           | 16..23 Neon / LED / Storefront
# 24..31 Metals & Transit          | 32..39 Asphalt, Stone & Ground | 40..47 Ceramic & Facade Tile
# 48..55 Brick, Masonry & Timber   | 56..63 Nature, Parks & Special
@lru_cache(maxsize=2048)
def _classify_tokyo10_material(part: str, color: str = "", variant: int = 0) -> int:
    low = str(part or "").lower()
    col = str(color or "").lower()
    v = variant & 3
    # 56..63 Nature & Parks
    if "park-ground" in low or "lawn" in low or "turf" in low:
        return 60 + (variant & 1)
    if "park-grass" in low:
        return 61 + (variant & 2) // 2
    if "trunk" in low:
        return 59
    if "tree" in low or "foliage" in low:
        return 57 if col.startswith(("#d4", "#e", "#f")) else (58 if "ff" in col else 56)
    # 8..15 Water & Glass
    if "river-water" in low or "water" in low or "canal" in low:
        return 13 + (variant & 1)
    if "glass" in low or "window" in low:
        if "lit-window" in low:
            return 23
        if "roof" in low or "skylight" in low:
            return 11 if "subway" not in low else 12
        return 8 + (variant % 3)
    # 16..23 Neon / LED / Emissive Storefront
    if "storefront" in low or "kiosk" in low or "shop" in low:
        return 23
    if "beacon" in low:
        return 22
    if "lamp-accent" in low:
        return 21
    if "signal" in low:
        return 20
    if "neon" in low or "sign" in low:
        if col.startswith(("#e8", "#f0", "#ff")):
            return 17 if ("4" in col[3:5] or "3" in col[3:5]) else 18
        if col.startswith(("#4", "#5", "#0", "#7")):
            return 19
        return 16
    # 32..39 Asphalt, Stone & Ground
    if "embankment" in low:
        return 37
    if "stone" in low or "ashlar" in low or "granite-wall" in low or "shrine" in low:
        return 36
    if low == "path" or "sidewalk" in low or "paver" in low or "curb" in low or "plaza" in low:
        return 38 if col.startswith("#64") else (39 if (variant & 3) == 3 else 35)
    if "road-viaduct" in low:
        return 33
    if low in ("road", "ground") or "asphalt" in low or "crosswalk" in low or "arena-floor" in low:
        return 34 if col.startswith(("#e2", "#cf", "#d", "#f")) else (32 if (variant & 7) else 15)
    # 24..31 Metals & Transit
    if "train" in low:
        return 30
    if "vehicle" in low or "car" in low or "bus" in low:
        return 31
    if "viaduct-rail" in low:
        return 29
    if "aluminum" in low or "titanium" in low or "cocoon" in low:
        return 27 + (variant & 1)
    if "hvac" in low:
        return 25
    if "gantry" in low or "lamp-pole" in low:
        return 26
    if "steel" in low or "girder" in low or "rail" in low or "iron" in low:
        return 24
    # 40..47 Ceramic & Facade Tile
    if "ceramic" in low or "tile" in low or "porcelain" in low:
        return 40 + (variant & 7)
    # 48..55 Brick, Masonry & Timber
    if "timber" in low or "louver" in low or "cedar" in low or "plank" in low or "wood" in low:
        return 52 + v
    if "brick" in low or "terracotta" in low or "masonry" in low:
        return 48 + v
    # 0..7 Concrete & Structural
    if "viaduct-deck" in low:
        return 3
    if "viaduct-pier" in low or "pillar" in low:
        return 4
    if "roof" in low:
        return 5
    if "subway" in low:
        return 6
    return (variant & 3) if v < 3 else 7


def _bridge_locked(fn):
    """Serialize concurrent access to an ArenaBridge and its Numba/NumPy state."""
    def _wrapped(self, *args, **kwargs):
        with self._state_lock:
            return fn(self, *args, **kwargs)
    _wrapped.__name__ = fn.__name__
    _wrapped.__doc__ = fn.__doc__
    return _wrapped


def _actor_scale_bytes(actor, valid_bounds, active_mask):
    """Keep per-glyph scale metadata aligned with the filtered actor positions."""
    for field in ("glyph_scale_bytes", "glyph_voxel_sizes"):
        raw = getattr(actor, field, None)
        if raw is None:
            continue
        try:
            values = np.frombuffer(raw, np.uint8) if isinstance(raw, (bytes, bytearray)) else np.asarray(raw)
        except (TypeError, ValueError):
            continue
        if values.shape != valid_bounds.shape or values.dtype.kind not in "iuf":
            continue
        selected = values[valid_bounds][active_mask]
        if not np.isfinite(selected).all():
            continue
        if field == "glyph_voxel_sizes":
            selected = np.rint(np.clip(selected, 0, ACTOR_MAX_SCALE) / ACTOR_MAX_SCALE * 255)
        return np.clip(selected, 1, 255).astype(np.uint32)

    actor_size = max(0.5, min(2.6, float(getattr(actor, "size", 1.0))))
    return np.full(np.count_nonzero(active_mask), round(0.27 * actor_size / ACTOR_MAX_SCALE * 255),
                   dtype=np.uint32)


class ArenaBridge:
    """Own one authoritative duel simulation and serialize its render state."""

    def __init__(self, scene_id: str = "shibuya_crossing", *, materials1024=False, fighter="gojo", pilot=False, furniture_enabled=True, ward_oriented=False, shell_index: bool | None = None, diag: bool | None = None):
        self.ward_oriented = bool(ward_oriented)
        self.shell_index = bool(shibuya_ward.WARD_SHELL_SPATIAL_INDEX.get() if shell_index is None else shell_index)
        self.pilot = pilot
        self.fighter = fighter
        self.materials1024 = materials1024
        self.furniture_enabled = bool(furniture_enabled)
        if scene_id not in ALLOWED_SCENES:
            raise ValueError(f"unsupported scene: {scene_id}")
        self.scene_id = scene_id
        self._state_lock = threading.RLock()
        self.freeze_diag = BackendFreezeDiag(enabled=diag)
        self._last_spatial_index_ms: float = 0.0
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
        self._manual_cleave = {}
        self._manual_cleave_seq = 0
        self._slash_holds = {}
        self._slash_ready_at = {}
        self._manual_blue = ManualBlueControl()
        debris_batch.warmup()
        self._start_game(scene_id)

    def _start_game(self, scene_id: str, *, scene_path=None):
        # Older bookmarks on the current web client open the unified Shibuya map.
        if self.materials1024 and scene_id.startswith("shibuya_") and scene_id not in (scramble.SCENE, shibuya_ward.SCENE):
            scene_id = "tokyo_10km"
        domain_sequence = self.game.domain_manager.event_sequence if self.game is not None else 0
        self.close()
        self._manual_cleave.clear()
        self._slash_holds.clear()
        self._slash_ready_at.clear()
        self._manual_blue.clear()
        self.skill_ab = None
        self.scene_id = scene_id
        runtime_root = ROOT / "tmp"
        runtime_root.mkdir(exist_ok=True)
        self._runtime = tempfile.TemporaryDirectory(
            prefix="anime-threejs-",
            dir=str(runtime_root),
        )
        self.course = None
        duel = sweep_course.FIGHTER if scene_id == sweep_course.SCENE else (
            "yuta" if self.fighter == "yuta" else "shinjuku")
        token = shibuya_ward.WARD_ORIENTED_LAYOUT.set(True) if self.ward_oriented else None
        shell_token = shibuya_ward.WARD_SHELL_SPATIAL_INDEX.set(self.shell_index)
        _prev_furn = shibuya_ward.DEFAULT_FURNITURE_ENABLED
        shibuya_ward.DEFAULT_FURNITURE_ENABLED = self.furniture_enabled
        try:
            self.game = world_game.WorldGame(
                120,
                40,
                backend="raster",
                runtime_dir=Path(self._runtime.name),
                scene_id=scene_id,
                scene_path=scene_path,
                duel_preset=duel if scene_path is None else None,
                solid_web_roofs=True,
            )
        finally:
            shibuya_ward.DEFAULT_FURNITURE_ENABLED = _prev_furn
            shibuya_ward.WARD_SHELL_SPATIAL_INDEX.reset(shell_token)
            if token is not None:
                shibuya_ward.WARD_ORIENTED_LAYOUT.reset(token)
        if self.pilot and self.game.duel_preset == "yuta":
            owner = self._duelist(yuta_combat.YUTA)
            if owner is not None:
                owner._player_controlled = True
                owner._last_player_input_at = 0.
        self.game._anime_director = self.director
        self.game._invincible_until = self.invincible_until
        if scene_id == skill_ab.SCENE_ID:
            self.game.spawn_duel_preset("shinjuku", anchors=(skill_ab.CASTER_START, skill_ab.TARGET_START))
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
        _raw_macro = self.game.world.macro_metropolis
        survey_path = os.environ.get("VECTOR_TOKYO_SURVEY")
        if scene_id == "tokyo_10km" and survey_path:
            from tokyo_survey import load_compiled_survey
            _raw_macro = load_compiled_survey(survey_path,
                                              inner_cut=float(self.game.scene_blueprint.extent) + 26)
        self._ward_streamer, self._ward_initial_arrays = shibuya_ward.get_runtime(self.game.world)
        self._ward_clear_pending = self._ward_streamer is None
        self._ward_last_focus_pos = None
        self._ward_snapshot_tick = -1
        self._ward_active_pinned_sig = ()
        if self._ward_streamer is not None:
            self.game.collision.boundary_contains = self._ward_streamer.pack.contains_point
        self._macro_streamer = scene_blueprint.MacroDistrictStreamer(_raw_macro) if _raw_macro else None
        _promo_span = macro_proxy_promoter.get_runtime(self.game.world)
        self._macro_promoter = (
            macro_proxy_promoter.MacroProxyPromoter(_promo_span[0], _promo_span[1])
            if (_promo_span is not None and self._macro_streamer is not None) else None
        )
        self._macro_city_clear_pending = self._macro_streamer is None
        self._last_sent_macro_promoted = None
        self._last_sent_macro_damaged = None
        if self._macro_streamer is not None:
            sx, sz = self.game.world.start
            _extra_pts = [
                (float(a.anchor[0]), float(a.anchor[1]))
                for a in self.game.roster.actors.values()
                if a.alive and getattr(a, "roster_visible", True)
            ]
            _, _init_cols = self._macro_streamer.initial_payload(
                sx, sz, world_game.BoxCollider, extra_points=_extra_pts
            )
            self.game.collision.set_streamed_colliders(_init_cols, district=self._macro_streamer)
        else:
            self.game.collision.set_streamed_colliders(())
        if self._ward_streamer is not None:
            self._apply_ward_arrays(self._ward_initial_arrays, rebuild_world=False)
        elif self.game.rasterizer is not None:
            self.game.collision.vector_buildings = web_movement.VectorBuildings(
                self.game, self._building_geometry, self._vector_half_sizes,
            )
            self.game.collision.vector_buildings.movement_solid = self._vector_solid
            if self.scene_id in ("tokyo_10km", scramble.SCENE):
                # Pay static material classification once during scene load.
                scene_destruction._ensure_state(self.game)
                if self.scene_id == scramble.SCENE:
                    structural_support_rules.prepare_structural_graphs(self.game)
                    scene_destruction.prepare_cohesive_topology(self.game)
                prepare_shrine_index(self.game)
        if getattr(self, '_macro_promoter', None) is not None:
            self._macro_promoter.clear_pool(self)
        self._sync_building_registry()
        if self.game.duel_preset == sweep_course.FIGHTER:
            self.course = sweep_course.Course(self)
            # A stationary training partner keeps the reference start repeatable.
            target = self._duelist(shinjuku_duel.SUKUNA_PRESET)
            target._course_dummy = True
            for trainee in (self.course.fighter, target):
                x,z = trainee.anchor
                trainee.base_y = self.game.collision.support_height(x, 0., z)
            if self.pilot:
                self.course.fighter._player_controlled = True
        self.director.reset()
        self.vector_compiler.reset()

    @_bridge_locked
    def close(self):
        self._walk_intent = None
        self._fresh_walk_received = False
        if self.game is not None:
            try:
                shibuya_ward.release_runtime(self.game.world)
                macro_proxy_promoter.release_runtime(self.game.world)
                self._ward_streamer = self._ward_initial_arrays = None
                self._macro_promoter = None
                self.game.close()
            finally:
                self.game = None
        if self._runtime is not None:
            self._runtime.cleanup()
            self._runtime = None

    @_bridge_locked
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
            props = self.game.scene_blueprint.props
            prop = props[index] if index < len(props) else {"vector_only": True}
            if box.label not in ("skyscraper", "midrise", "pillar", "viaduct", "viaduct-pier", "interior-walk", "interior-decor"):
                continue
            self._building_geometry.append((box, np.arange(geometry.start, geometry.stop, dtype=np.intp)))
            self._buildings.append(
                {
                    "id": f"building-{index}",
                    "kind": box.label,
                    **({"bonded_city": True} if prop.get("structure") == "bonded_shibuya_v1" else {}),
                    **({"vector_only": True} if (
                        prop.get("vector_only") or prop.get("kind") == "viaduct" or prop.get("structure") == "bonded_shibuya_v1"
                    ) else {}),
                    "pos": [round(box.x, 3), 0.0, round(box.z, 3)],
                    "size": [round(box.half_width * 2.0, 3), round(box.height, 3), round(box.half_depth * 2.0, 3)],
                    "base_color": str(prop.get("wall_color", "#29354b")),
                    "glass_color": str(prop.get("glass_color", "#315f89")),
                    "seed": int(prop.get("seed", index * 977 + 31)),
                }
            )

    def _prepare_vector_stream(self):
        self._terrain_substrate = None
        self._vec1_delta_buffers = {}  # Scratch belongs to this stream, not the previous scene.
        self.game._metric_height = self._metric_height()
        rasterizer = self.game.rasterizer
        if rasterizer is None:
            self._vector_env_count = 0
            self._vector_solid = np.zeros(0, dtype=bool)
            self._vector_half_sizes = np.zeros(0, dtype=np.float32)
            self._vector_base_scale = np.zeros(0, dtype=np.uint8)
            self._vector_material = np.zeros(0, dtype=np.uint8)
            self._last_sent_env_crack = None
            self._last_sent_env_pos = np.zeros((0, 3), dtype=np.float32)
            self._last_sent_env_active = np.zeros(0, dtype=bool)
            self._vector_needs_full_env = True
            self._last_env_sig = (0, 0, 0, False)
            self._last_sent_env_crack = np.zeros(0, dtype=np.uint8)
            self._vector_env_destroyed = 0
            self._vector_actor_points = 0
            return
        env_n = min(len(self.game.world.entity.glyphs), len(rasterizer.positions))
        self._vector_env_count = env_n
        if self.scene_id in ("tokyo_10km", scramble.SCENE, shibuya_ward.SCENE):
            self._terrain_substrate = TerrainSubstrate(self.game.world.entity.glyphs, env_n)
        base_pos = rasterizer.positions[:env_n]
        y = base_pos[:, 1]
        is_shinjuku = self.scene_id == "shinjuku_ruins"
        scales = np.full(env_n, 2.15 if is_shinjuku else 2.05, dtype=np.float32)
        scales[y <= 0.5] = 3.98 if self.scene_id == "tokyo_10km" else 2.45
        # Solid cel-shaded architectural vector cubes (core 3.68m, outer 1km LOD 5.85m)
        max_xz = np.maximum(np.abs(base_pos[:, 0]), np.abs(base_pos[:, 2]))
        scales[y > 1.8] = 3.68
        if self.scene_id == "tokyo_10km":
            scales[(y > 1.8) & (max_xz > 160.0)] = 5.85
            # Dense, metric prop grids use their authored pitch at every height.
            # Scope by ownership, not material: a train window is not a tower.
            glyphs = self.game.world.entity.glyphs
            # A decorative arcade gate intentionally has no collider; its
            # authored ranges still carry exact widths into full/delta frames.
            for first, stop, pitch in self.game.world.cell_pitch_ranges:
                scales[first:stop] = pitch
            for geo in self.game.world.prop_geometry:
                if geo.collider.label == "train":
                    scales[geo.start:geo.stop] = scene_blueprint.TRAIN_PITCH
                elif geo.collider.label == "gantry":
                    for i in range(geo.start, geo.stop):
                        scales[i] = (scene_blueprint.SIGNAL_WIDTH if glyphs[i].part == "neon-signal"
                                     else scene_blueprint.GANTRY_PITCH)
        if any(prop.get("kind") == "viaduct" for prop in self.game.scene_blueprint.props):
            from vector_viaduct import sample_width
            glyphs = self.game.world.entity.glyphs
            for box, indexes in self._building_geometry:
                if box.label == "viaduct":
                    for i in indexes:
                        width = sample_width(glyphs[i].part)
                        if width is not None:
                            scales[i] = width
        if self.scene_id in (scramble.SCENE,sweep_course.SCENE):
            for start, stop, pitch in self.game.world.cell_pitch_ranges:
                scales[start:stop] = pitch
        if self.scene_id == "shibuya_open":
            for definition, (_, indexes) in zip(self._buildings, self._building_geometry):
                if definition.get("bonded_city"):
                    scales[indexes] = 3.68  # uniform module width, including buried footing cells
        if self.scene_id == skill_ab.SCENE_ID:
            # Scale the low range columns to their actual compact voxel model;
            # use the same quantization in VEC1 and VectorBuildings collision.
            for _, indices in self._building_geometry:
                scales[indices] = 1.41
        self._vector_base_scale = np.clip(
            np.round((scales / ENV_MAX_SCALE) * 255.0), 1, 255
        ).astype(np.uint8)
        if self.scene_id == scramble.SCENE:
            import impact_subcells
            from building_frames import FrameIndex
            self.game.building_frames = FrameIndex(self.game, self._vector_base_scale * (ENV_MAX_SCALE / 510.))
            self._sent_frame_revision = -1
            self.game.impact_subcells = impact_subcells.ImpactSubcells(self.game, self._vector_base_scale)
        # Match the quantized widths sent to VEC1. The ground remains
        # walkable support rather than an extruded wall, and actor glyphs
        # are not static obstacles.
        self._vector_half_sizes = self._vector_base_scale.astype(np.float32) * (ENV_MAX_SCALE / 510.0)
        self._vector_solid = np.fromiter(
            (glyph.part not in scene_destruction.PROTECTED_PARTS
             for glyph in self.game.world.entity.glyphs[:env_n]),
            dtype=np.bool_, count=env_n,
        )
        tokyo = self.scene_id == scene_blueprint.TOKYO_SCENE_ID
        classify = _classify_tokyo_material if tokyo else _classify_render_material
        self.extended = self.materials1024 and self.scene_id in ("tokyo_10km", scramble.SCENE, shibuya_ward.SCENE)
        self.game._extended_surfaces = self.extended
        mega = self.scene_id in ("tokyo_10km", scramble.SCENE, shibuya_ward.SCENE)
        self._last_sent_env_crack = np.zeros(env_n, dtype=np.uint8) if tokyo or mega else None
        if self.scene_id == shibuya_ward.SCENE:
            _, init_arrs = shibuya_ward.get_runtime(self.game.world)
            self._vector_material = np.zeros(env_n, dtype=np.uint16)
            if init_arrs is not None:
                pn = min(env_n, len(init_arrs["mat"]))
                self._vector_material[:pn] = init_arrs["mat"][:pn]
        elif self.scene_id == scramble.SCENE:
            self._vector_material = scramble.materials(self.game.world, self.game.scene_blueprint.props)[:env_n]
        elif self.extended:
            self._vector_material = surfaces.district_materials(
                self.game.world.entity.glyphs[:env_n], self.game.world.prop_geometry,
                self.game.scene_blueprint.props, _classify_tokyo10_material,
            )
        else:
            self._vector_material = np.fromiter(
                ((classify_shibuya_128_material(
                    glyph.part, glyph.color,
                    (int(glyph.position[0] // 24) * 7 + int(glyph.position[2] // 24) * 13) & 7,
                    fallback_64=_classify_tokyo10_material,
                ) if mega else classify(glyph.part))
                 for glyph in self.game.world.entity.glyphs[:env_n]),
                dtype=np.uint16 if mega else np.uint8, count=env_n,
            )
        self.game._vector_material = self._vector_material
        self.game._orig_vector_material = self._vector_material.copy() if mega else None
        self.game._battle_mat_dirty = set()
        self.game._scorched_colors = None
        for actor in self.game.roster.base_actors.values():
            i = np.asarray(actor.glyph_indexes, dtype=np.intp)
            self._vector_solid[i[i < env_n]] = False
        self._last_sent_env_pos = (
            rasterizer.positions[:env_n] + rasterizer.offsets[:env_n]
        ).astype(np.float32, copy=True)
        self._last_sent_env_active = rasterizer.active[:env_n].copy()
        self._vector_needs_full_env = True
        self._survey_ownership_pending = self.scene_id == scramble.SCENE
        self._vector_env_destroyed = 0
        self._vector_actor_points = 0

    @_bridge_locked
    def vector_frame(self, force_full: bool = False, include_actors: bool = True) -> bytes:
        rasterizer = self.game.rasterizer if self.game is not None else None
        if rasterizer is None or self._vector_env_count <= 0:
            return struct.pack("<6I", VEC1_MAGIC, 0, 0, 0, 0, 0)

        env_n = self._vector_env_count
        wide_materials = self._vector_material.dtype == np.uint16
        crack_shift = surfaces.CRACK_SHIFT if self.extended else (MAT16_CRACK_SHIFT if wide_materials else 4)
        full_env = bool(force_full or self._vector_needs_full_env)
        env_active = rasterizer.active[:env_n]
        env_colors = rasterizer.colors[:env_n]
        dirty = getattr(self.game, "_battle_mat_dirty", None)
        crack = None
        if self._last_sent_env_crack is not None:
            damage = getattr(self.game, "_destruction_damage", None)
            crack = damage[:env_n] if damage is not None else self._last_sent_env_crack
        reserved = 0
        detail = getattr(self.game, "impact_subcells", None)
        if detail is not None:
            env_active, reserved = detail.frame(self.game, env_active, self._vector_material, crack)
        if dirty and not full_env and crack is not None:
            # Invalidate the cached material entries for both delta encoders.
            # 255 is outside the two-bit crack range. Never touch live damage.
            if crack is self._last_sent_env_crack:
                crack = crack.copy()
            self._last_sent_env_crack[np.fromiter(dirty, dtype=np.intp)] = 255
        delta_material = b""
        if full_env:
            env_pos = (rasterizer.positions[:env_n] + rasterizer.offsets[:env_n]).astype(np.float32, copy=False)
            self._vector_needs_full_env = False
            self._survey_ownership_pending = self.scene_id == scramble.SCENE
            if self.scene_id == shibuya_ward.SCENE and force_full:
                self._ward_ownership_pending = True
            self._last_sent_env_pos = env_pos.copy()
            self._last_sent_env_active = env_active.copy()
            if crack is not None:
                self._last_sent_env_crack = crack.copy()
            env_delta_count = env_n
            env_scale_byte = np.where(env_active, self._vector_base_scale, 0).astype(np.uint32)
            env_rgba = (env_colors.astype(np.uint32) & 0x00FFFFFF) | (env_scale_byte << 24)
            offset_sq = np.einsum("ij,ij->i", rasterizer.offsets[:env_n], rasterizer.offsets[:env_n])
            self._vector_env_destroyed = int((~env_active | (offset_sq > 0.04)).sum()) - reserved
            env_parts = (
                np.ascontiguousarray(env_pos, dtype="<f4"),
                np.ascontiguousarray(env_rgba, dtype="<u4"),
            )
        else:
            buffers = getattr(self, "_vec1_delta_buffers", None)
            if buffers is None:
                buffers = {}
                self._vec1_delta_buffers = buffers
            env_delta_count, destroyed_cnt, diff_pos_cnt, env_parts, delta_material = vec1_environment_delta.env_delta_parts(
                rasterizer.positions[:env_n],
                rasterizer.offsets[:env_n],
                env_active,
                env_colors,
                self._vector_base_scale,
                self._last_sent_env_pos,
                self._last_sent_env_active,
                crack,
                self._last_sent_env_crack,
                self._vector_material,
                crack_shift,
                self._vec1_delta_buffers,
            )
            if env_delta_count > 0:
                if detail is not None and detail.used and diff_pos_cnt >= 12:
                    # Newly occupied child slots are not falling buildings.
                    diff_pos_cnt -= int(np.count_nonzero(env_parts[0] >= detail.start))
                self._vector_env_destroyed = destroyed_cnt - reserved
                vre = getattr(self.game, "vector_rule_engine", None)
                if vre is not None and hasattr(vre, "record_rule") and diff_pos_cnt >= 12:
                    vre.record_rule(
                        "R25",
                        f"重力支撑坍塌 · {env_delta_count} 建筑向量实时位移",
                        outcome="collapse",
                        dom=min(9.9, env_delta_count / 100.0),
                        elapsed=float(getattr(self.game, "elapsed", 0.0)),
                        cooldown=1.2,
                    )

        if self._terrain_substrate is not None:
            if full_env:
                self._terrain_substrate.note_full(self.game)
            elif env_delta_count:
                self._terrain_substrate.note(self.game, env_parts[0])

        env_destroyed = self._vector_env_destroyed
        if getattr(self, "_ward_streamer", None) is not None:
            unused = shibuya_ward.ENV_POOL_CAPACITY - self._ward_streamer.used_voxels
            env_destroyed = max(0, env_destroyed - unused)

        # Fast-path: when hybrid 3D rigs render actors and no env vector moved, skip sending empty frames!
        if not include_actors and not full_env and env_delta_count == 0:
            return b""

        # Gather active visible actor vector points only when requested
        actor_count = 0
        actor_parts = ()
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
                valid_bounds = (idx >= 0) & (idx < total_pts)
                idx = idx[valid_bounds]
                if len(idx) == 0:
                    continue
                active_mask = rasterizer.active[idx]
                idx = idx[active_mask]
                if len(idx) == 0:
                    continue
                actor_idx_chunks.append(idx)

                actor_scale_chunks.append(_actor_scale_bytes(actor, valid_bounds, active_mask))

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
                actor_parts = (actor_pos, actor_rgba)

        self._vector_actor_points = actor_count
        has_materials = full_env and (wide_materials or self.scene_id in ("shibuya_metropolis", scene_blueprint.TOKYO_SCENE_ID))
        has_mat16 = (has_materials or bool(delta_material)) and wide_materials
        flags = (
            (1 if full_env else 0)
            | (2 if include_actors else 0)
            | (4 if has_materials else 0)
            | (8 if delta_material else 0)
            | (VEC1_FLAG_MAT16 if has_mat16 else 0)
            | (surfaces.FLAG_MAT1024 if self.extended and has_mat16 else 0)
        )
        header = struct.pack(
            "<6I",
            VEC1_MAGIC,
            flags,
            env_n,
            env_delta_count,
            actor_count,
            env_destroyed,
        )
        material_payload = delta_material
        if has_materials:
            material_payload = vec1_environment_delta.material_payload(self._vector_material, crack, crack_shift)
        if dirty:
            dirty.clear()
        # Consume the contiguous columns while holding the bridge lock. Only
        # the finished immutable bytes leave this stream, never borrowed views.
        return b"".join((header, *env_parts, *actor_parts, material_payload))

    def _actor_pose(self, actor) -> str:
        if self.skill_ab is not None:
            if actor is self.skill_ab.caster and self.skill_ab.phase == "windup":
                return "windup"
            if actor is self.skill_ab.target and float(getattr(actor, "_recoil_timer", 0.0)) > 0.0:
                return "hit"
        if void_controlled(actor) or actor.time_lock_remaining > 0.0 or actor.freeze_remaining > 0.0:
            return "stun"
        if getattr(actor, "_tactical_state", "") == "evade_lateral" and float(getattr(actor, "_tactical_active_timer", 0.0)) > 0.0:
            return "dash"
        if float(getattr(actor, "_recoil_timer", 0.0)) > 0.0 and float(getattr(actor, "_last_hit_damage", 0.0)) >= 35.0:
            return "hit_heavy"
        if actor.stagger_remaining > 0.0 or float(getattr(actor, "_recoil_timer", 0.0)) > 0.0:
            return "hit"
        if actor.ai_telegraph > 0.0:
            return "windup"
        if (getattr(actor, "_duel_roof_route", None) is not None
                and getattr(actor, "_shift_mode", "normal") == "climb"):
            return "climb"
        if float(getattr(actor, "_jump_vy", 0.0)) > 0.0:
            return "jump"
        if float(getattr(actor, "_dodge_timer", 0.0)) > 0.0:
            return "dash"
        if float(getattr(actor, "_strike_timer", 0.0)) > 0.0:
            return f"combo_{int(getattr(actor, '_combo_step', 0)) % 3}"
        previous = self.previous_positions.get(actor.identifier)
        if previous is not None and _distance(previous, actor.anchor) > 0.012:
            return "run"
        return "idle"

    def _actor_yaw(self, actor, opponent) -> float:
        if self.skill_ab is not None and actor is self.skill_ab.caster:
            return math.pi  # Face the locked range axis (-Z), not the flank target.
        route = getattr(actor, "_duel_roof_route", None)
        if (route is not None and not getattr(actor, "_player_controlled", False)
                and getattr(actor, "_shift_mode", "normal") == "climb"):
            return math.atan2(*route.inward)
        if opponent is None:
            return 0.0
        dx = opponent.anchor[0] - actor.anchor[0]
        dz = opponent.anchor[1] - actor.anchor[1]
        return math.atan2(dx, dz)

    def _metric_height(self):
        blueprint = self.game.scene_blueprint
        return blueprint.human_body_height if blueprint.unit_system == "metre" else None

    def _metric_scene(self):
        return self._metric_height() is not None

    def _body_dims(self, actor):
        return web_fps_aim.dims(actor, metric_height=self._metric_height())

    def _fps_aim(self, actor, command):
        return web_fps_aim.from_input(actor, command, metric_height=self._metric_height())
    _fps_trace = web_fps_aim.trace

    def _player_direction(self, actor, command, forward, strafe):
        camera_relative = command.get("yaw") is not None
        yaw = (_finite(command["yaw"]) if camera_relative
               else self._actor_yaw(actor, self._opponent(actor)))
        sign = -1.0 if camera_relative else 1.0
        sin, cos = math.sin(yaw), math.cos(yaw)
        return sign * sin * forward + cos * strafe, sign * cos * forward - sin * strafe

    def _player_sweep(self, actor):
        _, height, radius = self._body_dims(actor)
        metric = self._metric_scene()
        return web_movement.PlayerSweep(
            self.game, actor, self._vector_solid, self._vector_half_sizes,
            radius if metric else world_game.PLAYER_RADIUS * max(1.0, float(actor.size)),
            body_height=height if metric else None,
        )

    def _move_player(self, actor, dx, dz, *, slide=False):
        start = tuple(map(float, actor.anchor))
        bound = max(
            float(getattr(self.game.scene_blueprint, "extent", 110.0)),
            float(getattr(self.game.collision, "playable_radius", 110.0)),
        )
        end = (max(-bound, min(bound, start[0] + dx)),
               max(-bound, min(bound, start[1] + dz)))
        sweep = self._player_sweep(actor)
        if getattr(actor, "_player_controlled", False):
            landing, blocked = actor_body_contact.resolve_player(
                self.game, actor, start, end, sweep, slide=slide)
        else:
            landing, blocked = sweep.resolve(start, end, slide=slide)
        if math.dist(start, landing) > 1e-6:
            actor.anchor = landing
            rasterizer = self.game.rasterizer
            if rasterizer is not None and len(actor.glyph_indexes):
                idx = np.asarray(actor.glyph_indexes, dtype=np.intp)
                idx = idx[idx < len(rasterizer.offsets)]
                rasterizer.offsets[idx, 0] += landing[0] - start[0]
                rasterizer.offsets[idx, 2] += landing[1] - start[1]
            self._sync_macro_streamer()
        return blocked

    def _stop_walk(self, actor, *, cancel_shift=False):
        if hasattr(actor, "_parkour_jump_buffer_until"):
            import parkour_momentum
            parkour_momentum.cancel_pending_input(actor)
        if self._walk_intent is not None and self._walk_intent[0] is actor:
            self._walk_intent = None
        if cancel_shift:
            actor._parkour = None
            actor._shift_down_at = None
            actor._shift_mode = "normal"

    def _advance_walk(self, dt, real_dt):
        """Live clients refresh intent every 45 ms. Never bank stale movement."""
        if self._walk_intent is None:
            return
        import vertical_traversal as traversal
        actor, direction, shift, remaining = self._walk_intent
        if (not getattr(actor, "_player_controlled", False) or traversal.immobilized(actor)
                or void_controlled(actor)):
            self._stop_walk(actor, cancel_shift=True)
            return
        if real_dt > remaining or real_dt > .08:
            # Expire motion, not the physical key. Disable climbing immediately
            # (gravity must resume) and never repay missed steps. A fresh held
            # packet can resume the same gesture without a new 180 ms delay.
            self._stop_walk(actor)
            actor._shift_mode = "normal"
            actor._parkour = None
            return
        self._walk_intent = actor, direction, shift, remaining - real_dt
        sprint_only = bool(getattr(actor, "_parkour_controls", False))
        if sprint_only and parkour.advance(self, actor, direction, shift, dt):
            return
        if shift:
            status = traversal.shift_hold(self.game, actor, direction, dt=dt, sprint_only=sprint_only)
            if not status["ok"] or status.get("mode") == "climb":
                return
        speed = traversal.WALK_SPEED
        if getattr(actor, "_shift_mode", "normal") == "sprint":
            speed *= traversal.SPRINT_SPEED_MULT
        if any(direction):
            receipt = getattr(self, "_diag_walk_receipt", None)
            before = tuple(actor.anchor) if receipt and receipt["actor"] == actor.identifier else None
            blocked = self._move_player(actor, *(v * speed * dt for v in direction), slide=True)
            if before is not None:
                receipt["displacement_m"] += math.dist(before, actor.anchor)
            if blocked and self.freeze_diag.enabled:
                self.freeze_diag.note_collision_hit(
                    actor_id=str(actor.identifier),
                    collider=None,  # Sweep reports blocking, not the identity of the collider.
                    blocked=True,
                    pos=(float(actor.anchor[0]), float(getattr(actor, "base_y", 0.0)), float(actor.anchor[1])),
                )

    def _player_blink(self, actor, command, forward, strafe, *, distance=11.5):
        self._stop_walk(actor)
        mag = math.hypot(forward, strafe)
        if mag < 0.01:
            forward, strafe, mag = 1.0, 0.0, 1.0
        vx, vz = self._player_direction(actor, command, forward / mag, strafe / mag)
        old_pos = (float(actor.anchor[0]), float(actor.base_y) + 1.8, float(actor.anchor[1]))
        blocked = self._move_player(actor, vx * distance, vz * distance)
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
            if float(getattr(actor, "domain_burnout", 0.0)) <= 0.0:
                tags.append("无穷")
            if getattr(actor, "_domain_rct_active", False):
                tags.append("RCT")
            if float(getattr(actor, "falling_blossom_remaining", 0.0)) > 0.0:
                tags.append("落花之情")
        if actor.preset == "mahoraga":
            stacks = max(actor.adaptation_stacks.values(), default=0)
            tags.append(f"WHEEL {stacks}/4")
        # domain_clashed is historical (used by duel progression), not live.
        field = self.game.domain_manager.active.get(actor.identifier)
        if field is not None and field.clashing:
            tags.append("CLASH")
        if actor.preset == shinjuku_duel.SUKUNA_PRESET and getattr(actor, "_world_slash_unlocked", False):
            tags.append("WORLD SLASH")
        if actor.ai_pending_skill:
            tags.append(actor.ai_pending_skill.upper().replace("_", " "))
        if void_controlled(actor):
            tags.append("VOID FROZEN")
        elif actor.time_lock_remaining > 0.0 or actor.freeze_remaining > 0.0:
            tags.append("FROZEN")
        if float(getattr(actor, "domain_burnout", 0.0)) > 0.0:
            tags.append(f"术式熔断 {float(actor.domain_burnout):.1f}s")
        t_tag = str(getattr(actor, "_tactical_tag", "") or "")
        if t_tag and (float(getattr(actor, "_tactical_active_timer", 0.0)) > 0.0 or float(getattr(actor, "_tactical_recovery_open", 0.0)) > 0.0):
            tags.append(t_tag)
        if float(getattr(actor, "_black_flash_zone_until", 0.0)) > float(self.game.elapsed):
            tags.append("黑闪ZONE")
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
            manual = self._manual_cleave.get(actor.identifier) if player_controlled else None
            now = float(self.game.elapsed)
            if manual is not None:
                cast_id, _, due = manual[:3]
                skill_windup = {"id": cast_id, "skill": "cleave", "remaining": max(0.0, due - now),
                                "duration": CLEAVE_PLAYER_WINDUP}
            elif not player_controlled and pending_skill and windup_remaining > 0.0:
                cast_count = int(getattr(actor, "ai_cast_count", 0))
                skill_windup = {
                    "id": f"{actor.identifier}:{cast_count}:{pending_skill}",
                    "skill": pending_skill,
                    "remaining": windup_remaining,
                }
                if pending_skill == "cleave":
                    skill_windup["id"] = getattr(actor, "_cleave_ai_windup_id", skill_windup["id"])
                skill_windup["duration"] = (yuta_combat.MOVES[yuta_combat.BEAM][1]
                                            if actor.preset == yuta_combat.YUTA and pending_skill == yuta_combat.BEAM
                                            else boss_ai.resolve_profile(actor).telegraph_time)
            release = getattr(actor, "_cleave_release", None)
            skill_release = boss_ai.cleave_release_state(release, now)
            sources = sorted(getattr(actor, "_void_lock_sources", ()))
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
                    "eye_height": round(self._body_dims(actor)[0], 4),
                    **({"body_height": round(self._body_dims(actor)[1],4),
                        "body_radius": round(self._body_dims(actor)[2],4)} if self._metric_scene() else {}),
                    "pose": self._actor_pose(actor),
                    "hit_flash": round(float(getattr(actor, "_hit_flash", 0.0)), 3),
                    "fps_hit": getattr(actor, "_fps_hit", None),
                    "vertical_speed": round(float(getattr(actor, "_jump_vy", 0.0)), 3),
                    "last_hit_damage": round(float(getattr(actor, "_last_hit_damage", 0.0)), 1),
                    "tags": self._actor_tags(actor),
                    "void_controlled": bool(sources),
                    "void_control": {
                        "active": bool(sources),
                        "sources": sources,
                    },
                    "player_controlled": player_controlled,
                    "skill_windup": skill_windup,
                    "combat_motion": (self.course.cue() if self.course and self.course.fighter is actor
                                      else actor_cues.sample(actor, now, skill_windup, self.director.active_chant)),
                    **({"pair": yuta_combat.status(self.game, actor)} if actor.preset == yuta_combat.YUTA else {}),
                    "slash_charge": self._slash_hold_state(actor),
                    "blue_control": self._manual_blue.state(self, actor.identifier),
                    **({"gojo_technique": self._manual_blue.technique_state(self, actor.identifier)}
                       if actor.preset == shinjuku_duel.GOJO_PRESET else {}),
                    "locomotion_mode": (
                        actor._parkour.mode if player_controlled and getattr(actor, "_parkour", None) else
                        getattr(actor, "_shift_mode", "normal")
                        if getattr(actor, "_shift_mode", "normal") in ("sprint", "climb")
                        else "normal"
                    ),
                    **(
                        {
                            "parkour_wall": (
                                [round(float(actor._parkour.wall[0]), 3), round(float(actor._parkour.wall[1]), 3)]
                                if getattr(actor, "_parkour", None) and actor._parkour.wall is not None
                                else None
                            ),
                            "parkour_speed": round(
                                float(math.hypot(*actor._parkour.velocity))
                                if getattr(actor, "_parkour", None) else 0.0,
                                2,
                            ),
                            "parkour_chain": int(getattr(actor._parkour, "chain", 0)) if getattr(actor, "_parkour", None) else 0,
                            "parkour_event": getattr(actor, "_parkour_event", None),
                        }
                        if player_controlled else {}
                    ),
                    "air_dash_available": not bool(getattr(actor, "_air_dash_used", False)),
                    "dash_cooldown": round(shift_dash_remaining(self.game, actor), 3),
                    "skill_release": skill_release,
                    "domain_burnout": round(float(getattr(actor, "domain_burnout", 0.0)), 2),
                    "domain_status": self.game.domain_manager.actor_status(actor, self.game),
                    "tactical_state": str(getattr(actor, "_tactical_state", "neutral") or "neutral"),
                    "tactical_tag": str(getattr(actor, "_tactical_tag", "") or ""),
                    "power_scale": tactical_combat.actor_power_scale(actor),
                    "body_breaks": sorted(body_links.broken(actor)),
                    "severed_parts": sorted(str(part) for part in getattr(actor, "severed_parts", ())),
                    "falling_blossom": round(float(getattr(actor, "falling_blossom_remaining", 0.0)), 2),
                    **({"blossom_counter_at": round(actor._blossom_counter_at, 6)}
                       if getattr(actor, "falling_blossom_remaining", 0.) > 0.
                       and hasattr(actor, "_blossom_counter_at") else {}),
                    "phase": int(getattr(actor, "phase", 1)),
                    "target": opponent.identifier if opponent is not None else "",
                }
            )
            if actor.preset == shinjuku_duel.GOJO_PRESET and actors[-1]["body_breaks"]:
                actors[-1]["domain_status"]["arm_rct"] = arm_recovery.status(actor)
            duel_intent = getattr(actor, "_duel_intent", None)
            if not player_controlled and isinstance(duel_intent, dict):
                # Publish the server's announced or confirmed phase; the
                # view never decides whether an evade or punish succeeded.
                actors[-1]["duel_intent"] = {
                    key: duel_intent[key]
                    for key in ("id", "kind", "skill", "progress", "origin", "aim", "direction", "released")
                    if key in duel_intent
                }
            if actor.preset == shinjuku_duel.SUKUNA_PRESET:
                actors[-1]["world_slash"] = shinjuku_duel.world_slash_progress(actor, opponent)
            if actor.preset == "mahoraga":
                # Each actor owns its real wheel state. Flinch/animation or an
                # opponent's announced move is not evidence of adaptation.
                actors[-1]["adaptation"] = {
                    "last_family": actor.adaptation_last_family or None,
                    "turn_seq": actor.adaptation_turn_count,
                    **({"repairing": True} if actor.limb_repair and actor.limb_repair.pending else {}),
                    "families": [
                        {"id": family, "stacks": stacks, "immune": family in actor.adaptation_immune}
                        for family, stacks in sorted(actor.adaptation_stacks.items())
                    ],
                }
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

    def _sync_building_registry(self):
        if self.game is None:
            return
        if self._ward_streamer is not None:
            self.game.building_registry = self._ward_streamer.registry
            return
        reg = getattr(self.game, "building_registry", None)
        if not isinstance(reg, CityBuildingRegistry) or reg.scene_id != self.scene_id:
            reg = CityBuildingRegistry(self.scene_id)
            self.game.building_registry = reg
            for idx, (defn, (col, indexes)) in enumerate(zip(self._buildings, self._building_geometry)):
                bid = str(defn.get("id") or f"building-{idx}")
                s_idx = int(indexes[0]) if len(indexes) else -1
                e_idx = int(indexes[-1]) + 1 if len(indexes) else -1
                reg.register_destructible(
                    bid,
                    chunk_key="core",
                    cx=float(col.x),
                    cz=float(col.z),
                    half_w=float(col.half_width),
                    half_d=float(col.half_depth),
                    height=float(col.height),
                    slot_start=s_idx,
                    slot_stop=e_idx,
                    source_key=str(defn.get("kind") or col.label),
                )
        reg.clear_tier(BuildingTier.COLLISION_PROXY)
        base_set = set(id(c) for c in getattr(self.game.collision, "_base_colliders", ()))
        promo = getattr(self, "_macro_promoter", None)
        for col in getattr(self.game.collision, "colliders", ()):
            if id(col) in base_set:
                continue
            bid = macro_proxy_promoter.macro_collider_id(col)
            if promo is not None and promo.is_promoted(bid):
                continue
            reg.register_collision_proxy(
                bid,
                chunk_key="macro",
                cx=float(col.x),
                cz=float(col.z),
                half_w=float(col.half_width),
                half_d=float(col.half_depth),
                height=float(col.height),
                reason=NonDestructibleReason.MACRO_PROXY_UNPROMOTED,
                source_key=str(col.label),
            )

    def _apply_ward_arrays(self, arrs: dict, *, rebuild_world: bool = True):
        game = self.game
        raster = game.rasterizer
        slash = game.slash_system
        env_n = shibuya_ward.ENV_POOL_CAPACITY
        used = arrs["used"]
        if rebuild_world:
            # No moving object, support graph or wave may keep indices into a
            # recycled pool. Restore settled offsets below by stable building id.
            waves = list(game.destruction_waves)
            scene_destruction.reset(game)
            for wave in waves:
                wave.shell_index = None
                game.destruction_waves.append(wave)
            for dom in game.domain_manager.active.values():
                field = getattr(dom, "terrain_field", None)
                if field is not None:
                    field.indices = field.sectors = None
                    field.fatigue.clear()
            slash.reset()
            game._cracked_env_indexes.clear()
            game._battle_mat_dirty.clear()
            prop_geo, cols = [], []
            for idx, (cx, cz, hw, hd, ch, start, stop, label) in enumerate(arrs["colliders_meta"]):
                bc = world_game.BoxCollider(cx, cz, hw, hd, label, height=ch)
                cols.append(bc)
                prop_geo.append(scene_blueprint.PropGeometry(idx, bc, start, stop))
            game.scene_blueprint.props[:] = [{"kind": "survey_shell", "vector_only": True} for _ in prop_geo]
            object.__setattr__(game.world, "prop_geometry", tuple(prop_geo))
            object.__setattr__(game.world, "colliders", tuple(cols))
            game.collision._base_colliders = tuple(cols)
            self._prepare_buildings()
        proxy_cols = [
            world_game.BoxCollider(cx, cz, hw, hd, label, height=ch, footprint=fp)
            for (cx, cz, hw, hd, ch, label, fp) in arrs.get("proxy_colliders_meta", ())
        ]
        game.collision.set_streamed_colliders(proxy_cols)
        raster.positions[:env_n] = arrs["pos"]
        raster.colors[:env_n] = arrs["col"]
        raster.active[:env_n] = arrs["active"]
        raster.offsets[:env_n] = arrs["offsets"]
        self._vector_material[:env_n] = arrs["mat"]
        game._orig_vector_material[:env_n] = arrs["mat"]
        self._vector_base_scale[:env_n] = np.clip(
            np.round(arrs["scl"] * (255.0 / ENV_MAX_SCALE)), 1, 255
        ).astype(np.uint8)
        self._vector_half_sizes[:env_n] = self._vector_base_scale[:env_n].astype(np.float32) * (ENV_MAX_SCALE / 510.0)
        if self.ward_oriented:
            from building_frames import FrameIndex
            ranges=[[p["start"],p["stop"],p["frame_key"]]
                    for p in self._ward_streamer.active_parts if p.get("frame_key")]
            game.building_frames = FrameIndex.from_ranges(self._ward_streamer.pack.frame_bases, ranges,
                                                         self._vector_half_sizes)
            self._ward_frame_pending = True
        # Process the three columns directly instead of reducing one tiny
        # row per slot. Even a subnormal displacement still counts as moved.
        dx, dy, dz = arrs["offsets"].T
        moved = (dx != 0) | (dy != 0) | (dz != 0)
        self._vector_solid[:env_n] = arrs["solid"]
        # This very same index backs movement, aim, roof traversal, strikes
        # and terrain destruction. Do not leave the station hash behind!
        xyz = np.floor(arrs["pos"][:used] / slash.environment_cell_size).astype(np.int32)
        if not isinstance(slash.environment_cells, PackedSpatialCells):
            slash.environment_cells = PackedSpatialCells()
        _t_sp = time.perf_counter()
        slash.environment_cells.build_from_xyz(xyz)
        self._last_spatial_index_ms = (time.perf_counter() - _t_sp) * 1000.0
        slash.claimed[:env_n] = moved
        game.collision.vector_buildings = web_movement.VectorBuildings(
            game, self._building_geometry, self._vector_half_sizes,
        )
        game.collision.vector_buildings.movement_solid = self._vector_solid
        scene_destruction._ensure_state(game)
        game._destruction_claimed[:env_n] = moved | (arrs["solid"] & ~arrs["active"])
        game._destruction_damage[:env_n] = arrs["damage"]
        game._destructible_env_mask[:env_n] = self._ward_streamer.registry.destructible_mask(env_n)
        profiles = [scene_destruction.MATERIAL_PROFILES[scene_destruction.classify_material(part)]
                    for part in shibuya_ward.PART_ID_TO_STR]
        for field, name in ((game._material_min_strength, "min_strength"),
                            (game._material_radius_scale, "radius_scale")):
            field[:env_n] = np.asarray([v[name] for v in profiles])[arrs["pids"]]
        # We already have the exact active structural slots and cell
        # coordinates. Avoid reconstructing them by flattening every bucket.
        ids = np.flatnonzero(arrs["solid"][:used])
        # Gather into axis-major order without an intermediate (N, 3) gather.
        slash._shrine_index = ids, np.stack([axis[ids] for axis in xyz.T])
        self._vector_needs_full_env = True
        self._ward_ownership_pending = not rebuild_world

    def _sync_ward_streamer(self):
        if self._ward_streamer is None or self.game is None:
            return
        focus = next((a for a in self.game.roster.actors.values() if getattr(a, "_player_controlled", False)), None)
        if focus is None:
            focus = next(
                (a for a in self.game.roster.actors.values()
                 if getattr(a, "character_id", None) == "gojo_satoru" or str(a.identifier).startswith("gojo_satoru")),
                None,
            ) or next(iter(self.game.roster.actors.values()), None)
        if focus is None:
            return
        fx, fz = float(focus.anchor[0]), float(focus.anchor[1])
        # Compute velocity for predictive look-ahead preloading
        vx, vz = 0.0, 0.0
        now_t = float(getattr(self.game, "elapsed", 0.0))
        if self._ward_last_focus_pos is not None:
            lx, lz, lt = self._ward_last_focus_pos
            dt_v = max(1e-3, now_t - lt)
            if dt_v <= 0.5:
                vx, vz = (fx - lx) / dt_v, (fz - lz) / dt_v
        self._ward_last_focus_pos = (fx, fz, now_t)
        # Periodically snapshot live destruction so damaged buildings immediately notify ledger/frontend
        if self.tick % 8 == 0 and self._ward_snapshot_tick != self.tick:
            self._ward_snapshot_tick = self.tick
            self._ward_streamer.snapshot_active_destruction(self.game, first_hits_only=True)
        # Pin chunks overlapping active domains (200m) and furnace waves (300m)
        pinned = []
        dm = getattr(self.game, "domain_manager", None)
        if dm is not None:
            for dom in getattr(dm, "active", {}).values():
                c = getattr(dom, "center", None)
                if c is not None:
                    pinned.append((float(c[0]), float(c[2]), float(getattr(dom, "radius", 200.0)) + 40.0))
            for fw in getattr(dm, "_furnace_waves", ()):
                c = getattr(fw, "center", None)
                if c is not None:
                    pinned.append((float(c[0]), float(c[2]), 320.0))
        occupied_pts = tuple(
            (float(a.anchor[0]), float(a.anchor[1]))
            for a in self.game.roster.actors.values()
            if a.alive and getattr(a, "roster_visible", True)
        )
        (cx, cz), desired_keys = self._ward_streamer.compute_desired_battle_keys(
            fx, fz, vx=vx, vz=vz, pinned_points=pinned, occupied_points=occupied_pts
        )
        self._ward_streamer.update_visual_window(cx, cz)
        ax, az = self._ward_streamer.active_center
        pinned_sig = tuple(sorted((round(px / 16.0), round(pz / 16.0), round(pr / 16.0)) for px, pz, pr in pinned))
        pinned_changed = bool(pinned) and pinned_sig != getattr(self, "_ward_active_pinned_sig", ())
        pinned_keys = self._ward_streamer.pinned_battle_keys(pinned)
        pinned_needs_swap = bool(pinned_keys) and any(
            k not in self._ward_streamer.active_battle_keys for k in pinned_keys
        )
        interior_needs_swap = self._ward_streamer.interior_transition_needed(
            fx, fz, occupied_points=occupied_pts
        )
        refocus_exceeded = math.hypot(fx - ax, fz - az) >= shibuya_ward.REFOCUS_METRES
        if pinned_changed or pinned_needs_swap or interior_needs_swap or refocus_exceeded:
            reasons = []
            if pinned_changed:
                reasons.append("pinned_changed")
            if pinned_needs_swap:
                reasons.append("pinned_needs_swap")
            if interior_needs_swap:
                reasons.append("interior_needs_swap")
            if refocus_exceeded:
                reasons.append("refocus_dist")
            _t0 = time.perf_counter()
            self._ward_streamer.snapshot_active_destruction(self.game)
            _t1 = time.perf_counter()
            arrs = self._ward_streamer.build_active_arrays(
                desired_keys, fx, fz, pinned_points=pinned, occupied_points=occupied_pts
            )
            _t2 = time.perf_counter()
            self._apply_ward_arrays(arrs, rebuild_world=True)
            _t3 = time.perf_counter()
            self._ward_active_pinned_sig = pinned_sig
            self.freeze_diag.record_swap(
                tick=self.tick,
                sim_t=float(getattr(self.game, "elapsed", 0.0)),
                swap_count=self._ward_streamer.swap_count,
                reasons=reasons,
                snapshot_ms=(_t1 - _t0) * 1000.0,
                build_arrays_ms=(_t2 - _t1) * 1000.0,
                interior_load_ms=self._ward_streamer.last_interior_load_ms,
                spatial_index_ms=self._last_spatial_index_ms,
                apply_ms=(_t3 - _t2) * 1000.0,
                active_rooms=sorted(self._ward_streamer.active_room_ids),
                occupied_pts=[[round(ox, 2), round(oz, 2)] for ox, oz in occupied_pts],
                focus_pos=[round(fx, 2), round(fz, 2)],
            )
        elif not pinned and getattr(self, "_ward_active_pinned_sig", ()):
            self._ward_active_pinned_sig = ()
            _t0 = time.perf_counter()
            self._ward_streamer.snapshot_active_destruction(self.game)
            _t1 = time.perf_counter()
            arrs = self._ward_streamer.build_active_arrays(
                desired_keys, fx, fz, pinned_points=(), occupied_points=occupied_pts
            )
            _t2 = time.perf_counter()
            self._apply_ward_arrays(arrs, rebuild_world=True)
            _t3 = time.perf_counter()
            self.freeze_diag.record_swap(
                tick=self.tick,
                sim_t=float(getattr(self.game, "elapsed", 0.0)),
                swap_count=self._ward_streamer.swap_count,
                reasons=["pinned_cleared"],
                snapshot_ms=(_t1 - _t0) * 1000.0,
                build_arrays_ms=(_t2 - _t1) * 1000.0,
                interior_load_ms=self._ward_streamer.last_interior_load_ms,
                spatial_index_ms=self._last_spatial_index_ms,
                apply_ms=(_t3 - _t2) * 1000.0,
                active_rooms=sorted(self._ward_streamer.active_room_ids),
                occupied_pts=[[round(ox, 2), round(oz, 2)] for ox, oz in occupied_pts],
                focus_pos=[round(fx, 2), round(fz, 2)],
            )

    def _sync_macro_streamer(self):
        if self._ward_streamer is not None:
            self._sync_ward_streamer()
        if self._macro_streamer is None:
            return
        focus = next((a for a in self.game.roster.actors.values() if getattr(a, "_player_controlled", False)), None)
        if focus is None:
            focus = next(
                (a for a in self.game.roster.actors.values()
                 if getattr(a, "character_id", None) == "gojo_satoru" or str(a.identifier).startswith("gojo_satoru")),
                None,
            ) or next(iter(self.game.roster.actors.values()), None)
        if focus is None:
            return
        extra_pts = [
            (float(a.anchor[0]), float(a.anchor[1]))
            for a in self.game.roster.actors.values()
            if a is not focus and a.alive and getattr(a, "roster_visible", True)
        ]
        _, cols = self._macro_streamer.update_focus(
            float(focus.anchor[0]), float(focus.anchor[1]), world_game.BoxCollider,
            extra_points=extra_pts, emit_delta=False,
        )
        if cols is not None:
            self.game.collision.set_streamed_colliders(cols, district=self._macro_streamer)
            self._sync_building_registry()
        if getattr(self, "_macro_promoter", None) is not None:
            self._macro_promoter.sync_near_focus(self, float(focus.anchor[0]), float(focus.anchor[1]))

    def _consume_macro_update(self, *, force_full=False):
        # Send the shell spans in the JSON paired with every full VEC1,
        # including forced snapshots, scene resets and socket reconnects.
        if self._ward_streamer is not None:
            self._macro_city_clear_pending = False
            self._ward_clear_pending = False
            payload = self._ward_streamer.consume_payload(force_full=getattr(self, "_ward_ownership_pending", False))
            self._ward_ownership_pending = False
            if payload:
                payload["macro_city"] = None
            if self.ward_oriented and (force_full or self._ward_frame_pending):
                payload["building_frames"] = {**self.game.building_frames.manifest(), "children": [],
                                              "layout": "ward-rectangle-v1",
                                              "generation": self._ward_streamer.swap_count}
                self._ward_frame_pending = False
            return payload
        if self.scene_id == scramble.SCENE:
            detail = self.game.impact_subcells
            payload = {}
            if self._survey_ownership_pending:
                self._survey_ownership_pending = False
                self._macro_city_clear_pending = False
                payload.update(macro_city=None, shibuya_ward=None, survey_battle=scramble.ownership(
                    self.game.world, self.game.scene_blueprint))
            if payload or detail.frame_revision != self._sent_frame_revision:
                self._sent_frame_revision = detail.frame_revision
                payload["building_frames"] = {**self.game.building_frames.manifest(),
                                              "children": detail.frame_ranges}
            return payload
        if self._macro_streamer is not None:
            payload = self._macro_streamer.consume_visual(force_full=force_full)
            promo = getattr(self, "_macro_promoter", None)
            if promo is not None:
                cur_hidden = tuple(sorted(set(promo.promoted.keys()) | promo.demolished_ids))
                cur_damaged = promo.demoted_damaged_payload()
                full = payload.get("macro_city") is not None
                if full or cur_hidden != getattr(self, "_last_sent_macro_promoted", None) or cur_damaged != getattr(self, "_last_sent_macro_damaged", None):
                    self._last_sent_macro_promoted = cur_hidden
                    self._last_sent_macro_damaged = cur_damaged
                    payload = dict(payload)
                    payload["macro_promoted"] = list(cur_hidden)
                    payload["macro_damaged"] = cur_damaged
            return payload
        if self._macro_city_clear_pending or getattr(self, "_ward_clear_pending", False):
            self._macro_city_clear_pending = False
            self._ward_clear_pending = False
            return {"macro_city": None, "shibuya_ward": None}
        return {}

    def _serialize_buildings(self):
        return [
            {**definition, "integrity": round(self._building_integrity(indexes), 3)}
            for definition, (_, indexes) in zip(self._buildings, self._building_geometry)
            if not definition.get("vector_only")
        ]

    def _serialize_rigid_blocks(self):
        blocks = []
        for chunk_index, chunk in enumerate(self.game.debris_chunks):
            for block_index, block in enumerate(getattr(chunk, "blocks", ())):
                local = block.local_pts
                if not len(local):
                    continue
                # One voxel has zero centre-to-centre extent regardless
                # of its orientation. Avoid two NumPy reductions per chip
                # in the hot path but keep the exact existing wire size.
                size = ([0.2, 0.2, 0.2] if len(local) == 1 else
                        [round(max(0.2, v), 3) for v in (local.max(axis=0) - local.min(axis=0)).tolist()])
                blocks.append(
                    {
                        "id": f"debris-{chunk_index}-{block_index}",
                        "pos": [round(v, 3) for v in block.centroid.tolist()],
                        "size": size,
                        "velocity": [round(v, 3) for v in block.velocity.tolist()],
                        "spin": [round(v, 3) for v in block.omega.tolist()],
                        "settled": bool(block.settled),
                        "color": "#ff7c63" if chunk.mode in ("blast", "shred") else "#b99cff",
                    }
                )
                # Expose only visible hinge motion. Debris indexes are
                # reused, so the observer deduplicates by world pivot.
                if (self.scene_id == scramble.SCENE and
                        getattr(block, "collapse_phase", "") == "tilting" and
                        block.hinge_pivot is not None):
                    blocks[-1]["tilt_pivot"] = [round(v, 3) for v in block.hinge_pivot.tolist()]
                if len(blocks) == 256:
                    return blocks
        return blocks

    def _serialize_projectiles(self):
        projectiles = []
        for projectile in self.game.combat_feel.projectiles:
            projectiles.append(
                {
                    "id": projectile.identifier,
                    "owner_id": projectile.owner_id,
                    "pos": [round(float(v), 3) for v in projectile.position],
                    "velocity": [round(float(v), 3) for v in projectile.velocity],
                    "trail": [
                        [round(float(axis), 3) for axis in point]
                        for point in projectile.trail
                    ],
                    "skill": projectile.skill_name,
                    "color": projectile.color,
                    "radius": round(float(projectile.radius), 3),
                    **({"world_slash_lock": projectile.slash_lock} if projectile.slash_lock else {}),
                    **({"loadout": projectile.cast_plan.wire(), "loadout_cast_id": projectile.loadout_cast_id} if projectile.cast_plan else {}),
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

    def _serialize_domains(self, seen_cut_pulses=None):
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
            env_cut = None
            if instance.last_environment_cut:
                env_cut = dict(instance.last_environment_cut)
                if seen_cut_pulses is not None:
                    pulse_key = (instance.owner_id, instance.opened_at, int(env_cut.get("pulse", 0)))
                    if pulse_key in seen_cut_pulses:
                        env_cut.pop("segments", None)
                        env_cut.pop("dust_samples", None)
                        env_cut.pop("shatter_samples", None)
                    elif env_cut.get("segments") or env_cut.get("dust_samples") or env_cut.get("shatter_samples"):
                        seen_cut_pulses.add(pulse_key)
            domains.append(
                {
                    "id": instance.spec.domain_id,
                    "display_name": instance.spec.display_name,
                    "tint_rgb": list(instance.spec.tint_rgb),
                    **({"contacts": [ident for ident, at in instance.last_contact_at.items()
                                     if manager._sim_time-at < .16]} if instance.spec.domain_id == yuta_combat.DOMAIN else {}),
                    "type": instance.spec.domain_type,
                    "owner": instance.owner_id,
                    "center": [round(float(v), 3) for v in instance.center],
                    "radius": round(float(instance.spec.radius), 2),
                    "remaining": round(float(instance.remaining), 3),
                    "opened_at": instance.opened_at,
                    "age": round(max(0.0, self.game.elapsed - instance.opened_at), 3),
                    "clash_percent": clash_percent if side else 100,
                    **({"environment_cut": env_cut} if env_cut else {}),
                    "barrier_hp": round(float(instance.barrier_hp), 3),
                    "max_barrier_hp": round(float(instance.max_barrier_hp), 3),
                    "maintain_hp": round(float(instance.maintain_hp), 3),
                    "max_maintain_hp": round(float(instance.max_maintain_hp), 3),
                    "clashing": instance.clashing,
                    "form": instance.spec.form,
                    "side": side,
                    "dust_fuel": round(float(instance.dust_fuel), 1),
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
            if actor.preset in (shinjuku_duel.GOJO_PRESET, shinjuku_duel.SUKUNA_PRESET, yuta_combat.YUTA)
        }
        gojo = duelists.get(shinjuku_duel.GOJO_PRESET) or duelists.get(yuta_combat.YUTA)
        sukuna = duelists.get(shinjuku_duel.SUKUNA_PRESET)
        if gojo is None or sukuna is None:
            return ""
        if not gojo.alive and not sukuna.alive:
            return "DRAW"
        if not gojo.alive:
            return "RYOMEN SUKUNA"
        if not sukuna.alive:
            return "YUTA OKKOTSU" if gojo.preset == yuta_combat.YUTA else "GOJO SATORU"
        return ""

    @_bridge_locked
    def public_state(self, *, seen_cut_pulses=None, force_full=False):
        self._sync_macro_streamer()
        if self.game is None:
            raise RuntimeError("bridge is closed")
        self.tick += 1
        phase = int(getattr(self.game, "battle_phase", 1) or 1)
        label = str(
            getattr(self.game, "battle_phase_label", f"PHASE {phase}")
            or f"PHASE {phase}"
        )
        manager = self.game.domain_manager
        sukuna = None if self.skill_ab is not None else self._duelist(shinjuku_duel.SUKUNA_PRESET)
        shrine_controlled_gojo = any(
            instance.spec.domain_id == "malevolent_shrine"
            and any(
                actor.preset == shinjuku_duel.GOJO_PRESET
                and actor.time_lock_remaining > 0.0
                for actor in self.game.roster.actors.values()
            )
            for instance in manager.active.values()
        )
        ground = (self._terrain_substrate.consume(self.game.collision, force_full=force_full)
                  if self._terrain_substrate is not None else
                  {"full": True, "add": [], "remove": []} if force_full else None)
        return {
            **({"terrain_substrate": ground} if ground else {}),
            "server_time": round(time.time(), 3),
            # These advance with simulation, not wall time. A paid Furnace
            # wave outlives its domain; the domain clock remains valid then.
            "world_time": round(float(self.game.elapsed), 6),
            "domain_time": round(float(manager._sim_time), 6),
            "tick": self.tick,
            "scene_id": self.scene_id,
            "unit_system": "metre" if self._metric_scene() else "legacy",
            "battle_phase": phase,
            "battle_phase_label": label,
            "time_scale": round(float(self.game.time_scale), 3),
            "gravity_scale": round(float(getattr(self.game, "gravity_scale", 1.0)), 3),
            "message": str(self.game.message),
            "winner": self._winner(),
            "actors": self._serialize_actors(),
            "body_remnants": [
                {"id": a.identifier, "preset": a.preset, "body_breaks": sorted(body_links.broken(a))}
                for a in self.game.roster.actors.values() if not a.alive and getattr(a, "body_breaks", None)
                and self.game.elapsed - max(b["at"] for b in a.body_breaks.values()) <= 1.5
            ],
            "skill_ab": self.skill_ab.serialize(self) if self.skill_ab is not None else None,
            "ten_shadows": shinjuku_duel.ten_shadows_status(sukuna, phase, self.game) if sukuna else None,
            "buildings": self._serialize_buildings(),
            **({"course": self.course.status()} if self.course else {}),
            **self._consume_macro_update(force_full=force_full),
            "rigid_blocks": self._serialize_rigid_blocks(),
            "collapse_events": list(getattr(self.game, "_collapse_events", ())),
            "hit_sparks": list(getattr(self.game, "_hit_spark_events", ())),
            "projectiles": self._serialize_projectiles(),
            "world_slash_windup": self._world_slash_windup(),
            "world_slash_events": list(self.game.combat_feel.world_slash_events),
            "skill_contacts": list(self.game.combat_feel.skill_contacts),
            "projectile_events": list(self.game.combat_feel.projectile_events),
            "surface_relief": vector_surface_relief.snapshot(self.game),
            "surface_cuts": combat_feel.surface_cut.visible_marks(self.game.combat_feel.surface_cuts, self.game),
            "loadout_impacts": list(self.game.combat_feel.loadout_impacts),
            "loadout_terminals": list(self.game.combat_feel.loadout_terminals),
            "loadout_catalog": vector_loadout.catalog(),
            "vector_loadouts": {a.identifier: a._vector_loadout.wire()
                                for a in self.game.roster.actors.values()
                                if getattr(a, "_vector_loadout", None) is not None},
            "black_holes": [
                {
                    "center": [round(float(v), 3) for v in field.center],
                    "radius": round(float(field.radius), 3),
                    "strength": round(float(field.strength), 3),
                    "remaining": round(float(field.remaining), 3),
                }
                for field in self.game.black_holes
            ],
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
                if arc.skill not in ("dismantle", "cleave")
            ],
            "domains": self._serialize_domains(seen_cut_pulses=seen_cut_pulses),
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
                    "id": text.sequence,
                    "pos": [round(v, 3) for v in text.origin],
                    "text": text.text,
                    "color": text.color,
                    "remaining": round(text.remaining, 3),
                    "duration": text.duration,
                    **({"target_id": text.target_id} if text.target_id else {}),
                    **({"damage": round(text.damage, 1)} if text.damage > 0.0 else {}),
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
            **({"room_shell_index": {
                "enabled": self._ward_streamer.pack.shell_spatial_index_enabled(),
                "retained_shells": len(self._ward_streamer.pack._closed_interior_shells),
                "indexed_shells": len(self._ward_streamer.pack._interior_shell_index),
                "occupied_candidates": self._ward_streamer.pack.last_occupied_candidates,
                "transition_candidates": self._ward_streamer.last_transition_candidates,
                "evictions": self._ward_streamer.pack.closed_shell_evictions,
                "reloads": self._ward_streamer.pack.closed_shell_reloads,
            }} if self._ward_streamer is not None and self.shell_index else {}),
            "vector_stats": {
                "env_total": self._vector_env_count,
                "env_destroyed": max(0, self._vector_env_destroyed - (
                    shibuya_ward.ENV_POOL_CAPACITY - self._ward_streamer.used_voxels if self._ward_streamer else 0)),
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

    @_bridge_locked
    def advance(self, dt: float):
        walk_received = getattr(self, "_fresh_walk_received", False)
        self._fresh_walk_received = False
        if self.skill_ab is not None:
            self.skill_ab.step(self, max(0.0, min(0.08, float(dt))))
            return
        # The websocket reads input after the delay measured by dt. A fresh
        # walk packet must not expire against time before we received it, or
        # move across that time. At most one normal, collision-swept input step.
        # Without a new packet, keep dropping motion across long clock gaps.
        fresh_sample = 1.0 / 60.0 if walk_received and dt > .08 else None
        if (.08 < dt <= .16 and self.game.time_scale == 1.0
                and any(getattr(a, "_player_controlled", False)
                        for a in self.game.roster.actors.values())):
            if fresh_sample is None:
                self._advance_walk(0., dt)
            dt *= .5
            self._advance_tick(dt, walk_sample=0.)
        self._advance_tick(dt, walk_sample=fresh_sample)

    def _advance_tick(self, dt: float, *, walk_sample=None):
        before = {
            actor.identifier: (actor.hp, actor.dead)
            for actor in self.game.roster.actors.values()
        }
        effective_dt = max(0.0, min(0.08, float(dt) * float(self.game.time_scale)))
        self._sync_macro_streamer()
        real_dt = max(0., float(dt))
        if walk_sample is None:
            self._advance_walk(effective_dt, real_dt)
        elif walk_sample:
            self._advance_walk(min(effective_dt, walk_sample * self.game.time_scale), walk_sample)
        # Input duration is real time, even through slow motion or capped sim
        # ticks. Only simulation time can produce movement.
        self.game._input_elapsed = getattr(self.game, "_input_elapsed", 0.) + real_dt
        self.game.update(effective_dt)
        for _a in self.game.roster.actors.values():
            if getattr(_a, "_hit_flash", 0.0) > 0.0:
                _a._hit_flash = max(0.0, float(_a._hit_flash) - effective_dt)
            if getattr(_a, "_recoil_timer", 0.0) > 0.0:
                _a._recoil_timer = max(0.0, float(_a._recoil_timer) - effective_dt)
        self._advance_manual_cleave()
        if self.course:
            self.course.step()
        if self.game.duel_preset == "yuta":
            yuta_combat.advance(self)
        for actor_id, (_, start) in tuple(self._slash_holds.items()):
            actor = self._actor(actor_id)
            if self._slash_unavailable(actor) or self.game.elapsed - start > slash_charge.EXPIRES_SECONDS:
                self._slash_holds.pop(actor_id, None)
        self._manual_blue.advance(self, effective_dt)
        self.director.step(self, effective_dt)
        if getattr(self.game, "_blue_punch_pulls", None):
            import melee_combos
            melee_combos.step_blue_punch_pulls(self.game, effective_dt)
        coll = getattr(self.game, "collision", None)
        for _a in self.game.roster.actors.values():
            if not _a.alive:
                continue
            _floor = max(-4.5, float(coll.ground_height(*_a.anchor)) if coll is not None else 0.0)
            if float(getattr(_a, "base_y", 0.0)) < _floor - 0.15:
                if coll is not None and getattr(coll, "vector_buildings", None) is not None:
                    x, z = _a.anchor
                    _floor = max(-4.5, min(_floor, coll.support_height(x, _a.base_y, z)))
                    if _a.base_y >= _floor - .15:
                        continue
                _a.base_y = _floor
                _a._jump_vy = 0.0
                _a._traverse_in_air = False
                _a._traverse_drive = 0.0
        self.vector_compiler.step(self, effective_dt)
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

    def _open_domain(self, actor, skill: str, timing_edge=0.0, *, form="standard"):
        # timing_edge remains a compatible argument for old animation producers.
        if void_controlled(actor):
            return None
        spec = domain_engine.get_actor_domain_spec(actor, self.game) if actor is not None else None
        if spec is None or spec.domain_id != skill:
            return None
        return self.game.domain_manager.expand(self.game, actor, spec, form=form)

    def _cast_domain_war(self, *, form="standard", restage=False):
        gojo = self._duelist(shinjuku_duel.GOJO_PRESET)
        sukuna = self._duelist(shinjuku_duel.SUKUNA_PRESET)
        if gojo is None or sukuna is None:
            return False
        if not restage and (void_controlled(gojo) or void_controlled(sukuna)):
            return False
        manager = self.game.domain_manager
        if restage and not (manager.can_expand(gojo) and manager.can_expand(sukuna)):
            # Deliberate user-triggered clash staging clears prior domain/burnout
            # state without resetting HP or erasing terrain destruction.
            manager.reset()
            for actor in (gojo, sukuna):
                actor.domain_burnout = 0.0
                actor._domain_energy_spent = 0.0
                if hasattr(actor, "_void_lock_sources"):
                    actor._void_lock_sources.clear()
        if not (manager.can_expand(gojo) and manager.can_expand(sukuna)):
            return False
        closed = domain_engine.with_barrier_form(domain_engine.get_actor_domain_spec(gojo), form)
        opened = domain_engine.get_actor_domain_spec(sukuna, self.game)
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

    def _advance_manual_cleave(self):
        now = float(self.game.elapsed)
        for owner_id, entry in tuple(self._manual_cleave.items()):
            cast_id, target_id, due = entry[:3]
            sight = entry[3] if len(entry) > 3 else None
            actor = self._actor(owner_id)
            if (actor is None or not actor.alive or not getattr(actor, "_player_controlled", False)
                    or void_controlled(actor)
                    or getattr(actor, "frozen", False) or getattr(actor, "time_lock_remaining", 0) > 0
                    or getattr(actor, "stagger_remaining", 0) > 0 or getattr(actor, "domain_burnout", 0) > 0):
                del self._manual_cleave[owner_id]
                continue
            if now < due:
                continue
            del self._manual_cleave[owner_id]
            boss_ai.mark_cleave_release(self.game, actor, cast_id)
            if sight is not None:
                # The hand moves with the actor; never track a victim after windup.
                eye = (actor.anchor[0], actor.base_y + self._body_dims(actor)[0], actor.anchor[1])
                sight = web_fps_aim.Sight(eye, sight.direction)
                distance, target, wall = self._fps_trace(actor, sight, 3.5)
                if wall:
                    scene_skills.try_touch_surface(self.game, actor, None, aim=sight.point(distance))
            else:
                target = self._actor(target_id)
            if (target is not None and target.alive and target.roster_visible
                    and boss_ai.are_factions_hostile(actor.faction, target.faction)):
                self._spawn_skill(actor, "cleave", target=target, legacy_manual=sight is None)

    def _gojo_technique_denial(self, actor, skill):
        if actor is None or actor.preset != shinjuku_duel.GOJO_PRESET or skill not in CAST_SECONDS:
            return None
        ack = {"ok": False, "actor": actor.identifier, "skill": skill}
        if skill == "lapse_blue" and (
            actor.identifier in self._manual_blue.holds or self._manual_blue._anchor(self, actor.identifier)
        ):
            return {**ack, "reason": "blue_already_in_field"}
        left = self._manual_blue.cooldown(self, actor.identifier, skill)
        if left:
            return {**ack, "reason": "technique_cooldown", "cooldown_remaining": round(left, 2)}
        return None

    def _spawn_skill(self, actor, skill: str, *, aim=None, origin=None, target=None, point_blank=False,
                     legacy_manual=False):
        if skill in ("black_flash", "melee_strike"):
            return False
        if actor is None or void_controlled(actor) or self.game.domain_manager.is_furnace_charging(actor.identifier):
            return False
        if skill == "falling_blossom_emotion":
            return self.game.domain_manager.activate_falling_blossom(self.game, actor)
        if skill == "shrink_domain":
            return self.game.domain_manager.shrink_domain(self.game, actor)
        if skill == "terrain_vault":
            import melee_combos
            return bool(melee_combos.execute_terrain_vault(self, actor, opponent=target).get("ok"))
        opponent = target if target is not None else self._opponent(actor)
        if opponent is None and not (aim is not None and skill in combat_feel.PROJECTILE_VISUALS):
            return False
        if skill in ("summon_mahoraga", "summon_agito"):
            return shinjuku_duel.release_shadow(self.game, actor, skill.removeprefix("summon_"), opponent) is not None
        if skill == "cleave" and not boss_ai.cleave_can_reach(self.game, actor, opponent, legacy_manual=legacy_manual):
            return scene_skills.try_touch_surface(self.game, actor, opponent, aim=aim)
        if skill == "dismantle" and point_blank:
            if not boss_ai.cleave_can_reach(self.game, actor, opponent, legacy_manual=legacy_manual):
                return False
            boss_ai._apply_damage_to_actor(self.game, actor, opponent, skill, boss_ai.resolve_profile(actor),
                                          contact_variant="point_blank")
            actor_cues.release(self.game, actor, skill)
            shinjuku_duel.record_completed_duel_skill(actor, opponent, skill)
            return True
        if skill == "world_cutting_slash" and not self._world_slash_ready(actor):
            return False
        profile = boss_ai.SKILL_DAMAGE_PROFILE.get(
            skill,
            (55.0, "impact", "blast", 6.0, 1.2),
        )
        base_damage, _damage_type, mode, radius, strength = profile
        if skill in combat_feel.PROJECTILE_VISUALS:
            if skill == "fuga_flame":
                shot_point = boss_ai.furnace_cast_point
            elif skill == "dismantle":
                mh = self._metric_height()
                shot_point = lambda a, _mh=mh: boss_ai.slash_release_point(a, metric_height=_mh)
            else:
                shot_point = boss_ai._actor_pos
            self.game.combat_feel.spawn_projectile(
                actor.identifier,
                actor.faction,
                skill,
                origin if origin is not None else shot_point(actor),
                aim if aim is not None else shot_point(opponent),
                fps_metric_height=self._metric_height() if origin is not None else None,
                power=base_damage,
                dest_mode=mode,
                dest_radius=radius,
                strength=strength,
            )
            if skill in ("dismantle", "world_cutting_slash"):
                actor_cues.release(self.game, actor, skill, recovery=.65 if skill == "world_cutting_slash" else .42)
            shinjuku_duel.record_completed_duel_skill(actor, opponent, skill)
            return True
        boss_ai._apply_damage_to_actor(
            self.game,
            actor,
            opponent,
            skill,
            boss_ai.resolve_profile(actor),
        )
        shinjuku_duel.record_completed_duel_skill(actor, opponent, skill)
        return True

    def _cast_loadout_slot(self, actor, slot, *, request_id="", sight=None):
        if self.game.domain_manager.is_furnace_charging(actor.identifier):
            return {"ok": False, "reason": "cast_busy"}
        loadout = getattr(actor, "_vector_loadout", None)
        plan = loadout.get(slot) if loadout is not None else None
        if not plan:
            return {"ok": False, "reason": "empty_slot"}
        opponent = self._opponent(actor)
        if not actor.alive or (sight is None and opponent is None):
            return {"ok": False, "reason": "no_target"}
        if float(getattr(actor, "domain_burnout", 0.0)) > 0.0:
            return {"ok": False, "reason": "ct_burnout"}
        if plan.carrier_id == "world_cutting_slash" and not self._world_slash_ready(actor):
            return {"ok": False, "skill": plan.carrier_id, "reason": "world_slash_locked"}
        damage, _, mode, radius, strength = boss_ai.SKILL_DAMAGE_PROFILE[plan.carrier_id]
        if not loadout.reserve(plan, float(self.game.elapsed)):
            return {"ok": False, "reason": "loadout_resource_or_cooldown"}
        shot_point = boss_ai.furnace_cast_point if plan.carrier_id == "fuga_flame" else boss_ai._actor_pos
        origin, point = (sight.origin, sight.point(100.)) if sight else (shot_point(actor), shot_point(opponent))
        self.game.combat_feel.spawn_cast_plan(actor, plan, origin, point,
                                             power=damage, dest_mode=mode, dest_radius=radius, strength=strength,
                                             request_id=request_id,
                                             fps_metric_height=self._metric_height() if sight else None)
        shinjuku_duel.record_completed_duel_skill(actor, opponent, plan.carrier_id)
        return {"ok": True, "actor": actor.identifier, "skill": plan.carrier_id, "slot": slot}

    def _slash_unavailable(self, actor):
        if actor is None or not actor.alive or actor.preset != shinjuku_duel.SUKUNA_PRESET:
            return "wrong_caster"
        if not getattr(actor, "_player_controlled", False):
            return "not_player_controlled"
        if self.game.domain_manager.is_furnace_charging(actor.identifier):
            return "cast_busy"
        if float(getattr(actor, "domain_burnout", 0.0)) > 0.0:
            return "ct_burnout"
        if (void_controlled(actor) or actor.time_lock_remaining > 0.0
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
        return {"skill": skill, "progress": round(slash_charge.fraction(self.game.elapsed - started), 4),
                "max_seconds": slash_charge.MAX_SECONDS}

    def _handle_slash_charge(self, command):
        skill, phase = command.get("skill", ""), command.get("phase", "")
        result = {"ok": False, "command": "slash_charge", "skill": skill, "phase": phase}
        if not isinstance(skill, str) or skill not in slash_charge.SKILLS or phase not in ("start", "release", "cancel"):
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
            if hold is not None or actor_id in self._manual_cleave:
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
        mh = self._metric_height()
        origin = boss_ai.slash_release_point(actor, metric_height=mh)
        if command.get("yaw") is not None:
            heading = slash_charge.direction(_finite(command["yaw"]), _finite(command.get("pitch")))
        else:
            opponent = self._opponent(actor)
            if opponent is None:
                return {**result, "reason": "no_target", "charge": charge}
            aim = boss_ai.slash_release_point(opponent, metric_height=mh)
            d = math.dist(origin, aim)
            heading = tuple((b - a) / d for a, b in zip(origin, aim)) if d > .001 else (0., 0., -1.)
        feel = self.game.combat_feel
        base, _, mode, radius, strength = boss_ai.SKILL_DAMAGE_PROFILE[skill]
        actor_cues.release(self.game, actor, skill)
        reply = {**result, "ok": True, "charge": round(charge, 4),
                 "direction": [round(v, 4) for v in heading]}
        opponent = self._opponent(actor)
        if opponent is not None:
            shinjuku_duel.record_completed_duel_skill(actor, opponent, skill)
        if skill == "dismantle":
            reach = 38. + 26. * charge
            shot = feel.spawn_projectile(
                actor_id, actor.faction, skill, origin, slash_charge.along(origin, heading, reach),
                power=base * (1. + .85 * charge), dest_mode=mode, dest_radius=radius * (1. + .55 * charge), strength=strength,
            )
            shot.slash_charge = charge
            lanes, shot.slash_width, shot.slash_height = slash_charge.net_lanes(heading, charge)
            shot.slash_lanes = [offset for offset in lanes if not any(offset) or slash_charge.first_solid(
                self.game.collision, origin, tuple(v + o for v, o in zip(origin, offset)),
            ) is None]
            shot.slash_density = len(shot.slash_lanes)
            shot.radius = 1.5 + .9 * charge
            shot.power_scale = 1. + .85 * charge
            shot.remaining = reach / math.sqrt(sum(v * v for v in shot.velocity))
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
        cleave_reach = (3.5 + 1.3 * charge) if mh is not None else (8.4 + 2.6 * charge)
        outcome, target = feel.resolve_charged_slash(
            self.game, actor, skill, origin, slash_charge.along(origin, heading, cleave_reach), charge,
        )
        return {**reply, "outcome": outcome, "target": target}

    @_bridge_locked
    def apply_live_command(self, command: dict):
        """Current playback controls are fixed at the browser transport boundary.

        Direct engine scripts may still replay historical shift/traverse packets,
        but no browser query parameter or client command switches the live rules.
        """
        cmd_type = str(command.get("type", "")).strip()
        if cmd_type == "diag_toggle":
            self.freeze_diag.set_enabled(bool(command.get("enabled", True)))
            if command.get("clear"):
                self.freeze_diag.clear()
            return {"ok": True, "command": "diag_toggle", "enabled": self.freeze_diag.enabled}
        if cmd_type == "diag_dump":
            return {"ok": True, "command": "diag_dump", "diag": self.freeze_diag.dump()}
        self._live_movement_command = True
        try:
            return self.apply_command(command)
        finally:
            self._live_movement_command = False

    def apply_command(self, command: dict):
        live = bool(getattr(self, "_live_movement_command", False))
        if not isinstance(command, dict):
            raise ValueError("command must be an object")
        kind = str(command.get("type") or command.get("command") or "").strip()
        # Defeated actors stay in the roster for fragments and the result.
        # Late input from their old camera must not move or cast as them.
        if kind in ("player_control", "player_attack", "player_dash", "player_shift",
                    "player_traverse", "cast_skill", "cast_loadout", "rct_ct_recovery", "rct_arm_recovery"):
            owner = self._actor(str(command.get("actor_id", "")))
            if owner is not None and not owner.alive:
                ack = {"command": kind, "actor": owner.identifier}
                if kind == "player_control" and command.get("active") is False:
                    owner._player_controlled = False
                    self._manual_blue.holds.pop(owner.identifier, None)
                    self._slash_holds.pop(owner.identifier, None)
                    return {**ack, "ok": True}  # release only, ignore bundled actions
                if not (kind == "player_shift" and command.get("phase") == "cancel"):
                    return {**ack, "ok": False, "reason": "actor_defeated"}
        if kind == "walk_stop":
            actor = self._actor(str(command.get("actor_id", "")))
            if actor is not None:
                self._stop_walk(actor, cancel_shift=True)
            return {"command": kind, "ok": True}
        if kind == "slash_charge":
            return {**self._handle_slash_charge(command), "actor": command.get("actor_id")}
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
        if kind == "reset":
            return self.reset()
        if kind == "switch_scene":
            scene_id = str(command.get("scene_id", ""))
            if scene_id not in ALLOWED_SCENES and not (
                self.skill_ab is not None and scene_id == skill_ab.SCENE_ID
            ):
                raise ValueError("unsupported scene_id")
            if "fighter" in command:
                fighter = str(command.get("fighter") or "gojo").strip().lower()
                if fighter not in ("gojo", "yuta", "relay"):
                    raise ValueError("unsupported fighter")
                self.fighter = fighter
            if "pilot" in command:
                self.pilot = bool(command.get("pilot"))
            return self.reset(scene_id)
        if self.skill_ab is not None:
            return {"ok": False, "command": kind, "reason": "range_uses_locked_cast"}
        if kind == "spawn_actor":
            preset = str(command.get("preset", "")).strip()
            faction = str(command.get("faction", "sukuna") or "sukuna").strip()
            allowed = set(prompt_rule_compiler.ALLOWED_SPAWNS) | set(world_runtime.PRESETS)
            if preset not in allowed:
                return {"ok": False, "command": kind, "reason": "unsupported_preset", "preset": preset}
            spawned = self._spawn_rule_actor(preset, faction)
            if spawned is None:
                return {"ok": False, "command": kind, "reason": "spawn_unavailable", "preset": preset}
            return {
                "ok": True,
                "command": kind,
                "preset": preset,
                "actor": spawned.identifier,
                "faction": spawned.faction,
            }
        if kind == "blue_control":
            return self._manual_blue.handle(self, command)
        if kind == "blue_focus":
            from blue_field import request
            return request(self, str(command.get("actor_id", "")), str(command.get("field_id", "")),
                           str(command.get("mode", "")))
        if kind == "set_loadout":
            actor = self._actor(str(command.get("actor_id", "")))
            if actor is None:
                return {"ok": False, "reason": "actor_unavailable"}
            slot = str(command.get("slot", ""))
            components = command.get("components")
            loadout = getattr(actor, "_vector_loadout", None) or vector_loadout.Loadout()
            try:
                loadout.set_slot(slot, components)
            except (TypeError, ValueError) as exc:
                return {"ok": False, "reason": str(exc)}
            actor._vector_loadout = loadout
            return {"ok": True, "command": kind, "slot": slot, "actor": actor.identifier}
        if kind == "cast_loadout":
            actor = self._actor(str(command.get("actor_id", "")))
            if actor is None:
                return {"ok": False, "reason": "actor_unavailable"}
            if void_controlled(actor):
                return _void_control_ack(actor, kind)
            slot = str(command.get("slot", ""))
            if slot not in ("LMB", "RMB", "1", "2", "3", "4", "5"):
                return {"ok": False, "reason": "unknown_slot"}
            request_id = str(command.get("request_id", ""))
            if len(request_id) > 48 or (request_id and not request_id.replace("-", "").isalnum()):
                return {"ok": False, "reason": "invalid_request_id"}
            return {**self._cast_loadout_slot(actor, slot, request_id=request_id, sight=self._fps_aim(actor, command)), "command": kind}
        if kind == "toggle_slowmo":
            if command.get("restore_only") is True:
                self.game.time_scale = 1.0
                return {"ok": True, "time_scale": 1.0}
            value = self.game.toggle_slow_motion()
            return {"ok": True, "time_scale": value}
        if kind == "domain_clash":
            form = str(command.get("form", "standard"))
            for preset in (shinjuku_duel.GOJO_PRESET, shinjuku_duel.SUKUNA_PRESET):
                actor = self._duelist(preset)
                if void_controlled(actor):
                    return _void_control_ack(actor, kind, form=form)
            ok = self._cast_domain_war(form=form, restage=command.get("restage") is True)
            return {"ok": ok, "form": form, **({} if ok else {"reason": "no_domain_overlap"})}
        if kind == "cast_skill":
            skill = str(command.get("skill", ""))
            if skill in ("black_flash", "melee_strike"):
                return {"ok": False, "skill": skill, "reason": "contact_only"}
            owner_id = str(command.get("actor_id", ""))
            sukuna_skill = skill in ("summon_mahoraga", "summon_agito", "malevolent_shrine", "dismantle", "zero_dismantle", "cleave", "world_cutting_slash")
            preset = shinjuku_duel.SUKUNA_PRESET if sukuna_skill else shinjuku_duel.GOJO_PRESET
            actor = self._actor(owner_id) if owner_id else self._duelist(preset)
            if void_controlled(actor):
                return _void_control_ack(actor, kind, skill=skill)
            if skill in ("dismantle", "zero_dismantle", "cleave", "world_cutting_slash") and (
                actor is None or actor.preset != shinjuku_duel.SUKUNA_PRESET
            ):
                return {"ok": False, "skill": skill, "reason": "wrong_caster"}
            if skill == "zero_dismantle":
                if float(getattr(actor, "domain_burnout", 0.0)) > 0.0:
                    return {"ok": False, "skill": "dismantle", "reason": "ct_burnout"}
                ok = self._spawn_skill(actor, "dismantle", point_blank=True,
                                       legacy_manual=command.get("view") != "first_person")
                return {"ok": ok, "skill": "dismantle", "variant": "point_blank", "actor": actor.identifier,
                        **({} if ok else {"reason": "point_blank_out_of_range"})}
            sight = self._fps_aim(actor, command) if actor is not None else None
            if skill == "world_cutting_slash":
                if not self._world_slash_ready(actor):
                    return {"ok": False, "skill": skill, "reason": "world_slash_locked"}
                return {"ok": self.director.start_chant(self, actor, skill, sight=sight), "skill": skill}
            if skill in DOMAIN_SKILLS:
                instance = self._open_domain(actor, skill, form=str(command.get("form", "standard")))
                state = self.game.domain_manager.actor_status(actor, self.game) if actor else {}
                return {"ok": instance is not None, "skill": skill,
                        **({} if instance else {"reason": state.get("expand_reason") or "domain_unavailable"})}
            if skill == "falling_blossom_emotion":
                ok = self.game.domain_manager.activate_falling_blossom(self.game, actor)
                return {"ok": ok, "skill": skill, "actor": actor.identifier if actor else "", "falling_blossom": round(float(getattr(actor, "falling_blossom_remaining", 0.0)), 2) if actor else 0.0}
            if skill == "shrink_domain":
                ok = self.game.domain_manager.shrink_domain(self.game, actor)
                dom = self.game.domain_manager.active.get(actor.identifier) if actor else None
                return {"ok": ok, "skill": skill, "actor": actor.identifier if actor else "", "barrier_form": getattr(dom.spec, "form", "") if dom is not None else ""}
            if skill == "terrain_vault":
                import melee_combos
                return melee_combos.execute_terrain_vault(self, actor)
            if skill == "black_hole":
                return {"ok": True, "skill": skill, "target": self._cast_building_black_hole()}
            if skill not in boss_ai.SKILL_DAMAGE_PROFILE:
                raise ValueError("unsupported skill")
            denial = self._gojo_technique_denial(actor, skill)
            if denial:
                return denial
            ok = self._spawn_skill(
                actor,
                skill,
                origin=sight.origin if sight is not None else None,
                aim=sight.point(100.0) if sight is not None else None,
                legacy_manual=sight is None,
            )
            if ok and actor.preset == shinjuku_duel.GOJO_PRESET:
                self._manual_blue.commit_cast(self, actor.identifier, skill)
            result = {"ok": ok, "skill": skill}
            if skill in ("cleave", "dismantle"):
                result["actor"] = actor.identifier
                if not ok:
                    result["reason"] = "cleave_out_of_range" if skill == "cleave" else "cast_unavailable"
            return result
        if kind == "prompt_rule":
            # Sandboxed spectator tools stay available. While a client controls
            # a held fighter, however, a rule prompt cannot substitute for a cast.
            actor = next((a for a in self.game.roster.actors.values()
                          if getattr(a, "_player_controlled", False) and void_controlled(a)), None)
            if actor is not None:
                return _void_control_ack(actor, kind)
            return self.apply_prompt(str(command.get("prompt", "")))
        if kind == "player_control":
            if live and command.get("dash"):
                return {"ok": False, "command": kind, "reason": "use_parkour_dash"}
            actor = self._actor(str(command.get("actor_id", ""))) or self._duelist(
                shinjuku_duel.GOJO_PRESET
            )
            if actor is None:
                raise ValueError("player actor unavailable")
            is_active = bool(command.get("active", True))
            if is_active and self.course and actor is not self.course.fighter:
                return {"ok":False, "reason":"course_partner"}
            if is_active:
                # Ensure ONLY the selected fighter is player-controlled so the other remains Boss AI!
                for other_a in self.game.roster.actors.values():
                    if other_a is not actor:
                        if getattr(other_a, "_player_controlled", False):
                            self._stop_walk(other_a, cancel_shift=True)
                        other_a._player_controlled = False
                        self._slash_holds.pop(other_a.identifier, None)
                        self._manual_blue.holds.pop(other_a.identifier, None)
            if live:
                actor._parkour_controls = is_active
            actor._player_controlled = is_active
            if not is_active:
                self._stop_walk(actor, cancel_shift=True)
                self._manual_blue.holds.pop(actor.identifier, None)
            if actor._player_controlled:
                if actor.preset == yuta_combat.YUTA:
                    actor.ai_pending_skill, actor.ai_telegraph, actor._committed_ai_target = "", 0., None
                actor._last_player_input_at = float(self.game.elapsed)
            forward = max(-1.0, min(1.0, _finite(command.get("forward", 0.0))))
            strafe = max(-1.0, min(1.0, _finite(command.get("strafe", 0.0))))
            dash_now = bool(command.get("dash", False))
            skill_key = str(command.get("skill_key", ""))
            if (forward or strafe or dash_now or skill_key) and void_controlled(actor):
                return _void_control_ack(actor, kind, pos=list(actor.anchor), blocked=True)
            blocked = False
            import vertical_traversal
            shift_held = bool(command.get("shift_held", False))
            # Opt in explicitly: replay/legacy commands still move exactly once.
            live_walk = command.get("continuous_walk") is True and is_active and not dash_now
            if live_walk:
                if not shift_held and getattr(actor, "_shift_down_at", None) is not None:
                    # A current unmodified walk also clears a missed key-up.
                    self._stop_walk(actor, cancel_shift=True)
                mv = self._player_direction(actor, command, forward, strafe)
                norm = max(1., math.hypot(*mv))
                self._walk_intent = actor, (mv[0] / norm, mv[1] / norm), shift_held, .100
            elif shift_held:
                mv_dir = self._player_direction(actor, command, forward, strafe) if (forward or strafe) else (0.0, 0.0)
                vertical_traversal.shift_hold(self.game, actor, mv_dir, dt=1.0 / 60.0, sprint_only=live)
            if dash_now:
                blocked = self._player_blink(actor, command, forward, strafe)
            elif (forward or strafe) and not live_walk:
                vx, vz = self._player_direction(actor, command, forward, strafe)
                if getattr(actor, "_shift_mode", "normal") == "climb":
                    blocked = False
                else:
                    speed_mult = vertical_traversal.SPRINT_SPEED_MULT if getattr(actor, "_shift_mode", "normal") == "sprint" else 1.0
                    step = vertical_traversal.WALK_SPEED * .045 * speed_mult / max(1., math.hypot(vx, vz))
                    blocked = self._move_player(actor, vx * step, vz * step, slide=True)
            sight = self._fps_aim(actor, command)
            chant = self.director.active_chant
            if (
                sight is not None
                and chant is not None
                and not chant.released
                and chant.caster_id == actor.identifier
                and chant.fps_direction is not None
            ):
                chant.fps_direction = sight.direction
            if sight is not None and self.course and actor is self.course.fighter and self.course.pending:
                self.course.update_aim(sight)
            skill = None
            if skill_key:
                if not is_active or self.game.domain_manager.is_furnace_charging(actor.identifier):
                    return {"ok": False, "reason": "cast_busy", "actor": actor.identifier}
                loadout = getattr(actor, "_vector_loadout", None)
                if loadout is not None and skill_key in ("1", "2", "3", "4", "5") and loadout.get(skill_key):
                    return {**self._cast_loadout_slot(actor, skill_key, sight=sight), "blocked": blocked, "pos": list(actor.anchor)}
                if self.course and actor is self.course.fighter and skill_key not in ("9","f"):
                    if skill_key == "1":
                        return self.course.cast(actor,sight)
                    return {"ok":False,"reason":"unknown_slot","actor":actor.identifier}
                if actor.preset == yuta_combat.YUTA and skill_key not in ("9", "f"):
                    return yuta_combat.command(self, actor, skill_key, sight)
                preset_skills = (
                    {
                        "1": "dismantle",
                        "2": "cleave",
                        "3": "fuga_flame",
                        "9": "terrain_vault",
                        "f": "terrain_vault",
                        "5": "malevolent_shrine",
                        "6": "world_cutting_slash",
                    }
                    if actor.preset == shinjuku_duel.SUKUNA_PRESET
                    else {
                        "1": "lapse_blue",
                        "2": "reversal_red",
                        "3": "hollow_purple",
                        "9": "terrain_vault",
                        "f": "terrain_vault",
                        "5": "unlimited_void",
                        "6": "unlimited_purple",
                        "7": "falling_blossom_emotion",
                        "8": "shrink_domain",
                    }
                )
                skill = preset_skills.get(skill_key) or PLAYER_CAST_SKILLS.get(skill_key)
                if skill_key == "4" and skill is None:
                    return {"ok": False, "reason": "passive_only", "skill": "black_flash"}
                if skill is not None:
                    if actor.identifier in self._manual_cleave:
                        return {"ok": False, "reason": "cast_busy", "skill": skill}
                    burnout_left = float(getattr(actor, "domain_burnout", 0.0))
                    if skill == "falling_blossom_emotion":
                        ok = self.game.domain_manager.activate_falling_blossom(self.game, actor)
                        return {"ok": ok, "actor": actor.identifier, "skill": skill, "falling_blossom": round(float(getattr(actor, "falling_blossom_remaining", 0.0)), 2), "pos": list(actor.anchor), "blocked": blocked}
                    if skill == "shrink_domain":
                        ok = self.game.domain_manager.shrink_domain(self.game, actor)
                        dom = self.game.domain_manager.active.get(actor.identifier)
                        return {"ok": ok, "actor": actor.identifier, "skill": skill, "barrier_form": getattr(dom.spec, "form", "") if dom is not None else "", "pos": list(actor.anchor), "blocked": blocked}
                    if skill == "terrain_vault":
                        import melee_combos
                        res = melee_combos.execute_terrain_vault(self, actor)
                        return {**res, "blocked": blocked}
                    if burnout_left > 0.0 and skill in shinjuku_duel.INNATE_CT_SKILLS:
                        self.event_feed.append({"t": round(float(self.game.elapsed), 2), "text": f"⚠ 术式熔断中（剩余 {burnout_left:.1f}s）！无法发动固有术式 — 可用体术（黑闪随命中触发），或按 [R] 反转术式强行修复！"})
                        return {
                            "ok": False,
                            "reason": "ct_burnout",
                            "burnout_remaining": round(burnout_left, 2),
                        }
                    if skill == "world_cutting_slash" and not self._world_slash_ready(actor):
                        return {"ok": False, "reason": "world_slash_locked"}
                    if skill in DOMAIN_SKILLS:
                        status = self.game.domain_manager.actor_status(actor, self.game)
                        if not status["can_expand"]:
                            return {"ok": False, "reason": status["expand_reason"], "skill": skill}
                    if skill == "cleave":
                        if (getattr(actor, "frozen", False) or getattr(actor, "time_lock_remaining", 0) > 0
                                or getattr(actor, "stagger_remaining", 0) > 0
                                or boss_ai.cleave_release_state(getattr(actor, "_cleave_release", None), float(self.game.elapsed))):
                            return {"ok": False, "reason": "cast_busy", "skill": skill}
                        self._manual_cleave_seq += 1
                        cast_id = f"{actor.identifier}:manual-cleave:{self._manual_cleave_seq}"
                        target = None if sight is not None else self._opponent(actor)
                        self._manual_cleave[actor.identifier] = (cast_id, target.identifier if target else "",
                            float(self.game.elapsed) + CLEAVE_PLAYER_WINDUP, sight)
                        return {"ok": True, "actor": actor.identifier, "skill": "cleave", "windup": True,
                                "phase": "windup", "windup_remaining": CLEAVE_PLAYER_WINDUP,
                                "pos": list(actor.anchor), "blocked": blocked}
                    is_chant = skill in anime_director.CHANT_LIBRARY
                    # Preserve the in-flight chant and its release recovery before
                    # checking whether a fresh cast is on cooldown.
                    if is_chant and self.director.active_chant is not None:
                        return {"ok": False, "reason": "cast_busy", "skill": skill}
                    denial = self._gojo_technique_denial(actor, skill)
                    if denial:
                        return denial
                    if is_chant:
                        if skill == "fuga_flame" and actor.preset == shinjuku_duel.SUKUNA_PRESET:
                            if actor.identifier in self._slash_holds:
                                return {"ok": False, "reason": "cast_busy", "skill": skill}
                            ignition = self.game.domain_manager.request_player_furnace(self.game, actor)
                            if ignition is not None:
                                return {**ignition, "actor": actor.identifier, "skill": skill,
                                        "pos": list(actor.anchor), "blocked": blocked}
                        if not self.director.start_chant(self, actor, skill, sight=sight):
                            return {"ok": False, "reason": "cast_unavailable", "skill": skill}
                        if actor.preset == shinjuku_duel.GOJO_PRESET:
                            self._manual_blue.commit_cast(self, actor.identifier, skill)
                    else:
                        target = ((self._fps_trace(actor, sight, 3.5)[1] if sight else self._opponent(actor))
                                  if skill == "dismantle" else None)
                        point_blank = target is not None and boss_ai.cleave_can_reach(
                            self.game, actor, target, legacy_manual=sight is None)
                        ok = self._spawn_skill(
                            actor, skill, target=target, point_blank=point_blank, legacy_manual=sight is None,
                            origin=sight.origin if sight else None, aim=sight.point(100.) if sight else None,
                        )
                        if skill in ("cleave", "dismantle"):
                            result = {"ok": ok, "actor": actor.identifier, "skill": skill,
                                      "pos": list(actor.anchor), "blocked": blocked}
                            if point_blank and ok:
                                result["variant"] = "point_blank"
                            if not ok:
                                result["reason"] = "cleave_out_of_range" if skill == "cleave" else "cast_unavailable"
                            return result
            return {
                "ok": True,
                "actor": actor.identifier,
                "pos": [actor.anchor[0], actor.anchor[1]],
                **({"skill": skill} if skill is not None else {}),
                "blocked": blocked,
            }
        if kind in ("rct_ct_recovery", "rct_arm_recovery"):
            actor = self._actor(str(command.get("actor_id", ""))) or self._duelist(
                shinjuku_duel.GOJO_PRESET
            )
            if actor is None:
                raise ValueError("player actor unavailable")
            if void_controlled(actor):
                return _void_control_ack(actor, kind)
            if not getattr(actor, "_player_controlled", False):
                return {"ok": False, "reason": "not_controlled"}
            if kind == "rct_arm_recovery":
                return {**arm_recovery.focus(actor), "command": kind}
            result = self.game.domain_manager.force_recover(self.game, actor)
            if not result["ok"]:
                return result
            self.director._emit_cue("rct_heal", preset=actor.preset)
            self.event_feed.append({"at": round(float(self.game.elapsed), 2), "kind": "domain",
                                    "text": f"反转术式 · 熔断解除（−{result['hp_cost']:g} HP）"})
            return result
        if kind == "player_attack":
            actor = self._actor(str(command.get("actor_id", ""))) or self._duelist(
                shinjuku_duel.GOJO_PRESET
            )
            if actor is None:
                raise ValueError("player actor unavailable")
            if void_controlled(actor):
                return _void_control_ack(actor, kind)
            if self.game.domain_manager.is_furnace_charging(actor.identifier):
                return {"ok": False, "reason": "cast_busy", "actor": actor.identifier}
            sight = self._fps_aim(actor, command)
            if sight is not None and not getattr(actor, "_player_controlled", False):
                return {"ok": False, "reason": "not_controlled", "command": kind}
            if getattr(actor, "_player_controlled", False) and sight is None:
                return {"ok": False, "reason": "aim_required", "command": kind}
            if sight is not None:
                actor._last_player_input_at = float(self.game.elapsed)
            loadout = getattr(actor, "_vector_loadout", None)
            import melee_combos
            kicking = melee_combos.kick_only(actor)
            if not kicking and loadout is not None and loadout.get("LMB"):
                return {**self._cast_loadout_slot(actor, "LMB", sight=sight), "command": kind}
            if not melee_combos.can_swing(actor):
                return {"ok": False, "command": kind, "actor": actor.identifier, "reason": "no_striking_limb"}
            if actor.preset == yuta_combat.YUTA and not kicking:
                return yuta_combat.command(self, actor, "LMB", sight)
            # 蓄力中按平A：把正在蓄力的苍/赫转为一次性附魔普攻并立即取消原术式发射；挥空也消耗本次附魔
            imbued_skill = None
            chant = self.director.active_chant
            if (
                not kicking and chant is not None
                and not chant.released
                and chant.caster_id == actor.identifier
                and chant.spec.skill in ("lapse_blue", "reversal_red")
            ):
                imbued_skill = chant.spec.skill
                self.director.active_chant = None
                actor.ai_telegraph = 0.0
                actor.ai_pending_skill = ""
            elif not kicking and sight is not None and self._manual_blue.consume_for_punch(self, actor):
                imbued_skill = "lapse_blue"

            def miss(reason):
                motion = melee_combos.play_melee_whiff(self.game, self.director, actor)
                return {"ok": False, "reason": reason, "command": kind, "motion": motion,
                        "actor": actor.identifier,
                        **({"imbued_consumed": imbued_skill} if imbued_skill else {})}

            if sight is not None:
                dist, opponent, wall = self._fps_trace(actor, sight, 3.5)
                if opponent is None:
                    return miss("path_blocked" if wall else "aim_miss")
                hit_pos = sight.point(dist)
            else:
                # Legacy non-FPS camera control: preserve target-facing combos,
                # but NEVER move the attacker as a side effect of a punch.
                opponent = self._opponent(actor)
                if opponent is None or abs(actor.base_y-opponent.base_y)>3.0 or _distance(actor.anchor, opponent.anchor)>3.5:
                    return miss("target_out_of_reach")
                # Use the actual arm-height segment, not the movement sweep:
                # nearby sidewalk edges must not eat a punch. A solid wall still does.
                origin = (actor.anchor[0], actor.base_y + self._body_dims(actor)[0], actor.anchor[1])
                point = (opponent.anchor[0], opponent.base_y + self._body_dims(opponent)[1] * .62, opponent.anchor[1])
                gap = math.dist(origin, point)
                if gap > 1e-5:
                    ray = web_fps_aim.Sight(origin, tuple((b-a)/gap for a,b in zip(origin,point)))
                    wall = web_fps_aim._solid(self, ray, gap)
                    if wall is not None and wall < gap - .01:
                        return miss("path_blocked")
                hit_pos = point

            result = melee_combos.execute_melee_attack(
                self,
                actor,
                opponent,
                hit_pos,
                origin=sight.origin if sight else None,
                imbued_skill=imbued_skill,
                punch_direction=sight.direction if sight else None,
            )
            if not result.get("ok"):
                return {**result, **miss(result["reason"])}
            # resolve_melee_contact already confirmed this exact contact, with its guard tier.
            return result
        if kind == "player_traverse":
            import vertical_traversal
            actor = self._actor(str(command.get("actor_id", "")))
            if void_controlled(actor):
                return _void_control_ack(actor, kind)
            if actor is None or not getattr(actor, "_player_controlled", False):
                return {"ok": False, "command": kind, "reason": "not_controlled"}
            if (self.director.active_chant and self.director.active_chant.caster_id == actor.identifier
                    or actor.identifier in self._manual_cleave):
                return {"ok": False, "command": kind, "reason": "committed"}
            f = max(-1., min(1., _finite(command.get("forward", 0.))))
            s = max(-1., min(1., _finite(command.get("strafe", 0.))))
            actor._last_player_input_at = float(self.game.elapsed)
            action = command.get("action")
            if action is not None:
                actor._parkour_controls = True
                if action == "dash":
                    result = vertical_traversal.execute_player_dash(self, actor, command, f, s)
                    if result["ok"]:
                        actor._parkour = None
                        if hasattr(actor, "_parkour_jump_buffer_until"):
                            import parkour_momentum
                            parkour_momentum.cancel_pending_input(actor)
                    return {"command": kind, "actor": actor.identifier, **result}
                mode, reason = parkour.request(self, actor, action, self._player_direction(actor, command, f, s))
            elif live:
                return {"ok": False, "command": kind, "reason": "parkour_action_required"}
            else:
                direction = self._player_direction(actor, command, f if f or s else 1., s)
                mode, reason = vertical_traversal.launch(self.game, actor, direction)
            return {"ok": True, "command": kind, "actor": actor.identifier, "mode": mode} if mode else {
                "ok": False, "command": kind, "actor": actor.identifier, "reason": reason}
        if kind == "player_shift":
            import vertical_traversal
            actor = self._actor(str(command.get("actor_id", ""))) or self._duelist(
                shinjuku_duel.GOJO_PRESET
            )
            if actor is None:
                raise ValueError("player actor unavailable")
            phase = str(command.get("phase", "")).strip().lower()
            if phase in ("up", "cancel"):
                # Never leave a suspended hold armed when control is lost.
                self._stop_walk(actor, cancel_shift=phase == "cancel" or void_controlled(actor))
            if phase == "cancel":
                return {"ok": True, "command": kind, "actor": actor.identifier, "triggered": "none"}
            if void_controlled(actor):
                return _void_control_ack(actor, kind, pos=list(actor.anchor), blocked=True)
            forward = max(-1.0, min(1.0, _finite(command.get("forward", 0.0))))
            strafe = max(-1.0, min(1.0, _finite(command.get("strafe", 0.0))))
            actor._last_player_input_at = float(self.game.elapsed)
            if phase == "down":
                res = vertical_traversal.shift_down(self.game, actor)
                if res["ok"] and live:
                    actor._parkour_controls = True
                    actor._shift_tap_armed = False
                return {"command": kind, "actor": actor.identifier, **res}
            if phase == "hold":
                dt_hold = max(1.0 / 240.0, min(0.08, _finite(command.get("dt", 1.0 / 60.0))))
                mv_dir = self._player_direction(actor, command, forward, strafe) if (forward or strafe) else (0.0, 0.0)
                res = vertical_traversal.shift_hold(self.game, actor, mv_dir, dt=dt_hold, sprint_only=live)
                return {"command": kind, "actor": actor.identifier, **res}
            if phase == "up":
                res = vertical_traversal.shift_up(self, actor, command, forward, strafe)
                return {"command": kind, "actor": actor.identifier, **res}
            return {"ok": False, "command": kind, "reason": "invalid_shift_phase"}
        if kind == "player_dash":
            if live:
                return {"ok": False, "command": kind, "reason": "use_parkour_dash"}
            actor = self._actor(str(command.get("actor_id", ""))) or self._duelist(
                shinjuku_duel.GOJO_PRESET
            )
            if actor is None:
                raise ValueError("player actor unavailable")
            if void_controlled(actor):
                return _void_control_ack(actor, kind, pos=list(actor.anchor), blocked=True)
            forward = max(-1.0, min(1.0, _finite(command.get("forward", 1.0))))
            strafe = max(-1.0, min(1.0, _finite(command.get("strafe", 0.0))))
            blocked = self._player_blink(actor, command, forward, strafe)
            return {"ok": True, "command": "player_dash", "actor": actor.identifier,
                    "pos": [actor.anchor[0], actor.anchor[1]], "blocked": blocked}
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
                ok = self._cast_domain_war(restage=True)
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
_active_ws_clients = 0
_ws_conn_seq = 0
_shutdown_task: asyncio.Task | None = None
_auto_shutdown_delay = 3.0
_navigation_grace_until = 0.0
_NAVIGATION_GRACE_SECONDS = 15.0


def _cancel_pending_shutdown():
    global _shutdown_task
    if _shutdown_task is not None and not _shutdown_task.done():
        _shutdown_task.cancel()
    _shutdown_task = None


async def _delayed_shutdown(delay: float):
    try:
        await asyncio.sleep(delay)
        if _active_ws_clients == 0 and _active_server is not None:
            print("All arena tabs closed; shutting down server...", flush=True)
            _active_server.should_exit = True
            await asyncio.sleep(2.5)
            if _active_ws_clients == 0 and _active_server is not None:
                _active_server.force_exit = True
    except asyncio.CancelledError:
        return


def _renew_navigation_grace():
    """A real HTML navigation may be in flight between counted tabs."""
    global _shutdown_task, _navigation_grace_until
    if _auto_shutdown_delay <= 0:
        return
    # A heavy WebGL teardown may delay the incoming document's handshake.
    # Keep a bounded launch grace only until the new counted tab arrives.
    _navigation_grace_until = time.monotonic() + _NAVIGATION_GRACE_SECONDS
    if _active_ws_clients == 0 and _shutdown_task is not None and not _shutdown_task.done():
        _cancel_pending_shutdown()
        _shutdown_task = asyncio.create_task(_delayed_shutdown(max(_auto_shutdown_delay, _NAVIGATION_GRACE_SECONDS)))


def _entry_document(path):
    """Count real document navigation, not cached HTTP 200 responses.

    These lifecycle-bearing documents connect a counted WebSocket. They must
    visit the route to renew the existing bounded grace whenever a network
    navigation occurs. Static assets retain their ordinary cache policy.
    """
    _renew_navigation_grace()
    return FileResponse(path, headers={"Cache-Control": "no-store"})


@app.get("/previews/creative/index.html", include_in_schema=False)
@app.get("/previews/creative/")
async def creative_preview():
    return _entry_document(WEB_DIR / "previews" / "creative" / "index.html")


@app.get("/")
async def index(request: Request):
    # Existing arena deep links still open directly; the plain launch URL is the lobby.
    return _entry_document(WEB_DIR / ("playtest.html" if not (set(request.query_params) - {"diag"}) else "index.html"))


@app.get("/playtest.html", include_in_schema=False)
@app.get("/playtest/lab")
@app.get("/playtest")
async def playtest_hub():
    return _entry_document(WEB_DIR / "playtest.html")


@contextmanager
def _accepted_tab():
    """A tab stays counted until cleanup ends, even if init or teardown raises."""
    global _active_ws_clients, _shutdown_task, _navigation_grace_until
    _active_ws_clients += 1
    _navigation_grace_until = 0.0
    _cancel_pending_shutdown()
    try:
        yield
    finally:
        _active_ws_clients -= 1
        if not _active_ws_clients and _active_server is not None and _auto_shutdown_delay > 0:
            _cancel_pending_shutdown()
            _shutdown_task = asyncio.create_task(_delayed_shutdown(max(_auto_shutdown_delay, _navigation_grace_until - time.monotonic())))


# Explicit, single-use intent from a counted same-origin hub socket. Old
# cached pages cannot send it; ordinary close/pagehide is NOT navigation proof.
_ENTRY_NAV_MESSAGES = frozenset("entry-nav:" + path for path in (
    "/", "/playtest", "/playtest/lab", "/playtest.html",
    "/previews/creative/", "/previews/creative/index.html",
))


def _entry_navigation_deadline(websocket: WebSocket, text: str) -> float:
    if _auto_shutdown_delay <= 0 or text not in _ENTRY_NAV_MESSAGES:
        return 0.0
    # Compare the browser-origin header to the actual WebSocket request host.
    # Neither a supplied timeout nor an arbitrary/cross-origin URL is accepted.
    scheme = "https" if websocket.url.scheme == "wss" else "http"
    host = websocket.headers.get("host")
    if not host or websocket.headers.get("origin") != f"{scheme}://{host}":
        return 0.0
    return time.monotonic() + _NAVIGATION_GRACE_SECONDS


@app.websocket("/ws/hub")
async def playtest_hub_ws(websocket: WebSocket):
    global _navigation_grace_until
    await websocket.accept()
    with _accepted_tab():
        lease_until = 0.0
        try:
            while True:
                text = await websocket.receive_text()
                if not lease_until:
                    lease_until = _entry_navigation_deadline(websocket, text)
        except (WebSocketDisconnect, ConnectionResetError, BrokenPipeError, RuntimeError):
            pass
        finally:
            # Only the sole departing tab can carry its own, not-yet-expired
            # lease into the zero-tab gap. It is consumed by a new tab and
            # cannot prolong a different tab's eventual ordinary close.
            if _active_ws_clients == 1 and lease_until > time.monotonic():
                _navigation_grace_until = max(_navigation_grace_until, lease_until)


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    with _accepted_tab():
        await _serve_arena_socket(websocket)


async def _serve_arena_socket(websocket: WebSocket):
    vector_stream = str(websocket.query_params.get("vector", "")).lower() in (
        "1",
        "true",
        "yes",
    )
    requested_scene = str(websocket.query_params.get("scene", "")).strip()
    initial_scene = requested_scene if requested_scene in ALLOWED_SCENES else "shibuya_crossing"
    diag_q = str(websocket.query_params.get("diag", "")).lower()
    diag_flag = True if diag_q in ("1", "true", "yes") else (False if diag_q in ("0", "false", "no") else None)
    bridge = ArenaBridge(initial_scene, materials1024=websocket.query_params.get("materials") == "1024",
                         diag=diag_flag,
                         ward_oriented=vector_stream and websocket.query_params.get("wardEdges") == "1",
                         shell_index=vector_stream and websocket.query_params.get("shellIndex") == "1",
                         **({"fighter": websocket.query_params.get("fighter"), "pilot": websocket.query_params.get("pilot") == "1"}
                            if websocket.query_params.get("fighter") == "yuta" or initial_scene == sweep_course.SCENE else {}))
    combat_receipts = websocket.query_params.get("combatReadout") == "1"
    fractures = vector_stream and websocket.query_params.get("fractures") == "1"
    if fractures:
        from detached_visuals import detached_groups
    global _ws_conn_seq
    _ws_conn_seq += 1
    conn_id = _ws_conn_seq
    diag_round = 1
    bridge.freeze_diag.set_session(conn_id=conn_id, scene_id=bridge.scene_id, round_id=diag_round)
    bridge.freeze_diag.record_event("ws_open", tick=bridge.tick, sim_t=float(getattr(bridge.game, "elapsed", 0.0)), detail={"vector": vector_stream, "materials": websocket.query_params.get("materials") == "1024", "requested_scene": initial_scene})
    seen_cut_pulses: set[tuple[str, float, int]] = set()
    surfaces_delta = vector_surface_relief.SurfaceStream() if websocket.query_params.get("surfaceDelta") == "1" else None
    close_reason = "normal"
    try:
        previous = time.perf_counter()
        while True:
            now = time.perf_counter()
            delay = max(0.002, 1.0 / 60.0 - (now - previous))
            try:
                command = await asyncio.wait_for(websocket.receive_json(), timeout=delay)
            except asyncio.TimeoutError:
                command = None
            walk_received = False
            force_full = False
            bridge._diag_walk_receipt = None
            if command is not None:
                try:
                    _t_cmd = time.perf_counter()
                    prior_walk = bridge._walk_intent
                    _prev_scene = bridge.scene_id
                    _prev_tick = bridge.tick
                    if command.get("type") == "resync_vectors":
                        # Rebuild the browser snapshot, never the simulation.
                        force_full = vector_stream
                        response = {"ok": force_full, "command": "resync_vectors"}
                        if force_full:
                            seen_cut_pulses.clear()
                            if surfaces_delta is not None:
                                surfaces_delta.previous.clear()
                        bridge.freeze_diag.record_event("resync_vectors", tick=bridge.tick, sim_t=float(getattr(bridge.game, "elapsed", 0.0)), detail={"force_full": force_full, "ok": force_full})
                    else:
                        response = bridge.apply_live_command(command)
                    if "input_seq" in command and isinstance(response, dict) and "input_seq" not in response:
                        response = {**response, "input_seq": command["input_seq"], "tick": bridge.tick}
                    if response.get("ok") and command.get("type") in ("switch_scene", "reset", "skill_ab_setup", "skill_ab_exit"):
                        _prev_round = diag_round
                        diag_round += 1
                        bridge.freeze_diag.set_session(conn_id=conn_id, scene_id=bridge.scene_id, round_id=diag_round)
                        bridge.freeze_diag.record_event("round_change", tick=bridge.tick, sim_t=float(getattr(bridge.game, "elapsed", 0.0)), detail={"command": str(command.get("type")), "prev_scene": _prev_scene, "prev_tick": _prev_tick, "prev_round": _prev_round, "new_round": diag_round, "reason": response.get("reason")})
                        if surfaces_delta is not None:
                            surfaces_delta.previous.clear()
                        seen_cut_pulses.clear()
                    walk_received = (response.get("ok") and bridge._walk_intent is not None
                                     and bridge._walk_intent is not prior_walk)
                    if bridge.freeze_diag.enabled and command.get("type") != "diag_dump":
                        if "input_seq" in response:
                            response["diag_round"] = diag_round
                        if (walk_received and command.get("continuous_walk") is True
                                and type(command.get("input_seq")) is int):
                            bridge._diag_walk_receipt = {"input_seq": command["input_seq"],
                                "round": diag_round, "actor": bridge._walk_intent[0].identifier,
                                "displacement_m": 0.0}
                        _pos = response.get("pos") if isinstance(response.get("pos"), list) else None
                        bridge.freeze_diag.record_ack(
                            input_seq=command.get("input_seq"),
                            tick=bridge.tick,
                            sim_t=float(getattr(bridge.game, "elapsed", 0.0)),
                            cmd_type=str(command.get("type", "")),
                            ok=bool(response.get("ok")),
                            reason=response.get("reason"),
                            blocked=response.get("blocked") if isinstance(response.get("blocked"), bool) else None,
                            collider=response.get("collider") if isinstance(response.get("collider"), str) else None,
                            player_pos=_pos,
                            handle_ms=(time.perf_counter() - _t_cmd) * 1000.0,
                        )
                    await websocket.send_json({"type": "ack", **response})
                except (TypeError, ValueError) as exc:
                    await websocket.send_json(
                        {"type": "error", "message": str(exc)}
                    )
            current = time.perf_counter()
            frame_dt = max(1.0 / 240.0, current - previous)
            previous = current
            bridge._fresh_walk_received = walk_received
            _t_adv0 = time.perf_counter()
            bridge.advance(frame_dt)
            _t_adv1 = time.perf_counter()
            vec_bytes = bridge.vector_frame(force_full=force_full, include_actors=False) if vector_stream else None
            _t_vec1 = time.perf_counter()
            state = bridge.public_state(seen_cut_pulses=seen_cut_pulses, force_full=force_full)
            if combat_receipts:
                state["combat_session"] = {"conn": conn_id, "round": diag_round}
                for row in state["actors"]:
                    if not row["player_controlled"]:
                        continue
                    owner = bridge.game.roster.actors.get(row["id"])
                    cast = getattr(owner, "_pair_cast", None)
                    if isinstance(cast, yuta_combat.Cast) and cast.due > bridge.game.elapsed:
                        row["pair_windup"] = {"skill": cast.skill, "remaining": round(cast.due - bridge.game.elapsed, 3)}
                    if not row["fps_hit"]:
                        continue
                    target = getattr(owner, "_fps_contact_target", None)
                    if (target and target[0] == row["fps_hit"]["seq"] and
                            isinstance(target[1], str) and target[1] and target[1] != row["id"]):
                        row["fps_contact"] = {**row["fps_hit"], "source": row["id"], "target": target[1]}
            if fractures and bridge.scene_id == shibuya_ward.SCENE and bridge.extended:
                state["detached"] = {"paired": bool(vec_bytes), "groups": detached_groups(bridge.game)}
            if bridge._diag_walk_receipt and bridge._diag_walk_receipt["displacement_m"] > 0:
                state["diag_walk"] = bridge._diag_walk_receipt
            bridge._diag_walk_receipt = None
            if bridge.freeze_diag.enabled:
                # Issued by the authority; never infer server round/connection from browser counters.
                state["diag_session"] = {"conn": conn_id, "round": diag_round,
                                         "pid": bridge.freeze_diag.pid}
            encoded_state = surfaces_delta.encode(state) if surfaces_delta is not None else state
            _t_st1 = time.perf_counter()
            await websocket.send_json(encoded_state)
            if vec_bytes:
                await websocket.send_bytes(vec_bytes)
            _t_send1 = time.perf_counter()
            if bridge.freeze_diag.enabled:
                _p = next((a for a in bridge.game.roster.actors.values() if getattr(a, "_player_controlled", False)), None)
                bridge.freeze_diag.record_tick(
                    tick=bridge.tick,
                    sim_t=float(getattr(bridge.game, "elapsed", 0.0)),
                    frame_dt_ms=frame_dt * 1000.0,
                    advance_ms=(_t_adv1 - _t_adv0) * 1000.0,
                    vec_encode_ms=(_t_vec1 - _t_adv1) * 1000.0,
                    vec_bytes=len(vec_bytes) if vec_bytes else 0,
                    state_encode_ms=(_t_st1 - _t_vec1) * 1000.0,
                    ws_send_ms=(_t_send1 - _t_st1) * 1000.0,
                    time_scale=float(getattr(bridge.game, "time_scale", 1.0)),
                    player_pos=[round(float(_p.anchor[0]), 3), round(float(getattr(_p, "base_y", 0.0)), 3), round(float(_p.anchor[1]), 3)] if _p is not None else None,
                    player_controlled=bool(getattr(_p, "_player_controlled", False)) if _p is not None else None,
                    walk_active=bridge._walk_intent is not None,
                    cast_busy=bool(getattr(_p, "_cast_busy_timer", 0.0) > 0.0) if _p is not None else False,
                    scene_id=bridge.scene_id,
                    round_id=diag_round,
                    player_hp=float(getattr(_p, "hp", 0.0)) if _p is not None and hasattr(_p, "hp") else None,
                    env_destroyed=(state.get("vector_stats") or {}).get("env_destroyed"),
                    vec_kind=(("full" if (vec_bytes[4] & 1) else "delta") if vec_bytes else "none"),
                )
            await asyncio.sleep(max(0.0, 1.0 / 60.0 - (time.perf_counter() - current)))
    except (WebSocketDisconnect, ConnectionResetError, BrokenPipeError) as exc:
        close_reason = type(exc).__name__
    except RuntimeError as exc:
        msg = str(exc).lower()
        if "close" not in msg and "disconnect" not in msg:
            close_reason = f"error:{type(exc).__name__}"
            raise
        close_reason = "runtime_close"
    except Exception as exc:
        close_reason = f"error:{type(exc).__name__}"
        raise
    finally:
        bridge.freeze_diag.record_event("ws_close", tick=bridge.tick, sim_t=float(getattr(getattr(bridge, "game", None), "elapsed", 0.0)), detail={"reason": close_reason})
        bridge.close()


app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")


def _open_arena_page(host: str, port: int, entry_path: str = "/playtest"):
    if host in ("0.0.0.0", "::"):
        host = "127.0.0.1" if host == "0.0.0.0" else "::1"
    if ":" in host:
        host = f"[{host}]"
    path = entry_path if entry_path.startswith("/") else f"/{entry_path}"
    url = f"http://{host}:{port}{path}"
    try:
        if webbrowser.open(url, new=2):
            return
    except (OSError, webbrowser.Error):
        pass
    print(f"Open this address in your browser: {url}", flush=True)


_open_entry_path = "/playtest"


class _BrowserLaunchServer(uvicorn.Server):
    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        # Open only after this process owns the bound socket. A busy port
        # must not send the user to a different checkout's running server.
        if self.started:
            port = self.servers[0].sockets[0].getsockname()[1]
            threading.Thread(
                target=_open_arena_page, args=(self.config.host, port, _open_entry_path), daemon=True,
            ).start()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Serve the anime Three.js arena")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open-browser", action="store_true",
                        help="Open the unified playtest hub after this server has started.")
    parser.add_argument("--entry", default="/playtest",
                        help="Path to open with --open-browser (default: /playtest; use /?scene=shibuya_ward_2025&play=1 for direct arena).")
    parser.add_argument("--auto-shutdown-delay", type=float, default=3.0,
                        help="Seconds to wait after the last browser tab closes before shutting down (0 disables).")
    parser.add_argument("--no-host-audio", action="store_true",
                        help="Do not use the Python host speaker during this server run; browser audio is unchanged.")
    args = parser.parse_args(argv)
    global _active_server, _auto_shutdown_delay, _open_entry_path
    _open_entry_path = str(args.entry or "/playtest")
    _auto_shutdown_delay = max(0.0, float(args.auto_shutdown_delay))
    config = uvicorn.Config(
        app,
        host=args.host,
        port=args.port,
        log_level="info",
        access_log=False,
        timeout_graceful_shutdown=2,
    )
    server_class = _BrowserLaunchServer if args.open_browser else uvicorn.Server
    server = server_class(config)
    _active_server = server
    previous_bank = sound_fx.DEFAULT_SOUND_BANK
    if args.no_host_audio:
        sound_fx.DEFAULT_SOUND_BANK = sound_fx.ProceduralSoundBank(enabled=False)
    try:
        server.run()
    finally:
        _active_server = None
        sound_fx.DEFAULT_SOUND_BANK = previous_bank


if __name__ == "__main__":
    main()
