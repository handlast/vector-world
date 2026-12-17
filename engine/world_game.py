"""Sunfall Vale: a playable first-person glyph-vector world prototype.

The scene is generated as literal glyph-vector surface samples. Terrain,
water, mountains, buildings, trees, and the bridge all share the existing
character z-buffer renderer; collision uses the same authored world data.
"""

from __future__ import annotations

import argparse
import json
import math
import body_links
import random
import statistics
import sys
import tempfile
import time
import traceback
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import glyph_vectors  # noqa: E402
try:
    from engine.smart_cloth_physics import apply_actor_cloth_physics as _apply_actor_cloth_physics
except ImportError:
    try:
        from smart_cloth_physics import apply_actor_cloth_physics as _apply_actor_cloth_physics
    except ImportError:
        _apply_actor_cloth_physics = None
import skill_boss_blueprint_loader  # noqa: E402
import skill_composition  # noqa: E402
import skill_runtime  # noqa: E402
import skill_effects  # noqa: E402
import visual_director  # noqa: E402
import world_boss  # noqa: E402
import mahoraga_adaptation  # noqa: E402
import world_runtime  # noqa: E402
import merlin_boss  # noqa: E402
import shinjuku_duel  # noqa: E402
import boss_ai  # noqa: E402
import combat_feel  # noqa: E402
import sound_fx  # noqa: E402
import domain_engine  # noqa: E402
import chunk_culling  # noqa: E402
import mesh_sculptor  # noqa: E402
import scene_blueprint  # noqa: E402
from glyph_color_depth_grid import CompactGrid  # noqa: E402

merlin_boss.register_merlin()
shinjuku_duel.register_shinjuku_bosses()

try:
    from numba import njit  # noqa: E402
except ImportError:
    njit = None


WORLD_HALF = 105.0
WORLD_LIMIT = 99.0
EYE_HEIGHT = 1.72
PLAYER_RADIUS = 0.55
WATER_Y = 0.15
BRIDGE_Y = 1.9
BRIDGE_HALF_WIDTH = 3.4
BRIDGE_Z0 = 13.0
BRIDGE_Z1 = 34.0
TARGET_FPS = 60
AUTO_GPU_MIN_GLYPHS = 180_000
MOUSE_YAW_SENSITIVITY = 0.0008
MOUSE_PITCH_SENSITIVITY = 0.00055
FONT = "Consolas"
FONT_SIZE = 13
BACKGROUND = "#050a14"

SHARDS = (
    ("south", "south bridge", (0.0, 43.0)),
    ("bridge", "bridge heart", (0.0, 23.0)),
    ("forest", "pine wood", (-42.0, -12.0)),
    ("meadow", "east meadow", (43.0, -3.0)),
    ("mountain", "mountain foot", (-18.0, -63.0)),
)

HOUSES = (
    (-17.0, -15.0, 10.5, 7.5, 5.0, 4.0, ("#8b5b43", "#d39b69", "#372b39")),
    (17.0, -17.0, 11.5, 8.0, 5.6, 4.5, ("#7e6548", "#c58e5d", "#3a3040")),
    (-24.0, -33.0, 9.5, 7.0, 4.6, 3.8, ("#835348", "#dca46e", "#302b3a")),
    (24.0, -35.0, 11.0, 8.5, 5.4, 4.3, ("#75634f", "#c99462", "#332d3d")),
    (-9.0, -44.0, 12.0, 7.5, 5.2, 4.4, ("#8b6147", "#d4a06d", "#302d3e")),
    (12.0, -49.0, 9.0, 7.2, 4.4, 3.8, ("#705d4c", "#bb825e", "#292c3c")),
)

SUN_POSITION = (-82.0, 108.0, -150.0)
SLASH_IMMUNE_PARTS = {"ground", "grass-blade"}
PLAYER_MAX_HP = 100.0
PLAYER_IFRAME_SECONDS = 0.72
SLASH_MIN_DISTANCE = 10.0
SLASH_MAX_DISTANCE = 32.0
HUD_SKILL_LABELS = {
    "spatial_slash": "SPACE CUT",
    "golden_chain": "GOLD CHAIN",
    "black_hole": "BLACK HOLE",
    "time-slash": "TIME SLASH",
    "gravity-cut": "GRAVITY CUT",
    "gravity-bind": "GRAVITY BIND",
}

PART_COVERAGE = {
    "ground": 1.15,
    "water": 0.78,
    "bridge-deck": 0.48,
    "bridge-rail": 0.12,
    "bridge-post": 0.16,
    "building-wall": 0.58,
    "building-roof": 0.62,
    "building-door": 0.22,
    "building-window": 0.18,
    "building-ridge": 0.18,
    "tower-wall": 0.38,
    "tower-roof": 0.52,
    "shrine-base": 0.30,
    "shrine-pillar": 0.20,
    "shrine-core": 0.16,
    "shard-pedestal": 0.22,
    "tree-trunk": 0.18,
    "tree-crown": 0.58,
    "grass-blade": 0.08,
    "monster-body": 0.34,
    "monster-head": 0.26,
    "monster-leg": 0.12,
    "monster-horn": 0.08,
    "mist-thrall-body": 0.30,
    "mist-thrall-head": 0.24,
    "mist-thrall-leg": 0.10,
    "boss-torso": 0.62,
    "boss-chest": 0.68,
    "boss-pelvis": 0.54,
    "boss-head": 0.42,
    "boss-core": 0.48,
    "boss-shoulder-left": 0.38,
    "boss-shoulder-right": 0.38,
    "boss-upper-arm-left": 0.28,
    "boss-upper-arm-right": 0.28,
    "boss-forearm-left": 0.26,
    "boss-forearm-right": 0.26,
    "boss-fist-left": 0.30,
    "boss-fist-right": 0.30,
    "boss-thigh-left": 0.38,
    "boss-thigh-right": 0.38,
    "boss-shin-left": 0.28,
    "boss-shin-right": 0.28,
    "boss-foot-left": 0.34,
    "boss-foot-right": 0.34,
    "boss-armor-heart": 0.58,
    "boss-armor-left": 0.58,
    "boss-armor-right": 0.58,
    "boss-moss": 0.06,
    "boss-crack": 0.05,
    "boss-crown": 0.18,
    "arena-rune": 0.10,
    "arena-pillar": 0.34,
    "arena-gate": 0.46,
    "arena-monument": 0.32,
}

MATERIAL_PART_NAMES = tuple(
    f"@material/{kind}"
    for kind in visual_director.PROFILES
)
PART_NAMES = tuple(PART_COVERAGE) + MATERIAL_PART_NAMES + ("unknown",)
PART_IDS = {
    name: index
    for index, name in enumerate(PART_NAMES)
}
MATERIAL_PART_IDS = {
    kind: PART_IDS[f"@material/{kind}"]
    for kind in visual_director.PROFILES
}

PART_PROFILES = tuple(
    visual_director.PROFILES[name.removeprefix("@material/")]
    if name.startswith("@material/")
    else visual_director.material_profile(name)
    for name in PART_NAMES
)
NO_BLOCK_MASK = np.asarray(
    [not profile.occludes for profile in PART_PROFILES],
    dtype=np.bool_,
)
RIM_MASK = np.asarray(
    [profile.rim_rgb != (1.0, 1.0, 1.0) for profile in PART_PROFILES],
    dtype=np.bool_,
)
RIM_RGB = np.asarray(
    [profile.rim_rgb for profile in PART_PROFILES],
    dtype=np.float32,
)
PART_SHADE = np.asarray(
    [profile.shade for profile in PART_PROFILES],
    dtype=np.float32,
)
PART_DETAIL = np.asarray(
    [profile.detail for profile in PART_PROFILES],
    dtype=np.float32,
)


def part_id_for_name(part, context=""):
    """Return a registered id, falling back to the material-category id."""
    registered = PART_IDS.get(str(part))
    if registered is not None:
        return registered
    return MATERIAL_PART_IDS[
        visual_director.classify_material(part, context)
    ]


def _normalize(vector):
    return glyph_vectors._normalize(tuple(float(value) for value in vector))


def _cross(left, right):
    return (
        left[1] * right[2] - left[2] * right[1],
        left[2] * right[0] - left[0] * right[2],
        left[0] * right[1] - left[1] * right[0],
    )


def _clamp(value, minimum, maximum):
    return max(minimum, min(maximum, value))


def _p95(values):
    if not values:
        return 0.0
    if len(values) < 2:
        return float(values[0])
    return float(statistics.quantiles(values, n=20)[18])


def river_center(x):
    return 23.0 + 5.4 * math.sin(x / 21.0) + 1.4 * math.sin(x / 7.5)


def land_height(x, z):
    """Procedural valley floor with a river cut and mountain walls."""
    base = (
        3.1
        + 0.55 * math.sin(x * 0.075 + 0.6)
        + 0.38 * math.cos(z * 0.061)
        + 0.28 * math.sin((x + z) * 0.037)
    )
    distance = abs(z - river_center(x))
    if distance < 9.0:
        depression = (1.0 - distance / 9.0) ** 2
        base -= 6.6 * depression

    north = max(0.0, (-z - 47.0) / 70.0)
    base += north ** 1.75 * (
        34.0
        + 12.0 * math.sin(x * 0.095)
        + 7.0 * math.sin(x * 0.21 + 0.8)
    )
    west = max(0.0, (-x - 77.0) / 28.0)
    base += west ** 1.9 * (19.0 + 6.0 * math.sin(z * 0.12))
    east = max(0.0, (x - 82.0) / 25.0)
    base += east ** 1.9 * (16.0 + 5.0 * math.cos(z * 0.11))
    return base


def terrain_normal(x, z):
    epsilon = 0.65
    dx = (land_height(x + epsilon, z) - land_height(x - epsilon, z)) / (2 * epsilon)
    dz = (land_height(x, z + epsilon) - land_height(x, z - epsilon)) / (2 * epsilon)
    return _normalize((-dx, 1.0, -dz))


def on_bridge(x, z):
    return abs(x) <= BRIDGE_HALF_WIDTH and BRIDGE_Z0 <= z <= BRIDGE_Z1


def ground_height(x, z):
    height = land_height(x, z)
    if on_bridge(x, z):
        height = max(height, BRIDGE_Y)
    return height


def terrain_slope(x, z):
    epsilon = 0.7
    dx = (land_height(x + epsilon, z) - land_height(x - epsilon, z)) / (2 * epsilon)
    dz = (land_height(x, z + epsilon) - land_height(x, z - epsilon)) / (2 * epsilon)
    return math.hypot(dx, dz)


@dataclass
class FlyCamera:
    position: tuple[float, float, float]
    yaw: float = 0.0
    pitch: float = -0.035
    fov_y: float = math.radians(62.0)
    near: float = 0.25
    far: float = 235.0
    up: tuple[float, float, float] = (0.0, 1.0, 0.0)

    def __post_init__(self):
        self.pitch = _clamp(float(self.pitch), -1.28, 1.28)

    @property
    def eye(self):
        return self.position

    def basis(self):
        cos_pitch = math.cos(self.pitch)
        forward = (
            math.sin(self.yaw) * cos_pitch,
            math.sin(self.pitch),
            -math.cos(self.yaw) * cos_pitch,
        )
        right = (math.cos(self.yaw), 0.0, math.sin(self.yaw))
        camera_up = _cross(right, forward)
        return self.position, _normalize(forward), _normalize(right), _normalize(camera_up)

    def orbit(self, delta_yaw, delta_pitch):
        self.yaw = (self.yaw + float(delta_yaw)) % math.tau
        self.pitch = _clamp(
            self.pitch + float(delta_pitch),
            -1.28,
            1.28,
        )

    def projector(self, columns, rows, cell_aspect):
        eye, forward, right, camera_up = self.basis()
        focal = rows * cell_aspect / (2.0 * math.tan(self.fov_y * 0.5))
        half_columns = columns * 0.5
        half_rows = rows * 0.5

        def project(point):
            relative = (
                point[0] - eye[0],
                point[1] - eye[1],
                point[2] - eye[2],
            )
            distance = sum(a * b for a, b in zip(relative, forward))
            if distance < self.near or distance > self.far:
                return None
            horizontal = sum(a * b for a, b in zip(relative, right))
            vertical = sum(a * b for a, b in zip(relative, camera_up))
            return (
                half_columns + horizontal / distance * focal,
                half_rows - vertical / distance * focal / cell_aspect,
                -distance,
            )

        return project

    def project(self, point, columns, rows, cell_aspect):
        return self.projector(columns, rows, cell_aspect)(point)


def _raster_cloud(
    positions,
    active,
    offsets,
    colors,
    alphas,
    char_codes,
    coverage,
    part_ids,
    eye,
    forward,
    right,
    camera_up,
    focal,
    columns,
    rows,
    cell_aspect,
    near,
    far,
):
    """Depth-tested perspective splats whose cell radius scales with distance."""
    depth = np.full(columns * rows, -1.0e30, dtype=np.float64)
    output_colors = np.zeros(columns * rows, dtype=np.uint32)
    output_alphas = np.zeros(columns * rows, dtype=np.uint8)
    output_chars = np.zeros(columns * rows, dtype=np.uint32)
    output_parts = np.zeros(columns * rows, dtype=np.uint8)
    half_columns = columns * 0.5
    half_rows = rows * 0.5

    for index in range(len(positions)):
        if not active[index]:
            continue
        if alphas[index] == 0:
            continue
        relative_x = positions[index, 0] + offsets[index, 0] - eye[0]
        relative_y = positions[index, 1] + offsets[index, 1] - eye[1]
        relative_z = positions[index, 2] + offsets[index, 2] - eye[2]
        distance = (
            relative_x * forward[0]
            + relative_y * forward[1]
            + relative_z * forward[2]
        )
        if distance < near or distance > far:
            continue
        projected_x = (
            half_columns
            + (
                relative_x * right[0]
                + relative_y * right[1]
                + relative_z * right[2]
            ) / distance * focal
        )
        projected_y = (
            half_rows
            - (
                relative_x * camera_up[0]
                + relative_y * camera_up[1]
                + relative_z * camera_up[2]
            ) / distance * focal / cell_aspect
        )
        radius_x = focal * coverage[index] / distance
        radius_y = radius_x / cell_aspect
        # A finite glyph must survive when its center sits between four cells.
        if radius_x < 0.62:
            radius_x = 0.62
        if radius_y < 0.62:
            radius_y = 0.62
        left = max(0, int(math.floor(projected_x - radius_x)))
        right_edge = min(columns - 1, int(math.ceil(projected_x + radius_x)))
        top = max(0, int(math.floor(projected_y - radius_y)))
        bottom = min(rows - 1, int(math.ceil(projected_y + radius_y)))
        if left > right_edge or top > bottom:
            continue
        sample_depth = -distance
        fog = min(0.72, max(0.0, (distance - 32.0) / (far - 32.0)) ** 0.82)
        source_color = int(colors[index])
        red = source_color & 255
        green = (source_color >> 8) & 255
        blue = (source_color >> 16) & 255
        red = int(red * (1.0 - fog) + 7.0 * fog)
        green = int(green * (1.0 - fog) + 25.0 * fog)
        blue = int(blue * (1.0 - fog) + 35.0 * fog)
        shaded_color = red | (green << 8) | (blue << 16)
        for y in range(top, bottom + 1):
            dy = (y + 0.5 - projected_y) / radius_y
            if abs(dy) > 1.15:
                continue
            for x in range(left, right_edge + 1):
                dx = (x + 0.5 - projected_x) / radius_x
                if dx * dx + dy * dy > 1.32:
                    continue
                cell = y * columns + x
                if sample_depth < depth[cell]:
                    continue
                depth[cell] = sample_depth
                output_colors[cell] = shaded_color
                output_alphas[cell] = alphas[index]
                output_chars[cell] = char_codes[index]
                output_parts[cell] = part_ids[index]
    return depth, output_colors, output_alphas, output_chars, output_parts


if njit is not None:
    _raster_cloud = njit(cache=True, nogil=True)(_raster_cloud)


class CoverageRasterizer:
    """Rasterize the authored glyph surfaces into perspective-sized cell coverage."""

    def __init__(self, entity, *, gpu=False):
        self.entity = entity
        (
            self.positions,
            self.offsets,
            self.colors,
            self.alphas,
            self.char_codes,
            self.coverage,
            self.part_ids,
        ) = self._glyph_arrays(entity)
        self.active = np.ones(len(entity.glyphs), dtype=np.bool_)
        self.static_revision = 0
        self.gpu = None
        self.gpu_requested = bool(gpu)
        self.gpu_error = None
        if self.gpu_requested:
            import gpu_coverage

            available, reason = gpu_coverage.availability()
            if not available:
                raise RuntimeError(f"GPU 光栅后端不可用: {reason}")

    @staticmethod
    def _glyph_arrays(entity):
        material_context = visual_director.entity_context(entity)
        positions = np.asarray(
            [glyph.position for glyph in entity.glyphs],
            dtype=np.float32,
        )
        normals = np.asarray(
            [glyph.normal for glyph in entity.glyphs],
            dtype=np.float32,
        )
        raw_colors = np.asarray(
            [glyph_vectors._hex_rgb(glyph.color) for glyph in entity.glyphs],
            dtype=np.float32,
        )
        light = np.asarray(glyph_vectors._normalize(glyph_vectors.DEFAULT_LIGHT))
        lambert = np.maximum(normals @ light, 0.0)
        brightness = (
            glyph_vectors.DEFAULT_AMBIENT
            + glyph_vectors.DEFAULT_DIFFUSE * lambert
        )
        rgb = np.clip(
            np.rint(raw_colors * brightness[:, None]),
            0,
            255,
        ).astype(np.uint32)
        colors = (
            rgb[:, 0] | (rgb[:, 1] << 8) | (rgb[:, 2] << 16)
        ).astype(np.uint32)
        alphas = np.asarray(
            [glyph.alpha for glyph in entity.glyphs],
            dtype=np.uint8,
        )
        char_codes = np.asarray(
            [ord(glyph.char) for glyph in entity.glyphs],
            dtype=np.uint32,
        )
        part_ids = np.asarray(
            [
                part_id_for_name(glyph.part, material_context)
                for glyph in entity.glyphs
            ],
            dtype=np.uint8,
        )
        coverage = np.asarray(
            [
                PART_COVERAGE.get(
                    glyph.part,
                    PART_PROFILES[int(part_ids[index])].coverage,
                )
                for index, glyph in enumerate(entity.glyphs)
            ],
            dtype=np.float32,
        )
        return (
            positions,
            np.zeros((len(entity.glyphs), 3), dtype=np.float32),
            colors,
            alphas,
            char_codes,
            coverage,
            part_ids,
        )

    def append_entity(self, entity):
        """Append one roster entity without rebuilding the shared z-buffer."""
        start = len(self.positions)
        arrays = self._glyph_arrays(entity)
        names = (
            "positions",
            "offsets",
            "colors",
            "alphas",
            "char_codes",
            "coverage",
            "part_ids",
        )
        for name, values in zip(names, arrays):
            setattr(self, name, np.concatenate((getattr(self, name), values)))
        self.active = np.concatenate((
            self.active,
            np.ones(len(entity.glyphs), dtype=np.bool_),
        ))
        self.static_revision += 1
        return start

    def render(self, camera, columns, rows, cell_aspect):
        eye, forward, right, camera_up = camera.basis()
        focal = rows * cell_aspect / (2.0 * math.tan(camera.fov_y * 0.5))
        if (
            self.gpu_requested
            and self.gpu is None
            and self.gpu_error is None
        ):
            import gpu_coverage

            self.gpu = gpu_coverage.GpuCoverageRasterizer(columns, rows)
        if self.gpu is not None:
            try:
                return self.gpu.render(
                    self.positions,
                    self.active,
                    self.offsets,
                    self.colors,
                    self.alphas,
                    self.char_codes,
                    self.coverage,
                    self.part_ids,
                    eye,
                    forward,
                    right,
                    camera_up,
                    focal,
                    cell_aspect,
                    camera.near,
                    camera.far,
                    static_revision=self.static_revision,
                )
            except Exception as error:
                self.gpu_error = str(error)
                self.gpu.close()
                self.gpu = None
        return _raster_cloud(
            self.positions,
            self.active,
            self.offsets,
            self.colors,
            self.alphas,
            self.char_codes,
            self.coverage,
            self.part_ids,
            np.asarray(eye, dtype=np.float32),
            np.asarray(forward, dtype=np.float32),
            np.asarray(right, dtype=np.float32),
            np.asarray(camera_up, dtype=np.float32),
            float(focal),
            int(columns),
            int(rows),
            float(cell_aspect),
            float(camera.near),
            float(camera.far),
        )

    def close(self):
        if self.gpu is not None:
            self.gpu.close()
            self.gpu = None


@dataclass(frozen=True)
class BoxCollider:
    x: float
    z: float
    half_width: float
    half_depth: float
    label: str
    height: float = 0.0
    footprint: tuple[tuple[float, float], ...] | None = None


def _point_in_or_near_polygon(ring: tuple[tuple[float, float], ...], x: float, z: float, radius: float) -> bool:
    n = len(ring)
    if n < 3:
        return True
    inside = False
    r2 = radius * radius
    x0, z0 = ring[-1]
    for x1, z1 in ring:
        if (z0 > z) != (z1 > z):
            if x < (x1 - x0) * (z - z0) / (z1 - z0) + x0:
                inside = not inside
        # Distance squared from (x, z) to segment (x0, z0)-(x1, z1)
        dx = x1 - x0
        dz = z1 - z0
        seg2 = dx * dx + dz * dz
        if seg2 > 1e-12:
            t = max(0.0, min(1.0, ((x - x0) * dx + (z - z0) * dz) / seg2))
            px = x0 + t * dx
            pz = z0 + t * dz
            if (x - px) * (x - px) + (z - pz) * (z - pz) <= r2:
                return True
        x0, z0 = x1, z1
    return inside


@dataclass(frozen=True)
class CircleCollider:
    x: float
    z: float
    radius: float
    label: str


@dataclass
class CutHole:
    identifier: int
    x: float
    z: float
    radius: float
    kind: str


@dataclass(frozen=True)
class DestructibleDemo:
    identifier: str
    center: tuple[float, float]
    base_y: float
    cut_y: float
    top_y: float
    glyph_indexes: tuple[int, ...]


@dataclass(frozen=True)
class WorldData:
    entity: glyph_vectors.VectorEntity
    colliders: tuple
    shards: tuple
    destructible: DestructibleDemo
    monster: world_boss.MonsterActor
    boss: world_boss.MonsterActor
    actors: tuple[world_boss.MonsterActor, ...]
    arena: world_boss.ArenaRingCollider
    shrine: tuple[float, float]
    start: tuple[float, float]
    stats: dict
    prop_geometry: tuple = ()
    # (first, stop, pitch in metres) for authored grids without solid proxies.
    cell_pitch_ranges: tuple[tuple[int, int, float], ...] = ()
    macro_metropolis: dict | None = None


class _DistrictBroadPhase:
    """XZ bins for immutable proxy bounds, not live vectors or destructible state.

    The city already has a compact manifest. Store only (owner, row) references
    in every touched bin, including overhanging facades and the player margin.
    Distant boxes are materialized only for actual swept movement samples.
    """
    CELL = 128.0

    def __init__(self, base, district):
        self.district = district
        self.base = {}
        self.other = []
        self.rows = {}
        for box in base:
            if isinstance(box, BoxCollider):
                self._add(self.base, box.x, box.z, box.half_width, box.half_depth, box)
            elif isinstance(box, CircleCollider):
                self._add(self.base, box.x, box.z, box.radius, box.radius, box)
            else:
                self.other.append(box)  # e.g. arena rings keep their exact checks
        for owner, rows in district.all_by_chunk.items():
            for i, row in enumerate(rows):
                self._add(self.rows, row[0], row[1], row[2]*0.5, row[3]*0.5, (owner, i))

    def _add(self, bins, x, z, hw, hd, value):
        # Slightly over-cover exact floating point boundary contacts.
        hw += PLAYER_RADIUS + 1e-6
        hd += PLAYER_RADIUS + 1e-6
        for i in range(math.floor((x-hw)/self.CELL), math.floor((x+hw)/self.CELL)+1):
            for j in range(math.floor((z-hd)/self.CELL), math.floor((z+hd)/self.CELL)+1):
                bins.setdefault((i, j), []).append(value)

    def at(self, x, z, swept_move):
        key = math.floor(x/self.CELL), math.floor(z/self.CELL)
        yield from self.other
        yield from self.base.get(key, ())
        for owner, i in self.rows.get(key, ()):
            group = self.district.collision_group(owner, swept_move=swept_move)
            if group is not None:
                yield group[i]


class WorldCollision:
    def __init__(self, colliders, *, flat_ground=False, playable_radius=None):
        self._base_colliders = tuple(colliders)
        self.colliders = self._base_colliders
        self.playable_radius = float(WORLD_LIMIT if playable_radius is None else playable_radius)
        self.flat_ground = bool(flat_ground)
        self.holes = {}
        self.rubble_surfaces = []      # (min_x, max_x, min_z, max_z, top_y)
        self._rubble_grid = None
        self._rubble_revision = 0
        self.terrain_craters = []      # (cx, cz, radius, depth, rim_h)
        self.terrain_revision = 0
        self.skill_ground_traces = None
        self.breached_colliders = set()
        self.vector_buildings = None
        self._district_index = None
        self.boundary_contains = None
        self.demoted_breach_check = None

    def set_streamed_colliders(self, extra, *, district=None):
        self.colliders = self._base_colliders + tuple(extra)
        if self.breached_colliders:
            # IDs are valid only for still-mounted objects. Preserve static and
            # overlapping groups, but never leak a breach via a recycled id().
            self.breached_colliders.intersection_update(map(id, self.colliders))
        if district is None:
            self._district_index = None
        elif self._district_index is None or self._district_index.district is not district:
            self._district_index = _DistrictBroadPhase(self._base_colliders, district)

    def _rubble_grid_add(self, box):
        grid = getattr(self, "_rubble_grid", None)
        if grid is None:
            return
        pad = 0.35
        inv = 1.0 / 16.0
        for gx in range(math.floor((box[0] - pad) * inv), math.floor((box[1] + pad) * inv) + 1):
            for gz in range(math.floor((box[2] - pad) * inv), math.floor((box[3] + pad) * inv) + 1):
                key = (gx, gz)
                lst = grid.get(key)
                if lst is None:
                    grid[key] = [box]
                else:
                    lst.append(box)

    def _rubble_grid_remove(self, box):
        grid = getattr(self, "_rubble_grid", None)
        if grid is None:
            return
        pad = 0.35
        inv = 1.0 / 16.0
        for gx in range(math.floor((box[0] - pad) * inv), math.floor((box[1] + pad) * inv) + 1):
            for gz in range(math.floor((box[2] - pad) * inv), math.floor((box[3] + pad) * inv) + 1):
                key = (gx, gz)
                lst = grid.get(key)
                if lst:
                    try:
                        lst.remove(box)
                    except ValueError:
                        pass
                    if not lst:
                        del grid[key]

    def invalidate_rubble_grid(self):
        self._rubble_grid = None
        self._rubble_revision += 1

    def add_rubble_surface(self, min_x, max_x, min_z, max_z, top_y):
        # Do not bless a stale grid after an out-of-band clear or replacement.
        if self._rubble_grid is not None and self._rubble_grid_meta != (
                id(self.rubble_surfaces), len(self.rubble_surfaces)):
            self.invalidate_rubble_grid()
        self._rubble_revision += 1
        if len(self.rubble_surfaces) >= 160:
            old = self.rubble_surfaces.pop(0)
            self._rubble_grid_remove(old)
        box = (float(min_x), float(max_x), float(min_z), float(max_z), float(top_y))
        self.rubble_surfaces.append(box)
        if getattr(self, "_rubble_grid", None) is not None:
            self._rubble_grid_add(box)
            self._rubble_grid_meta = (id(self.rubble_surfaces), len(self.rubble_surfaces))

    def add_terrain_crater(self, cx, cz, radius, depth, rim_h):
        self.terrain_revision += 1
        if len(self.terrain_craters) >= 48:
            self.terrain_craters.pop(0)
        self.terrain_craters.append(
            (float(cx), float(cz), max(1.0, float(radius)), float(depth), float(rim_h))
        )

    def breach_colliders_near(self, x, z, radius):
        r = float(radius)
        for collider in self.colliders:
            if id(collider) in self.breached_colliders:
                continue
            if self.vector_buildings is not None and self.vector_buildings.owns(collider):
                continue  # A real opening doesn't invalidate the rest of the building.
            if isinstance(collider, BoxCollider):
                dx = max(0.0, abs(float(x) - collider.x) - collider.half_width)
                dz = max(0.0, abs(float(z) - collider.z) - collider.half_depth)
                if math.hypot(dx, dz) <= r:
                    self.breached_colliders.add(id(collider))
            elif isinstance(collider, CircleCollider):
                if math.hypot(float(x) - collider.x, float(z) - collider.z) <= collider.radius + r:
                    self.breached_colliders.add(id(collider))

    def reset_destruction(self):
        self.terrain_revision += 1
        self.skill_ground_traces = None
        self.rubble_surfaces.clear()
        self.invalidate_rubble_grid()
        self.terrain_craters.clear()
        self.breached_colliders.clear()

    def add_hole(self, identifier, x, z, radius, kind):
        if kind in ("terrain", "bridge"):
            self.terrain_revision += 1
        self.holes[identifier] = CutHole(
            identifier=identifier,
            x=float(x),
            z=float(z),
            radius=float(radius),
            kind=kind,
        )

    def update_hole(self, identifier, radius):
        hole = self.holes.get(identifier)
        if hole is not None:
            if hole.kind in ("terrain", "bridge") and hole.radius != radius:
                self.terrain_revision += 1
            hole.radius = max(0.0, float(radius))

    def remove_hole(self, identifier):
        hole = self.holes.pop(identifier, None)
        if hole is not None and hole.kind in ("terrain", "bridge"):
            self.terrain_revision += 1

    def terrain_height(self, x, z):
        base_h = 0.0 if self.flat_ground else ground_height(x, z)
        height = base_h
        for hole in self.holes.values():
            if hole.kind not in ("terrain", "bridge"):
                continue
            if math.hypot(x - hole.x, z - hole.z) > hole.radius:
                continue
            if hole.kind == "bridge" and on_bridge(x, z):
                height = min(height, land_height(x, z))
            elif hole.kind == "terrain":
                height = min(height, land_height(x, z) - 4.2)
        for cx, cz, r, depth, rim_h in self.terrain_craters:
            d = math.hypot(x - cx, z - cz)
            if d <= r * 1.15:
                u = d / r
                if u < 0.78:
                    t_in = u / 0.78
                    height -= depth * (1.0 - t_in * t_in)
                else:
                    t_rim = (u - 0.78) / 0.37
                    height += rim_h * math.sin(t_rim * math.pi)
        traces = getattr(self, "skill_ground_traces", None)
        if traces is not None:
            height -= traces.depth_at(x, z)
        # Never let stacked craters dig a bottomless pit under the walkable floor
        return max(base_h - 4.0, height)

    def ground_height(self, x, z):
        height = self.terrain_height(x, z)
        surfaces = self.rubble_surfaces
        if not surfaces:
            return height
        meta = (id(surfaces), len(surfaces))
        if getattr(self, "_rubble_grid", None) is None or getattr(self, "_rubble_grid_meta", None) != meta:
            self._rubble_grid = {}
            for box in surfaces:
                self._rubble_grid_add(box)
            self._rubble_grid_meta = meta
        candidates = self._rubble_grid.get((math.floor(x * 0.0625), math.floor(z * 0.0625)))
        if not candidates:
            return height
        pad = 0.35
        for min_x, max_x, min_z, max_z, top_y in candidates:
            if (min_x - pad) <= x <= (max_x + pad) and (min_z - pad) <= z <= (max_z + pad):
                if top_y > height:
                    height = top_y
        return height

    def _pass_hole(self, x, z, kind):
        return any(
            hole.kind == kind
            and math.hypot(x - hole.x, z - hole.z) <= hole.radius * 0.72
            for hole in self.holes.values()
        )

    def mounted_macro_top(self, x, z, *, margin=0.0):
        """Only physical, resident district buildings. Never visual survey proxies."""
        if self._district_index is None:
            return None
        vectors = self.vector_buildings
        for box in self._district_index.at(x, z, swept_move=False):
            if (isinstance(box, BoxCollider) and box.label == "macro-building"
                    and id(box) not in self.breached_colliders
                    and not (vectors is not None and vectors.owns(box))
                    and box.height >= 4.
                    and abs(x - box.x) <= box.half_width + margin
                    and abs(z - box.z) <= box.half_depth + margin):
                if self.demoted_breach_check is not None and self.demoted_breach_check(box, x, box.height - 0.5, z):
                    continue
                return box.height
        return None

    def rooftop_height(self, x, z, current_y=0.0):
        """Return rooftop elevation if (x, z) lies on an intact building roof reachable from current_y."""
        best_h = 0.0
        cy = float(current_y)
        for collider in self.colliders:
            if id(collider) in self.breached_colliders:
                continue
            if not isinstance(collider, BoxCollider):
                continue
            if self.vector_buildings is not None and self.vector_buildings.owns(collider):
                best_h = max(best_h, self.vector_buildings.roof_height(collider, x, cy, z))
                continue
            h = float(getattr(collider, "height", 0.0))
            if h < 4.0:
                continue
            if (
                abs(x - collider.x) <= collider.half_width + 0.35
                and abs(z - collider.z) <= collider.half_depth + 0.35
                and cy >= h - 2.4
            ):
                if collider.footprint is not None and not _point_in_or_near_polygon(
                    collider.footprint, x, z, 0.35
                ):
                    continue
                if self.demoted_breach_check is not None and self.demoted_breach_check(
                    collider, x, h - 0.5, z
                ):
                    continue
                if h > best_h:
                    best_h = h
        return best_h

    def support_height(self, x, current_y, z):
        """Return highest walkable support surface (ground/rubble or intact rooftop) beneath current_y."""
        gh = self.ground_height(x, z)
        rh = self.rooftop_height(x, z, current_y)
        vectors = self.vector_buildings
        if (vectors is not None and vectors.floor_bins
                and not any(h.kind in ("terrain", "bridge")
                            and math.hypot(x - h.x, z - h.z) <= h.radius for h in self.holes.values())):
            floor = vectors.floor_height(x, z)
            if floor is not None:
                # VEC1 is the actual deformed top, not the analytic crater
                # function or a cluster-wide rubble rectangle.
                gh = floor
            elif self.flat_ground:
                # Outer flat-city districts outside authored road bins still use
                # exact voxel rubble_height instead of a cluster-wide rubble slab.
                gh = self.terrain_height(x, z)
            rubble = vectors.rubble_height(x, current_y, z)
            if rubble is not None:
                gh = max(gh, rubble)
        # 0 is the legacy sentinel for "no roof", not a plane across pits.
        return max(gh, rh) if rh > 0.0 else gh

    def blocked_3d(self, x, y, z, *, include_vector_buildings=True, radius=None, height=None,
                   swept_move=False):
        """Check terrain, obstacles and (when installed by the web arena) live building vectors."""
        if self.boundary_contains is not None:
            if not self.boundary_contains(x, z):
                return True
        elif math.hypot(x, z) > self.playable_radius:
            return True
        terrain_hole = self._pass_hole(x, z, "terrain")
        bridge_hole = self._pass_hole(x, z, "bridge")
        if (
            not self.flat_ground
            and not on_bridge(x, z)
            and land_height(x, z) < WATER_Y - 0.55
            and not terrain_hole
            and not bridge_hole
        ):
            return True
        cy = float(y)
        vectors = self.vector_buildings
        if include_vector_buildings and vectors is not None:
            vb_kw = {}
            if radius is not None:
                vb_kw["radius"] = radius
            if height is not None:
                vb_kw["height"] = height
            if vectors.blocked(x, cy, z, **vb_kw):
                return True
        candidates = (self.colliders if self._district_index is None
                      else self._district_index.at(x, z, swept_move))
        for collider in candidates:
            if id(collider) in self.breached_colliders or (vectors is not None and vectors.owns(collider)):
                continue
            if isinstance(collider, BoxCollider):
                h = float(getattr(collider, "height", 0.0))
                if h >= 4.0 and cy >= h - 1.6:
                    # Actor is standing on or flying above this building's rooftop
                    continue
                if (
                    abs(x - collider.x) <= collider.half_width + PLAYER_RADIUS
                    and abs(z - collider.z) <= collider.half_depth + PLAYER_RADIUS
                ):
                    if collider.footprint is not None and not _point_in_or_near_polygon(
                        collider.footprint, x, z, PLAYER_RADIUS
                    ):
                        continue
                    if self.demoted_breach_check is not None and self.demoted_breach_check(
                        collider, x, cy, z
                    ):
                        continue
                    if (
                        collider.label in ("house", "tower")
                        and self._pass_hole(x, z, "structure")
                    ):
                        continue
                    return True
            elif isinstance(collider, world_boss.ArenaRingCollider):
                if collider.contains_boundary(x, z):
                    return True
            elif (
                isinstance(collider, CircleCollider)
                and math.hypot(x - collider.x, z - collider.z)
                <= collider.radius + PLAYER_RADIUS
            ):
                if collider.label == "tree" and self._pass_hole(x, z, "tree"):
                    continue
                return True
        return False

    def blocked(self, x, z):
        if self.vector_buildings is not None:
            return self.blocked_3d(x, self.ground_height(x, z), z)
        if self.boundary_contains is not None:
            if not self.boundary_contains(x, z):
                return True
        elif math.hypot(x, z) > self.playable_radius:
            return True
        terrain_hole = self._pass_hole(x, z, "terrain")
        bridge_hole = self._pass_hole(x, z, "bridge")
        if (
            not self.flat_ground
            and not on_bridge(x, z)
            and land_height(x, z) < WATER_Y - 0.55
            and not terrain_hole
            and not bridge_hole
        ):
            return True
        for collider in self.colliders:
            if id(collider) in self.breached_colliders:
                continue
            if isinstance(collider, BoxCollider):
                if (
                    abs(x - collider.x) <= collider.half_width + PLAYER_RADIUS
                    and abs(z - collider.z) <= collider.half_depth + PLAYER_RADIUS
                ):
                    if collider.footprint is not None and not _point_in_or_near_polygon(
                        collider.footprint, x, z, PLAYER_RADIUS
                    ):
                        continue
                    if self.demoted_breach_check is not None and self.demoted_breach_check(
                        collider, x, 0.0, z
                    ):
                        continue
                    if (
                        collider.label in ("house", "tower")
                        and self._pass_hole(x, z, "structure")
                    ):
                        continue
                    return True
            elif isinstance(collider, world_boss.ArenaRingCollider):
                if collider.contains_boundary(x, z):
                    return True
            elif (
                isinstance(collider, CircleCollider)
                and
                math.hypot(x - collider.x, z - collider.z)
                <= collider.radius + PLAYER_RADIUS
            ):
                if (
                    collider.label == "tree"
                    and self._pass_hole(x, z, "tree")
                ):
                    continue
                if (
                    collider.label in ("tower", "data-stone")
                    and self._pass_hole(x, z, "structure")
                ):
                    continue
                return True
        return False

    def move(self, x, z, dx, dz):
        old_height = self.ground_height(x, z)
        next_x = x
        next_z = z
        if dx:
            candidate = x + dx
            candidate_height = self.ground_height(candidate, z)
            if (
                not self.blocked(candidate, z)
                and candidate_height <= old_height + 0.9
                and not (
                    not on_bridge(candidate, z)
                    and terrain_slope(candidate, z) > 1.65
                    and candidate_height > old_height + 0.035
                )
            ):
                next_x = candidate
        if dz:
            candidate = z + dz
            candidate_height = self.ground_height(next_x, candidate)
            if (
                not self.blocked(next_x, candidate)
                and candidate_height <= old_height + 0.9
                and not (
                    not on_bridge(next_x, candidate)
                    and terrain_slope(next_x, candidate) > 1.65
                    and candidate_height > old_height + 0.035
                )
            ):
                next_z = candidate
        return next_x, next_z

    def wading(self, x, z):
        return (
            not on_bridge(x, z)
            and WATER_Y - 0.55 <= land_height(x, z) < WATER_Y + 0.35
        )


class GoldenChainController:
    """Patrol one vector monster and freeze it beneath sky-and-ground chains."""

    FREEZE_SECONDS = 6.0

    def __init__(self, monster, entity, rasterizer):
        self.monster = monster
        self.entity = entity
        self.rasterizer = rasterizer
        self.glyphs = np.asarray(
            [
                entity.glyphs[index].position
                for index in monster.glyph_indexes
            ],
            dtype=np.float32,
        )
        self.indices = np.asarray(monster.glyph_indexes, dtype=np.intp)
        self.elapsed = 0.0
        self.freeze_remaining = 0.0
        self.center = (
            monster.anchor[0],
            land_height(*monster.anchor) + 1.8,
            monster.anchor[1],
        )

    @property
    def frozen(self):
        return self.freeze_remaining > 0.0

    def update(self, dt):
        if hasattr(self, 'combat_feel') and self.combat_feel.step_feel_timers(dt):
            return
        dt = float(dt) * float(getattr(self, 'time_scale', 1.0))
        if hasattr(self, 'roster'):
            combat_feel.step_actor_animations(self, dt, float(getattr(self, 'elapsed', 0.0)))
        if self.frozen:
            self.freeze_remaining = max(0.0, self.freeze_remaining - dt)
            return
        self.elapsed += dt
        axis_x, axis_z = self.monster.move_axis
        travel = math.sin(self.elapsed * 0.34) * self.monster.move_span
        bob = 0.08 * math.sin(self.elapsed * 2.2)
        if self.rasterizer is not None:
            self.rasterizer.offsets[self.indices, 0] = axis_x * travel
            self.rasterizer.offsets[self.indices, 1] = bob
            self.rasterizer.offsets[self.indices, 2] = axis_z * travel
        x = self.monster.anchor[0] + axis_x * travel
        z = self.monster.anchor[1] + axis_z * travel
        self.center = (x, land_height(x, z) + 1.8 + bob, z)

    def cast(self, camera):
        if self.frozen:
            return "Mist Warden is already sealed."
        eye, forward, _right, _up = camera.basis()
        to_target = (
            self.center[0] - eye[0],
            self.center[1] - eye[1],
            self.center[2] - eye[2],
        )
        length = math.sqrt(sum(value * value for value in to_target))
        if length > 48.0:
            return "Mist Warden is beyond chain range."
        aim = sum(a * b for a, b in zip(forward, to_target)) / max(length, 1e-9)
        if aim < 0.94:
            return "Aim at the Mist Warden to bind it."
        self.freeze_remaining = self.FREEZE_SECONDS
        return "Golden chains bind the Mist Warden."

    def _put_world(self, game, point, char, color):
        projected = game._project_world(point)
        if projected is None:
            return
        x, y, _depth = projected
        if 0 <= x < game.columns and 0 <= y < game.rows:
            game.grid.put_color(
                int(x),
                int(y),
                char,
                game.grid._resolve_color(color),
            )

    def draw(self, game):
        if not self.frozen:
            return
        cx, cy, cz = self.center
        ground = land_height(cx, cz)
        phase = (self.FREEZE_SECONDS - self.freeze_remaining) * 3.2
        for ring_radius, count in ((2.70, 44), (1.75, 32), (0.95, 20)):
            for index in range(count):
                angle = math.tau * index / count + phase * 0.55
                self._put_world(
                    game,
                    (
                        cx + ring_radius * math.cos(angle),
                        ground + 0.10,
                        cz + ring_radius * math.sin(angle),
                    ),
                    "◇" if index % 3 else "✦",
                    "#ffe08a" if index % 2 else "#b07825",
                )
        for spoke in range(8):
            angle = math.tau * spoke / 8.0 + phase * 0.55
            self._put_world(
                game,
                (
                    cx + 0.52 * math.cos(angle),
                    ground + 0.12,
                    cz + 0.52 * math.sin(angle),
                ),
                "=" if spoke % 2 else "✦",
                "#ffe08a",
            )
        for chain in range(4):
            phase_offset = math.tau * chain / 4.0
            for level in range(22):
                ratio = level / 21.0
                radius = 1.8 * (1.0 - ratio * 0.70)
                angle = phase_offset + ratio * math.tau * 1.15 + phase
                self._put_world(
                    game,
                    (
                        cx + radius * math.cos(angle),
                        ground + 14.0 * (1.0 - ratio) + cy * ratio,
                        cz + radius * math.sin(angle),
                    ),
                    "o" if level % 2 else "8",
                    "#ffe08a" if level % 3 else "#b07825",
                )
        for chain in range(3):
            phase_offset = math.tau * chain / 3.0 + 0.5
            for level in range(14):
                ratio = level / 13.0
                radius = 1.15 * (1.0 - ratio * 0.66)
                angle = phase_offset - ratio * math.tau * 0.9 + phase
                self._put_world(
                    game,
                    (
                        cx + radius * math.cos(angle),
                        ground + (cy - ground) * ratio,
                        cz + radius * math.sin(angle),
                    ),
                    "o" if level % 2 else "=",
                    "#ffd66d",
                )
        for y_offset, radius, count in (
            (-0.55, 0.68, 12),
            (0.0, 0.88, 16),
            (0.55, 0.62, 12),
        ):
            for index in range(count):
                angle = math.tau * index / count + phase
                self._put_world(
                    game,
                    (
                        cx + radius * math.cos(angle),
                        cy + y_offset,
                        cz + radius * math.sin(angle),
                    ),
                    "o" if index % 2 else "=",
                    "#ffe08a",
                )


@dataclass
class BinaryParticle:
    x: float
    y: float
    z: float
    vx: float
    vy: float
    vz: float
    char: str
    resting: float = 0.0


class DataDamageEffect:
    """A reversible, vector-backed breach with binary repair streams."""

    BREAK_DELAY = 4.2
    REPAIR_DURATION = 2.8

    def __init__(self, demo, entity):
        self.demo = demo
        self.entity = entity
        self.hidden = tuple(
            index
            for index in demo.glyph_indexes
            if entity.glyphs[index].position[1] > demo.cut_y
        )
        self.state = "ready"
        self.timer = 0.0
        self.particles = []
        self.rng = random.Random(20261207)

    def reset(self, rasterizer):
        if rasterizer is not None:
            rasterizer.active[list(self.hidden)] = True
        self.state = "ready"
        self.timer = 0.0
        self.particles.clear()

    def trigger(self, rasterizer, player_position):
        if self.state != "ready" or rasterizer is None:
            return "The data stone is still recompiling."
        x, z = self.demo.center
        if math.hypot(player_position[0] - x, player_position[2] - z) > 22.0:
            return "Move closer to the cyan data stone."
        rasterizer.active[list(self.hidden)] = False
        self.particles.clear()
        for particle_index, glyph_index in enumerate(self.hidden):
            if particle_index % 2:
                continue
            glyph = self.entity.glyphs[glyph_index]
            px, py, pz = glyph.position
            dx, dz = px - x, pz - z
            length = max(0.2, math.hypot(dx, dz))
            impulse = self.rng.uniform(1.0, 2.8)
            self.particles.append(BinaryParticle(
                x=px,
                y=py,
                z=pz,
                vx=dx / length * impulse + self.rng.uniform(-0.5, 0.5),
                vy=self.rng.uniform(1.0, 3.0),
                vz=dz / length * impulse + self.rng.uniform(-0.5, 0.5),
                char="0" if particle_index % 4 else "1",
            ))
        self.state = "ruptured"
        self.timer = 0.0
        return "Data fracture detected. The surface is rebuilding."

    def update(self, dt, rasterizer):
        if self.state == "ready" or rasterizer is None:
            return
        self.timer += dt
        for particle in self.particles:
            ground = land_height(particle.x, particle.z) + 0.08
            if particle.y > ground or particle.vy > 0:
                particle.vy -= 9.8 * dt
                particle.x += particle.vx * dt
                particle.y += particle.vy * dt
                particle.z += particle.vz * dt
                if particle.y <= ground:
                    particle.y = ground
                    particle.vx = particle.vz = particle.vy = 0.0
            else:
                particle.resting += dt
                if particle.resting > 0.65:
                    particle.y -= dt * 1.1
        self.particles = [
            particle
            for particle in self.particles
            if particle.y > land_height(particle.x, particle.z) - 1.4
            and self.timer < 7.5
        ]

        if self.state == "ruptured" and self.timer >= self.BREAK_DELAY:
            self.state = "repairing"
        if self.state == "repairing":
            progress = (self.timer - self.BREAK_DELAY) / self.REPAIR_DURATION
            threshold = self.demo.cut_y + (
                self.demo.top_y - self.demo.cut_y
            ) * min(1.0, progress)
            restore = [
                index
                for index in self.hidden
                if self.entity.glyphs[index].position[1] <= threshold
            ]
            rasterizer.active[restore] = True
            if progress >= 1.0:
                rasterizer.active[list(self.hidden)] = True
                self.state = "ready"
                self.timer = 0.0
                self.particles.clear()

    def draw(self, game):
        if self.state == "ready":
            return
        x, z = self.demo.center
        center = game._project_world((x, self.demo.cut_y, z))
        if center is not None:
            progress = 0.0
            if self.state == "repairing":
                progress = min(
                    1.0,
                    (self.timer - self.BREAK_DELAY) / self.REPAIR_DURATION,
                )
            half_width = max(2, int(10 * (1.0 - progress)))
            phase = int(self.timer * 12)
            for dy in range(-2, 3):
                for dx in range(-half_width, half_width + 1):
                    if (dx * 7 + dy * 11 + phase) % 5 == 0:
                        continue
                    char = "0" if (dx + dy + phase) % 2 else "1"
                    game.grid.put_color(
                        int(center[0]) + dx,
                        int(center[1]) + dy,
                        char,
                        game.grid._resolve_color(
                            "#6effc2" if char == "1" else "#2ca98d"
                        ),
                    )
            for strand in range(-half_width, half_width + 1, 3):
                for level in range(1, 10):
                    if (level + strand + phase) % 4 == 0:
                        continue
                    game.grid.put_color(
                        int(center[0]) + strand,
                        int(center[1]) - level,
                        "0" if (level + phase) % 2 else "1",
                        game.grid._resolve_color(
                            "#79ffd0" if level < 4 else "#247a68"
                        ),
                    )
        for particle in self.particles:
            projected = game._project_world((particle.x, particle.y, particle.z))
            if projected is None:
                continue
            px, py, _depth = projected
            if 0 <= px < game.columns and 0 <= py < game.rows:
                game.grid.put_color(
                    int(px),
                    int(py),
                    particle.char,
                    game.grid._resolve_color(
                        "#62ffd0" if particle.vy > -5 else "#237e6b"
                    ),
                )


def _cut_group(part):
    if part in ("ground", "grass-blade"):
        return ("ground", "grass-blade")
    if part.startswith("bridge-"):
        return ("bridge-deck", "bridge-rail", "bridge-post")
    if part.startswith("building-") or part.startswith("tower-"):
        return (
            "building-wall",
            "building-roof",
            "building-door",
            "building-window",
            "building-ridge",
            "tower-wall",
            "tower-roof",
        )
    if part.startswith("tree-"):
        return ("tree-trunk", "tree-crown")
    if part.startswith("shrine-") or part.startswith("shard-"):
        return (
            "shrine-base",
            "shrine-pillar",
            "shrine-core",
            "shard-pedestal",
        )
    return (part,)


def _part_ids_for_group(part):
    return {
        part_id_for_name(name)
        for name in _cut_group(part)
    }


def _is_anchored_part(part):
    return (
        part in SLASH_IMMUNE_PARTS
        or visual_director.classify_material(part) == "terrain"
    )


def _cut_radius(part):
    if part == "water":
        return 3.2
    if part.startswith("bridge-"):
        return 2.2
    if part.startswith("building-") or part.startswith("tower-"):
        return 2.8
    if part.startswith("tree-"):
        return 2.2
    return 2.2


def _cut_collision_kind(part):
    if part in ("ground", "grass-blade"):
        return "terrain"
    if part.startswith("bridge-"):
        return "bridge"
    if part.startswith("tree-"):
        return "tree"
    if (
        part.startswith("building-")
        or part.startswith("tower-")
        or part.startswith("shrine-")
        or part.startswith("shard-")
    ):
        return "structure"
    return "none"


def _cut_collision_radius(part, radius):
    if part in ("ground", "grass-blade"):
        return min(4.0, radius * 0.55)
    if part.startswith("bridge-"):
        return min(2.4, radius * 0.48)
    if part.startswith("tree-"):
        return min(1.4, radius * 0.30)
    if part in ("building-wall", "building-roof", "tower-wall", "tower-roof"):
        return min(1.8, radius * 0.28)
    return min(1.6, radius * 0.32)


@dataclass
class SpatialCut:
    identifier: int
    origin: tuple[float, float, float]
    part: str
    radius: float
    collision_radius: float
    hidden: tuple[int, ...]
    binary_points: tuple[tuple[float, float, float], ...]
    particles: list
    timer: float = 0.0
    state: str = "ruptured"


class SpatialCutManager:
    BREAK_DELAY = 4.2
    REPAIR_DURATION = 2.8
    MAX_CUTS = 8

    def __init__(self, entity, rasterizer, collision):
        self.entity = entity
        self.rasterizer = rasterizer
        self.collision = collision
        self.cuts = []
        self.next_identifier = 1
        self.rng = random.Random(9317)

    def reset(self):
        if self.rasterizer is not None:
            for cut in self.cuts:
                self.rasterizer.active[list(cut.hidden)] = True
        self.cuts.clear()
        if self.collision is not None:
            for identifier in list(self.collision.holes):
                self.collision.remove_hole(identifier)

    def cut(
        self,
        source_index,
        *,
        allow_overlap=False,
        extra_radius=0.0,
    ):
        if self.rasterizer is None:
            return "Spatial fracture is unavailable in this renderer."
        glyph_count = len(self.entity.glyphs)
        if not 0 <= source_index < glyph_count:
            return "Space slash missed."
        origin = self.entity.glyphs[source_index].position
        part = self.entity.glyphs[source_index].part
        if _is_anchored_part(part):
            return "Ground is anchored to the spatial fabric."
        if not allow_overlap and any(
            math.dist(origin, cut.origin) < cut.radius * 0.75
            and cut.state != "ready"
            for cut in self.cuts
        ):
            return "This space is already being rewritten."

        group_ids = _part_ids_for_group(part)
        radius = _cut_radius(part) + max(0.0, float(extra_radius))
        positions = self.rasterizer.positions
        distances = np.sum(
            (positions - np.asarray(origin, dtype=np.float32)) ** 2,
            axis=1,
        )
        candidates = np.flatnonzero(
            (distances <= radius * radius)
            & np.isin(self.rasterizer.part_ids, list(group_ids))
            & self.rasterizer.active
        )
        if not len(candidates):
            return "The slash found no connected vector space."

        hidden = tuple(int(index) for index in candidates)
        self.rasterizer.active[list(hidden)] = False
        particles = []
        step = max(1, len(hidden) // 90)
        for particle_index, glyph_index in enumerate(hidden[::step]):
            glyph = self.entity.glyphs[glyph_index]
            px, py, pz = glyph.position
            dx, dz = px - origin[0], pz - origin[2]
            length = max(0.2, math.hypot(dx, dz))
            impulse = self.rng.uniform(1.2, 3.7)
            particles.append(BinaryParticle(
                x=px,
                y=py,
                z=pz,
                vx=dx / length * impulse + self.rng.uniform(-0.7, 0.7),
                vy=self.rng.uniform(1.2, 3.6),
                vz=dz / length * impulse + self.rng.uniform(-0.7, 0.7),
                char="0" if particle_index % 3 else "1",
            ))
        binary_points = tuple(
            (
                origin[0] + self.rng.uniform(-radius, radius) * 0.92,
                origin[1] + self.rng.uniform(-radius * 0.62, radius * 0.62),
                origin[2] + self.rng.uniform(-radius, radius) * 0.92,
            )
            for _ in range(min(220, max(110, len(hidden) * 2)))
        )
        if len(self.cuts) >= self.MAX_CUTS:
            expired = self.cuts.pop(0)
            self.rasterizer.active[list(expired.hidden)] = True
            if self.collision is not None:
                self.collision.remove_hole(expired.identifier)
        identifier = self.next_identifier
        collision_radius = _cut_collision_radius(part, radius)
        self.cuts.append(SpatialCut(
            identifier=identifier,
            origin=origin,
            part=part,
            radius=radius,
            collision_radius=collision_radius,
            hidden=hidden,
            binary_points=binary_points,
            particles=particles,
        ))
        if self.collision is not None:
            self.collision.add_hole(
                identifier,
                origin[0],
                origin[2],
                collision_radius,
                _cut_collision_kind(part),
            )
        self.next_identifier += 1
        return f"Spatial cut opened: {len(hidden)} vector blocks."

    def update(self, dt, player_position):
        if self.rasterizer is None:
            return
        completed = []
        for cut in self.cuts:
            cut.timer += dt
            for particle in cut.particles:
                ground = land_height(particle.x, particle.z) + 0.08
                if particle.y > ground or particle.vy > 0:
                    particle.vy -= 9.8 * dt
                    particle.x += particle.vx * dt
                    particle.y += particle.vy * dt
                    particle.z += particle.vz * dt
                    if particle.y <= ground and particle.vy < 0:
                        particle.y = ground
                        particle.vx = particle.vz = particle.vy = 0.0
                else:
                    particle.resting += dt
                    if particle.resting > 0.55:
                        particle.y -= dt * 1.15
            cut.particles = [
                particle
                for particle in cut.particles
                if particle.y > land_height(particle.x, particle.z) - 1.5
            ]
            if cut.state == "ruptured" and cut.timer >= self.BREAK_DELAY:
                cut.state = "repairing"
            if cut.state == "repairing":
                progress = min(
                    1.0,
                    (cut.timer - self.BREAK_DELAY) / self.REPAIR_DURATION,
                )
                restore = [
                    index
                    for index in cut.hidden
                    if (
                        self.entity.glyphs[index].position[1]
                        <= cut.origin[1] + cut.radius * (2.0 * progress - 1.0)
                    )
                ]
                self.rasterizer.active[restore] = True
                if self.collision is not None:
                    self.collision.update_hole(
                        cut.identifier,
                        cut.collision_radius * max(0.0, 1.0 - progress),
                    )
                if progress >= 1.0:
                    self.rasterizer.active[list(cut.hidden)] = True
                    if self.collision is not None:
                        self.collision.remove_hole(cut.identifier)
                    cut.state = "ready"
                    completed.append(cut)
        for cut in completed:
            self.cuts.remove(cut)

    def draw(self, game):
        for cut in self.cuts:
            progress = 0.0
            if cut.state == "repairing":
                progress = min(
                    1.0,
                    (cut.timer - self.BREAK_DELAY) / self.REPAIR_DURATION,
                )
            restore_height = cut.origin[1] + cut.radius * (2.0 * progress - 1.0)
            phase = int(cut.timer * 18)
            for point_index, (x, y, z) in enumerate(cut.binary_points):
                if progress > 0 and y < restore_height:
                    continue
                projected = game._project_world((x, y, z))
                if projected is None:
                    continue
                px, py, _depth = projected
                if not (0 <= px < game.columns and 0 <= py < game.rows):
                    continue
                char = "1" if (point_index + phase) % 2 else "0"
                game.grid.put_color(
                    int(px),
                    int(py),
                    char,
                    game.grid._resolve_color(
                        "#77ffd2" if char == "1" else "#218f78"
                    ),
                )
            for strand in (-0.55, -0.2, 0.2, 0.55):
                for level in range(12):
                    if (level + phase + int(strand * 10)) % 4 == 0:
                        continue
                    projected = game._project_world((
                        cut.origin[0] + strand * cut.radius,
                        cut.origin[1] + level * cut.radius * 0.12,
                        cut.origin[2] + strand * cut.radius,
                    ))
                    if projected is None:
                        continue
                    px, py, _depth = projected
                    if 0 <= px < game.columns and 0 <= py < game.rows:
                        game.grid.put_color(
                            int(px),
                            int(py),
                            "0" if (level + phase) % 2 else "1",
                            game.grid._resolve_color(
                                "#5cffd0" if level < 7 else "#1d7565"
                            ),
                        )
            for particle in cut.particles:
                projected = game._project_world((
                    particle.x,
                    particle.y,
                    particle.z,
                ))
                if projected is None:
                    continue
                px, py, _depth = projected
                if 0 <= px < game.columns and 0 <= py < game.rows:
                    game.grid.put_color(
                        int(px),
                        int(py),
                        particle.char,
                        game.grid._resolve_color(
                            "#6fffd2" if particle.vy > -5 else "#247f6c"
                        ),
                    )


PLANAR_SLASH_IMMUNE_PARTS = SLASH_IMMUNE_PARTS | {
    "water",
    "monster-body",
    "monster-head",
    "monster-leg",
    "monster-horn",
    "mist-thrall-body",
    "mist-thrall-head",
    "mist-thrall-leg",
}
PASSIVE_CHARACTER_PREFIXES = ("boss-",)


def _is_character_part(part):
    return (
        _is_anchored_part(part)
        or part in PLANAR_SLASH_IMMUNE_PARTS
        or part.startswith(PASSIVE_CHARACTER_PREFIXES)
        or visual_director.classify_material(part)
        in {"creature", "boss-body", "boss-limb", "armor"}
    )


@dataclass
class PermanentPlanarCut:
    identifier: int
    indices: np.ndarray
    origins: np.ndarray
    pivot: np.ndarray
    axis: np.ndarray
    translation: np.ndarray
    velocity: np.ndarray
    angle: float = 0.0
    angular_velocity: float = 0.35
    settled: bool = False
    flash: float = 0.85


@dataclass
class CurvedSlashVisual:
    curve: skill_effects.SpatialCurve
    distance: float = 0.0
    age: float = 0.0
    speed: float = 105.0
    trail_length: float = 7.5

    @property
    def finished(self):
        return (
            self.distance >= self.curve.path_distance
            and self.age >= self.curve.path_distance / self.speed + 0.22
        )


class PlanarSlashSystem:
    """Forward slash that permanently separates the upper half of touched objects."""

    def __init__(self, entity, rasterizer):
        self.entity = entity
        self.rasterizer = rasterizer
        self.cuts = []
        self.curves = []
        self.environment_cell_size = 4.0
        self.environment_cells = defaultdict(list)
        glyph_count = (
            len(rasterizer.positions)
            if rasterizer is not None
            else len(entity.glyphs)
        )
        self.claimed = np.zeros(glyph_count, dtype=np.bool_)
        self.next_identifier = 1
        self.part_members = {
            part_id: np.flatnonzero(self.rasterizer.part_ids == part_id)
            for part_id in set(self.rasterizer.part_ids.tolist())
        } if rasterizer is not None else {}
        if rasterizer is not None:
            self._build_environment_index()

    def _environment_cell(self, point):
        cell = self.environment_cell_size
        return (
            int(math.floor(float(point[0]) / cell)),
            int(math.floor(float(point[1]) / cell)),
            int(math.floor(float(point[2]) / cell)),
        )

    def _build_environment_index(self):
        base_count = len(self.entity.glyphs)
        for index in range(base_count):
            key = self._environment_cell(self.rasterizer.positions[index])
            self.environment_cells[key].append(index)

    def reset(self):
        for cut in self.cuts:
            self.rasterizer.offsets[cut.indices] = 0.0
            self.claimed[cut.indices] = False
        self.cuts.clear()
        self.curves.clear()

    def fire_curve(self, curve, *, emit=True):
        if self.rasterizer is None:
            return "Spatial slash is unavailable in this renderer."
        if self.curves:
            self.curves.pop(0)
        self.curves.append(CurvedSlashVisual(curve))
        hits = self.emit_curve(curve) if emit else 0
        return (
            f"Space slash: {curve.path_distance:.1f} units, "
            f"{hits} environment cut(s)."
        )

    def _create_cut(self, source, group_indexes, right):
        source_position = (
            self.rasterizer.positions[source]
            + self.rasterizer.offsets[source]
        )
        cut_y = float(source_position[1])
        upper = np.asarray(
            [
                index
                for index in group_indexes
                if (
                    self.rasterizer.positions[index, 1]
                    + self.rasterizer.offsets[index, 1]
                ) > cut_y + 0.06
                and not self.claimed[index]
            ],
            dtype=np.intp,
        )
        if len(upper) < 3:
            return False
        origins = (
            self.rasterizer.positions[upper]
            + self.rasterizer.offsets[upper]
        ).copy()
        pivot = origins.mean(axis=0)
        axis = -np.asarray(right, dtype=np.float32)
        direction = np.asarray((0.0, 0.0, 1.0), dtype=np.float32)
        translation_velocity = np.asarray((
            direction[0] * 1.2 + right[0] * 0.8,
            0.2,
            direction[2] * 1.2 + right[2] * 0.8,
        ), dtype=np.float32)
        self.claimed[upper] = True
        self.cuts.append(PermanentPlanarCut(
            identifier=self.next_identifier,
            indices=upper,
            origins=origins,
            pivot=pivot,
            axis=axis,
            translation=np.zeros(3, dtype=np.float32),
            velocity=translation_velocity,
        ))
        self.next_identifier += 1
        return True

    def crossed_environment_indexes(self, curve, half_width):
        """Find live authored vector centers inside the curve's 3D capsules."""
        if self.rasterizer is None:
            return np.empty(0, dtype=np.intp)
        candidate_ids = set()
        span = max(1, int(math.ceil(float(half_width) / self.environment_cell_size + 0.5)))
        neighbors = range(-span, span + 1)
        for start, end, length in curve.sample_segments():
            steps = max(1, int(math.ceil(length / self.environment_cell_size)))
            for step in range(steps + 1):
                ratio = step / steps
                point = tuple(
                    start[index] + (end[index] - start[index]) * ratio
                    for index in range(3)
                )
                cx, cy, cz = self._environment_cell(point)
                for dx in neighbors:
                    for dy in neighbors:
                        for dz in neighbors:
                            candidate_ids.update(
                                self.environment_cells.get(
                                    (cx + dx, cy + dy, cz + dz),
                                    (),
                                )
                            )
        if not candidate_ids:
            return np.empty(0, dtype=np.intp)
        base_indexes = np.asarray(sorted(candidate_ids), dtype=np.intp)
        active = self.rasterizer.active[base_indexes]
        points = (
            self.rasterizer.positions[base_indexes]
            + self.rasterizer.offsets[base_indexes]
        )
        origin = np.asarray(curve.points[0], dtype=np.float32)
        reach = curve.path_distance + 2.5
        near_mask = np.sum((points - origin) ** 2, axis=1) <= reach * reach
        hit_mask = np.zeros(len(base_indexes), dtype=np.bool_)
        radius_squared = float(half_width) * float(half_width)
        for start, end, _length in curve.sample_segments():
            hit_mask |= (
                MonsterRoster._segment_distances_squared(
                    points,
                    start,
                    end,
                )
                <= radius_squared
            )
        return base_indexes[hit_mask & active & near_mask]

    def emit_curve(self, curve, half_width=1.15):
        """Cut each environment group at most once along a curved slash."""
        hits = set(self.crossed_environment_indexes(curve, half_width).tolist())
        groups = {}
        for index in hits:
            part = self.entity.glyphs[index].part
            if _is_character_part(part):
                continue
            groups.setdefault(_cut_group(part), []).append(index)
        hit_count = 0
        for indexes in sorted(groups.values()):
            eligible = np.asarray(
                [index for index in indexes if not self.claimed[index]],
                dtype=np.intp,
            )
            if not len(eligible):
                continue
            source = int(eligible[0])
            part = self.entity.glyphs[source].part
            group_ids = _part_ids_for_group(part)
            radius = _cut_radius(part) + half_width * 0.35
            origin = (
                self.rasterizer.positions[source]
                + self.rasterizer.offsets[source]
            )
            part_pools = [
                self.part_members[part_id]
                for part_id in group_ids
                if part_id in self.part_members
            ]
            if not part_pools:
                continue
            pool = np.concatenate(part_pools)
            distances = np.sum(
                (
                    self.rasterizer.positions[pool]
                    + self.rasterizer.offsets[pool]
                    - origin
                ) ** 2,
                axis=1,
            )
            local_candidates = np.flatnonzero(
                self.rasterizer.active[pool]
                & ~self.claimed[pool]
                & (distances <= radius * radius)
            )
            candidates = pool[local_candidates]
            if self._create_cut(
                source,
                candidates.tolist(),
                (1.0, 0.0, 0.0),
            ):
                hit_count += 1
        return hit_count

    def update(self, dt):
        for cut in self.cuts:
            if cut.settled:
                continue
            cut.velocity[1] -= 9.8 * dt
            cut.translation += cut.velocity * dt
            cut.angle += cut.angular_velocity * dt
            axis = cut.axis
            relative = cut.origins - cut.pivot
            cosine = math.cos(cut.angle)
            sine = math.sin(cut.angle)
            cross = np.cross(axis, relative)
            projection = relative @ axis
            rotated = (
                relative * cosine
                + cross * sine
                + axis[None, :] * (projection * (1.0 - cosine))[:, None]
            )
            moved = cut.pivot + rotated + cut.translation
            floors = np.asarray([
                land_height(float(x), float(z))
                for x, z in zip(moved[:, 0], moved[:, 2])
            ])
            penetration = float(np.max(floors - moved[:, 1]))
            if penetration > 0.0:
                cut.translation[1] += penetration
                moved[:, 1] += penetration
                cut.velocity[:] = 0.0
                cut.angular_velocity = 0.0
                cut.settled = True
            self.rasterizer.offsets[cut.indices] = moved - cut.origins
            cut.flash = max(0.0, cut.flash - dt)
        updated_curves = []
        for visual in self.curves:
            visual.age += dt
            visual.distance = min(
                visual.curve.path_distance,
                visual.distance + visual.speed * dt,
            )
            if not visual.finished:
                updated_curves.append(visual)
        self.curves = updated_curves

    def draw(self, game):
        for visual in self.curves:
            self._draw_curved_blade(game, visual)
        for cut in self.cuts:
            if cut.flash <= 0:
                continue
            for offset in (-1.4, 0.0, 1.4):
                projected = game._project_world((
                    cut.pivot[0] + offset,
                    cut.pivot[1],
                    cut.pivot[2],
                ))
                if projected is None:
                    continue
                x, y, _ = projected
                if 0 <= x < game.columns and 0 <= y < game.rows:
                    game.grid.put_color(
                        int(x),
                        int(y),
                        "\\" if offset else "=",
                        game.grid._resolve_color("#fff1b2"),
                    )

    def _draw_curved_blade(self, game, visual):
        """Draw a screen-readable crescent with a motion-stretched afterimage."""
        if visual.distance <= 0.0:
            return
        self._draw_screen_sweep(
            game,
            visual.curve,
            visual.distance,
            (
                "#684225",
                "#b66a31",
                "#ffc35c",
                "#fffdf2",
                "#fff0a8",
            ),
        )

    def draw_locked_curve(self, game, curve):
        """Draw the frozen time-cut as a cyan seam instead of a projectile tail."""
        self._draw_screen_sweep(
            game,
            curve,
            curve.path_distance,
            (
                "#163f48",
                "#247d88",
                "#55dfe4",
                "#d0ffff",
                "#87fbff",
            ),
        )
        projected = game._project_world(curve.points[-1])
        if projected is None:
            return
        center_x, center_y, _depth = projected
        for dy, char, color in (
            (-5, "|", "#7ce7ea"),
            (-4, ":", "#43c6d2"),
            (4, ":", "#43c6d2"),
            (5, "|", "#7ce7ea"),
        ):
            x = int(round(center_x))
            y = int(round(center_y + dy))
            if 0 <= x < game.columns and 0 <= y < game.rows:
                game.grid.put_color(
                    x,
                    y,
                    char,
                    game.grid._resolve_color(color),
                )

    def _draw_screen_sweep(self, game, curve, head_distance, colors):
        """Anchor a long blade trail and crescent to the projected strike point."""
        head = self._curve_point_at(curve, head_distance)
        head_projected = game._project_world(head)
        endpoint_projected = game._project_world(curve.points[-1])
        if head_projected is None or endpoint_projected is None:
            return
        head_x, head_y, _depth = head_projected
        screen_center = (game.columns * 0.5, game.rows * 0.5)
        direction_x = endpoint_projected[0] - screen_center[0]
        direction_y = endpoint_projected[1] - screen_center[1]
        if math.hypot(direction_x, direction_y) < 0.4:
            curve_delta = tuple(
                curve.points[-1][axis] - curve.points[0][axis]
                for axis in range(3)
            )
            _eye, _forward, camera_right, camera_up = game.camera.basis()
            direction_x = sum(
                curve_delta[axis] * camera_right[axis]
                for axis in range(3)
            )
            direction_y = -sum(
                curve_delta[axis] * camera_up[axis]
                for axis in range(3)
            )
        length = math.hypot(direction_x, direction_y)
        if length <= 1e-6:
            direction_x, direction_y, length = 1.0, -0.24, 1.028
        direction_x /= length
        direction_y /= length
        if abs(direction_y) < 0.10:
            direction_y = -0.24
            length = math.hypot(direction_x, direction_y)
            direction_x /= length
            direction_y /= length
        normal_x, normal_y = -direction_y, direction_x
        progress = min(1.0, max(0.0, head_distance / curve.path_distance))
        lead = min(40.0, game.columns * 0.15) * (1.0 - progress) ** 1.6
        head_x -= direction_x * lead
        head_y -= direction_y * lead
        trail_length = max(28, min(54, int(round(game.columns * 0.19))))
        tail = (
            head_x - direction_x * trail_length,
            head_y - direction_y * trail_length,
        )
        midpoint = (
            (tail[0] + head_x) * 0.5,
            (tail[1] + head_y) * 0.5,
        )
        control = (
            midpoint[0] - normal_x * trail_length * 0.11,
            midpoint[1] - normal_y * trail_length * 0.11,
        )

        def point_at(t):
            keep = 1.0 - t
            return (
                keep * keep * tail[0]
                + 2.0 * keep * t * control[0]
                + t * t * head_x,
                keep * keep * tail[1]
                + 2.0 * keep * t * control[1]
                + t * t * head_y,
            )

        samples = max(18, trail_length)
        for sample in range(0, samples + 1, 3):
            t = sample / samples
            x, y = point_at(t)
            for side in (-3.0, 3.0):
                self._put_slash_cell(
                    game,
                    x + normal_x * side,
                    y + normal_y * side,
                    "." if side < 0 else ":",
                    colors[0],
                )
        for sample in range(0, samples + 1, 2):
            t = sample / samples
            x, y = point_at(t)
            for side in (-1.7, 1.7):
                self._put_slash_cell(
                    game,
                    x + normal_x * side,
                    y + normal_y * side,
                    "~",
                    colors[1] if t < 0.68 else colors[2],
                )
        previous = point_at(0.0)
        for sample in range(samples + 1):
            t = sample / samples
            x, y = point_at(t)
            delta_x = x - previous[0]
            delta_y = y - previous[1]
            if abs(delta_x) > abs(delta_y) * 1.5:
                char = "-"
            elif delta_x * delta_y >= 0.0:
                char = "\\"
            else:
                char = "/"
            if t > 0.82:
                char = "="
            elif t < 0.24 and sample % 3:
                char = "."
            half_thickness = 0.25 + 3.25 * t * t
            width = int(round(half_thickness))
            for lateral in range(-width, width + 1):
                lateral_ratio = lateral / max(half_thickness, 1.0)
                if lateral < 0:
                    color = colors[4] if t > 0.30 else colors[2]
                elif lateral > 0:
                    color = colors[2] if t > 0.30 else colors[1]
                else:
                    color = colors[3]
                blade_char = char
                if abs(lateral_ratio) > 0.72:
                    blade_char = "~" if t > 0.55 else "."
                elif lateral != 0:
                    blade_char = "-"
                self._put_slash_cell(
                    game,
                    x + normal_x * lateral,
                    y + normal_y * lateral,
                    blade_char,
                    color,
                )
            previous = (x, y)

        crescent_span = max(8, min(17, int(round(game.columns * 0.055))))
        for layer, (advance, color) in enumerate((
            (3.2, colors[1]),
            (1.5, colors[2]),
            (0.0, colors[3]),
        )):
            for offset in range(-crescent_span, crescent_span + 1):
                ratio = offset / crescent_span
                x = (
                    head_x
                    + normal_x * offset
                    + direction_x * advance * (1.0 - ratio * ratio)
                )
                y = (
                    head_y
                    + normal_y * offset
                    + direction_y * advance * (1.0 - ratio * ratio)
                )
                if abs(ratio) > 0.91:
                    char = "."
                elif layer == 2 and abs(ratio) < 0.32:
                    char = "="
                else:
                    char = "-"
                self._put_slash_cell(game, x, y, char, color)
        for dx, dy, char in (
            (0, 0, "*"),
            (-1, 0, "+"),
            (1, 0, "+"),
            (0, -1, "|"),
            (0, 1, "|"),
        ):
            self._put_slash_cell(
                game,
                head_x + dx,
                head_y + dy,
                char,
                colors[4],
            )

    @staticmethod
    def _put_slash_cell(game, x, y, char, color):
        grid_x = int(round(x))
        grid_y = int(round(y))
        if 0 <= grid_x < game.columns and 0 <= grid_y < game.rows:
            game.grid.put_color(
                grid_x,
                grid_y,
                char,
                game.grid._resolve_color(color),
            )

    @staticmethod
    def _curve_point_at(curve, distance):
        remaining = max(0.0, min(curve.path_distance, float(distance)))
        for start, end, length in curve.sample_segments():
            if remaining <= length or length <= 1e-9:
                ratio = min(1.0, remaining / max(length, 1e-9))
                return tuple(
                    start[index] + (end[index] - start[index]) * ratio
                    for index in range(3)
                )
            remaining -= length
        return curve.points[-1]


class _GeometryBuilder:
    def __init__(self):
        self.glyphs = []
        self.colliders = []
        self.counts = Counter()

    def add(self, position, normal, char, color, part, alpha=255):
        if len(char) != 1 or char.isspace():
            raise ValueError(f"字符必须是一个非空字符: {char!r}")
        self.glyphs.append(glyph_vectors.GlyphVector(
            tuple(float(value) for value in position),
            _normalize(normal),
            char,
            color,
            alpha=int(alpha),
            part=part,
        ))
        self.counts[part] += 1

    def quad(
        self,
        origin,
        axis_u,
        axis_v,
        normal,
        columns,
        rows,
        char,
        color,
        part,
    ):
        columns = max(2, int(columns))
        rows = max(2, int(rows))
        for row in range(rows):
            v = row / (rows - 1)
            for column in range(columns):
                u = column / (columns - 1)
                self.add(
                    (
                        origin[0] + axis_u[0] * u + axis_v[0] * v,
                        origin[1] + axis_u[1] * u + axis_v[1] * v,
                        origin[2] + axis_u[2] * u + axis_v[2] * v,
                    ),
                    normal,
                    char,
                    color,
                    part,
                )


def _hash01(x, z, salt=0):
    value = math.sin(x * 12.9898 + z * 78.233 + salt * 37.719) * 43758.5453
    return value - math.floor(value)


def _terrain(builder):
    step = 2.2
    value = -WORLD_HALF
    while value <= WORLD_HALF:
        value += step
        z_value = -WORLD_HALF
        while z_value <= WORLD_HALF:
            z_value += step
            x = value + (_hash01(value, z_value, 1) - 0.5) * 1.9
            z = z_value + (_hash01(value, z_value, 2) - 0.5) * 1.9
            if math.hypot(x, z) > WORLD_HALF:
                continue
            height = land_height(x, z)
            slope = terrain_slope(x, z)
            normal = terrain_normal(x, z)
            river_distance = abs(z - river_center(x))
            road = abs(x) < 3.3 and -45.0 < z < 20.0
            mountain_trail = (
                z < -42.0
                and abs(x - (-18.0 + (z + 42.0) * 0.12)) < 3.1
            )
            if height > 29.0:
                char, color = "*", "#e9f4fa"
                alpha = 235
            elif height > 18.0:
                char, color = "^", "#7d8893"
                alpha = 225
            elif slope > 0.72:
                char, color = "#", "#5c6266"
                alpha = 230
            elif river_distance < 11.0:
                char, color = ",", "#586846"
                alpha = 175
            elif road or mountain_trail:
                char, color = (
                    "░" if _hash01(x, z, 3) > 0.45 else "="
                ), "#9a744d"
                alpha = 160
            else:
                mix = (
                    math.sin(x * 0.071 + z * 0.019)
                    + math.cos(z * 0.056 - x * 0.013)
                ) * 0.5
                shade = _hash01(x, z, 4)
                if slope > 0.24:
                    char = "/" if normal[0] >= 0.0 else "\\"
                elif shade < 0.32:
                    char = "'"
                elif shade < 0.72:
                    char = ","
                else:
                    char = "."
                green = 104 + int(20 * mix) + int(12 * _hash01(x, z, 5))
                red = 76 + int(10 * mix)
                blue = 92 + int(9 * math.cos(x * 0.031 - z * 0.043))
                color = f"#{red:02x}{green:02x}{blue:02x}"
                alpha = 150 if char in ("'", ",") else 175
            builder.add(
                (x, height, z),
                normal,
                char,
                color,
                "ground",
                alpha=alpha,
            )

    for x in [(-WORLD_HALF + index * 1.5) for index in range(
        int((WORLD_HALF * 2) / 1.5) + 1
    )]:
        center = river_center(x)
        for offset in [(-7.2 + index * 1.2) for index in range(13)]:
            z = center + offset
            if land_height(x, z) > WATER_Y + 0.7:
                continue
            char = "≈" if _hash01(x, z, 8) > 0.28 else "~"
            color = "#32a8ca" if _hash01(x, z, 9) > 0.36 else "#7ed8df"
            builder.add(
                (x, WATER_Y + 0.03 * math.sin(x * 0.35 + z * 0.18), z),
                (0.0, 1.0, 0.0),
                char,
                color,
                "water",
                alpha=225,
            )


def _add_house(builder, spec):
    cx, cz, width, depth, wall_height, roof_height, palette = spec
    base = land_height(cx, cz)
    x0, x1 = cx - width * 0.5, cx + width * 0.5
    z0, z1 = cz - depth * 0.5, cz + depth * 0.5
    top = base + wall_height
    wall, roof, trim = palette
    builder.quad(
        (x0, base, z1), (width, 0.0, 0.0), (0.0, wall_height, 0.0),
        (0.0, 0.0, 1.0), max(4, int(width)), max(3, int(wall_height * 1.4)),
        "#", wall, "building-wall",
    )
    builder.quad(
        (x1, base, z0), (-width, 0.0, 0.0), (0.0, wall_height, 0.0),
        (0.0, 0.0, -1.0), max(4, int(width)), max(3, int(wall_height * 1.4)),
        "#", "#6f4e40", "building-wall",
    )
    builder.quad(
        (x0, base, z0), (0.0, 0.0, depth), (0.0, wall_height, 0.0),
        (-1.0, 0.0, 0.0), max(3, int(depth)), max(3, int(wall_height * 1.4)),
        "|", "#684c42", "building-wall",
    )
    builder.quad(
        (x1, base, z1), (0.0, 0.0, -depth), (0.0, wall_height, 0.0),
        (1.0, 0.0, 0.0), max(3, int(depth)), max(3, int(wall_height * 1.4)),
        "|", wall, "building-wall",
    )
    builder.quad(
        (x0, top, z1), (width, 0.0, 0.0), (0.0, roof_height, -depth * 0.5),
        _normalize((0.0, depth * 0.5, roof_height)),
        max(5, int(width)), max(3, int(roof_height * 1.7)),
        "\\", roof, "building-roof",
    )
    builder.quad(
        (x0, top, z0), (width, 0.0, 0.0), (0.0, roof_height, depth * 0.5),
        _normalize((0.0, depth * 0.5, -roof_height)),
        max(5, int(width)), max(3, int(roof_height * 1.7)),
        "/", "#a96f52", "building-roof",
    )

    door_x = cx + width * 0.18
    for y in [base + wall_height * ratio for ratio in (0.16, 0.38, 0.62)]:
        builder.add(
            (door_x, y, z1 + 0.04),
            (0.0, 0.0, 1.0),
            "D",
            "#2d2024",
            "building-door",
        )
    for offset in (-0.27, 0.27):
        for y in (base + wall_height * 0.58, base + wall_height * 0.76):
            builder.add(
                (cx + offset * width, y, z1 + 0.05),
                (0.0, 0.0, 1.0),
                "o",
                trim,
                "building-window",
            )
    for x in [x0 + width * index / 5 for index in range(1, 5)]:
        builder.add(
            (x, top + roof_height, cz),
            (0.0, 1.0, 0.0),
            "=",
            trim,
            "building-ridge",
        )
    builder.colliders.append(
        BoxCollider(cx, cz, width * 0.5 + 0.45, depth * 0.5 + 0.45, "house")
    )


def _add_tower(builder, cx, cz):
    base = land_height(cx, cz)
    height = 12.0
    radius = 3.2
    for level in range(9):
        y = base + height * level / 8.0
        for index in range(22):
            angle = math.tau * index / 22
            x = cx + radius * math.cos(angle)
            z = cz + radius * math.sin(angle)
            normal = _normalize((math.cos(angle), 0.0, math.sin(angle)))
            char = "|" if abs(math.cos(angle)) < 0.55 else "="
            builder.add((x, y, z), normal, char, "#786b55", "tower-wall")
    roof_y = base + height
    for ring, (ring_y, ring_radius) in enumerate((
        (roof_y, 4.5),
        (roof_y + 2.1, 3.3),
        (roof_y + 4.1, 1.8),
        (roof_y + 5.6, 0.7),
    )):
        for index in range(max(5, 20 - ring * 3)):
            angle = math.tau * index / max(5, 20 - ring * 3)
            builder.add(
                (
                    cx + ring_radius * math.cos(angle),
                    ring_y,
                    cz + ring_radius * math.sin(angle),
                ),
                _normalize((math.cos(angle), 0.55, math.sin(angle))),
                "^",
                "#9b4d42",
                "tower-roof",
            )
    builder.colliders.append(CircleCollider(cx, cz, radius + 0.35, "tower"))


def _add_shrine(builder, cx, cz):
    base = land_height(cx, cz)
    for radius, count, char in ((4.8, 32, "."), (3.4, 26, "=")):
        for index in range(count):
            angle = math.tau * index / count
            builder.add(
                (cx + radius * math.cos(angle), base + 0.1, cz + radius * math.sin(angle)),
                (0.0, 1.0, 0.0),
                char,
                "#8a876f",
                "shrine-base",
            )
    for angle in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5):
        px = cx + 2.2 * math.cos(angle)
        pz = cz + 2.2 * math.sin(angle)
        for level in range(5):
            builder.add(
                (px, base + 0.35 + level * 0.72, pz),
                (0.0, 0.0, 1.0),
                "|" if level < 3 else "+",
                "#b8a56f",
                "shrine-pillar",
            )
    for level in range(7):
        builder.add(
            (cx, base + 0.5 + level * 0.65, cz),
            (0.0, 0.0, 1.0),
            "*" if level > 3 else "|",
            "#ffd780",
            "shrine-core",
        )
    builder.colliders.append(CircleCollider(cx, cz, 1.1, "shrine"))


def _add_bridge(builder):
    z_count = int((BRIDGE_Z1 - BRIDGE_Z0) * 2.2)
    x_count = int(BRIDGE_HALF_WIDTH * 3)
    builder.quad(
        (-BRIDGE_HALF_WIDTH, BRIDGE_Y, BRIDGE_Z0),
        (BRIDGE_HALF_WIDTH * 2, 0.0, 0.0),
        (0.0, 0.0, BRIDGE_Z1 - BRIDGE_Z0),
        (0.0, 1.0, 0.0),
        x_count,
        z_count,
        "=",
        "#9a633d",
        "bridge-deck",
    )
    for x in (-BRIDGE_HALF_WIDTH, BRIDGE_HALF_WIDTH):
        for index in range(z_count):
            z = BRIDGE_Z0 + (BRIDGE_Z1 - BRIDGE_Z0) * index / (z_count - 1)
            builder.add((x, BRIDGE_Y + 1.0, z), (0.0, 0.0, 1.0), "|", "#ba8350", "bridge-rail")
        for z in (BRIDGE_Z0, (BRIDGE_Z0 + BRIDGE_Z1) * 0.5, BRIDGE_Z1):
            for y in (BRIDGE_Y + 0.35, BRIDGE_Y + 0.7, BRIDGE_Y + 1.05):
                builder.add((x, y, z), (0.0, 0.0, 1.0), "|", "#7e5234", "bridge-post")


def _add_pedestal(builder, x, z, active):
    base = ground_height(x, z)
    color = "#ffd77a" if active else "#8f8060"
    for index in range(12):
        angle = math.tau * index / 12
        builder.add(
            (x + 0.75 * math.cos(angle), base + 0.18, z + 0.75 * math.sin(angle)),
            (0.0, 1.0, 0.0),
            "=",
            color,
            "shard-pedestal",
        )


def _add_data_stone(builder, x=6.5, z=40.0):
    base = land_height(x, z)
    top = base + 4.2
    cut = base + 1.45
    start = len(builder.glyphs)
    width = 1.15
    depth = 1.05
    levels = 13
    for level in range(levels):
        y = base + (top - base) * level / (levels - 1)
        for face in range(4):
            side = -1.0 if face < 2 else 1.0
            for column in range(5):
                ratio = -1.0 + 2.0 * column / 4.0
                if face < 2:
                    px = x + width * ratio
                    pz = z + depth * side
                    normal = (0.0, 0.0, side)
                else:
                    px = x + width * side
                    pz = z + depth * ratio
                    normal = (side, 0.0, 0.0)
                builder.add(
                    (px, y, pz),
                    normal,
                    "|" if face >= 2 else "=",
                    "#42cba8" if level % 3 else "#b9ffe8",
                    "shrine-pillar",
                )
    for row in range(4):
        for column in range(5):
            builder.add(
                (
                    x + width * (-1.0 + 2.0 * column / 4.0),
                    top,
                    z + depth * (-1.0 + 2.0 * row / 3.0),
                ),
                (0.0, 1.0, 0.0),
                "=",
                "#86efd0",
                "shrine-pillar",
            )
    builder.colliders.append(CircleCollider(x, z, 1.25, "data-stone"))
    return DestructibleDemo(
        identifier="data-stone",
        center=(x, z),
        base_y=base,
        cut_y=cut,
        top_y=top,
        glyph_indexes=tuple(range(start, len(builder.glyphs))),
    )


def _add_monster(builder, x=10.0, z=8.0):
    base = land_height(x, z)
    start = len(builder.glyphs)

    def ellipsoid(cx, cy, cz, rx, ry, rz, part, char, color):
        latitudes = 7
        longitudes = 14
        for latitude in range(1, latitudes):
            phi = math.pi * latitude / latitudes
            for longitude in range(longitudes):
                theta = math.tau * longitude / longitudes
                normal = _normalize((
                    math.sin(phi) * math.cos(theta) / max(rx, 0.1),
                    math.cos(phi) / max(ry, 0.1),
                    math.sin(phi) * math.sin(theta) / max(rz, 0.1),
                ))
                builder.add(
                    (
                        cx + rx * math.sin(phi) * math.cos(theta),
                        cy + ry * math.cos(phi),
                        cz + rz * math.sin(phi) * math.sin(theta),
                    ),
                    normal,
                    char,
                    color,
                    part,
                )

    ellipsoid(
        x,
        base + 1.75,
        z,
        1.45,
        0.78,
        0.82,
        "monster-body",
        "▓",
        "#59486b",
    )
    ellipsoid(
        x + 1.35,
        base + 2.0,
        z,
        0.72,
        0.68,
        0.68,
        "monster-head",
        "▒",
        "#786187",
    )
    for lx in (-0.82, 0.76):
        for lz in (-0.42, 0.42):
            for level in range(5):
                builder.add(
                    (x + lx, base + 1.15 * level / 4.0, z + lz),
                    (0.0, 0.0, 1.0 if lz > 0 else -1.0),
                    "|",
                    "#43364f",
                    "monster-leg",
                )
    for dz in (-0.32, 0.32):
        for level in range(4):
            builder.add(
                (
                    x + 1.62 + level * 0.16,
                    base + 2.42 + level * 0.24,
                    z + dz,
                ),
                (1.0, 0.2, dz),
                "/",
                "#e4b85d",
                "monster-horn",
            )
    for dz in (-0.25, 0.25):
        builder.add(
            (x + 1.87, base + 2.12, z + dz),
            (1.0, 0.0, dz),
            "*",
            "#ffd66d",
            "monster-head",
        )
    indexes = tuple(range(start, len(builder.glyphs)))
    upper_cut = base + 1.55
    return world_boss.MonsterActor(
        identifier="mist-warden",
        preset="warden",
        anchor=(x, z),
        glyph_indexes=indexes,
        base_y=base,
        max_hp=180.0,
        hp=180.0,
        speed=0.75,
        move_axis=(1.0, 0.0),
        move_span=5.0,
        center_height=2.05,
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


def _add_tree(builder, x, z, seed, pine):
    base = land_height(x, z)
    height = 7.8 + 2.8 * _hash01(x, z, seed)
    trunk_color = "#704933"
    for level in range(6):
        builder.add(
            (x, base + height * level / 5.0, z),
            (0.0, 0.0, 1.0),
            "|",
            trunk_color,
            "tree-trunk",
        )
    if pine:
        layers = ((2.8, height * 0.52), (2.15, height * 0.70), (1.35, height * 0.86), (0.55, height))
        rng = random.Random(seed * 7919 + 17)
        for ring, (radius, ring_height) in enumerate(layers):
            count = max(5, 14 - ring * 2)
            for index in range(count):
                angle = (
                    math.tau * index / count
                    + rng.uniform(-0.12, 0.12)
                )
                local_radius = radius * rng.uniform(0.86, 1.12)
                builder.add(
                    (
                        x + local_radius * math.cos(angle),
                        base + ring_height + rng.uniform(-0.28, 0.28),
                        z + local_radius * math.sin(angle),
                    ),
                    _normalize((math.cos(angle), 0.42, math.sin(angle))),
                    "^",
                    "#2f7756" if ring < 3 else "#50936b",
                    "tree-crown",
                )
    else:
        rng = random.Random(seed * 104729 + 31)
        clusters = (
            (0.0, 0.0, 0.72, 2.55, 1.75),
            (-1.35, 0.25, 0.67, 1.85, 1.45),
            (1.30, -0.30, 0.70, 1.95, 1.55),
            (0.20, 1.20, 0.78, 1.80, 1.40),
            (-0.45, -1.25, 0.64, 1.65, 1.30),
        )
        for cluster_x, cluster_z, center, radius_x, radius_y in clusters:
            center_y = base + height * center + rng.uniform(-0.18, 0.18)
            for latitude in range(4):
                phi = math.pi * (latitude + 0.55) / 4.55
                ring_radius = math.sin(phi)
                for longitude in range(9):
                    theta = (
                        math.tau * longitude / 9
                        + latitude * 0.31
                        + rng.uniform(-0.08, 0.08)
                    )
                    normal = _normalize((
                        math.sin(phi) * math.cos(theta) / radius_x,
                        math.cos(phi) / radius_y,
                        math.sin(phi) * math.sin(theta) / radius_x,
                    ))
                    builder.add(
                        (
                            x + cluster_x + radius_x * ring_radius * math.cos(theta),
                            center_y + radius_y * math.cos(phi),
                            z + cluster_z + radius_x * ring_radius * math.sin(theta),
                        ),
                        normal,
                        "^" if normal[1] > 0.58 else "*" if rng.random() < 0.70 else "o",
                        (
                            "#5ca66b"
                            if normal[1] > 0.42
                            else "#43875c"
                            if normal[1] > -0.20
                            else "#326b4b"
                        ),
                        "tree-crown",
                    )
    builder.colliders.append(CircleCollider(x, z, 0.72, "tree"))


def _add_trees(builder, shards):
    randomizer = random.Random(20261207)
    placed = []
    attempts = 0
    while len(placed) < 48 and attempts < 1600:
        attempts += 1
        angle = randomizer.uniform(0.0, math.tau)
        distance = math.sqrt(randomizer.random()) * 82.0
        x = math.cos(angle) * distance
        z = math.sin(angle) * distance
        if land_height(x, z) < WATER_Y + 0.8:
            continue
        if abs(x) < 5.0 and -52.0 < z < 46.0:
            continue
        if any(
            abs(x - house[0]) < house[2] * 0.9
            and abs(z - house[1]) < house[3] * 1.4
            for house in HOUSES
        ):
            continue
        if math.hypot(
            x - world_boss.ARENA_CENTER[0],
            z - world_boss.ARENA_CENTER[1],
        ) < world_boss.ARENA_RADIUS + 3.0:
            continue
        if any(math.hypot(x - sx, z - sz) < 5.0 for _name, _label, (sx, sz) in shards):
            continue
        if any(math.hypot(x - px, z - pz) < 3.2 for px, pz in placed):
            continue
        placed.append((x, z))
        _add_tree(builder, x, z, len(placed), pine=(len(placed) % 3 != 0))


def _add_grass_tufts(builder):
    randomizer = random.Random(7319)
    placed = 0
    attempts = 0
    while placed < 430 and attempts < 5000:
        attempts += 1
        angle = randomizer.uniform(0.0, math.tau)
        distance = math.sqrt(randomizer.random()) * 88.0
        x = math.cos(angle) * distance
        z = math.sin(angle) * distance
        height = land_height(x, z)
        if height < WATER_Y + 0.55 or height > 14.0:
            continue
        if terrain_slope(x, z) > 0.62:
            continue
        if abs(x) < 4.0 and -50.0 < z < 46.0:
            continue
        if any(
            abs(x - house[0]) < house[2] * 0.75
            and abs(z - house[1]) < house[3] * 0.9
            for house in HOUSES
        ):
            continue
        if math.hypot(
            x - world_boss.ARENA_CENTER[0],
            z - world_boss.ARENA_CENTER[1],
        ) < world_boss.ARENA_RADIUS - 1.0:
            continue
        if any(
            isinstance(item, CircleCollider)
            and math.hypot(x - item.x, z - item.z) < item.radius + 1.0
            for item in builder.colliders
        ):
            continue
        blade_count = randomizer.randint(3, 6)
        tuft_height = randomizer.uniform(0.5, 1.35)
        for blade in range(blade_count):
            spread = 0.35 * (blade - (blade_count - 1) * 0.5)
            lean = randomizer.uniform(-0.32, 0.32)
            char = "/" if lean < -0.09 else "\\" if lean > 0.09 else "|"
            for segment in range(3):
                ratio = segment / 2.0
                builder.add(
                    (
                        x + spread + lean * ratio,
                        height + tuft_height * ratio,
                        z + lean * 0.45 * ratio,
                    ),
                    _normalize((lean, 1.0, -0.15)),
                    char if segment < 2 else "'",
                    "#8fbd62" if segment < 2 else "#d1df86",
                    "grass-blade",
                )
        placed += 1


def build_world():
    builder = _GeometryBuilder()
    _terrain(builder)
    _add_bridge(builder)
    for house in HOUSES:
        _add_house(builder, house)
    _add_tower(builder, -31.0, -5.0)
    shrine = (0.0, -25.0)
    _add_shrine(builder, *shrine)
    destructible = _add_data_stone(builder)
    arena = world_boss.add_arena(builder, ground_height)
    boss = world_boss.add_colossus(builder, ground_height)
    monster = _add_monster(builder)
    thralls = tuple(
        world_boss.add_thrall(
            builder,
            ground_height,
            x,
            z,
            identifier=f"mist-thrall-{index}",
        )
        for index, (x, z) in enumerate(
            ((44.0, -27.0), (66.0, -42.0), (49.0, -49.0)),
            start=1,
        )
    )
    actors = (monster, boss, *thralls)
    for _identifier, _label, (x, z) in SHARDS:
        _add_pedestal(builder, x, z, True)
    _add_trees(builder, SHARDS)
    _add_grass_tufts(builder)

    entity = glyph_vectors.VectorEntity(
        identifier="sunfall-vale-world",
        name="日光谷字符向量世界",
        kind="game-world",
        material="procedural low-poly terrain, water, timber and vegetation",
        glyphs=tuple(builder.glyphs),
        description="程序化村落、山脊、河流、木桥、树林与日火石阵。",
        splat_radius=1,
        geometry_source="engine/world_game.py:build_world",
    )
    glyph_vectors._validate_entity(entity)
    stats = dict(builder.counts)
    stats["total-glyphs"] = len(builder.glyphs)
    material_audit = visual_director.audit_materials(
        glyph.part for glyph in builder.glyphs
    )
    stats["visual-material-categories"] = material_audit["categories"]
    stats["visual-unknown-material-count"] = material_audit["unknown"]
    stats["visual-material-warnings"] = material_audit["warnings"]
    stats["houses"] = len(HOUSES)
    stats["trees"] = sum(1 for item in builder.colliders if item.label == "tree")
    stats["shards"] = len(SHARDS)
    stats["boss-glyphs"] = len(boss.glyph_indexes)
    stats["arena-glyphs"] = sum(
        1 for glyph in entity.glyphs if glyph.part.startswith("arena-")
    )
    return WorldData(
        entity=entity,
        colliders=tuple(builder.colliders),
        shards=tuple((identifier, label, x, z) for identifier, label, (x, z) in SHARDS),
        destructible=destructible,
        monster=monster,
        boss=boss,
        actors=actors,
        arena=arena,
        shrine=shrine,
        start=(0.0, 54.0),
        stats=stats,
    )


def _seed_spawn(actor):
    return {
        "id": actor.identifier,
        "preset": actor.preset,
        "anchor": [actor.anchor[0], actor.anchor[1]],
        "hp": actor.max_hp,
        "speed": actor.speed,
        "size": actor.size,
        "builtin": True,
    }


def _translated_entity(entity, anchor_x, ground_y, anchor_z):
    minimum_y = min(glyph.position[1] for glyph in entity.glyphs)
    center_x = sum(glyph.position[0] for glyph in entity.glyphs) / len(entity.glyphs)
    center_z = sum(glyph.position[2] for glyph in entity.glyphs) / len(entity.glyphs)
    glyphs = tuple(
        glyph_vectors.GlyphVector(
            (
                anchor_x + glyph.position[0] - center_x,
                ground_y + glyph.position[1] - minimum_y,
                anchor_z + glyph.position[2] - center_z,
            ),
            glyph.normal,
            glyph.char,
            glyph.color,
            alpha=glyph.alpha,
            weights=glyph.weights,
            part=glyph.part,
        )
        for glyph in entity.glyphs
    )
    return glyph_vectors.VectorEntity(
        identifier=entity.identifier,
        name=entity.name,
        kind=entity.kind,
        material=entity.material,
        glyphs=glyphs,
        bones=entity.bones,
        description=entity.description,
        splat_radius=entity.splat_radius,
        geometry_source=entity.geometry_source,
    )


def _offset_actor_indexes(actor, offset):
    actor.glyph_indexes = tuple(index + offset for index in actor.glyph_indexes)
    actor.upper_glyphs = tuple(index + offset for index in actor.upper_glyphs)
    actor.lower_glyphs = tuple(index + offset for index in actor.lower_glyphs)
    actor.core_indexes = tuple(index + offset for index in actor.core_indexes)
    actor.part_glyphs = {
        name: tuple(index + offset for index in indexes)
        for name, indexes in actor.part_glyphs.items()
    }
    actor.armor = tuple(
        world_boss.ArmorPlate(
            plate.identifier,
            tuple(index + offset for index in plate.glyph_indexes),
            plate.destroyed,
        )
        for plate in actor.armor
    )


@dataclass(frozen=True)
class ActorSlashHit:
    actor: world_boss.MonsterActor
    parts: tuple[str, ...]
    armor_indexes: tuple[int, ...]
    glyph_indexes: tuple[int, ...]


@dataclass
class BlackHoleField:
    center: tuple[float, float, float]
    remaining: float = 2.4
    radius: float = 13.0
    strength: float = 0.22
    capacity: float = 1200.0
    freeze: bool = False
    affected: set[str] = field(default_factory=set)
    rejected: set[str] = field(default_factory=set)


@dataclass
class SlashImpact:
    point: tuple[float, float, float]
    age: float = 0.0
    scale: float = 1.0
    duration: float = 0.42
    delay: float = 0.14


@dataclass
class PendingTimeSlash:
    composite: skill_composition.CompositeSkill
    curve: skill_effects.SpatialCurve
    hits: tuple[ActorSlashHit, ...]
    remaining: float


class MonsterRoster:
    """Keep versioned roster documents and the live shared glyph scene in sync."""

    def __init__(self, actors, rasterizer, entity=None, runtime_dir=None, *, controller_actor=None):
        self.controller_actor = controller_actor
        self.runtime_dir = Path(runtime_dir or world_runtime.default_runtime_dir())
        self.roster_path = self.runtime_dir / "world-roster.json"
        self.rasterizer = rasterizer
        self.entity = entity
        self.base_actors = {actor.identifier: actor for actor in actors}
        self.actors = dict(self.base_actors)
        self.dynamic_entities = []
        self.dynamic_ids = set()
        self.dynamic_part_names = {}
        self.last_revision = 0
        self.last_check = -1.0
        self.sever_elapsed = {}
        self.cut_cache = {}
        self.on_append = None
        self.command_nonce = 0
        self.pending_command = None
        self.seed = {
            "format": world_runtime.ROSTER_FORMAT,
            "revision": 1,
            "spawns": [_seed_spawn(actor) for actor in actors],
        }
        if not self.roster_path.exists():
            world_runtime.atomic_write_json(self.roster_path, self.seed)
        self.sync(force=True)

    @property
    def scene_entities(self):
        return tuple(self.dynamic_entities)

    def sync(self, force=False):
        document = world_runtime.load_roster(self.roster_path, self.seed["spawns"])
        revision = document["revision"]
        if not force and revision == self.last_revision:
            return False
        by_id = {
            spawn["id"]: spawn
            for spawn in document["spawns"]
        }
        command = document.get("command")
        if (
            isinstance(command, dict)
            and int(command.get("nonce", 0)) > self.command_nonce
        ):
            self.command_nonce = int(command["nonce"])
            self.pending_command = command
        for identifier, actor in self.actors.items():
            actor.roster_visible = identifier in by_id

        for identifier, spawn in by_id.items():
            actor = self.actors.get(identifier)
            if actor is None:
                actor = self._create_dynamic_actor(spawn)
                if actor is None:
                    continue
                self.actors[identifier] = actor
            actor.roster_visible = True
            self._apply_spawn_stats(actor, spawn)
        self.last_revision = revision
        self._sync_visibility()
        return True

    def take_pending_command(self):
        command, self.pending_command = self.pending_command, None
        return command

    def _apply_spawn_stats(self, actor, spawn):
        requested_hp = float(spawn.get("hp", actor.max_hp))
        if abs(requested_hp - actor.max_hp) > 1e-6:
            ratio = actor.hp / max(actor.max_hp, 1e-6) if actor.alive else 0.0
            actor.max_hp = requested_hp
            if actor.alive:
                actor.hp = min(requested_hp, requested_hp * ratio)
        actor.speed = float(spawn.get("speed", actor.speed))
        actor.size = float(spawn.get("size", actor.size))
        if "faction" in spawn:
            actor.faction = str(spawn["faction"])
        if "ai_archetype" in spawn:
            actor.ai_archetype = str(spawn["ai_archetype"])

    def _create_dynamic_actor(self, spawn):
        if self.rasterizer is None:
            return None
        import semantic_plan

        preset = spawn["preset"]
        x, z = (float(value) for value in spawn["anchor"])
        builder = _GeometryBuilder()
        if preset == "warden":
            actor = _add_monster(builder, x, z)
        elif preset in ("yuta_okkotsu", "rika", "rift_runner"):
            import yuta_combat
            actor = yuta_combat.build_proxy(builder, ground_height, x, z, preset, spawn["id"])
        elif preset == "thrall":
            actor = world_boss.add_thrall(
                builder,
                ground_height,
                x,
                z,
                identifier=spawn["id"],
            )
        elif preset in (
            "colossus",
            "mahoraga",
            "sukuna_vessel",
            "mirror_phantom",
            "abyss_seraph",
            merlin_boss.MERLIN_PRESET,
            shinjuku_duel.GOJO_PRESET,
            shinjuku_duel.SUKUNA_PRESET,
            shinjuku_duel.AGITO_PRESET,
        ):
            fn = getattr(world_boss, f"add_{preset}")
            actor = fn(builder, ground_height, x, z) if preset == "colossus" else fn(builder, ground_height, x, z, identifier=spawn["id"])
        elif preset in world_boss.CUSTOM_BOSS_BLUEPRINTS:
            actor = world_boss.build_boss_from_blueprint(
                world_boss.CUSTOM_BOSS_BLUEPRINTS[preset], builder, ground_height, x, z, identifier=spawn["id"]
            )
        elif preset == "mesh":
            actor = mesh_sculptor.load_mesh_as_boss(
                spawn["mesh_path"],
                builder,
                ground_height,
                preset="mesh",
                identifier=spawn["id"],
                x=x,
                z=z,
                target_height=float(spawn.get("target_height", 18.0)),
                sample_count=int(spawn.get("sample_count", 8000)),
                hp=float(spawn.get("hp", 1400.0)),
            )
        elif preset in mesh_sculptor.MESH_BOSS_REGISTRY:
            actor = mesh_sculptor.build_registered_mesh_boss(
                preset, builder, ground_height, x, z, identifier=spawn["id"]
            )
        else:
            asset = semantic_plan.compile_plan(spawn["plan"])
            entity = _translated_entity(
                asset.entity,
                x,
                ground_height(x, z),
                z,
            )
            entity = glyph_vectors.VectorEntity(
                identifier=spawn["id"],
                name=entity.name,
                kind="game/roster-custom",
                material=entity.material,
                glyphs=entity.glyphs,
                bones=entity.bones,
                description=entity.description,
                splat_radius=entity.splat_radius,
                geometry_source=entity.geometry_source,
            )
            actor = self._custom_actor(spawn["id"], x, z, entity)
            start = self.rasterizer.append_entity(entity)
            _offset_actor_indexes(actor, start)
            self._register_part_names(entity, start)
            self.dynamic_entities.append(entity)
            self.dynamic_ids.add(actor.identifier)
            if self.on_append is not None:
                self.on_append(entity)
            return actor

        actor.identifier = spawn["id"]
        if preset == merlin_boss.MERLIN_PRESET:
            actor.combat_controller = merlin_boss.MerlinCombatController(actor)
        entity = glyph_vectors.VectorEntity(
            identifier=spawn["id"],
            name=f"Sunfall roster {preset}",
            kind=f"game/monster/{preset}",
            material="procedural glyph rock or mist",
            glyphs=tuple(builder.glyphs),
            description="Runtime-spawned character from world-roster/1.",
            splat_radius=1,
            geometry_source="engine/world_game.py:MonsterRoster",
        )
        start = self.rasterizer.append_entity(entity)
        _offset_actor_indexes(actor, start)
        self._register_part_names(entity, start)
        self.dynamic_entities.append(entity)
        self.dynamic_ids.add(actor.identifier)
        if self.on_append is not None:
            self.on_append(entity)
        return actor

    def _register_part_names(self, entity, start):
        for local_index, glyph in enumerate(entity.glyphs):
            self.dynamic_part_names[start + local_index] = glyph.part

    def _custom_actor(self, identifier, x, z, entity):
        base_y = min(glyph.position[1] for glyph in entity.glyphs)
        upper_cut = (
            max(glyph.position[1] for glyph in entity.glyphs)
            + min(glyph.position[1] for glyph in entity.glyphs)
        ) * 0.5
        indexes = tuple(range(len(entity.glyphs)))
        parts = {}
        for index, glyph in enumerate(entity.glyphs):
            parts.setdefault(glyph.part, []).append(index)
        return world_boss.MonsterActor(
            identifier=identifier,
            preset="custom",
            anchor=(x, z),
            glyph_indexes=indexes,
            base_y=base_y,
            max_hp=100.0,
            hp=100.0,
            speed=1.0,
            center_height=(
                max(glyph.position[1] for glyph in entity.glyphs) - base_y
            ) * 0.5,
            upper_glyphs=tuple(
                index
                for index in indexes
                if entity.glyphs[index].position[1] > upper_cut
            ),
            lower_glyphs=tuple(
                index
                for index in indexes
                if entity.glyphs[index].position[1] <= upper_cut
            ),
            part_glyphs={
                name: tuple(values)
                for name, values in parts.items()
            },
        )

    def update(self, dt, elapsed):
        if elapsed - self.last_check >= 0.5:
            self.last_check = elapsed
            self.sync()
        if self.rasterizer is None:
            return
        visibility_changed = False
        for actor in self.actors.values():
            if not actor.alive:
                if actor.glyph_indexes and self.rasterizer.active[
                    actor.glyph_indexes[0]
                ]:
                    self._hide(actor)
                    visibility_changed = True
                continue
            # The scene's native BossController ticks its own actor. Dynamic
            # fighters must tick here even when they share a preset with it.
            if actor is not self.controller_actor and actor.stagger_remaining > 0.0:
                actor.stagger_remaining = max(0.0, actor.stagger_remaining - dt)
                if actor.stagger_remaining <= 1e-9:
                    actor.stagger_remaining = 0.0
                    actor.poise = actor.max_poise
            if actor.vector_control_remaining > 0.0 and actor.preset != "colossus":
                actor.vector_control_remaining = max(
                    0.0,
                    actor.vector_control_remaining - dt,
                )
                if actor.vector_control_remaining <= 0.0:
                    actor.vector_mode = ""
                    actor.vector_strength = 0.0
            if actor.time_lock_remaining > 0.0 and actor.preset != "colossus":
                actor.time_lock_remaining = max(
                    0.0,
                    actor.time_lock_remaining - dt,
                )
            if actor.freeze_remaining > 0.0 and actor.preset != "colossus":
                actor.freeze_remaining = max(
                    0.0,
                    actor.freeze_remaining - dt,
                )
                if actor.freeze_remaining <= 0.0:
                    actor.vector_mode = ""
                    actor.vector_strength = 0.0
            if actor.time_lock_remaining > 0.0:
                continue
            if actor.preset == "mahoraga" and actor.limb_repair is not None and dt > 0.:
                mahoraga_adaptation.step_limb_repair(actor, dt, self)
            actor.patrol_phase += dt * actor.speed
            travel = (
                math.sin(actor.patrol_phase * 0.55) * actor.move_span
                if actor.move_span
                else 0.0
            )
            indexes = np.asarray(actor.glyph_indexes, dtype=np.intp)
            positions = self.rasterizer.positions[indexes]
            if actor.preset != "colossus":
                scale = actor.size - 1.0
                motion_scale = 0.0 if actor.frozen else 1.0
                self.rasterizer.offsets[indexes, 0] = (
                    actor.move_axis[0] * travel * motion_scale
                    + (positions[:, 0] - actor.anchor[0]) * scale
                )
                self.rasterizer.offsets[indexes, 1] = (
                    0.05 * math.sin(actor.patrol_phase * 2.2) * motion_scale
                    + (positions[:, 1] - actor.base_y) * scale
                )
                self.rasterizer.offsets[indexes, 2] = (
                    actor.move_axis[1] * travel * motion_scale
                    + (positions[:, 2] - actor.anchor[1]) * scale
                )
            if actor.preset == "mahoraga" and actor.adaptation_wheel_angle != 0.0 and "mahoraga-wheel" in actor.part_glyphs:
                w_idx = np.asarray(actor.part_glyphs["mahoraga-wheel"], dtype=np.intp)
                w_pos = self.rasterizer.positions[w_idx]
                wx, wz = actor.anchor[0], actor.anchor[1] - 0.8
                ca, sa = math.cos(actor.adaptation_wheel_angle), math.sin(actor.adaptation_wheel_angle)
                rx, rz = w_pos[:, 0] - wx, w_pos[:, 2] - wz
                self.rasterizer.offsets[w_idx, 0] += (rx * ca - rz * sa) - rx
                self.rasterizer.offsets[w_idx, 2] += (rx * sa + rz * ca) - rz
            for part in actor.severed_parts:
                p_idx = actor.part_glyphs.get(part)
                if not p_idx:
                    continue
                drop = min(actor.center_height, actor.severed_drop.get(part, 0.0) + dt * 7.5)
                actor.severed_drop[part] = drop
                arr = np.asarray(p_idx, dtype=np.intp)
                self.rasterizer.offsets[arr, 1] -= drop
                self.rasterizer.offsets[arr, 0] += (0.35 if "right" in part else -0.35) * drop
            if actor.vector_mode == "bind":
                center = np.asarray(actor.center(), dtype=np.float32)
                world_positions = (
                    positions + self.rasterizer.offsets[indexes]
                )
                self.rasterizer.offsets[indexes] += (
                    center[None, :] - world_positions
                ) * actor.vector_strength
            elif actor.vector_mode in ("repulse_blast", "shockwave_pulse", "blue_vortex", "vortex_lift", "gravity_crush", "flame_arrow", "starfall_meteor", "domain_void", "frost_nova"):
                m = actor.vector_mode
                center = np.asarray(actor.vector_anchor, dtype=np.float32)
                wp = positions + self.rasterizer.offsets[indexes]
                if m in ("repulse_blast", "shockwave_pulse"):
                    d = wp - center[None, :]
                    self.rasterizer.offsets[indexes] += (d / np.maximum(0.25, np.linalg.norm(d, axis=1, keepdims=True))) * (actor.vector_strength * 1.4)
                elif m in ("blue_vortex", "vortex_lift"):
                    d = center[None, :] - wp
                    tan = np.stack((-d[:, 2], np.zeros_like(d[:, 1]), d[:, 0]), axis=1)
                    self.rasterizer.offsets[indexes] += d * (actor.vector_strength * 0.25) + tan * 0.14
                    if m == "vortex_lift":
                        self.rasterizer.offsets[indexes, 1] += actor.vector_strength * 1.6
                elif m == "gravity_crush":
                    self.rasterizer.offsets[indexes, 1] -= actor.vector_strength * 1.5
                elif m in ("flame_arrow", "starfall_meteor"):
                    self.rasterizer.offsets[indexes, 1] += math.sin(elapsed * 14.0) * 0.35 + (0.9 if m == "flame_arrow" else -1.2)
                else:
                    self.rasterizer.offsets[indexes, 1] += 0.18 * math.sin(elapsed * 6.0)
            elif actor.vector_mode in ("attract", "attract_bind"):
                center = np.asarray(actor.vector_anchor, dtype=np.float32)
                world_positions = (
                    positions + self.rasterizer.offsets[indexes]
                )
                self.rasterizer.offsets[indexes] += (
                    center[None, :] - world_positions
                ) * actor.vector_strength
            if actor.detached_glyphs:
                body_links.pose_fragments(actor, self.rasterizer, elapsed)
            if _apply_actor_cloth_physics is not None and (
                getattr(actor, "cloth_solver", None) is not None
                or getattr(actor, "rig_animator", None) is not None
            ):
                _apply_actor_cloth_physics(actor, self.rasterizer, dt)
            if actor.severed and actor.upper_glyphs and "waist" not in actor.body_breaks:
                self.sever_elapsed[actor.identifier] = (
                    self.sever_elapsed.get(actor.identifier, 0.0) + dt
                )
                fall = min(4.6, self.sever_elapsed[actor.identifier] * 2.1)
                self.rasterizer.offsets[list(actor.upper_glyphs), 0] += (
                    1.15
                )
                self.rasterizer.offsets[list(actor.upper_glyphs), 1] -= fall
                self.rasterizer.offsets[list(actor.lower_glyphs), 0] -= 0.28
            if actor.bleed_per_second > 0.0:
                actor.apply_hp_damage(actor.bleed_per_second * dt)
                if not actor.alive:
                    visibility_changed = True
        if visibility_changed:
            self._sync_visibility()

    def find_best_target(self, camera, limit=48.0, aim_threshold=0.94):
        eye, forward, _right, _up = camera.basis()
        candidates = []
        for actor in self.actors.values():
            if not actor.roster_visible or not actor.alive:
                continue
            center = actor.center()
            relative = tuple(
                center[index] - eye[index]
                for index in range(3)
            )
            distance = math.sqrt(sum(value * value for value in relative))
            if distance <= 1e-9 or distance > limit:
                continue
            aim = sum(a * b for a, b in zip(forward, relative)) / distance
            if aim < aim_threshold:
                continue
            candidates.append((aim / max(distance, 1.0), actor))
        return max(
            candidates,
            key=lambda item: item[0],
            default=(0.0, None),
        )[1]

    @staticmethod
    def _segment_distances_squared(points, start, end):
        segment = np.asarray(end, dtype=np.float32) - np.asarray(
            start,
            dtype=np.float32,
        )
        length_squared = float(np.dot(segment, segment))
        if length_squared <= 1e-12:
            delta = points - np.asarray(start, dtype=np.float32)
            return np.sum(delta * delta, axis=1)
        relative = points - np.asarray(start, dtype=np.float32)
        ratio = np.clip(relative @ segment / length_squared, 0.0, 1.0)
        closest = (
            np.asarray(start, dtype=np.float32)[None, :]
            + ratio[:, None] * segment[None, :]
        )
        delta = points - closest
        return np.sum(delta * delta, axis=1)

    def hit_curve(self, curve, half_width=0.92):
        """Return crossed actor parts using one vectorized capsule per segment."""
        hits = []
        radius_squared = float(half_width) * float(half_width)
        segments = tuple(curve.sample_segments())
        for actor in self.actors.values():
            if not actor.roster_visible or not actor.alive:
                continue
            indexes = np.asarray(actor.glyph_indexes, dtype=np.intp)
            if not len(indexes):
                continue
            if self.rasterizer is None:
                base_count = len(self.entity.glyphs)
                if np.any(indexes >= base_count):
                    continue
                points = np.asarray([
                    self.entity.glyphs[int(index)].position
                    for index in indexes
                ], dtype=np.float32)
                active = np.ones(len(indexes), dtype=np.bool_)
            else:
                points = (
                    self.rasterizer.positions[indexes]
                    + self.rasterizer.offsets[indexes]
                )
                active = self.rasterizer.active[indexes]
            center = np.mean(points, axis=0)
            coarse_radius = float(np.max(np.linalg.norm(points - center, axis=1)))
            if not any(
                world_boss._distance_to_segment(
                    tuple(float(value) for value in center),
                    start,
                    end,
                )[0] <= coarse_radius + half_width
                for start, end, _length in segments
            ):
                continue
            crossed = np.zeros(len(indexes), dtype=np.bool_)
            for start, end, _length in segments:
                distances = self._segment_distances_squared(
                    points,
                    start,
                    end,
                )
                crossed |= distances <= radius_squared
            crossed &= active
            local_indexes = np.flatnonzero(crossed)
            if not len(local_indexes):
                continue
            absolute_indexes = indexes[local_indexes]
            parts = tuple(sorted({
                self.entity_part(actor, int(index))
                for index in absolute_indexes
            }))
            armor_indexes = tuple(
                plate_index
                for plate_index, plate in enumerate(actor.armor)
                if np.isin(
                    absolute_indexes,
                    np.asarray(plate.glyph_indexes, dtype=np.intp),
                ).any()
            )
            hits.append(ActorSlashHit(
                actor,
                tuple(part for part in parts if part),
                armor_indexes,
                tuple(int(index) for index in absolute_indexes),
            ))
        return hits

    def entity_part(self, actor, index):
        base_count = len(self.entity.glyphs)
        if 0 <= index < base_count:
            return self.entity.glyphs[index].part
        return self.dynamic_part_names.get(index, "unknown")

    def cut_hit(self, hit, curve, *, strength=1.0):
        """Apply a vector-plane cut to the exact crossed body parts."""
        actor = hit.actor
        if not actor.alive:
            return
        strength = max(0.0, min(1.5, float(strength)))
        parts = {
            part
            for part in hit.parts
            if part not in actor.severed_parts
        }
        for part in sorted(parts):
            indexes = actor.part_glyphs.get(part)
            if not indexes:
                continue
            points = (
                self.rasterizer.positions[list(indexes)]
                + self.rasterizer.offsets[list(indexes)]
            )
            center = np.mean(points, axis=0)
            nearest = min(
                (
                    world_boss._distance_to_segment(
                        tuple(float(value) for value in center),
                        start,
                        end,
                    )[0],
                    start,
                    end,
                )
                for start, end, _length in curve.sample_segments()
            )
            _distance, start, end = nearest
            tangent = _normalize(tuple(
                float(end[index] - start[index])
                for index in range(3)
            ))
            view = _normalize(tuple(
                float(center[index] - curve.points[0][index])
                for index in range(3)
            ))
            normal_raw = _cross(tangent, view)
            if sum(value * value for value in normal_raw) <= 1e-8:
                normal = (0.0, 1.0, 0.0)
            else:
                normal = _normalize(normal_raw)
            hit_point = tuple(float(value) for value in center)
            for index in indexes:
                position = tuple(
                    float(value)
                    for value in (
                        self.rasterizer.positions[index]
                        + self.rasterizer.offsets[index]
                    )
                )
                signed = sum(
                    (position[axis] - hit_point[axis]) * normal[axis]
                    for axis in range(3)
                )
                if signed >= 0.0:
                    amount = 0.72 + min(1.8, abs(signed) * 0.12)
                    delta = tuple(
                        (
                            normal[axis] * amount
                            + tangent[axis] * 0.16
                        )
                        * strength
                        for axis in range(3)
                    )
                else:
                    delta = tuple(
                        (
                            -normal[axis] * 0.18
                            - tangent[axis] * 0.08
                        )
                        * strength
                        for axis in range(3)
                    )
                previous = actor.cut_offsets.get(index, (0.0, 0.0, 0.0))
                actor.cut_offsets[index] = tuple(
                    previous[axis] + delta[axis]
                    for axis in range(3)
                )
            actor.severed_parts.add(part)
        self.cut_cache.pop(actor.identifier, None)
        self.apply_cut_offsets()

    def apply_cut_offsets(self):
        if self.rasterizer is None:
            return
        for actor in self.actors.values():
            if not actor.cut_offsets:
                continue
            cached = self.cut_cache.get(actor.identifier)
            if cached is None:
                indexes = np.fromiter(
                    actor.cut_offsets,
                    dtype=np.intp,
                    count=len(actor.cut_offsets),
                )
                deltas = np.asarray(
                    tuple(actor.cut_offsets.values()),
                    dtype=np.float32,
                )
                cached = self.cut_cache[actor.identifier] = (indexes, deltas)
            self.rasterizer.offsets[cached[0]] += cached[1]

    def _hide(self, actor):
        if self.rasterizer is not None and actor.glyph_indexes:
            self.rasterizer.active[list(actor.glyph_indexes)] = False

    def _sync_visibility(self):
        if self.rasterizer is None:
            return
        for actor in self.actors.values():
            visible = actor.roster_visible and actor.alive
            self.rasterizer.active[list(actor.glyph_indexes)] = visible
            if actor.core_indexes:
                self.rasterizer.active[list(actor.core_indexes)] = (
                    visible
                    and actor.phase == 2
                    and all(plate.destroyed for plate in actor.armor)
                )


class WorldGame:
    def __init__(
        self,
        columns,
        rows,
        backend="auto",
        cell_aspect=2.0,
        runtime_dir=None,
        scene_id=None,
        scene_path=None,
        duel_preset=None,
        solid_web_roofs=False,
    ):
        if columns < 32 or rows < 18:
            raise ValueError("游戏窗口至少需要 32 x 18 字符格")
        # Both the web bridge and desktop use this load boundary, before
        # any combat ticks. The sound bank is shared across scene changes.
        sound_fx.DEFAULT_SOUND_BANK.preload()
        self.columns = columns
        self.rows = rows
        self.cell_aspect = float(cell_aspect)
        self.atmosphere = None
        self.chunk_index = None
        self.domain_manager = domain_engine.DomainManager()
        self.combat_feel = combat_feel.CombatFeelEngine()
        self.time_scale = 1.0
        self.duel_preset = duel_preset
        if scene_path is not None or scene_id is not None:
            if scene_path is not None:
                bp = scene_blueprint.load_scene_blueprint(scene_path)
            else:
                scenes = scene_blueprint.discover_scenes(HERE / "data" / "scenes")
                if scene_id not in scenes:
                    raise ValueError(f"Unknown scene_id {scene_id!r}; available: {sorted(scenes)}")
                bp = scene_blueprint.load_scene_blueprint(scenes[scene_id])
            self.scene_id = bp.scene_id
            self.scene_blueprint = bp
            self.world, self.atmosphere, self.chunk_index = scene_blueprint.build_scene_world(
                bp, solid_roofs=solid_web_roofs,
            )
            _pr = getattr(bp, "playable_radius", None)
            if _pr is None and getattr(bp, "procedural_city", None):
                _m_ext = float(bp.procedural_city.get("macro_extent", bp.extent))
                _pr = max(WORLD_LIMIT, _m_ext - (150.0 if _m_ext > bp.extent else 15.0))
            self.collision = WorldCollision(
                self.world.colliders, flat_ground=bp.terrain == "flat_city",
                playable_radius=_pr,
            )
            survey_bounds = getattr(bp, "survey_playable_bounds", None)
            if survey_bounds is not None:
                x0, z0, x1, z1 = survey_bounds
                self.collision.boundary_contains = lambda x, z: x0 <= x <= x1 and z0 <= z <= z1
            self.ground_height = self.collision.ground_height
        else:
            self.world = build_world()
            self.collision = WorldCollision(self.world.colliders)
        self.runtime_dir = Path(runtime_dir or world_runtime.default_runtime_dir())
        self.roster_path = self.runtime_dir / "world-roster.json"
        self.save_path = self.runtime_dir / "world-save.json"
        self.loadout_path = self.runtime_dir / "skill-loadout.json"
        self.runtime_path = self.runtime_dir / "world-runtime.json"
        skill_boss_blueprint_loader.load_skill_blueprints_dir(HERE / "data" / "skills")
        skill_boss_blueprint_loader.load_boss_blueprints_dir(HERE / "data" / "bosses")
        mesh_sculptor.discover_mesh_bosses(HERE / "data" / "bosses")
        self.save = world_runtime.load_save(self.save_path)
        self.loadout = world_runtime.load_loadout(self.loadout_path)
        self.last_loadout_revision = 0
        self.last_loadout_check = -1.0
        self.left_composite = None
        self.right_composite = None
        self.slot_composites = {}
        self.grid = CompactGrid(columns, rows)
        self._screen_y, self._screen_x = np.indices(
            (rows, columns),
            dtype=np.float32,
        )
        self._star_patterns = {}
        normalized_x = (
            self._screen_x + 0.5 - columns * 0.5
        ) / max(1.0, columns * 0.5)
        normalized_y = (
            self._screen_y + 0.5 - rows * 0.5
        ) / max(1.0, rows * 0.5)
        self._vignette = np.clip(
            1.0 - 0.16 * (
                normalized_x * normalized_x
                + normalized_y * normalized_y
            ),
            0.72,
            1.0,
        ).astype(np.float32).ravel()
        start_x, start_z = self.world.start
        start_y = self.collision.ground_height(start_x, start_z)
        self.camera = FlyCamera(
            position=(start_x, start_y + EYE_HEIGHT, start_z),
            yaw=0.0,
            pitch=-0.035,
        )
        self._projector_key = None
        self._projector = None
        self.poses = {}
        self.backend_requested = backend
        self.auto_gpu_checked = False
        self.rasterizer = None
        self.backend = "cpu"
        self.backend_detail = ""
        if backend == "gpu" or (backend == "auto" and njit is None):
            try:
                import gpu_coverage

                available, reason = gpu_coverage.availability()
            except ImportError:
                available, reason = False, "缺少 gpu_coverage"
            if available:
                self.rasterizer = CoverageRasterizer(
                    self.world.entity,
                    gpu=True,
                )
                self.backend = "gpu"
                self.backend_detail = "dynamic OpenGL coverage raster"
            elif backend == "gpu":
                raise RuntimeError(f"GPU 后端不可用: {reason}")
        if self.rasterizer is None and backend in ("auto", "raster") and njit is not None:
            self.rasterizer = CoverageRasterizer(self.world.entity)
            self.backend = "raster"
            self.backend_detail = "distance-scaled cell coverage, Numba z-buffer"
        elif backend == "raster":
            raise RuntimeError("光栅后端不可用: 缺少 numba")
        if backend == "gpu" and self.rasterizer is None:
            raise RuntimeError("GPU 后端不可用: 缺少 moderngl")
        if self.rasterizer is None:
            self.backend = "cpu"
            if self.backend_detail:
                self.backend_detail += "; "
            self.backend_detail += (
                "NumPy glyph batch"
                if njit is None
                else "NumPy/Numba glyph batch"
            )
        self.damage_effect = DataDamageEffect(
            self.world.destructible,
            self.world.entity,
        )
        self.cut_manager = SpatialCutManager(
            self.world.entity,
            self.rasterizer,
            self.collision,
        )
        self.effect_engine = skill_effects.SkillEffectEngine()
        self.boss_controller = world_boss.BossController(self.world.boss)
        self.roster = MonsterRoster(
            self.world.actors,
            self.rasterizer,
            entity=self.world.entity,
            runtime_dir=self.runtime_dir,
            controller_actor=self.boss_controller.actor,
        )
        self.poses = {
            entity.identifier: {
                "anchor": [0.0, 0.0, 0.0],
                "rotation": [0.0, 0.0, 0.0],
                "scale": [1.0, 1.0, 1.0],
            }
            for entity in (self.world.entity, *self.roster.scene_entities)
        }
        self.slash_system = PlanarSlashSystem(self.world.entity, self.rasterizer)
        self.roster.on_append = self._on_roster_append
        self.monster_controller = GoldenChainController(
            self.world.monster,
            self.world.entity,
            self.rasterizer,
        )
        if self.save.get("boss_defeated"):
            self.world.boss.dead = True
            self.roster._sync_visibility()
        self.collected = set()
        self.mode = "playing"
        self.player_x, self.player_z = self.world.start
        self.player_y = start_y
        self.vertical_velocity = 0.0
        self.on_ground = True
        self.player_hp = PLAYER_MAX_HP
        self.invulnerable_remaining = 0.0
        self.knockback_x = 0.0
        self.knockback_z = 0.0
        self.challenge_active = False
        self.challenge_started = 0.0
        self.challenge_attempts = 0
        self.heart_available = bool(self.save.get("heart_pending"))
        self.heart_picked = bool(self.save.get("first_heart_collected"))
        self.heart_position = (
            self.world.boss.anchor[0],
            self.world.boss.base_y + 1.8,
            self.world.boss.anchor[1],
        )
        self.victory_started = None
        self.black_holes = []
        self.vector_fields = []
        self.active_domains = []
        self.player_power_buff_remaining = 0.0
        self.player_power_multiplier = 1.0
        self.player_infinity_remaining = 0.0
        self.player_max_mana = 400.0
        self.player_mana = 400.0
        self.player_mana_regen = 35.0
        self.slot_cooldowns = {}
        self.slash_impacts = []
        self.pending_time_slashes = []
        self.debris_chunks = []
        self.erased_env_indexes = set()
        self._destruction_claimed = None
        self._destructible_env_mask = None
        self.cast_sequence = 0
        self.respawn_remaining = 0.0
        self.last_runtime_write = -1.0
        self.elapsed = 0.0
        self.message = (
            "Wake 5 solar fires. The stone ring waits in the east."
        )
        self.message_until = 8.0
        self.last_engine_ms = 0.0
        self.last_visible_cells = 0
        self.last_fps = 0.0
        self._refresh_loadout(force=True)
        self._maybe_enable_adaptive_gpu()
        if (
            self.save.get("boss_defeated")
            and self.save.get("first_heart_collected")
            and not self.save.get("heart_pending")
        ):
            self.rechallenge_boss(force=True)
            self._set_message(
                "The Stone Heart answers. The colossus rises for another trial."
            )
        if self.duel_preset:
            self.spawn_duel_preset(self.duel_preset)

    def _maybe_enable_adaptive_gpu(self):
        if (
            self.auto_gpu_checked
            or self.backend_requested != "auto"
            or self.backend != "raster"
            or self.rasterizer is None
            or len(self.rasterizer.positions) < AUTO_GPU_MIN_GLYPHS
        ):
            return
        self.auto_gpu_checked = True
        try:
            import gpu_coverage

            available, _reason = gpu_coverage.availability()
        except ImportError:
            return
        if not available:
            return
        self.rasterizer.gpu_requested = True
        self.backend = "gpu"
        self.backend_detail = (
            f"adaptive OpenGL coverage raster at "
            f"{len(self.rasterizer.positions):,} source glyphs"
        )

    def _on_roster_append(self, entity):
        self.poses[entity.identifier] = {
            "anchor": [0.0, 0.0, 0.0],
            "rotation": [0.0, 0.0, 0.0],
            "scale": [1.0, 1.0, 1.0],
        }
        count = (
            len(self.rasterizer.positions)
            if self.rasterizer is not None
            else len(self.world.entity.glyphs)
        )
        if len(self.slash_system.claimed) < count:
            self.slash_system.claimed = np.pad(
                self.slash_system.claimed,
                (0, count - len(self.slash_system.claimed)),
                constant_values=False,
            )
        self._maybe_enable_adaptive_gpu()

    def _refresh_loadout(self, force=False):
        document = world_runtime.load_loadout(self.loadout_path)
        revision = int(document["revision"])
        if not force and revision == self.last_loadout_revision:
            return
        self.loadout = document
        self.slot_composites = {s: skill_composition.compose_skills(document[s]) for s in world_runtime.LOADOUT_SLOTS if s in document}
        self.left_composite = self.slot_composites.get("left")
        self.right_composite = self.slot_composites.get("right")
        self.last_loadout_revision = revision

    def reset(self):
        start_x, start_z = self.world.start
        self.player_x, self.player_z = start_x, start_z
        self.player_y = self.collision.ground_height(start_x, start_z)
        self.vertical_velocity = 0.0
        self.on_ground = True
        self.player_hp = PLAYER_MAX_HP
        self.invulnerable_remaining = 0.0
        self.knockback_x = 0.0
        self.knockback_z = 0.0
        self.collected.clear()
        self.mode = "playing"
        self.camera.yaw = 0.0
        self.camera.pitch = -0.035
        self.message = "The solar fires are dark again. Return to the vale."
        self.message_until = self.elapsed + 4.0
        self.damage_effect.reset(self.rasterizer)
        self.cut_manager.reset()
        skill_runtime.reset_destruction(self)
        if hasattr(self, 'domain_manager'):
            self.domain_manager.reset()
        if hasattr(self, 'combat_feel'):
            self.combat_feel.reset()
        self.slash_system.reset()
        self.effect_engine.reset()
        self._refresh_loadout(force=True)
        self.challenge_active = False
        self.world.arena.gate_open = True
        self.heart_available = False
        self.heart_picked = False
        self.victory_started = None
        self.black_holes.clear()
        self.vector_fields.clear()
        self.active_domains.clear()
        self.player_power_buff_remaining = 0.0
        self.player_power_multiplier = 1.0
        self.player_infinity_remaining = 0.0
        self.player_mana = self.player_max_mana
        self.slot_cooldowns.clear()
        self.slash_impacts.clear()
        self.pending_time_slashes.clear()
        for actor in self.roster.actors.values():
            actor.reset()
            controller = getattr(actor, "combat_controller", None)
            if controller is not None:
                controller.reset()
        self.boss_controller = world_boss.BossController(self.world.boss)
        self.monster_controller = GoldenChainController(
            self.world.monster,
            self.world.entity,
            self.rasterizer,
        )
        self.roster._sync_visibility()
        self.save["boss_defeated"] = False
        self.save["heart_pending"] = False
        world_runtime.atomic_write_json(self.save_path, self.save)

    def close(self):
        if self.rasterizer is not None:
            self.rasterizer.close()

    def look(self, delta_yaw, delta_pitch):
        if self.mode in ("won", "dead"):
            return
        self.camera.orbit(delta_yaw, delta_pitch)

    def _set_message(self, text, seconds=4.0):
        raw = str(text)
        clean = "".join(ch if 32 <= ord(ch) < 127 or ch in "·—×°" else " " for ch in raw)
        clean = " ".join(clean.split())
        self.message = clean or "ACTION COMPLETE"
        self.message_until = self.elapsed + seconds

    def _save_state(self):
        world_runtime.atomic_write_json(self.save_path, self.save)

    def _write_runtime(self, force=False):
        if not force and self.elapsed - self.last_runtime_write < 0.25:
            return
        self.last_runtime_write = self.elapsed
        crosshair = self.crosshair_world()
        world_runtime.save_runtime(
            self.runtime_path,
            player=self.camera.position,
            crosshair=crosshair[:2],
            boss_state={
                "active": self.challenge_active and self.world.boss.alive,
                "hp": round(self.world.boss.hp, 2),
                "phase": self.world.boss.phase,
                "attack_cooldown": round(
                    self.boss_controller.attack_cooldown,
                    2,
                ),
                "warning": (
                    self.boss_controller.warning.kind
                    if self.boss_controller.warning is not None
                    else None
                ),
                "charging_core": self.boss_controller.charging_core,
                "time_locked": round(
                    self.world.boss.time_lock_remaining,
                    2,
                ),
            },
            loadout=self.loadout,
        )

    def crosshair_world(self):
        _eye, forward, _right, _up = self.camera.basis()
        for step in range(12, 241):
            distance = step * 0.35
            point = tuple(
                self.camera.position[index] + forward[index] * distance
                for index in range(3)
            )
            if point[1] <= self.collision.ground_height(point[0], point[2]):
                return point
        return tuple(
            self.camera.position[index] + forward[index] * 84.0
            for index in range(3)
        )

    def open_monster_console(self):
        import subprocess

        console = HERE / "monster_console.pyw"
        subprocess.Popen(
            [
                sys.executable,
                str(console),
                "--runtime-dir",
                str(self.runtime_dir),
            ],
            cwd=str(HERE.parent),
        )
        self._set_message("Game control opened.")

    def trigger_damage(self):
        if self.rasterizer is None:
            self._set_message(
                "Data fracture requires the Numba raster or GPU backend."
            )
            return
        self.message = self.damage_effect.trigger(
            self.rasterizer,
            self.camera.position,
        )
        self.message_until = self.elapsed + 4.0

    def _make_slash_curve(self, pointer_distance, gesture, camera_snapshot):
        snapshot = camera_snapshot or FlyCamera(
            position=self.camera.position,
            yaw=self.camera.yaw,
            pitch=self.camera.pitch,
            fov_y=self.camera.fov_y,
            near=self.camera.near,
            far=self.camera.far,
        )
        curve = skill_effects.build_spatial_curve(
            snapshot,
            gesture or [(0.0, 0.0)],
            pointer_distance,
            minimum=SLASH_MIN_DISTANCE,
            maximum=SLASH_MAX_DISTANCE,
        )
        return curve

    def _apply_slash_hits(self, curve, targets, *, power_multiplier=1.0, skill_key="spatial_slash", freeze_seconds=0.35, ignore_armor=False, split_gap=1.15, caster=None, adaptation_exposure=None):
        if caster is not None:
            # Actor-owned casts have neither the native camera's direction nor
            # the native player's buffs. The immutable curve owns this input.
            cam_fwd = _normalize(tuple(b - a for a, b in zip(curve.points[0], curve.points[-1])))
            native_power = 1.0
        else:
            _eye, cam_fwd, _r, _u = self.camera.basis()
            native_power = self.player_power_multiplier
        spec = skill_composition.COMPONENTS.get(skill_key, skill_effects.SPATIAL_SLASH)
        grp, eff_p = skill_composition.skill_group(skill_key), float(power_multiplier) * native_power
        for hit in targets:
            actor = hit.actor
            self.cast_sequence += 1
            cast_id = f"slash-{self.cast_sequence}"
            base_hp = (6.0 if actor.preset == "thrall" else (spec.hp_damage or skill_effects.SPATIAL_SLASH.hp_damage)) * eff_p
            if actor.preset == "mahoraga" and mahoraga_adaptation.protected(self, actor):
                continue
            inter = actor.resolve_skill_interaction(
                skill_key, grp, base_hp, ignore_armor=ignore_armor, hit_parts=hit.parts,
                adaptation_exposure=adaptation_exposure, defer_adaptation=True,
            )
            if inter.get("adaptation_blocked"):
                continue  # A fully adapted slash must not still poise-break or sever glyphs.
            hp_damage = inter["effective_damage"]
            if freeze_seconds > 0.0 and hp_damage > 0.0:
                actor.freeze_remaining = max(actor.freeze_remaining, float(freeze_seconds))
            if self.rasterizer is not None and len(curve.points) >= 2 and actor.glyph_indexes and hp_damage > 0.0:
                idx_arr = np.asarray(actor.glyph_indexes, dtype=np.intp)
                sp = skill_effects.split_vectors_along_curve(self.rasterizer.positions[idx_arr] + self.rasterizer.offsets[idx_arr], curve.points[0], curve.points[-1], cam_fwd, radius=4.5, gap=split_gap * eff_p, slide=0.45 * eff_p)
                for li in np.flatnonzero(sp.hit_mask):
                    gi, off = int(idx_arr[li]), sp.split_offsets[li]
                    prev = actor.cut_offsets.get(gi, (0.0, 0.0, 0.0))
                    actor.cut_offsets[gi] = (prev[0] + float(off[0]), prev[1] + float(off[1]), prev[2] + float(off[2]))
            commands = (
                skill_effects.SkillCommand(
                    cast_id,
                    actor.identifier,
                    "hp_damage",
                    hp_damage,
                    "spatial-slash",
                    (("parts", hit.parts),),
                ),
                skill_effects.SkillCommand(
                    cast_id,
                    actor.identifier,
                    "poise_damage",
                    skill_effects.SPATIAL_SLASH.poise_damage,
                    "spatial-slash",
                    (("parts", hit.parts),),
                ),
                skill_effects.SkillCommand(
                    cast_id,
                    "environment",
                    "terrain",
                    1.0,
                    "spatial-slash",
                    (("curve", curve.points),),
                ),
            )
            before_hp = actor.hp
            self.effect_engine.apply(commands, {actor.identifier: actor})
            body_links.record_hit(self, actor, skill_key, before_hp - actor.hp, parts=hit.parts, attacker=caster)
            if self.rasterizer is None:
                hit_positions = np.asarray([
                    self.world.entity.glyphs[int(index)].position
                    for index in hit.glyph_indexes
                    if int(index) < len(self.world.entity.glyphs)
                ], dtype=np.float32)
            else:
                hit_positions = (
                    self.rasterizer.positions[list(hit.glyph_indexes)]
                    + self.rasterizer.offsets[list(hit.glyph_indexes)]
                )
            if not len(hit_positions):
                hit_positions = np.asarray(
                    (curve.points[0] if caster is not None else self.camera.position,),
                    dtype=np.float32,
                )
            impact_point = tuple(
                float(value)
                for value in np.mean(hit_positions, axis=0)
            )
            self.slash_impacts.append(SlashImpact(
                impact_point,
                scale=1.8 if actor.preset == "colossus" else 1.0,
            ))
            cut_parts = tuple(
                part
                for part in hit.parts
                if part not in actor.severed_parts
            )
            cut_strength = 1.0
            if actor.preset == "colossus":
                if hit.armor_indexes:
                    actor.destroy_armor(set(hit.armor_indexes))
                if any(
                    part.startswith("boss-armor-")
                    for part in cut_parts
                ):
                    cut_strength = 0.92
                else:
                    cut_strength = 0.42
                self.boss_controller.flash = 0.22
            if cut_parts and hp_damage > 0 and self.rasterizer is not None:
                self.roster.cut_hit(
                    ActorSlashHit(
                        actor,
                        tuple(cut_parts),
                        hit.armor_indexes,
                        hit.glyph_indexes,
                    ),
                    curve,
                    strength=cut_strength,
                )
            if actor.preset == "mahoraga" and actor.alive and before_hp > actor.hp:
                actor.commit_wheel_contact(inter, skill_key, grp, adaptation_exposure)
            if actor.last_event == "stagger":
                self.boss_controller.warning = None
                self._set_message("The colossus falls to one knee.")
            elif actor.last_event == "phase-two":
                self._set_message("Armor shattered. The molten core is exposed.")
            elif actor.dead:
                self._set_message(f"{actor.identifier} is defeated.")
            else:
                self._set_message(
                    f"Slash hit {actor.identifier}: "
                    f"{actor.hp:.0f}/{actor.max_hp:.0f} HP."
                )
        self.roster._sync_visibility()

    def fire_spatial_slash(
        self,
        pointer_distance,
        gesture=None,
        camera_snapshot=None,
    ):
        if self.mode in ("won", "dead"):
            return
        curve = self._make_slash_curve(
            pointer_distance,
            gesture,
            camera_snapshot,
        )
        self._set_message(self.slash_system.fire_curve(curve))
        self._apply_slash_hits(curve, self.roster.hit_curve(curve))

    def start_time_slash(
        self,
        pointer_distance,
        gesture=None,
        camera_snapshot=None,
        composite=None,
    ):
        if self.mode in ("won", "dead"):
            return
        curve = self._make_slash_curve(
            pointer_distance,
            gesture,
            camera_snapshot,
        )
        composite = composite or skill_composition.compose_skills(
            ("spatial_slash", "golden_chain")
        )
        hits = tuple(self.roster.hit_curve(curve))
        delay = composite.delay_seconds
        for hit in hits:
            hit.actor.time_lock_remaining = max(
                hit.actor.time_lock_remaining,
                delay,
            )
        self.pending_time_slashes.append(PendingTimeSlash(
            composite,
            curve,
            hits,
            delay,
        ))
        self.slash_system.fire_curve(curve, emit=False)
        self._set_message(
            f"TIME SLASH: {len(hits)} target(s) locked for {delay:.1f}s."
        )

    def _update_composites(self, dt):
        remaining = []
        for pending in self.pending_time_slashes:
            pending.remaining = max(0.0, pending.remaining - dt)
            if pending.remaining > 0.0:
                remaining.append(pending)
                continue
            self.slash_system.emit_curve(pending.curve)
            self._apply_slash_hits(pending.curve, pending.hits)
            self._set_message(
                f"TIME RETURNS: {len(pending.hits)} target(s) receive the slash."
            )
        self.pending_time_slashes = remaining

    def _update_slash_impacts(self, dt):
        for impact in self.slash_impacts:
            impact.age += dt
        self.slash_impacts = [
            impact
            for impact in self.slash_impacts
            if impact.age < impact.delay + impact.duration
        ]

    def cast_golden_chain(self):
        if self.mode in ("won", "dead"):
            return
        target = self.roster.find_best_target(self.camera)
        if target is None:
            self._set_message("Aim a living character at the golden chain.")
            return
        self.cast_sequence += 1
        cast_id = f"chain-{self.cast_sequence}"
        core_charge = bool(
            target is self.world.boss
            and self.boss_controller.charging_core
        )
        commands = (
            skill_effects.SkillCommand(
                cast_id,
                target.identifier,
                "control",
                skill_effects.GOLDEN_CHAIN.control_seconds,
                "golden-chain",
                (
                    ("core_charge", core_charge),
                    (
                        "vector_mode",
                        skill_effects.GOLDEN_CHAIN.vector_control.mode,
                    ),
                    (
                        "vector_strength",
                        skill_effects.GOLDEN_CHAIN.vector_control.strength,
                    ),
                ),
            ),
            skill_effects.SkillCommand(
                cast_id,
                target.identifier,
                "poise_damage",
                skill_effects.GOLDEN_CHAIN.poise_damage,
                "golden-chain",
            ),
        )
        self.effect_engine.apply(commands, {target.identifier: target})
        if target is self.world.monster:
            self.monster_controller.freeze_remaining = target.freeze_remaining
        if core_charge and self.boss_controller.interrupt_charge():
            self._set_message("Golden chains tear the core charge apart.")
        elif target.preset == "colossus":
            self._set_message(
                f"Golden chains bind the colossus "
                f"{target.freeze_remaining:.1f}s."
            )
        else:
            self._set_message(
                f"Golden chains bind {target.identifier} "
                f"{target.freeze_remaining:.1f}s."
            )

    def cast_black_hole(self, center=None, *, freeze=False, environment_radius=None):
        if self.mode in ("won", "dead"):
            return
        if center is None:
            crosshair = self.crosshair_world()
            center = (
                crosshair[0],
                crosshair[1] + 1.2,
                crosshair[2],
            )
        field_effect = BlackHoleField(
            tuple(float(value) for value in center),
            freeze=freeze,
        )
        self.black_holes.append(field_effect)
        if environment_radius is not None:
            field_effect.radius = max(field_effect.radius, float(environment_radius))
        skill_runtime.destruct_environment(
            self, "uproot", field_effect.center,
            9.0 if environment_radius is None else float(environment_radius),
            strength=1.0 if environment_radius is None else 1.45,
        )
        self._sync_black_hole(field_effect, 0.0)
        action = "attracts and freezes" if freeze else "attracts"
        self._set_message(f"Black hole {action} light vectors.")

    def destruct_environment(self, mode, center, radius, *, strength=1.0):
        """Shared entry point for agent-authored environment effects."""
        return skill_runtime.destruct_environment(
            self,
            mode,
            center,
            radius,
            strength=strength,
        )

    def _sync_black_hole(self, field_effect, dt):
        field_effect.remaining = max(0.0, field_effect.remaining - dt)
        cx, cy, cz = field_effect.center
        for actor in self.roster.actors.values():
            if not actor.roster_visible or not actor.alive:
                continue
            if math.hypot(
                actor.anchor[0] - cx,
                actor.anchor[1] - cz,
            ) > field_effect.radius:
                continue
            mass = skill_effects.vector_mass(len(actor.glyph_indexes))
            if mass > field_effect.capacity:
                if actor.identifier not in field_effect.rejected:
                    field_effect.rejected.add(actor.identifier)
                    self._set_message(
                        f"{actor.identifier} is too heavy: "
                        f"{int(mass)} vectors > {field_effect.capacity:.0f} capacity."
                    )
                continue
            actor.vector_mode = (
                "attract_bind"
                if field_effect.freeze
                else "attract"
            )
            actor.vector_strength = field_effect.strength
            actor.vector_anchor = field_effect.center
            actor.vector_control_remaining = max(
                actor.vector_control_remaining,
                0.12,
            )
            field_effect.affected.add(actor.identifier)
            if field_effect.freeze:
                seconds = skill_effects.GOLDEN_CHAIN.control_seconds
                if actor.preset == "colossus":
                    seconds *= 0.5
                actor.freeze_remaining = max(actor.freeze_remaining, seconds)
                actor.vector_mode = "attract_bind"
                actor.vector_anchor = field_effect.center
        if field_effect.remaining <= 0.0:
            for identifier in field_effect.affected:
                actor = self.roster.actors.get(identifier)
                if (
                    actor is not None
                    and actor.freeze_remaining <= 0.0
                    and actor.vector_anchor == field_effect.center
                ):
                    actor.vector_mode = ""
                    actor.vector_strength = 0.0

    def _update_black_holes(self, dt):
        kept = []
        for field_effect in self.black_holes:
            self._sync_black_hole(field_effect, dt)
            if field_effect.remaining > 0.0:
                kept.append(field_effect)
        self.black_holes = kept

    def cast_vector_field(self, kind, skill_id, **kwargs):
        return skill_runtime.cast_vector_field(self, kind, skill_id, **kwargs)

    def cast_domain_expansion(self, domain_key, **kwargs):
        return skill_runtime.cast_domain_expansion(self, domain_key, **kwargs)

    def _update_fields_and_domains(self, dt):
        return skill_runtime.update_fields_and_domains(self, dt)

    def use_skill(
        self,
        slot,
        pointer_distance=0.0,
        gesture=None,
        camera_snapshot=None,
    ):
        composite = self.left_composite if slot == "left" else (self.right_composite if slot == "right" else self.slot_composites.get(str(slot)))
        if composite is None:
            return
        slot_key = str(slot)
        if self.slot_cooldowns.get(slot_key, 0.0) > 0.0:
            self._set_message(f"Slot {slot_key} cooling down ({self.slot_cooldowns[slot_key]:.1f}s).")
            return
        if self.player_mana < composite.mana_cost:
            self._set_message(f"Not enough mana ({self.player_mana:.0f}/{composite.mana_cost:.0f}).")
            return
        self.player_mana = max(0.0, self.player_mana - composite.mana_cost)
        self.slot_cooldowns[slot_key] = composite.cooldown
        if composite.identifier == "spatial_slash":
            self.fire_spatial_slash(
                pointer_distance,
                gesture,
                camera_snapshot,
            )
            return
        if composite.identifier == "golden_chain":
            self.cast_golden_chain()
            return
        if composite.identifier == "black_hole":
            self.cast_black_hole()
            return
        if composite.identifier == "time-slash":
            self.start_time_slash(
                pointer_distance,
                gesture,
                camera_snapshot,
                composite=composite,
            )
            return
        if composite.identifier == "gravity-bind":
            self.cast_black_hole(freeze=True)
            self.cast_golden_chain()
            return
        if composite.identifier == "gravity-cut":
            curve = self._make_slash_curve(
                pointer_distance,
                gesture,
                camera_snapshot,
            )
            hits = tuple(self.roster.hit_curve(curve))
            center = (
                hits[0].actor.center()
                if hits
                else tuple(
                    value + (1.2 if index == 1 else 0.0)
                    for index, value in enumerate(self.crosshair_world())
                )
            )
            self.cast_black_hole(center)
            self.slash_system.fire_curve(curve)
            self._apply_slash_hits(curve, hits)
            return

        skill_runtime.execute_composite(self, composite, pointer_distance, gesture, camera_snapshot)
    def update(self, dt, forward=0.0, strafe=0.0, sprint=False, jump=False):
        dt = _clamp(float(dt), 0.0, 0.08)
        self.elapsed += dt
        if getattr(self, "combat_feel", None) is not None:
            self.combat_feel.step_spiderweb_fractures(self)
        if self.elapsed - self.last_loadout_check >= 0.5:
            self.last_loadout_check = self.elapsed
            self._refresh_loadout()
        self.invulnerable_remaining = max(0.0, self.invulnerable_remaining - dt)
        if self.mode == "dead":
            self.respawn_remaining = max(0.0, self.respawn_remaining - dt)
            self.slash_system.update(dt)
            self._update_slash_impacts(dt)
            self.cut_manager.update(dt, self.camera.position)
            if self.respawn_remaining <= 0.0:
                self._respawn_after_death()
            self._write_runtime()
            return
        if self.mode == "won":
            return
        horizontal_forward = (math.sin(self.camera.yaw), -math.cos(self.camera.yaw))
        horizontal_right = (math.cos(self.camera.yaw), math.sin(self.camera.yaw))
        dx = horizontal_forward[0] * forward + horizontal_right[0] * strafe
        dz = horizontal_forward[1] * forward + horizontal_right[1] * strafe
        magnitude = math.hypot(dx, dz)
        if magnitude > 1e-9:
            speed = 13.5 if sprint else 7.2
            if self.collision.wading(self.player_x, self.player_z):
                speed *= 0.52
            dx = dx / magnitude * speed * dt
            dz = dz / magnitude * speed * dt
            self.player_x, self.player_z = self.collision.move(
                self.player_x,
                self.player_z,
                dx,
                dz,
            )
        if abs(self.knockback_x) + abs(self.knockback_z) > 1e-5:
            self.player_x, self.player_z = self.collision.move(
                self.player_x,
                self.player_z,
                self.knockback_x * dt,
                self.knockback_z * dt,
            )
            damping = max(0.0, 1.0 - 8.5 * dt)
            self.knockback_x *= damping
            self.knockback_z *= damping

        floor = self.collision.ground_height(self.player_x, self.player_z)
        if self.on_ground and floor < self.player_y - 0.3:
            self.on_ground = False
            self.vertical_velocity = min(0.0, self.vertical_velocity)
        if jump and self.on_ground:
            self.vertical_velocity = 6.2
            self.on_ground = False
        if not self.on_ground:
            self.vertical_velocity -= 16.0 * dt
            self.player_y += self.vertical_velocity * dt
            if self.player_y <= floor:
                self.player_y = floor
                self.vertical_velocity = 0.0
                self.on_ground = True
        else:
            self.player_y = floor

        heading = 0.0
        if magnitude > 1e-9:
            heading = 0.06 * math.sin(self.elapsed * 10.0) * min(1.0, speed / 7.2)
        self.camera.position = (
            self.player_x,
            self.player_y + EYE_HEIGHT + heading,
            self.player_z,
        )

        for identifier, label, x, z in self.world.shards:
            if identifier in self.collected:
                continue
            shard_y = ground_height(x, z) + 1.5
            if (
                math.hypot(self.player_x - x, self.player_z - z) < 2.25
                and abs(self.camera.position[1] - shard_y) < 3.2
            ):
                self.collected.add(identifier)
                self.message = f"Solar fire awakened: {label}."
                self.message_until = self.elapsed + 3.5

        if len(self.collected) == len(self.world.shards):
            shrine_x, shrine_z = self.world.shrine
            if math.hypot(self.player_x - shrine_x, self.player_z - shrine_z) < 3.4:
                self.mode = "won"
                self.message = "The solar gate is open. Press R to play again."
                self.message_until = float("inf")
        self.damage_effect.update(dt, self.rasterizer)
        self.slash_system.update(dt)
        self._update_slash_impacts(dt)
        self.cut_manager.update(dt, self.camera.position)
        self._update_black_holes(dt)
        self._update_fields_and_domains(dt)
        self.roster.update(dt, self.elapsed)
        for actor in self.roster.actors.values():
            controller = getattr(actor, "combat_controller", None)
            if (
                controller is not None
                and actor.alive
                and actor.roster_visible
            ):
                controller.update(self, dt)
        command = self.roster.take_pending_command()
        if command and command.get("kind") == "rechallenge-colossus":
            self.rechallenge_boss(force=True)
        if self.world.monster in self.roster.actors.values():
            self.monster_controller.freeze_remaining = (
                self.world.monster.freeze_remaining
            )
            self.monster_controller.center = self.world.monster.center()
        self._update_boss_combat(dt)
        self.roster.apply_cut_offsets()
        self._update_composites(dt)
        self._update_stone_heart()
        self._write_runtime()

    def toggle_slow_motion(self) -> float:
        self.time_scale = 0.25 if float(getattr(self, "time_scale", 1.0)) > 0.5 else 1.0
        self._set_message(f"TIME SCALE: {self.time_scale:.2f}x (Press T to toggle)")
        return self.time_scale

    def spawn_duel_preset(self, preset: str, *, anchors=None):
        if str(preset or "").lower() not in ("shinjuku", "yuta", "rift_runner"):
            return
        for _aid, _act in list(self.roster.actors.items()):
            if _act.preset not in (shinjuku_duel.GOJO_PRESET, shinjuku_duel.SUKUNA_PRESET):
                _act.roster_visible = False
                _act.dead = True
                _act.hp = 0.0
        if self.world.boss is not None:
            self.world.boss.roster_visible = False
            self.world.boss.dead = True
            self.world.boss.hp = 0.0
        self.roster._sync_visibility()
        ax, az = self.world.shrine
        gojo_anchor, sukuna_anchor = anchors or ((ax - 7.0, az), (ax + 7.0, az))
        sp_g = world_runtime.basic_spawn(
            {"yuta":"yuta_okkotsu","rift_runner":"rift_runner"}.get(preset,shinjuku_duel.GOJO_PRESET),
            anchor=gojo_anchor, hp=1650. if preset in ("yuta","rift_runner") else 1800., faction="team_a"
        )
        sp_s = world_runtime.basic_spawn(
            shinjuku_duel.SUKUNA_PRESET, anchor=sukuna_anchor, hp=1850.0, faction="team_b"
        )
        for sp in (sp_g, sp_s):
            actor = self.roster._create_dynamic_actor(sp)
            if actor is not None:
                self.roster._apply_spawn_stats(actor, sp)
                self.roster.actors[actor.identifier] = actor
        if preset == "rift_runner":
            self._set_message("7 km · calibration lanes")
            return
        self._set_message("YUTA OKKOTSU vs RYOMEN SUKUNA!" if preset == "yuta" else
                          "SHINJUKU SHOWDOWN: GOJO SATORU vs RYOMEN SUKUNA!")

    def _update_boss_combat(self, dt):
        boss = self.world.boss
        distance = math.hypot(
            self.player_x - world_boss.ARENA_CENTER[0],
            self.player_z - world_boss.ARENA_CENTER[1],
        )
        in_arena = distance <= world_boss.BOSS_AGGRO_RADIUS
        if (
            boss.alive
            and boss.roster_visible
            and in_arena
            and not self.challenge_active
        ):
            self._start_boss_challenge()
        if self.challenge_active:
            self.world.arena.gate_open = False
        events = self.boss_controller.update(
            dt,
            player_position=(
                self.player_x,
                self.player_y,
                self.player_z,
            ),
            ground_fn=self.collision.ground_height,
            damage_player=self._damage_player,
            in_arena=in_arena,
            rasterizer=self.rasterizer,
        )
        for event in events:
            self._set_message(event)
        if boss.last_event == "stagger":
            self._set_message("The colossus falls to one knee.")
            boss.last_event = ""
        elif boss.last_event == "phase-two":
            self._set_message("Armor shattered. The molten core is exposed.")
            boss.last_event = ""
        if boss.dead and self.challenge_active:
            self._record_boss_victory()
        boss_ai.step_all(self, dt)

    def _start_boss_challenge(self):
        self.challenge_active = True
        self.challenge_started = self.elapsed
        self.challenge_attempts += 1
        self.save["challenges_started"] = (
            int(self.save.get("challenges_started", 0)) + 1
        )
        self._save_state()
        self.boss_controller.start_challenge()
        self.world.arena.gate_open = False
        self._set_message("SUNFALL COLOSSUS AWAKENS")

    def _damage_player(self, amount, origin):
        if self.invulnerable_remaining > 0.0 or self.mode != "playing":
            return 0.0
        applied = min(self.player_hp, max(0.0, float(amount)))
        self.player_hp -= applied
        self.invulnerable_remaining = PLAYER_IFRAME_SECONDS
        dx = self.player_x - origin[0]
        dz = self.player_z - origin[2]
        length = max(0.2, math.hypot(dx, dz))
        impulse = 20.0 if applied >= 35.0 else 12.0
        self.knockback_x = dx / length * impulse
        self.knockback_z = dz / length * impulse
        if self.player_hp <= 1e-6:
            self.player_hp = 0.0
            self.mode = "dead"
            self.respawn_remaining = 1.35
            self.challenge_active = False
            self.world.arena.gate_open = True
            self.boss_controller.reset(challenge=False)
            self._set_message("The colossus prevails. The ring reopens.")
        else:
            self._set_message(
                f"Colossus strike: {applied:.0f} damage."
            )
        return applied

    def _respawn_after_death(self):
        x = world_boss.ARENA_CENTER[0]
        z = world_boss.ARENA_CENTER[1] + world_boss.ARENA_RADIUS - 2.0
        self.player_x, self.player_z = x, z
        self.player_y = self.collision.ground_height(x, z)
        self.camera.position = (x, self.player_y + EYE_HEIGHT, z)
        self.player_hp = PLAYER_MAX_HP
        self.vertical_velocity = 0.0
        self.knockback_x = self.knockback_z = 0.0
        self.mode = "playing"
        self.world.boss.reset()
        self.world.arena.gate_open = True
        self.roster._sync_visibility()
        self._set_message("You return to the stone gate. The colossus waits.")

    def _record_boss_victory(self):
        elapsed = max(0.0, self.elapsed - self.challenge_started)
        self.challenge_active = False
        self.world.arena.gate_open = True
        self.heart_available = True
        self.heart_picked = False
        self.victory_started = self.elapsed
        self.save["boss_defeated"] = True
        self.save["heart_pending"] = True
        fastest = self.save.get("fastest_time_seconds")
        if fastest is None or elapsed < fastest:
            self.save["fastest_time_seconds"] = round(elapsed, 3)
        self._save_state()
        self._set_message(
            f"The colossus breaks apart. Clear time {elapsed:.1f}s."
        )

    def _update_stone_heart(self):
        if (
            not self.heart_available
            or self.heart_picked
            or self.world.boss.alive
        ):
            return
        hx, hy, hz = self.heart_position
        if (
            math.hypot(self.player_x - hx, self.player_z - hz) <= 2.3
            and abs(self.camera.position[1] - hy) <= 3.5
        ):
            self.heart_picked = True
            self.heart_available = False
            self.save["first_heart_collected"] = True
            self.save["heart_pending"] = False
            self._save_state()
            self._set_message("STONE HEART CLAIMED — the colossus may rise again.")

    def rechallenge_boss(self, *, force=False):
        monument = (
            world_boss.ARENA_CENTER[0] - 5.2,
            world_boss.ARENA_CENTER[1] + world_boss.ARENA_RADIUS + 1.5,
        )
        if not force and math.hypot(
            self.player_x - monument[0],
            self.player_z - monument[1],
        ) > 6.0:
            self._set_message("Return to the arena monument to call the colossus.")
            return
        if self.world.boss.alive and not self.challenge_active:
            self._set_message("The colossus already stands in the stone ring.")
            return
        document = world_runtime.load_roster(
            self.roster_path,
            self.roster.seed["spawns"],
        )
        spawns = list(document["spawns"])
        if not any(
            spawn["id"] == self.world.boss.identifier
            for spawn in spawns
        ):
            spawns.append(_seed_spawn(self.world.boss))
        document = world_runtime.next_roster(document, spawns)
        world_runtime.atomic_write_json(self.roster_path, document)
        self.roster.last_revision = 0
        self.roster.sync(force=True)
        self.world.boss.reset()
        self.world.boss.roster_visible = True
        self.boss_controller.reset(challenge=False)
        self.heart_available = False
        self.heart_picked = False
        self.save["boss_defeated"] = False
        self.save["heart_pending"] = False
        self._save_state()
        self.roster._sync_visibility()
        self._set_message("The monument calls the colossus back to the ring.")

    def _draw_sky(self):
        horizon = float(
            self.rows * 0.5
            + math.tan(self.camera.pitch) * self.rows * 1.05
        )
        rows = np.arange(self.rows, dtype=np.float32)[:, None]
        vertical = np.clip(
            (rows + 0.5) / max(1.0, horizon),
            0.0,
            1.0,
        )
        atmo = getattr(self, "atmosphere", None)
        if atmo is not None:
            top = np.asarray(atmo.sky_top, dtype=np.float32)
            middle = np.asarray(atmo.sky_horizon, dtype=np.float32)
            ground_bg = np.asarray((8, 11, 19), dtype=np.float32)
            above = (rows + 0.5) <= horizon
            sky_rgb = top[None, :] * (1.0 - vertical) + middle[None, :] * vertical
            sky_rgb = np.where(above, sky_rgb, ground_bg[None, :])
            sky_rgb = np.clip(sky_rgb, 0, 255).astype(np.uint32)
        else:
            top = np.asarray((4, 14, 31), dtype=np.float32)
            middle = np.asarray((22, 54, 78), dtype=np.float32)
            warm = np.asarray((129, 82, 72), dtype=np.float32)
            upper = np.clip(vertical / 0.58, 0.0, 1.0)
            lower = np.clip((vertical - 0.58) / 0.42, 0.0, 1.0)
            sky_rgb = (
                top[None, :] * (1.0 - upper)
                + middle[None, :] * upper
            ) * (1.0 - lower)
            sky_rgb += warm[None, :] * lower
            glow = np.exp(
                -0.5 * ((rows + 0.5 - horizon) / max(4.0, self.rows * 0.11)) ** 2
            )
            sky_rgb = np.clip(
                sky_rgb + glow * np.asarray((48, 20, 5), dtype=np.float32),
                0,
                255,
            ).astype(np.uint32)
        packed = (
            sky_rgb[:, 0]
            | (sky_rgb[:, 1] << 8)
            | (sky_rgb[:, 2] << 16)
        )
        background = np.frombuffer(
            self.grid._bg_colors,
            dtype="<u4",
        ).reshape(self.rows, self.columns)
        background[:] = packed[:, None]
        np.frombuffer(self.grid._bg_alpha, dtype=np.uint8).fill(255)

        phase = int(self.elapsed * 2.0) % 69
        pattern = self._star_patterns.get(phase)
        if pattern is None:
            flat_x = self._screen_x.ravel().astype(np.uint32)
            flat_y = self._screen_y.ravel().astype(np.uint32)
            star_hash = flat_x * 17 + flat_y * 31 + phase
            indexes = np.flatnonzero(star_hash % 23 == 0)
            pattern = (indexes, star_hash[indexes] % 3 == 0)
            self._star_patterns[phase] = pattern
        indexes, faint = pattern
        above_horizon = (
            self._screen_y.ravel()[indexes] < horizon * 0.88
        )
        indexes = indexes[above_horizon]
        faint = faint[above_horizon]
        if len(indexes):
            chars = np.frombuffer(
                self.grid._chars,
                dtype=np.dtype(f"<u{self.grid._chars.itemsize}"),
            )
            colors = np.frombuffer(self.grid._colors, dtype="<u4")
            alphas = np.frombuffer(self.grid._alpha, dtype=np.uint8)
            chars[indexes] = np.where(
                faint,
                ord("'"),
                ord("."),
            ).astype("<u2")
            colors[indexes] = np.where(
                faint,
                0x00536A7D,
                0x0081919B,
            ).astype("<u4")
            alphas[indexes] = np.where(
                faint,
                150,
                220,
            ).astype(np.uint8)
        self._draw_sun()

    def _project_world(self, point):
        key = (
            self.camera.position,
            self.camera.yaw,
            self.camera.pitch,
            self.camera.fov_y,
            self.camera.near,
            self.camera.far,
        )
        if key != self._projector_key:
            self._projector_key = key
            self._projector = self.camera.projector(
                self.columns,
                self.rows,
                self.cell_aspect,
            )
        return self._projector(point)

    def _draw_sun(self):
        projected = self._project_world(SUN_POSITION)
        if projected is None:
            return
        x, y, _depth = projected
        if not (-8 <= x < self.columns + 8 and -5 <= y < self.rows + 5):
            return
        radius = max(2, int(self.rows * 0.046))
        glow_radius = radius * 2
        left = max(0, int(x) - glow_radius)
        right = min(self.columns, int(x) + glow_radius + 1)
        top = max(0, int(y) - glow_radius)
        bottom = min(self.rows, int(y) + glow_radius + 1)
        if left < right and top < bottom:
            background = np.frombuffer(
                self.grid._bg_colors,
                dtype="<u4",
            ).reshape(self.rows, self.columns)
            glow_y, glow_x = np.indices(
                (bottom - top, right - left),
                dtype=np.float32,
            )
            distance = np.hypot(
                glow_x + left + 0.5 - x,
                (glow_y + top + 0.5 - y) * 1.8,
            )
            strength = np.clip(
                1.0 - distance / max(1.0, glow_radius),
                0.0,
                1.0,
            ) ** 1.65
            region = background[top:bottom, left:right]
            red = (region & 255).astype(np.float32)
            green = ((region >> 8) & 255).astype(np.float32)
            blue = ((region >> 16) & 255).astype(np.float32)
            red += strength * 92.0
            green += strength * 46.0
            blue += strength * 12.0
            background[top:bottom, left:right] = (
                np.clip(red, 0, 255).astype(np.uint32)
                | (np.clip(green, 0, 255).astype(np.uint32) << 8)
                | (np.clip(blue, 0, 255).astype(np.uint32) << 16)
            )
        for py in range(int(y) - radius * 2, int(y) + radius * 2 + 1):
            for px in range(int(x) - radius * 2, int(x) + radius * 2 + 1):
                distance = math.hypot(px - x, (py - y) * 1.8)
                if distance > radius * 1.9:
                    continue
                if distance <= radius:
                    char = "@"
                    color = "#ffe49a"
                elif distance <= radius * 1.45:
                    char = "*"
                    color = "#f5b86f"
                else:
                    char = "."
                    color = "#c77d63"
                self.grid.put_color(
                    px,
                    py,
                    char,
                    self.grid._resolve_color(color),
                )
        for offset in (-radius * 2, radius * 2):
            self.grid.put_color(
                int(x + offset),
                int(y),
                "-",
                self.grid._resolve_color("#d79769"),
            )

    def _render_batch(self):
        render = glyph_vectors.render_frame(
            (self.world.entity, *self.roster.scene_entities),
            self.poses,
            self.columns,
            self.rows,
            cell_aspect=self.cell_aspect,
            camera=self.camera,
            cells_only=True,
            compact=True,
        )
        return render["cells"], render["cells"].glyph_chars, self.last_engine_ms

    def _compose_batch(self, batch, glyph_chars):
        xs = batch.xs.tolist()
        ys = batch.ys.tolist()
        index_array = getattr(
            batch,
            "char_indexes",
            getattr(batch, "glyph_indexes"),
        )
        indexes = index_array.tolist()
        alphas = batch.alphas.tolist()
        raw_colors = batch.colors
        if getattr(raw_colors, "ndim", 1) == 2:
            colors = (
                raw_colors[:, 0].astype("u4")
                | (raw_colors[:, 1].astype("u4") << 8)
                | (raw_colors[:, 2].astype("u4") << 16)
            ).tolist()
        else:
            colors = raw_colors.tolist()
        for index, x in enumerate(xs):
            self.grid.put_authored(
                x,
                ys[index],
                glyph_chars[indexes[index]],
                int(colors[index]),
                210,
                int(alphas[index]),
                0,
            )
        self.last_visible_cells = len(xs)

    def _compose_raster(self):
        started = time.perf_counter()
        saved_active = None
        n_cull = 0
        if self.chunk_index is not None and len(self.chunk_index.chunks) > 4:
            n_cull = min(self.chunk_index.total_glyphs, len(self.rasterizer.active))
            cam_pos, cam_fwd, _cam_r, _cam_u = self.camera.basis()
            vis_mask = self.chunk_index.visible_glyph_mask(
                cam_pos, cam_fwd, fov_cos=-0.18, max_distance=280.0
            )
            # Vectorized keep for all Boss/actor glyphs (zero Python inner loop!)
            for act in self.roster.actors.values():
                if act.glyph_indexes:
                    a_idx = np.asarray(act.glyph_indexes, dtype=np.intp)
                    a_idx = a_idx[a_idx < n_cull]
                    if len(a_idx):
                        vis_mask[a_idx] = True
            saved_active = self.rasterizer.active[:n_cull].copy()
            self.rasterizer.active[:n_cull] &= vis_mask[:n_cull]
        try:
            depth, colors, alphas, char_codes, parts = self.rasterizer.render(
                self.camera,
                self.columns,
                self.rows,
                self.cell_aspect,
            )
        finally:
            if saved_active is not None:
                self.rasterizer.active[:n_cull] = saved_active
        self._last_depth = depth
        self.last_visible_cells = visual_director.compose_coverage(
            np.frombuffer(self.grid._bg_colors, dtype="<u4"),
            np.frombuffer(self.grid._bg_alpha, dtype=np.uint8),
            np.frombuffer(
                self.grid._chars,
                dtype=np.dtype(f"<u{self.grid._chars.itemsize}"),
            ),
            np.frombuffer(self.grid._colors, dtype="<u4"),
            np.frombuffer(self.grid._alpha, dtype=np.uint8),
            depth,
            colors,
            alphas,
            char_codes,
            parts,
            self.columns,
            self.rows,
            PART_SHADE,
            PART_DETAIL,
            NO_BLOCK_MASK,
            RIM_MASK,
            RIM_RGB,
        )
        self.last_engine_ms = (time.perf_counter() - started) * 1000

    def _draw_shards(self):
        for identifier, _label, x, z in self.world.shards:
            if identifier in self.collected:
                continue
            height = ground_height(x, z) + 1.7 + 0.25 * math.sin(self.elapsed * 2.4)
            projected = self._project_world((x, height, z))
            if projected is None:
                continue
            px, py, _depth = projected
            if not (0 <= px < self.columns and 0 <= py < self.rows):
                continue
            for dx, dy, char, color in (
                (0, 0, "*", "#fff3a8"),
                (-1, 0, "-", "#eab55e"),
                (1, 0, "-", "#eab55e"),
                (0, -1, "|", "#eab55e"),
                (0, 1, "|", "#eab55e"),
            ):
                self.grid.put_color(
                    int(px) + dx,
                    int(py) + dy,
                    char,
                    self.grid._resolve_color(color),
                )

    def _put_world(self, point, char, color):
        projected = self._project_world(point)
        if projected is None:
            return
        x, y, _depth = projected
        if 0 <= x < self.columns and 0 <= y < self.rows:
            self.grid.put_color(
                int(x),
                int(y),
                char,
                self.grid._resolve_color(color),
            )

    def _draw_combat_warnings(self):
        warning = self.boss_controller.warning
        if warning is None:
            return
        pulse = "#ffd15c" if int(warning.progress * 8) % 2 else "#a96b34"
        if warning.kind == "sweep":
            ox, oy, oz = warning.origin
            direction_angle = math.atan2(warning.direction[2], warning.direction[0])
            for step in range(8):
                radius = 3.0 + step * 0.8
                for offset in range(-5, 6):
                    angle = direction_angle + math.radians(offset * 10.0)
                    self._put_world(
                        (
                            ox + math.cos(angle) * radius,
                            self.world.boss.base_y + 0.25,
                            oz + math.sin(angle) * radius,
                        ),
                        "!" if offset % 2 else "/",
                        pulse,
                    )
        elif warning.kind == "quake":
            ox, oy, oz = warning.origin
            radius = 3.0 + warning.progress * 18.0
            for index in range(58):
                angle = math.tau * index / 58.0
                self._put_world(
                    (
                        ox + radius * math.cos(angle),
                        oy + 0.15,
                        oz + radius * math.sin(angle),
                    ),
                    "~",
                    "#ffb554",
                )
        elif warning.kind == "rocks":
            gx, gz = warning.gate
            gy = ground_height(gx, gz) + 0.16
            for radius, count in ((1.2, 16), (2.3, 24), (3.1, 32)):
                for index in range(count):
                    angle = math.tau * index / count
                    self._put_world(
                        (
                            gx + radius * math.cos(angle),
                            gy,
                            gz + radius * math.sin(angle),
                        ),
                        "·" if index % 3 else "x",
                        pulse,
                    )
            falling = max(0.0, warning.progress - 0.55) / 0.45
            self._put_world(
                (gx, gy + 18.0 * (1.0 - falling), gz),
                "O" if falling < 0.95 else "*",
                "#ffcf74",
            )

    def _draw_battle_bindings(self):
        for actor in self.roster.actors.values():
            if actor.freeze_remaining <= 0.0 or not actor.roster_visible:
                continue
            cx, cy, cz = actor.center()
            ground = self.collision.ground_height(cx, cz)
            phase = self.elapsed * 3.0
            radius = max(0.9, {
                "colossus": 4.8,
                "warden": 2.1,
                "thrall": 0.85,
            }.get(actor.preset, 1.5) * actor.size)
            height = min(15.0, cy - ground + 4.0)
            for chain in range(5 if actor.preset == "colossus" else 3):
                offset = math.tau * chain / (5 if actor.preset == "colossus" else 3)
                for level in range(18):
                    ratio = level / 17.0
                    angle = offset + phase + ratio * math.tau
                    ring = radius * (1.0 - ratio * 0.45)
                    self._put_world(
                        (
                            cx + ring * math.cos(angle),
                            ground + height * ratio + 0.25,
                            cz + ring * math.sin(angle),
                        ),
                        "8" if level % 2 else "o",
                        "#ffe08a" if level % 3 else "#b07825",
                    )
            for ring, count in ((radius, 26), (radius * 0.62, 18)):
                for index in range(count):
                    angle = math.tau * index / count - phase
                    self._put_world(
                        (
                            cx + ring * math.cos(angle),
                            ground + 0.12,
                            cz + ring * math.sin(angle),
                        ),
                        "◇",
                        "#ffd66d",
                    )

    def _draw_shockwaves(self):
        outer_color = self.grid._resolve_color("#ffb554")
        inner_color = self.grid._resolve_color("#7d6b4a")
        for wave in self.boss_controller.shockwaves:
            cx, cz = wave.center
            for ratio, char in ((0.0, "~"), (-1.1, "."), (-2.2, "'")):
                radius = max(0.4, wave.radius + ratio)
                for index in range(min(96, max(18, int(radius * 5.5)))):
                    angle = math.tau * index / min(
                        96,
                        max(18, int(radius * 5.5)),
                    )
                    x = cx + radius * math.cos(angle)
                    z = cz + radius * math.sin(angle)
                    self._put_world(
                        (x, ground_height(x, z) + 0.22, z),
                        char,
                        outer_color if ratio == 0.0 else inner_color,
                    )

    def _draw_vector_control_fields(self):
        field_colors = tuple(
            self.grid._resolve_color(color)
            for color in ("#d7a5ff", "#6ee7ff", "#34294f")
        )
        time_color = self.grid._resolve_color("#8df8ff")
        for field_effect in self.black_holes:
            cx, cy, cz = field_effect.center
            phase = self.elapsed * 4.0
            for layer, color in enumerate(field_colors):
                radius = max(0.8, field_effect.radius * (0.22 + layer * 0.31))
                for index in range(70):
                    angle = math.tau * index / 70.0 - phase
                    self._put_world(
                        (
                            cx + radius * math.cos(angle),
                            cy + 2.4 * math.sin(angle * 2.0 + phase),
                            cz + radius * math.sin(angle) * 0.52,
                        ),
                        "@" if layer == 0 and index % 6 == 0 else "·",
                        color,
                    )
        for pending in self.pending_time_slashes:
            self.slash_system.draw_locked_curve(self, pending.curve)
            for hit in pending.hits:
                cx, cy, cz = hit.actor.center()
                for index in range(18):
                    angle = math.tau * index / 18.0 + self.elapsed
                    self._put_world(
                        (
                            cx + 3.2 * math.cos(angle),
                            cy + 1.2 * math.sin(angle * 2.0),
                            cz + 1.0 * math.sin(angle),
                        ),
                        "◇",
                        time_color,
                    )
        skill_runtime.draw_fields_and_domains(self)

    def _draw_slash_impacts(self):
        hot = self.grid._resolve_color("#fffbe8")
        warm = self.grid._resolve_color("#f1b656")
        ember = self.grid._resolve_color("#9a5a34")
        spoke_hot = self.grid._resolve_color("#fff4c2")
        spoke_warm = self.grid._resolve_color("#b66d39")
        for impact in self.slash_impacts:
            if impact.age < impact.delay:
                continue
            projected = self._project_world(impact.point)
            if projected is None:
                continue
            x0, y0, _depth = projected
            progress = (impact.age - impact.delay) / impact.duration
            fade = max(0.0, 1.0 - progress)
            size = impact.scale * (1.0 + progress * 0.35)
            if progress < 0.72:
                reach = max(5, int(round((7.0 + progress * 17.0) * size)))
                for offset in range(-reach, reach + 1):
                    taper = abs(offset) / reach
                    if taper > 0.93:
                        continue
                    for slope, char in ((0.30, "="), (-0.22, "-")):
                        x = int(round(x0 + offset))
                        y = int(round(y0 + offset * slope))
                        if not (0 <= x < self.columns and 0 <= y < self.rows):
                            continue
                        if offset == 0:
                            shown = "*"
                        elif taper < 0.45:
                            shown = char
                        else:
                            shown = "-"
                        self.grid.put_color(
                            x,
                            y,
                            shown,
                            hot
                            if taper < 0.35 and fade > 0.35
                            else warm
                            if taper < 0.72
                            else ember,
                        )
            radius = (3.0 + progress * 18.0) * impact.scale
            for spoke in range(14):
                angle = math.tau * spoke / 14.0 + 0.09
                inner = max(2.0, radius * 0.35)
                outer = radius
                for step in range(int(inner), max(int(inner) + 1, int(outer) + 1), 2):
                    falloff = step / max(outer, 1.0)
                    if falloff > 1.0:
                        continue
                    x = int(round(x0 + math.cos(angle) * step))
                    y = int(round(y0 + math.sin(angle) * step * 0.52))
                    if not (0 <= x < self.columns and 0 <= y < self.rows):
                        continue
                    self.grid.put_color(
                        x,
                        y,
                        "*" if step <= 5 else ("-" if abs(math.cos(angle)) > 0.7 else "|"),
                        spoke_hot
                        if falloff < 0.42 and fade > 0.25
                        else spoke_warm,
                    )

    def _draw_stone_heart_and_debris(self):
        if self.victory_started is not None:
            age = self.elapsed - self.victory_started
            if age < 2.6:
                cx, cy, cz = self.world.boss.center()
                rng = random.Random(7319)
                for index in range(110):
                    spread = rng.uniform(-9.0, 9.0)
                    drop = rng.uniform(0.0, 20.0)
                    fall_ratio = min(1.0, age / 2.2)
                    y = cy + drop * (1.0 - fall_ratio)
                    self._put_world(
                        (
                            cx + spread,
                            y,
                            cz + rng.uniform(-8.0, 8.0),
                        ),
                        "▓" if index % 3 else "*",
                        "#e28752" if index % 5 else "#ffd06a",
                    )
            else:
                self.victory_started = None
        if (
            self.heart_available
            and not self.heart_picked
            and not self.world.boss.alive
        ):
            hx, hy, hz = self.heart_position
            bob = 0.3 * math.sin(self.elapsed * 2.8)
            for dx, dy, char in (
                (0, 0, "◆"),
                (-1, 0, "<"),
                (1, 0, ">"),
                (0, -1, "^"),
                (0, 1, "v"),
            ):
                self._put_world(
                    (hx, hy + bob + dy * 0.35, hz + dx * 0.35),
                    char,
                    "#ffb35c" if dy else "#fff0a5",
                )

    def _fill_terrain_gaps(self):
        horizon = (
            self.rows * 0.5
            + math.tan(self.camera.pitch) * self.rows * 1.05
        )
        start = max(0, int(horizon) + 1)
        end = self.rows - 3
        if start >= end:
            return
        chars = np.frombuffer(
            self.grid._chars,
            dtype=np.dtype(f"<u{self.grid._chars.itemsize}"),
        ).reshape(self.rows, self.columns)
        bg_colors = np.frombuffer(
            self.grid._bg_colors,
            dtype="<u4",
        ).reshape(self.rows, self.columns)
        bg_alpha = np.frombuffer(
            self.grid._bg_alpha,
            dtype=np.uint8,
        ).reshape(self.rows, self.columns)
        ratios = (
            np.arange(start, end, dtype=np.float32) - horizon
        ) / max(1.0, self.rows - horizon)
        greens = (31 + np.rint(12.0 * ratios)).astype(np.uint32)
        row_colors = (0x24 | (greens << 8) | (0x34 << 16))
        empty = (chars[start:end] == 32) & (bg_alpha[start:end] == 0)
        bg_colors[start:end][empty] = np.repeat(row_colors, self.columns)[
            empty.ravel()
        ]
        bg_alpha[start:end][empty] = np.repeat(
            (24 + np.rint(16.0 * ratios)).astype(np.uint8),
            self.columns,
        )[empty.ravel()]

    def _apply_cinematic_postprocess(self):
        rows = np.arange(self.rows, dtype=np.float32)
        horizon = (
            self.rows * 0.5
            + math.tan(self.camera.pitch) * self.rows * 1.05
        )
        haze = np.exp(
            -0.5
            * ((rows + 0.5 - horizon) / max(5.0, self.rows * 0.09)) ** 2
        ).astype(np.float32)
        background = np.frombuffer(self.grid._bg_colors, dtype="<u4")
        glyphs = np.frombuffer(self.grid._colors, dtype="<u4")
        alpha = np.frombuffer(self.grid._alpha, dtype=np.uint8)
        chars = np.frombuffer(
            self.grid._chars,
            dtype=np.dtype(f"<u{self.grid._chars.itemsize}"),
        )
        visual_director.apply_postprocess(
            background,
            glyphs,
            alpha,
            chars,
            haze,
            self._vignette,
            self.columns,
            self.rows,
        )
        self._apply_depth_of_field(background, glyphs, chars)

    def _apply_depth_of_field(self, background, glyphs, chars):
        """True Z-buffer Depth-of-Field (auto-focused on combatants) + 3D Depth-Jump Silhouette Separation (< 0.25ms)."""
        depth = getattr(self, "_last_depth", None)
        if depth is None or len(depth) != self.rows * self.columns:
            return
        rows, cols = self.rows, self.columns
        d2d = depth.reshape(rows, cols)
        valid = d2d > -1.0e29
        if not np.any(valid):
            return

        # 1) Auto-focus on active duelists' midpoint (or default 24m)
        cam_pos = self.camera.position
        focus_dist = 24.0
        alive_b = [
            a for a in self.roster.actors.values()
            if a.alive and getattr(a, "roster_visible", True) and getattr(a, "max_hp", 0.0) >= 300.0
        ]
        if alive_b:
            dists = [
                math.hypot(a.anchor[0] - cam_pos[0], a.anchor[1] - cam_pos[2])
                for a in alive_b
            ]
            focus_dist = float(np.clip(min(dists) + 3.0, 10.0, 42.0))

        # Exact camera distance in meters (sky = 999m)
        dist_m = np.where(valid, -d2d, 999.0).astype(np.float32)

        bg2d = background.reshape(rows, cols)
        fg2d = glyphs.reshape(rows, cols)
        ch2d = chars.reshape(rows, cols)

        # 2) Circle-of-Confusion for far out-of-focus background buildings (> focus_dist + 11m)
        coc = np.clip((dist_m - (focus_dist + 11.0)) / 30.0, 0.0, 1.0)
        far_mask = valid & (coc > 0.08)

        # Extract RGB channels for vectorized DoF attenuation + horizontal bokeh blur
        br = (bg2d & 255).astype(np.float32)
        bg = ((bg2d >> 8) & 255).astype(np.float32)
        bb = ((bg2d >> 16) & 255).astype(np.float32)
        fr = (fg2d & 255).astype(np.float32)
        fg = ((fg2d >> 8) & 255).astype(np.float32)
        fb = ((fg2d >> 16) & 255).astype(np.float32)

        # Atmospheric night bokeh target (deep midnight slate)
        fog_r, fog_g, fog_b = (6.0, 9.0, 17.0) if getattr(self, "atmosphere", None) is not None else (12.0, 20.0, 30.0)

        if np.any(far_mask):
            # 3-tap horizontal bokeh blur on far out-of-focus background cells
            blur_r = br.copy()
            blur_g = bg.copy()
            blur_b = bb.copy()
            blur_r[:, 1:-1] = (br[:, :-2] + br[:, 1:-1] * 2.0 + br[:, 2:]) * 0.25
            blur_g[:, 1:-1] = (bg[:, :-2] + bg[:, 1:-1] * 2.0 + bg[:, 2:]) * 0.25
            blur_b[:, 1:-1] = (bb[:, :-2] + bb[:, 1:-1] * 2.0 + bb[:, 2:]) * 0.25

            fade = coc * 0.72
            br = np.where(far_mask, blur_r * (1.0 - fade) + fog_r * fade, br)
            bg = np.where(far_mask, blur_g * (1.0 - fade) + fog_g * fade, bg)
            bb = np.where(far_mask, blur_b * (1.0 - fade) + fog_b * fade, bb)

            fg_fade = coc * 0.78
            fr = np.where(far_mask, fr * (1.0 - fg_fade) + fog_r * fg_fade, fr)
            fg = np.where(far_mask, fg * (1.0 - fg_fade) + fog_g * fg_fade, fg)
            fb = np.where(far_mask, fb * (1.0 - fg_fade) + fog_b * fg_fade, fb)

            # Optical ASCII bokeh: soften sharp glyphs in deep out-of-focus background
            deep_far = valid & (coc > 0.42) & (ch2d != 32)
            very_far = valid & (coc > 0.72) & (ch2d != 32)
            ch2d[deep_far] = ord(".")
            ch2d[very_far] = 32

        # 3) Focal-Plane Micro-Contrast Boost (in-focus characters & foreground stand out sharply!)
        in_focus = valid & (np.abs(dist_m - focus_dist) <= 12.0)
        if np.any(in_focus):
            fr = np.where(in_focus, np.minimum(255.0, fr * 1.15 + 6.0), fr)
            fg = np.where(in_focus, np.minimum(255.0, fg * 1.15 + 6.0), fg)
            fb = np.where(in_focus, np.minimum(255.0, fb * 1.15 + 6.0), fb)

        # 4) 3D Depth-Jump Silhouette Outline (dark rim on the far side of any >7m depth discontinuity!)
        near_obj = valid & (dist_m < focus_dist + 13.0)
        rim = np.zeros((rows, cols), dtype=bool)
        rim[:, 1:] |= near_obj[:, :-1] & ((dist_m[:, 1:] - dist_m[:, :-1]) > 7.0)
        rim[:, :-1] |= near_obj[:, 1:] & ((dist_m[:, :-1] - dist_m[:, 1:]) > 7.0)
        rim[1:, :] |= near_obj[:-1, :] & ((dist_m[1:, :] - dist_m[:-1, :]) > 7.0)
        rim[:-1, :] |= near_obj[1:, :] & ((dist_m[:-1, :] - dist_m[1:, :]) > 7.0)
        if np.any(rim):
            br = np.where(rim, 4.0, br)
            bg = np.where(rim, 7.0, bg)
            bb = np.where(rim, 14.0, bb)
            ch2d[rim] = 32

        bg2d[:] = (
            np.clip(br, 0, 255).astype(np.uint32)
            | (np.clip(bg, 0, 255).astype(np.uint32) << 8)
            | (np.clip(bb, 0, 255).astype(np.uint32) << 16)
        )
        fg2d[:] = (
            np.clip(fr, 0, 255).astype(np.uint32)
            | (np.clip(fg, 0, 255).astype(np.uint32) << 8)
            | (np.clip(fb, 0, 255).astype(np.uint32) << 16)
        )


    def _draw_hud(self, fps):
        hud_rows = self.rows - 5
        _hud_chars = np.frombuffer(
            self.grid._chars,
            dtype=np.dtype(f"<u{self.grid._chars.itemsize}"),
        ).reshape(self.rows, self.columns)
        _hud_chars[hud_rows:, :] = 32
        background = np.frombuffer(
            self.grid._bg_colors,
            dtype="<u4",
        ).reshape(self.rows, self.columns)
        hue = 0x000B1720
        for row in range(hud_rows, self.rows):
            background[row, :] = hue
        alpha = np.frombuffer(
            self.grid._bg_alpha,
            dtype=np.uint8,
        ).reshape(self.rows, self.columns)
        alpha[hud_rows:, :] = 225
        if self.challenge_active:
            boss = self.world.boss
            if boss.armor_intact:
                objective = f"BREAK THE COLOSSUS ARMOR {3 - boss.armor_intact}/3"
            elif boss.phase == 2:
                objective = "BREAK THE BURNING CORE"
            else:
                objective = "DEFEAT THE SUNFALL COLOSSUS"
        elif len(self.collected) == len(self.world.shards):
            objective = "SHINJUKU DUEL · [T] SLOW-MO" if getattr(self, "duel_preset", None) else "RETURN TO THE SHRINE"
        else:
            objective = (
                f"LIGHT THE FIRES {len(self.collected)}/{len(self.world.shards)}"
            )
        _raw_sid = getattr(self, "scene_id", None) or (self.scene_blueprint.get("scene_id") if isinstance(getattr(self, "scene_blueprint", None), dict) else None) or "SUNFALL VALE"
        _scene_title = str(_raw_sid).replace("_", " ").upper()
        self.grid.text(2, 1, _scene_title, "#ffe49a")
        self.grid.text(2, 2, objective[: max(12, min(len(objective), 20 if self.columns < 135 else 32))], "#f0c987")
        if self.world.monster.frozen:
            seal = (
                f"MIST WARDEN SEALED "
                f"{self.world.monster.freeze_remaining:.1f}s"
            )
            self.grid.text(
                max(2, self.columns - len(seal) - 2),
                3,
                seal,
                "#ffd66d",
            )
        cardinals = "N E S W".split()
        heading = cardinals[int(round(self.camera.yaw / (math.pi * 0.5))) % 4]
        compass_x = max(0, self.columns // 2 - 1)
        self.grid.text(compass_x, 1, heading, "#ffe49a")
        center_x = self.columns // 2
        center_y = self.rows // 2
        self.grid.put(center_x, center_y, "+", "#f2d5a0")
        controls = (
            "WASD move  mouse look  LMB/RMB & 1-5 skills  "
            "M controls  E rechallenge  F data cut  Space jump  R reset"
        )
        skill_x = 2
        for key, composite in (
            ("LMB", self.left_composite),
            ("RMB", self.right_composite),
        ):
            if composite is None:
                sigil, color, label = "--", "#6f8780", "EMPTY"
            else:
                sigil, color = skill_composition.composite_visual(composite)
                label = HUD_SKILL_LABELS.get(
                    composite.identifier,
                    composite.identifier.upper(),
                )
            prefix = f"{key} [{sigil}] "
            self.grid.text(skill_x, self.rows - 3, prefix, color)
            skill_x += len(prefix)
            self.grid.text(skill_x, self.rows - 3, label, "#efe6cf")
            skill_x += len(label)
            if key == "LMB":
                self.grid.text(skill_x + 1, self.rows - 3, "//", "#405853")
                skill_x += 5
        for sk in ("1", "2", "3", "4", "5"):
            if (comp := self.slot_composites.get(sk)) is not None:
                sg, cl = skill_composition.composite_visual(comp)
                b = f" {sk}[{sg}]"
                if skill_x + len(b) < self.columns - 18:
                    self.grid.text(skill_x, self.rows - 3, b, cl)
                    skill_x += len(b)
        if self.pending_time_slashes:
            remaining = max(
                pending.remaining
                for pending in self.pending_time_slashes
            )
            time_text = f"TIME LOCK {remaining:.1f}s"
            self.grid.text(
                max(2, self.columns - len(time_text) - 2),
                self.rows - 3,
                time_text,
                "#78efff",
            )
        status = f"MP {self.player_mana:3.0f}/{self.player_max_mana:.0f}  {self.backend.upper()} {self.last_engine_ms:5.1f}ms  {fps:4.1f}fps"
        max_ctrl = max(0, self.columns - len(status) - 6)
        self.grid.text(
            2,
            self.rows - 2,
            controls[:max_ctrl],
            "#9ab4ae",
        )
        self.grid.text(
            max(2, self.columns - len(status) - 2),
            self.rows - 2,
            status,
            "#9ab4ae",
        )
        hp_width = min(28, max(12, self.columns // 6))
        hp_fill = int(round(hp_width * self.player_hp / PLAYER_MAX_HP))
        bar_y = self.rows - 4
        self.grid.text(2, bar_y, f"HP {self.player_hp:03.0f}", "#e8d9bd")
        for index in range(hp_width):
            self.grid.put(
                9 + index,
                bar_y,
                "=" if index < hp_fill else ".",
                "#d76f50" if index < hp_fill else "#31433f",
            )
        if self.invulnerable_remaining > 0.0:
            self.grid.text(10 + hp_width, bar_y, "GUARD", "#ffe08a")
        if self.challenge_active and self.world.boss.alive:
            boss = self.world.boss
            width = min(max(18, self.columns // 3), 54)
            x0 = (self.columns - width) // 2
            hp_ratio = boss.hp / max(1.0, boss.max_hp)
            fill = int(round(width * hp_ratio))
            title = f"SUNFALL COLOSSUS  PHASE {boss.phase}"
            self.grid.text((self.columns - len(title)) // 2, 4, title, "#ffd08a")
            for index in range(width):
                self.grid.put(
                    x0 + index,
                    5,
                    "=" if index < fill else ".",
                    "#d75e3f" if index < fill else "#3b3230",
                )
            armor = "".join(
                "X" if plate.destroyed else "◆"
                for plate in boss.armor
            )
            poise = f"ARMOR {armor}  POISE {boss.poise:03.0f}/{boss.max_poise:.0f}"
            self.grid.text(max(2, x0), 6, poise, "#c2a677")
            if self.boss_controller.charging_core:
                warning = "CORE CHARGE — GOLDEN CHAIN CAN INTERRUPT"
                self.grid.text(
                    max(2, (self.columns - len(warning)) // 2),
                    7,
                    warning,
                    "#ffdf72",
                )
        target = self.roster.find_best_target(
            self.camera,
            limit=55.0,
            aim_threshold=0.985,
        )
        if (
            target is not None
            and target.preset in ("warden", "custom")
            and target is not self.world.boss
        ):
            label = f"{target.identifier.upper()} {target.hp:.0f}/{target.max_hp:.0f}"
            self.grid.text(
                max(2, self.columns - len(label) - 2),
                2,
                label,
                "#d98a91",
            )
        if hasattr(self, "domain_manager"):
            dom_hud = self.domain_manager.hud_status()
            if dom_hud:
                self.grid.text(max(2, (self.columns - len(dom_hud)) // 2), 5, dom_hud[: max(0, self.columns - 4)], "#ff9ef2")
        combat_feel.draw_boss_health_bars(self)
        if float(getattr(self, "time_scale", 1.0)) < 0.99:
            self.grid.text(max(2, self.columns - 18), 1, f"[SLOW-MO {self.time_scale:.2f}x]", "#ffe066")
        if self.elapsed < self.message_until:
            text = self.message[: max(0, self.columns - 8)]
            x = max(2, (self.columns - len(text)) // 2)
            self.grid.text(x, self.rows - 5, text, "#ffe49a")

        if self.mode == "dead":
            self._dialog(
                "FALLEN",
                f"Returning to the stone gate in {self.respawn_remaining:.1f}s.",
                "#ff967b",
            )
        elif self.heart_available and not self.heart_picked and not self.challenge_active:
            self._dialog(
                "COLOSSUS BROKEN",
                "Claim the Stone Heart at the center of the ring.",
                "#ffe49a",
            )
        elif self.mode == "won":
            width = min(self.columns - 8, 58)
            x0 = (self.columns - width) // 2
            y0 = self.rows // 2 - 4
            for y in range(y0, y0 + 9):
                for x in range(x0, x0 + width):
                    self.grid.put(x, y, "▒", "#412f39")
            title = "SUNFALL VALE RESTORED"
            self.grid.text((self.columns - len(title)) // 2, y0 + 2, title, "#ffe49a")
            again = "The five fires are awake. Press R to replay."
            self.grid.text((self.columns - len(again)) // 2, y0 + 5, again, "#f0d5a0")

    def _dialog(self, title, body, accent):
        width = min(self.columns - 8, 62)
        x0 = (self.columns - width) // 2
        y0 = self.rows // 2 - 3
        for y in range(y0, y0 + 7):
            for x in range(x0, x0 + width):
                self.grid.put(x, y, "▒", "#3b2d30")
        self.grid.text((self.columns - len(title)) // 2, y0 + 2, title, accent)
        shown = body[:width - 4]
        self.grid.text((self.columns - len(shown)) // 2, y0 + 4, shown, "#f0d5a0")

    def render(self, fps=0.0):
        started = time.perf_counter()
        self.grid.clear()
        self._draw_sky()
        if self.rasterizer is not None:
            _shake_saved = None
            if hasattr(self, "combat_feel"):
                sx, sy, sz = self.combat_feel.current_camera_shake_offset()
                if abs(sx) > 1e-4 or abs(sy) > 1e-4 or abs(sz) > 1e-4:
                    _shake_saved = tuple(self.camera.position)
                    self.camera.position = (_shake_saved[0] + sx, _shake_saved[1] + sy, _shake_saved[2] + sz)
            try:
                self._compose_raster()
            finally:
                if _shake_saved is not None:
                    self.camera.position = _shake_saved
            if self.backend == "gpu" and self.rasterizer.gpu_error:
                self.backend = "raster-fallback"
                self.backend_detail = self.rasterizer.gpu_error
        else:
            batch, glyph_chars, engine_ms = self._render_batch()
            self._compose_batch(batch, glyph_chars)
            self.last_engine_ms = (
                engine_ms if engine_ms > 0 else (time.perf_counter() - started) * 1000
            )
        self._fill_terrain_gaps()
        self._draw_shards()
        self._draw_stone_heart_and_debris()
        self.damage_effect.draw(self)
        self.cut_manager.draw(self)
        self.slash_system.draw(self)
        self._draw_slash_impacts()
        self._draw_combat_warnings()
        self._draw_shockwaves()
        self._draw_battle_bindings()
        self._draw_vector_control_fields()
        if hasattr(self, "combat_feel"):
            self.combat_feel.draw(self)
        self._apply_cinematic_postprocess()
        if self.atmosphere is not None:
            depth_buf = getattr(self.rasterizer, "depth", None) if self.rasterizer is not None else None
            chunk_culling.apply_atmosphere_and_weather(self.grid, depth_buf, self.atmosphere, self.elapsed, columns=self.columns, rows=self.rows)
        self.last_fps = fps
        self._draw_hud(fps)
        return self.grid

    def summary(self):
        return {
            "backend": self.backend,
            "backend_detail": self.backend_detail,
            "grid": [self.columns, self.rows],
            "source_glyphs": len(self.world.entity.glyphs),
            "visible_cells": self.last_visible_cells,
            "engine_ms": round(self.last_engine_ms, 3),
            "stats": self.world.stats,
            "collected": sorted(self.collected),
            "mode": self.mode,
            "player_hp": round(self.player_hp, 2),
            "boss_hp": round(self.world.boss.hp, 2),
            "boss_poise": round(self.world.boss.poise, 2),
            "boss_phase": self.world.boss.phase,
            "armor_intact": self.world.boss.armor_intact,
            "actors": sorted(self.roster.actors),
            "save": dict(self.save),
        }

    def configure_preview(self, scenario):
        """Place the camera and combat state for deterministic acceptance shots."""
        self.reset()
        self.elapsed = 12.0
        boss = self.world.boss
        boss.reset()
        self.boss_controller.reset(challenge=False)
        self.challenge_active = False
        self.world.arena.gate_open = True
        x = world_boss.ARENA_CENTER[0]
        z = world_boss.ARENA_CENTER[1] + 24.0
        pitch = 0.035
        if scenario == "arena-wide":
            z += 24.0
            pitch = 0.10
        elif scenario in (
            "boss-front",
            "slash-flight",
            "time-slash",
            "black-hole",
        ):
            z -= 1.0
            pitch = 0.17
        elif scenario in ("armor-broken", "phase-two"):
            z -= 2.0
            pitch = 0.16
            for plate_index in range(3):
                boss.destroy_armor({plate_index})
            boss.hp = boss.max_hp * 0.46
        elif scenario == "chain":
            z -= 2.0
            pitch = 0.16
            for plate_index in range(3):
                boss.destroy_armor({plate_index})
            boss.hp = boss.max_hp * 0.18
            boss.freeze_remaining = 3.0
            self.boss_controller.charging_core = True
            self.boss_controller.charge_timer = 2.0
        elif scenario == "quake":
            z -= 4.0
            pitch = 0.10
            self.challenge_active = True
            self.world.arena.gate_open = False
            self.boss_controller.challenge_active = True
            self.boss_controller.warning = world_boss.BossWarning(
                "quake",
                (boss.anchor[0], boss.base_y, boss.anchor[1]),
                (0.0, 0.0, 0.0),
                22.0,
                1.0,
                0.72,
            )
            self.boss_controller.shockwaves.append(
                world_boss.Shockwave(
                    center=boss.anchor,
                    radius=8.0,
                )
            )
        elif scenario == "victory":
            z -= 3.0
            pitch = 0.11
            boss.hp = 0.0
            boss.dead = True
            self.heart_available = True
            self.heart_picked = False
            self.victory_started = self.elapsed - 0.8
        else:
            raise ValueError(f"unknown preview scenario: {scenario}")
        self.player_x, self.player_z = x, z
        self.player_y = self.collision.ground_height(x, z)
        self.camera.position = (x, self.player_y + EYE_HEIGHT, z)
        self.camera.yaw = 0.0
        self.camera.pitch = pitch
        self.player_hp = PLAYER_MAX_HP
        self.roster._sync_visibility()
        self._set_message(f"Preview: {scenario}", 99.0)
        slash_camera = FlyCamera(
            position=self.camera.position,
            yaw=self.camera.yaw,
            pitch=self.camera.pitch,
            fov_y=self.camera.fov_y,
            near=self.camera.near,
            far=self.camera.far,
        )
        if scenario == "slash-flight":
            self.fire_spatial_slash(
                180.0,
                gesture=[(0.0, 0.0), (0.03, 0.012), (0.065, -0.008)],
                camera_snapshot=slash_camera,
            )
            self.slash_system.update(0.055)
        elif scenario == "black-hole":
            self.cast_black_hole(
                (
                    boss.anchor[0],
                    boss.base_y + 9.0,
                    boss.anchor[1],
                )
            )
        elif scenario == "time-slash":
            self.start_time_slash(
                180.0,
                gesture=[(0.0, 0.0), (0.03, 0.012), (0.065, -0.008)],
                camera_snapshot=slash_camera,
            )
        return self


def save_preview(grid, path, cell_size=(8, 16), font_size=13):
    from PIL import Image, ImageDraw, ImageFont

    width = grid.cols * cell_size[0]
    height = grid.rows * cell_size[1]
    background = (7, 25, 35)
    cell_colors = np.frombuffer(grid._bg_colors, dtype=np.uint32).reshape(
        grid.rows,
        grid.cols,
    )
    cell_alpha = np.frombuffer(grid._bg_alpha, dtype=np.uint8).reshape(
        grid.rows,
        grid.cols,
    ).astype(np.float32)[..., None] / 255.0
    foreground = np.empty((grid.rows, grid.cols, 3), dtype=np.float32)
    foreground[..., 0] = cell_colors & 255
    foreground[..., 1] = (cell_colors >> 8) & 255
    foreground[..., 2] = (cell_colors >> 16) & 255
    mixed = (
        np.asarray(background, dtype=np.float32) * (1.0 - cell_alpha)
        + foreground * cell_alpha
    ).astype(np.uint8)
    image = Image.fromarray(mixed, "RGB").resize(
        (width, height),
        Image.Resampling.NEAREST,
    )
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("C:/Windows/Fonts/consola.ttf", font_size)
    for chars, colors, alphas in (
        (grid._base_chars, grid._base_colors, grid._base_alpha),
        (grid._under_chars, grid._under_colors, grid._under_alpha),
        (grid._chars, grid._colors, grid._alpha),
    ):
        for index, char in enumerate(chars):
            if char == " " or alphas[index] <= 0:
                continue
            x, y = index % grid.cols, index // grid.cols
            value = colors[index]
            alpha = alphas[index] / 255.0
            foreground = (value & 255, (value >> 8) & 255, (value >> 16) & 255)
            color = tuple(
                round(background[channel] * (1.0 - alpha) + foreground[channel] * alpha)
                for channel in range(3)
            )
            draw.text(
                (x * cell_size[0], y * cell_size[1] - 2),
                char,
                fill=color,
                font=font,
            )
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)
    return path


def preview_suite(args):
    output = Path(args.preview_dir)
    output.mkdir(parents=True, exist_ok=True)
    scenarios = (
        "arena-wide",
        "boss-front",
        "black-hole",
        "slash-flight",
        "time-slash",
        "armor-broken",
        "chain",
        "quake",
        "phase-two",
        "victory",
    )
    with tempfile.TemporaryDirectory(prefix="sunfall-preview-") as runtime_dir:
        game = WorldGame(
            args.size[0],
            args.size[1],
            backend=args.backend,
            scene_id=getattr(args, 'scene', None),
            duel_preset=getattr(args, 'duel', None),
            runtime_dir=runtime_dir,
        )
        manifest = []
        try:
            for scenario in scenarios:
                game.configure_preview(scenario)
                grid = game.render()
                path = output / f"{scenario}.png"
                save_preview(grid, path)
                manifest.append({
                    "scenario": scenario,
                    "path": str(path.resolve()),
                    "engine_ms": round(game.last_engine_ms, 3),
                    "visible_cells": game.last_visible_cells,
                })
        finally:
            game.close()
    world_runtime.atomic_write_json(output / "manifest.json", manifest)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


def benchmark(args):
    generation_started = time.perf_counter()
    world = build_world()
    generation_ms = (time.perf_counter() - generation_started) * 1000.0
    del world
    with tempfile.TemporaryDirectory(prefix="sunfall-benchmark-") as runtime_dir:
        game = WorldGame(
            args.size[0],
            args.size[1],
            backend=args.backend,
            scene_id=getattr(args, 'scene', None),
            duel_preset=getattr(args, 'duel', None),
            runtime_dir=runtime_dir,
        )
        try:
            document = world_runtime.load_roster(game.roster_path, [])
            extras = [
                world_runtime.basic_spawn(
                    "thrall",
                    anchor=(
                        world_boss.ARENA_CENTER[0] + 5.0 * math.cos(index),
                        world_boss.ARENA_CENTER[1] + 5.0 * math.sin(index),
                    ),
                )
                for index in range(10)
            ]
            document = world_runtime.next_roster(
                document,
                [*document["spawns"], *extras],
            )
            world_runtime.atomic_write_json(game.roster_path, document)
            game.roster.sync(force=True)
            game.configure_preview("boss-front")
            for _ in range(5):
                game.update(1.0 / 60.0)
                game.render()
            slash_scan_times = []
            for index in range(20):
                curve = game._make_slash_curve(
                    160.0,
                    [
                        (0.0, 0.0),
                        (0.018 * math.sin(index), 0.008),
                        (0.036 * math.cos(index), -0.006),
                    ],
                    game.camera,
                )
                started = time.perf_counter()
                game.roster.hit_curve(curve)
                slash_scan_times.append(
                    (time.perf_counter() - started) * 1000.0
                )
            apply_curve = game._make_slash_curve(
                180.0,
                [(0.0, 0.0), (0.025, 0.008)],
                game.camera,
            )
            apply_started = time.perf_counter()
            game.slash_system.fire_curve(apply_curve)
            hits = game.roster.hit_curve(apply_curve)
            game._apply_slash_hits(apply_curve, hits)
            slash_apply_ms = (time.perf_counter() - apply_started) * 1000.0
            render_times = []
            frame_times = []
            for _ in range(int(args.benchmark_frames)):
                started = time.perf_counter()
                game.update(1.0 / 60.0)
                game.render()
                rendered = time.perf_counter()
                frame_times.append((rendered - started) * 1000.0)
                render_times.append(game.last_engine_ms)
            result = {
                "grid": list(args.size),
                "backend": game.backend,
                "source_glyphs": len(game.rasterizer.positions)
                if game.rasterizer is not None
                else len(game.world.entity.glyphs),
                "characters": len(game.roster.actors),
                "scenario": "world + colossus + 13 small/roster characters",
                "generation_ms": round(generation_ms, 3),
                "slash_scan_median_ms": round(
                    statistics.median(slash_scan_times),
                    3,
                ),
                "slash_apply_ms": round(slash_apply_ms, 3),
                "frames": len(frame_times),
                "render_median_ms": round(statistics.median(render_times), 3),
                "render_p95_ms": round(
                    statistics.quantiles(render_times, n=20)[18],
                    3,
                ),
                "frame_median_ms": round(statistics.median(frame_times), 3),
                "frame_p95_ms": round(_p95(frame_times), 3),
                "headless_fps": round(1000.0 / statistics.median(frame_times), 2),
            }
        finally:
            game.close()
    print(json.dumps(result, ensure_ascii=False, indent=2))


def run_window(args):
    import desktop

    def key_down(vk):
        return bool(desktop.GetAsyncKeyState(vk) & 0x8000)

    fps_limit = max(0.0, float(args.fps_limit))
    frame_budget = 1.0 / fps_limit if fps_limit else 0.0
    desktop.set_dpi_aware()
    monitors = desktop.list_monitors()
    monitor = next(
        (item for item in monitors if item.get("primary")),
        monitors[0] if monitors else {
            "hmon": None,
            "rect": (0, 0, 1600, 1000),
            "work": (0, 0, 1600, 1000),
        },
    )
    left, top, right, bottom = monitor["work"]
    preview_size = (
        max(960, min(1760, right - left - 70)),
        max(640, min(1020, bottom - top - 90)),
    )
    surface = desktop.Surface(
        monitor,
        None,
        FONT,
        FONT_SIZE,
        BACKGROUND,
        preview=True,
        preview_size=preview_size,
    )
    if args.hidden:
        desktop.ctypes.windll.user32.ShowWindow(surface.hwnd, 0)
    game = WorldGame(
        surface.cols,
        surface.rows,
        backend=args.backend,
            scene_id=getattr(args, 'scene', None),
            duel_preset=getattr(args, 'duel', None),
        cell_aspect=surface.aspect,
    )
    surface.set_mouse_look(True)
    surface.on_close = lambda: setattr(surface, "alive", False)
    previous_space = False
    previous_reset = False
    previous_console = False
    previous_rechallenge = False
    previous_damage = False
    previous_slowmo = False
    previous_hotkeys = {str(i): False for i in range(1, 6)}
    pointer_down = False
    slash_distance = 0.0
    slash_released = False
    slash_gesture = []
    slash_camera = None
    slash_yaw = 0.0
    slash_pitch = 0.0
    frame_times = []
    loop_times = []
    render_times = []
    paint_times = []
    previous_loop_started = None
    started = time.perf_counter()
    deadline = started + args.seconds if args.seconds is not None else None
    try:
        while surface.alive:
            desktop.pump_messages()
            if not surface.alive:
                break
            now = time.perf_counter()
            if deadline is not None and now >= deadline:
                break
            if previous_loop_started is None:
                dt = frame_budget or 1.0 / TARGET_FPS
            else:
                interval = max(1e-6, now - previous_loop_started)
                loop_times.append(interval)
                dt = min(0.08, interval)
            previous_loop_started = now
            frame_started = time.perf_counter()
            look_yaw = look_pitch = 0.0
            for action, x, y, _cell in surface.take_pointer_events():
                if action == "down":
                    pointer_down = True
                    slash_distance = 0.0
                    slash_released = False
                    slash_gesture = []
                    slash_yaw = 0.0
                    slash_pitch = 0.0
                    slash_camera = FlyCamera(
                        position=game.camera.position,
                        yaw=game.camera.yaw,
                        pitch=game.camera.pitch,
                        fov_y=game.camera.fov_y,
                        near=game.camera.near,
                        far=game.camera.far,
                    )
                elif action in ("motion", "left_move", "move"):
                    dx = x - surface.w // 2
                    dy = y - surface.h // 2
                    look_yaw += dx * MOUSE_YAW_SENSITIVITY
                    look_pitch -= dy * MOUSE_PITCH_SENSITIVITY
                    if pointer_down and math.hypot(dx, dy) > 0.5:
                        slash_distance += math.hypot(dx, dy)
                        slash_yaw += dx * MOUSE_YAW_SENSITIVITY
                        slash_pitch -= dy * MOUSE_PITCH_SENSITIVITY
                        slash_gesture.append((
                            slash_yaw,
                            slash_pitch,
                        ))
                elif action == "up":
                    if pointer_down:
                        slash_released = True
                    pointer_down = False
                elif action == "right_up":
                    game.use_skill("right")

            focused = desktop.GetForegroundWindow() == surface.hwnd
            forward = 0.0
            strafe = 0.0
            if focused:
                if key_down(0x57) or key_down(0x26):
                    forward += 1.0
                if key_down(0x53) or key_down(0x28):
                    forward -= 1.0
                if key_down(0x41):
                    strafe -= 1.0
                if key_down(0x44):
                    strafe += 1.0
                if key_down(0x25):
                    look_yaw -= 1.55 * dt
                if key_down(0x27):
                    look_yaw += 1.55 * dt
            space = focused and key_down(0x20)
            reset = focused and key_down(0x52)
            console = focused and key_down(0x4D)
            rechallenge = focused and key_down(0x45)
            damage = focused and key_down(0x46)
            slowmo = focused and key_down(0x54)
            jump = space and not previous_space
            if reset and not previous_reset:
                game.reset()
            if console and not previous_console:
                game.open_monster_console()
            if rechallenge and not previous_rechallenge:
                game.rechallenge_boss()
            if damage and not previous_damage:
                game.trigger_damage()
            if slowmo and not previous_slowmo:
                game.toggle_slow_motion()
            for i, vk in enumerate((0x31, 0x32, 0x33, 0x34, 0x35), 1):
                k, pr = str(i), focused and key_down(vk)
                if pr and not previous_hotkeys[k]:
                    game.use_skill(k, slash_distance, gesture=slash_gesture or None)
                previous_hotkeys[k] = pr
            previous_space = space
            previous_reset = reset
            previous_console = console
            previous_rechallenge = rechallenge
            previous_damage = damage
            previous_slowmo = slowmo
            game.look(look_yaw, look_pitch)
            game.update(
                dt,
                forward=forward,
                strafe=strafe,
                sprint=focused and key_down(0x10),
                jump=jump,
            )
            fps = (
                statistics.mean(1.0 / value for value in loop_times[-30:])
                if loop_times
                else 0.0
            )
            render_started = time.perf_counter()
            grid = game.render(fps)
            render_times.append((time.perf_counter() - render_started) * 1000)
            paint_started = time.perf_counter()
            surface.draw(None, None, {}, grid=grid)
            paint_times.append((time.perf_counter() - paint_started) * 1000)
            if slash_released:
                game.use_skill(
                    "left",
                    slash_distance,
                    gesture=slash_gesture,
                    camera_snapshot=slash_camera,
                )
                slash_released = False
                slash_distance = 0.0
                slash_gesture = []
                slash_camera = None
            frame_times.append(max(1e-6, time.perf_counter() - frame_started))
            frame_times = frame_times[-120:]
            sleep_time = max(0.0, frame_budget - frame_times[-1])
            if sleep_time:
                time.sleep(sleep_time)
    finally:
        game.close()
        surface.destroy()
        if args.seconds is not None and render_times:
            print(json.dumps({
                "grid": [surface.cols, surface.rows],
                "render_ms": round(statistics.median(render_times), 3),
                "render_p95_ms": round(_p95(render_times), 3),
                "paint_ms": round(statistics.median(paint_times), 3),
                "paint_p95_ms": round(_p95(paint_times), 3),
                "frame_ms": round(statistics.median(loop_times) * 1000, 3),
                "frame_p95_ms": round(_p95(loop_times) * 1000, 3),
                "fps": round(statistics.mean(1.0 / value for value in loop_times), 2),
                "fps_limit": fps_limit,
                "frames": len(frame_times),
            }, ensure_ascii=False))


def headless(args):
    columns, rows = args.size
    game = WorldGame(
        columns,
        rows,
        backend=args.backend,
        scene_id=getattr(args, "scene", None),
        duel_preset=getattr(args, "duel", None),
    )
    grid = game.render()
    if args.png:
        save_preview(grid, args.png)
    print(json.dumps(game.summary(), ensure_ascii=False, indent=2))
    game.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="日光谷字符向量第一人称游戏原型")
    parser.add_argument(
        "--backend",
        choices=("auto", "raster", "gpu", "cpu"),
        default="auto",
    )
    parser.add_argument("--scene", default=None, help="scene blueprint id (e.g. shibuya_crossing)")
    parser.add_argument("--duel", default=None, help="auto-spawn boss duel preset (e.g. shinjuku)")
    parser.add_argument("--renderer", choices=("pixel", "ascii"), default="pixel", help="true-color 3D pixel renderer (default) or legacy ascii")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--png", help="headless preview output path")
    parser.add_argument("--preview-dir", type=Path)
    parser.add_argument("--benchmark-frames", type=int)
    parser.add_argument("--size", nargs=2, type=int, default=(254, 70))
    parser.add_argument("--seconds", type=float)
    parser.add_argument(
        "--fps-limit",
        type=float,
        default=0.0,
        help="0 renders at the machine limit; positive values cap FPS",
    )
    parser.add_argument("--hidden", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.preview_dir is not None:
        preview_suite(args)
    elif args.benchmark_frames is not None:
        benchmark(args)
    elif args.headless:
        headless(args)
    elif getattr(args, "renderer", "pixel") == "pixel":
        import pixel_renderer
        pixel_renderer.run_pixel_window(args)
    else:
        run_window(args)


if __name__ == "__main__":
    try:
        main()
    except BaseException:
        crash_log = HERE.parent / "tmp" / "world-game" / "world-game-crash.log"
        crash_log.parent.mkdir(parents=True, exist_ok=True)
        with crash_log.open("a", encoding="utf-8") as handle:
            handle.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}]\n")
            handle.write(" ".join(sys.argv))
            handle.write("\n")
            traceback.print_exc(file=handle)
        raise
