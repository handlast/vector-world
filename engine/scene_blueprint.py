"""Universal data-driven 3D scene creation engine (SceneBlueprint -> WorldData).

Allows authoring completely new playable battlefields (e.g. Shibuya Crossing, Shinjuku,
ancient temples, or custom .obj/.glb arenas) purely in JSON under engine/data/scenes/,
with automatic BoxCollider generation, material durability tags (glass/wood/concrete/steel),
baked local point lights, depth fog, weather, and 32m spatial chunk frustum indexing.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

import chunk_culling
import glyph_vectors
import mesh_sculptor
import world_boss


DEFAULT_SCENES_DIR = Path(__file__).resolve().parent / "data" / "scenes"


@dataclass(frozen=True)
class PropGeometry:
    """Glyph ownership from actual compilation, not a guessed blueprint box."""
    prop_index: int
    collider: object
    start: int
    stop: int


@dataclass
class SceneBlueprint:
    scene_id: str
    name: str
    terrain: str = "flat_city"      # "flat_city" | "arena"
    extent: float = 78.0
    start: tuple[float, float] = (0.0, 26.0)
    arena_center: tuple[float, float] = (0.0, -4.0)
    boss_preset: str = "mahoraga"
    atmosphere: chunk_culling.AtmosphereSettings = field(default_factory=chunk_culling.AtmosphereSettings)
    props: list[dict] = field(default_factory=list)
    crosswalks: list[dict] = field(default_factory=list)
    source_dir: Path | None = None


def _rgb_tuple(val, default=(20, 26, 42)) -> tuple[int, int, int]:
    if isinstance(val, (list, tuple)) and len(val) >= 3:
        return (int(val[0]), int(val[1]), int(val[2]))
    if isinstance(val, str) and val.startswith("#") and len(val) == 7:
        return (int(val[1:3], 16), int(val[3:5], 16), int(val[5:7], 16))
    return default


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{max(0, min(255, int(rgb[0]))):02x}{max(0, min(255, int(rgb[1]))):02x}{max(0, min(255, int(rgb[2]))):02x}"


def load_scene_blueprint(path) -> SceneBlueprint:
    p = Path(path)
    raw = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Scene blueprint must be a JSON object: {p}")
    atmo_raw = raw.get("atmosphere", {})
    lights = []
    for lt in raw.get("lights", ()):
        lights.append(
            chunk_culling.PointLight(
                position=tuple(float(v) for v in lt["pos"]),
                rgb=_rgb_tuple(lt.get("color", (120, 220, 255))),
                radius=float(lt.get("radius", 18.0)),
                intensity=float(lt.get("intensity", 0.85)),
            )
        )
    atmosphere = chunk_culling.AtmosphereSettings(
        sky_top=_rgb_tuple(atmo_raw.get("sky_top"), (8, 11, 24)),
        sky_horizon=_rgb_tuple(atmo_raw.get("sky_horizon"), (24, 30, 54)),
        fog_color=_rgb_tuple(atmo_raw.get("fog_color"), (16, 20, 38)),
        fog_density=float(atmo_raw.get("fog_density", 0.018)),
        fog_start=float(atmo_raw.get("fog_start", 20.0)),
        weather=str(atmo_raw.get("weather", "none")),
        weather_intensity=float(atmo_raw.get("weather_intensity", 0.65)),
        point_lights=tuple(lights),
    )
    start = raw.get("start", [0.0, 26.0])
    arena = raw.get("arena_center", [0.0, -4.0])
    return SceneBlueprint(
        scene_id=str(raw.get("scene_id") or p.stem),
        name=str(raw.get("name") or p.stem),
        terrain=str(raw.get("terrain", "flat_city")),
        extent=float(raw.get("extent", 78.0)),
        start=(float(start[0]), float(start[1])),
        arena_center=(float(arena[0]), float(arena[1])),
        boss_preset=str(raw.get("boss_preset", "mahoraga")),
        atmosphere=atmosphere,
        props=list(raw.get("props", ())),
        crosswalks=list(raw.get("crosswalks", ())),
        source_dir=p.parent,
    )


def discover_scenes(scenes_dir=DEFAULT_SCENES_DIR) -> dict[str, Path]:
    directory = Path(scenes_dir)
    if not directory.exists():
        return {}
    return {p.stem: p for p in sorted(directory.glob("*.json"))}


# ---------------------------------------------------------------------------
# Procedural Urban / Architectural Prefabs (Hollow Shells + Material Tags)
# ---------------------------------------------------------------------------

def _add_flat_city_ground(builder, extent: float, crosswalks: list[dict], *, full_density=False):
    """Wet night asphalt + crisp white crosswalk stripes (100% crater/trench deformable!)."""
    step = 1.30
    n = int(extent / step)
    for ix in range(-n, n + 1):
        x = ix * step
        for iz in range(-n, n + 1):
            z = iz * step
            # Keep 0.95m ultra-dense asphalt in core battle district (<=48m), 2x stride in outer blocks
            if (not full_density and (abs(x) > 42.0 or abs(z) > 42.0)
                    and ((ix % 3) != 0 or (iz % 3) != 0)):
                continue
            in_stripe = False
            for cw in crosswalks:
                cx, cz = float(cw["x"]), float(cw["z"])
                w, d = float(cw.get("width", 14.0)), float(cw.get("depth", 5.0))
                if abs(x - cx) <= w * 0.5 and abs(z - cz) <= d * 0.5:
                    axis = cw.get("axis", "x")
                    stripe_coord = (x - cx) if axis == "x" else (z - cz)
                    if int(math.floor(stripe_coord / 1.4)) % 2 == 0:
                        in_stripe = True
                        break
            if in_stripe:
                builder.add((x, 0.02, z), (0.0, 1.0, 0.0), "#", "#e2e9f6", "road")
            else:
                # Subtle wet asphalt sheen variation
                on_road = (abs(x) <= 13.0) or (abs(z) <= 13.0)
                if on_road:
                    ch = "."
                    col = "#101520" if (ix * 7 + iz * 13) % 5 else "#141b29"
                    builder.add((x, 0.0, z), (0.0, 1.0, 0.0), ch, col, "road")
                else:
                    col = "#2a3140" if (ix + iz) % 2 == 0 else "#232a38"
                    builder.add((x, 0.14, z), (0.0, 1.0, 0.0), ".", "#161c28", "path")


def _add_skyscraper(builder, colliders, prop: dict, box_collider_cls, auto_lights: list, *, solid_roof=False):
    """Monumental vector skyscraper built directly in the Python Vector Engine.
    Solid cel-shaded facade vectors (steel corner girders, concrete floor slabs, midnight glass,
    and glowing Shibuya windows) so scene_destruction.py's gravity-support solver can genuinely
    slice, detach, topple, and shatter upper floors and stream live VEC1 deltas to WebGL2!
    """
    cx, cz = float(prop["x"]), float(prop["z"])
    # Push perimeter buildings slightly outward so the central Shibuya plaza stays open
    radial = (cx * cx + cz * cz) ** 0.5
    if 18.0 < radial < 52.0:
        push = 12.0 / max(1.0, radial)
        cx += cx * push
        cz += cz * push

    raw_w = float(prop.get("width", 12.0))
    raw_d = float(prop.get("depth", 12.0))
    raw_h = float(prop.get("height", 30.0))
    # Sleek monumental Tokyo skyline proportions (open plaza visibility, no boxy wall clutter)
    w = max(15.0, min(28.0, raw_w * 0.84))
    d = max(15.0, min(26.0, raw_d * 0.84))
    h = max(60.0, min(108.0, raw_h * 0.86 if raw_h >= 56.0 else raw_h * 1.75))

    wall_col = prop.get("wall_color", "#172034")
    glass_col = prop.get("glass_color", "#1f3250")
    lit_palette = prop.get("lit_colors", ["#ffd870", "#5ce8ff", "#ff6eb4", "#fff0b8"])
    seed = int(prop.get("seed", int(abs(cx * 31 + cz * 17))))

    hw, hd = w * 0.5, d * 0.5
    # Crisp architectural vector grid (3.4m stride -> solid cel-shaded facade with ~350 vectors/building)
    step_xy = 3.45
    step_y = 3.55
    nx = max(4, int(round(w / step_xy)))
    nz = max(4, int(round(d / step_xy)))
    ny = max(14, int(round(h / step_y)))

    def _emit_face(x, y, z, normal, is_corner: bool, is_floor_slab: bool, row_i: int, col_i: int):
        if is_corner:
            builder.add((x, y, z), normal, "|", "#121a2c", "steel-pillar")
        elif is_floor_slab:
            builder.add((x, y, z), normal, "-", wall_col, "concrete-wall")
        else:
            hsh = (seed * 131 + row_i * 73 + col_i * 37) % 100
            if hsh < 24 and row_i >= 2:
                wcol = lit_palette[(seed + row_i + col_i) % len(lit_palette)]
                builder.add((x, y, z), normal, "#", wcol, "lit-window")
            else:
                builder.add((x, y, z), normal, "+", glass_col, "glass-wall")

    for iy in range(ny + 1):
        y = iy * (h / ny)
        is_slab = (iy == 0) or (iy == ny) or (iy % 3 == 0)
        for ix in range(nx + 1):
            x = cx - hw + ix * (w / nx)
            is_c = (ix == 0) or (ix == nx)
            _emit_face(x, y, cz + hd, (0.0, 0.0, 1.0), is_c, is_slab, iy, ix)
            _emit_face(x, y, cz - hd, (0.0, 0.0, -1.0), is_c, is_slab, iy, ix + 5)
        for iz in range(1, nz):
            z = cz - hd + iz * (d / nz)
            _emit_face(cx + hw, y, z, (1.0, 0.0, 0.0), False, is_slab, iy, iz + 9)
            _emit_face(cx - hw, y, z, (-1.0, 0.0, 0.0), False, is_slab, iy, iz + 13)

    # Rooftop parapet perimeter
    for ix in range(1, nx):
        x = cx - hw + ix * (w / nx)
        builder.add((x, h, cz + hd), (0.0, 1.0, 0.0), "=", "#1b2436", "concrete-roof")
        builder.add((x, h, cz - hd), (0.0, 1.0, 0.0), "=", "#1b2436", "concrete-roof")

    # Optional neon billboard strip mounted on facade
    neon = prop.get("neon")
    if isinstance(neon, dict):
        ncol = neon.get("color", "#00f0ff")
        ny0 = float(neon.get("y", h * 0.48))
        if ny0 < h * 0.25:
            ny0 = h * 0.42
        nw = float(neon.get("width", w * 0.72))
        nh = float(neon.get("height", 3.6))
        face = neon.get("face", "+z")
        ny_s = 2
        nx_s = max(4, int(nw / 2.6))
        for iy in range(ny_s):
            yy = ny0 + iy * 2.4
            for ix in range(nx_s):
                t = -nw * 0.5 + ix * (nw / max(1, nx_s - 1))
                ch = "=" if iy == 0 else "-"
                if face == "+z":
                    pos, nrm = (cx + t, yy, cz + hd + 0.55), (0.0, 0.0, 1.0)
                elif face == "-z":
                    pos, nrm = (cx + t, yy, cz - hd - 0.55), (0.0, 0.0, -1.0)
                elif face == "+x":
                    pos, nrm = (cx + hw + 0.55, yy, cz + t), (1.0, 0.0, 0.0)
                else:
                    pos, nrm = (cx - hw - 0.55, yy, cz + t), (-1.0, 0.0, 0.0)
                builder.add(pos, nrm, ch, ncol, "neon-sign-wall")
        auto_lights.append(
            chunk_culling.PointLight(
                position=(cx, ny0 + nh * 0.5, cz + (hd + 1.5 if face == "+z" else -hd - 1.5)),
                rgb=_rgb_tuple(ncol, (80, 230, 255)),
                radius=24.0,
                intensity=0.80,
            )
        )

    if solid_roof:
        for ix in range(1, nx):
            for iz in range(1, nz):
                builder.add((cx - hw + ix * w / nx, h, cz - hd + iz * d / nz),
                            (0.0, 1.0, 0.0), "=", "#1b2436", "concrete-roof")
    colliders.append(box_collider_cls(cx, cz, hw, hd, "skyscraper", height=h))


def _add_streetlamp(builder, colliders, prop: dict, circle_collider_cls, auto_lights: list):
    x, z = float(prop["x"]), float(prop["z"])
    h = float(prop.get("height", 7.5))
    col = prop.get("color", "#ffe4a0")
    for iy in range(int(h / 0.7)):
        builder.add((x, iy * 0.7, z), (0.0, 0.0, 1.0), "|", "#5e6a7e", "steel-lamp-pole")
    for dx in (-0.45, 0.0, 0.45):
        builder.add((x + dx, h, z), (0.0, -1.0, 0.0), "@", col, "neon-lamp-accent")
    auto_lights.append(chunk_culling.PointLight((x, h - 0.5, z), _rgb_tuple(col, (255, 224, 155)), radius=14.0, intensity=0.65))
    colliders.append(circle_collider_cls(x, z, 0.55, "lamp"))





def _add_vector_block_target(builder, colliders, prop: dict, box_collider_cls, auto_lights: list, *, solid_roof=False):
    """Fill a standard target body with material-sized vector cells.

    ``block_size`` is an ablation-calibrated edge length, not a display-only
    spacing hint. A 100 m cube therefore contains fewer, larger cells for
    concrete/steel than for glass.
    """
    cx, cz = float(prop["x"]), float(prop["z"])
    w = max(7.0, float(prop.get("width", 14.0)))
    d = max(7.0, float(prop.get("depth", 10.5)))
    h = max(7.0, float(prop.get("height", 14.0)))
    hardness = str(prop.get("hardness", "medium")).lower()
    if hardness == "soft":
        part_name = "glass-target"
        collider_label = "vector_block_soft"
        default_wall, default_accent = "#38d6ff", "#8cf2ff"
        default_block_size = 4.02
    elif hardness == "hard":
        part_name = "steel-target"
        collider_label = "vector_block_hard"
        default_wall, default_accent = "#d97736", "#4b576b"
        default_block_size = 7.52
    else:
        part_name = "concrete-target"
        collider_label = "vector_block_medium"
        default_wall, default_accent = "#7888a0", "#94a6bf"
        default_block_size = 6.12

    wall_col = prop.get("wall_color", default_wall)
    accent_col = prop.get("glass_color", default_accent)
    hw, hd = w * 0.5, d * 0.5
    block_size = max(0.5, float(prop.get("block_size", default_block_size)))
    nx = max(1, int(round(w / block_size)))
    nz = max(1, int(round(d / block_size)))
    ny = max(1, int(round(h / block_size)))
    ch = "#" if hardness == "hard" else ("=" if hardness == "medium" else "+")

    for iy in range(ny):
        y = (iy + 0.5) * (h / ny)
        py = (y - h * 0.5) / max(1e-6, h * 0.5)
        col = accent_col if (iy % 2 == 1) else wall_col
        for ix in range(nx):
            x = cx - hw + (ix + 0.5) * (w / nx)
            px = (x - cx) / max(1e-6, hw)
            for iz in range(nz):
                z = cz - hd + (iz + 0.5) * (d / nz)
                pz = (z - cz) / max(1e-6, hd)
                axis = max(abs(px), abs(py), abs(pz))
                if axis == abs(px):
                    normal = (1.0 if px >= 0.0 else -1.0, 0.0, 0.0)
                elif axis == abs(py):
                    normal = (0.0, 1.0 if py >= 0.0 else -1.0, 0.0)
                else:
                    normal = (0.0, 0.0, 1.0 if pz >= 0.0 else -1.0)
                builder.add((x, y, z), normal, ch, col, part_name)
    colliders.append(box_collider_cls(cx, cz, hw, hd, collider_label, height=h))


def _add_midrise_block(builder, colliders, prop: dict, box_collider_cls, auto_lights: list, *, solid_roof=False):
    """Compact 12m-28m Shibuya commercial block with glowing storefront/neon accents & solid BoxCollider."""
    cx, cz = float(prop["x"]), float(prop["z"])
    w = max(10.0, float(prop.get("width", 14.0)))
    d = max(10.0, float(prop.get("depth", 12.0)))
    h = max(10.0, min(32.0, float(prop.get("height", 18.0))))
    wall_col = prop.get("wall_color", "#1d263b")
    win_col = prop.get("glass_color", "#2b4268")
    neon_col = prop.get("neon_color", "#ff5ca8")
    hw, hd = w * 0.5, d * 0.5
    step_xy, step_y = 3.2, 3.2
    nx = max(3, int(round(w / step_xy)))
    nz = max(3, int(round(d / step_xy)))
    ny = max(3, int(round(h / step_y)))
    for iy in range(ny + 1):
        y = iy * (h / max(1, ny))
        is_slab = (iy == 0 or iy == ny or iy % 2 == 0)
        for ix in range(nx + 1):
            x = cx - hw + ix * (w / nx)
            is_neon = (iy == 2 and 1 <= ix <= nx - 1)
            col = neon_col if is_neon else (wall_col if is_slab else win_col)
            ch = "=" if is_neon else ("#" if is_slab else "+")
            part = "neon-sign-wall" if is_neon else ("concrete-wall" if is_slab else "glass-window")
            builder.add((x, y, cz + hd), (0.0, 0.0, 1.0), ch, col, part)
            builder.add((x, y, cz - hd), (0.0, 0.0, -1.0), ch, col, part)
        for iz in range(1, nz):
            z = cz - hd + iz * (d / nz)
            col = wall_col if is_slab else win_col
            ch = "#" if is_slab else "+"
            part = "concrete-wall" if is_slab else "glass-window"
            builder.add((cx + hw, y, z), (1.0, 0.0, 0.0), ch, col, part)
            builder.add((cx - hw, y, z), (-1.0, 0.0, 0.0), ch, col, part)
    if solid_roof:
        for ix in range(1, nx):
            for iz in range(1, nz):
                builder.add((cx - hw + ix * w / nx, h, cz - hd + iz * d / nz),
                            (0.0, 1.0, 0.0), "=", "#1b2436", "concrete-roof")
    colliders.append(box_collider_cls(cx, cz, hw, hd, "midrise", height=h))


def _add_overpass_pillar(builder, colliders, prop: dict, box_collider_cls):
    """Shibuya elevated expressway / Yamanote viaduct concrete pillar + deck span."""
    cx, cz = float(prop["x"]), float(prop["z"])
    w = float(prop.get("width", 4.2))
    d = float(prop.get("depth", 4.2))
    h = float(prop.get("height", 11.0))
    hw, hd = w * 0.5, d * 0.5
    for iy in range(int(h / 1.4) + 1):
        y = iy * 1.4
        for sx in (-hw, 0.0, hw):
            for sz in (-hd, 0.0, hd):
                if abs(sx) < 0.1 and abs(sz) < 0.1:
                    continue
                builder.add((cx + sx, y, cz + sz), (0.0, 1.0, 0.0), "#", "#424f68", "concrete-pillar")
    # Overpass deck cap
    span_x = float(prop.get("deck_w", w * 2.6))
    span_z = float(prop.get("deck_d", d * 2.6))
    for ix in range(-2, 3):
        for iz in range(-2, 3):
            builder.add((cx + ix * (span_x * 0.25), h, cz + iz * (span_z * 0.25)), (0.0, 1.0, 0.0), "=", "#2e394e", "concrete-deck")
    colliders.append(box_collider_cls(cx, cz, hw, hd, "pillar", height=h))


def _add_vehicle(builder, colliders, prop: dict, box_collider_cls):
    """Destructible Shibuya street vehicle / bus / taxi obstacle."""
    cx, cz = float(prop["x"]), float(prop["z"])
    length = float(prop.get("length", 5.2))
    width = float(prop.get("width", 2.3))
    height = float(prop.get("height", 2.0))
    col = prop.get("color", "#f2b830")
    hl, hw = length * 0.5, width * 0.5
    for ix in range(4):
        x = cx - hl + ix * (length / 3.0)
        for iz in range(3):
            z = cz - hw + iz * (width / 2.0)
            builder.add((x, 0.9, z), (0.0, 1.0, 0.0), "@", col, "steel-vehicle")
            if 0 < ix < 3:
                builder.add((x, height, z), (0.0, 1.0, 0.0), "#", "#9ec8ff", "glass-window")
    colliders.append(box_collider_cls(cx, cz, hl, hw, "vehicle"))

def _add_train_car(builder, colliders, prop: dict, box_collider_cls):
    cx, cz = float(prop["x"]), float(prop["z"])
    y0 = float(prop.get("y", 0.4))
    length = float(prop.get("length", 14.0))
    width = float(prop.get("width", 3.4))
    height = float(prop.get("height", 3.6))
    body_col = prop.get("color", "#b8c8d8")
    stripe_col = prop.get("stripe_color", "#70e040")  # Yamanote line green!
    hl, hw = length * 0.5, width * 0.5
    for ix in range(int(length / 0.9) + 1):
        x = cx - hl + ix * (length / max(1, int(length / 0.9)))
        for iy in range(int(height / 0.85) + 1):
            y = y0 + iy * (height / max(1, int(height / 0.85)))
            is_win = (1 <= iy <= 2) and (ix % 3 != 0)
            is_stripe = (iy == 1) and (ix % 3 == 0)
            part = "glass-window-accent" if is_win else "steel-train"
            col = "#ffe6a0" if is_win else (stripe_col if is_stripe else body_col)
            ch = "#" if is_win else ("=" if is_stripe else "@")
            builder.add((x, y, cz + hw), (0.0, 0.0, 1.0), ch, col, part)
            builder.add((x, y, cz - hw), (0.0, 0.0, -1.0), ch, col, part)
        for iz in range(int(width / 0.9) + 1):
            z = cz - hw + iz * (width / max(1, int(width / 0.9)))
            builder.add((x, y0 + height, z), (0.0, 1.0, 0.0), "=", "#7e8a9c", "steel-train")
    colliders.append(box_collider_cls(cx, cz, hl, hw, "train"))


def _add_mesh_prop(builder, colliders, prop: dict, box_collider_cls, source_dir: Path | None):
    """Place ANY external .obj / .glb 3D model as a destructible scene prop with auto-BoxCollider!"""
    raw_path = Path(prop["path"])
    mesh_path = raw_path if raw_path.is_absolute() or raw_path.exists() else ((source_dir or Path.cwd()) / raw_path)
    x, z = float(prop["x"]), float(prop["z"])
    height = float(prop.get("height", 12.0))
    samples = int(prop.get("sample_count", 3500))
    material_prefix = str(prop.get("material", "concrete"))
    start_idx = len(builder.glyphs)
    mesh_sculptor.load_mesh_as_boss(
        mesh_path,
        builder,
        lambda _x, _z: float(prop.get("y", 0.0)),
        preset=f"{material_prefix}-{mesh_path.stem}",
        x=x,
        z=z,
        target_height=height,
        sample_count=samples,
        base_rgb=_rgb_tuple(prop.get("color"), (205, 215, 230)),
    )
    added = builder.glyphs[start_idx:]
    if added:
        xs = [g.position[0] for g in added]
        zs = [g.position[2] for g in added]
        hw = max(0.8, (max(xs) - min(xs)) * 0.5)
        hd = max(0.8, (max(zs) - min(zs)) * 0.5)
        colliders.append(box_collider_cls((min(xs) + max(xs)) * 0.5, (min(zs) + max(zs)) * 0.5, hw, hd, "mesh-prop"))


def build_scene_world(blueprint: SceneBlueprint, *, boss_preset: str | None = None, solid_roofs=False):
    """Compile a SceneBlueprint into a full WorldData + AtmosphereSettings + SpatialChunkIndex."""
    import world_game

    builder = world_game._GeometryBuilder()
    colliders = []
    prop_geometry = []
    auto_lights: list[chunk_culling.PointLight] = list(blueprint.atmosphere.point_lights)
    flat_ground = lambda _x, _z: 0.0

    # 1) Terrain
    _add_flat_city_ground(
        builder,
        blueprint.extent,
        blueprint.crosswalks,
        full_density=blueprint.scene_id == "skill_test_range",
    )

    # 2) Props (procedural + external .obj/.glb)
    for prop_index, prop in enumerate(blueprint.props):
        start, collider_start = len(builder.glyphs), len(colliders)
        kind = str(prop.get("kind", "skyscraper")).lower()
        if kind == "skyscraper":
            _add_skyscraper(builder, colliders, prop, world_game.BoxCollider, auto_lights, solid_roof=solid_roofs)
        elif kind == "streetlamp":
            _add_streetlamp(builder, colliders, prop, world_game.CircleCollider, auto_lights)
        elif kind == "train_car":
            _add_train_car(builder, colliders, prop, world_game.BoxCollider)
        elif kind == "midrise":
            _add_midrise_block(builder, colliders, prop, world_game.BoxCollider, auto_lights, solid_roof=solid_roofs)
        elif kind == "pillar":
            _add_overpass_pillar(builder, colliders, prop, world_game.BoxCollider)
        elif kind == "vehicle":
            _add_vehicle(builder, colliders, prop, world_game.BoxCollider)
        elif kind == "vector_block_target":
            _add_vector_block_target(builder, colliders, prop, world_game.BoxCollider, auto_lights, solid_roof=solid_roofs)
        elif kind == "mesh":
            _add_mesh_prop(builder, colliders, prop, world_game.BoxCollider, blueprint.source_dir)
        if len(colliders) == collider_start + 1 and len(builder.glyphs) > start:
            prop_geometry.append(PropGeometry(prop_index, colliders[-1], start, len(builder.glyphs)))

    # 3) Bake local point lights into static scene architecture glyphs before adding Boss
    if auto_lights and builder.glyphs:
        pos_arr = np.asarray([g.position for g in builder.glyphs], dtype=np.float32)
        nrm_arr = np.asarray([g.normal for g in builder.glyphs], dtype=np.float32)
        rgb_arr = np.asarray([_rgb_tuple(g.color, (180, 190, 205)) for g in builder.glyphs], dtype=np.uint8)
        lit_rgb = chunk_culling.bake_point_lights_into_colors(pos_arr, nrm_arr, rgb_arr, tuple(auto_lights))
        new_glyphs = []
        for g, rgb in zip(builder.glyphs, lit_rgb):
            new_glyphs.append(
                glyph_vectors.GlyphVector(
                    position=g.position,
                    normal=g.normal,
                    char=g.char,
                    color=_rgb_to_hex((int(rgb[0]), int(rgb[1]), int(rgb[2]))),
                    part=g.part,
                )
            )
        builder.glyphs = new_glyphs

    # 4) Spawn configured arena Boss
    preset = boss_preset or blueprint.boss_preset
    ax, az = blueprint.arena_center
    if preset == "mahoraga":
        boss = mesh_sculptor.add_sculpted_sdf_mahoraga(builder, flat_ground, x=ax, z=az)
    elif hasattr(world_boss, f"add_{preset}"):
        fn = getattr(world_boss, f"add_{preset}")
        boss = fn(builder, flat_ground, ax, az)
    else:
        boss = world_boss.add_colossus(builder, flat_ground, ax, az)

    entity = glyph_vectors.VectorEntity(
        identifier=f"scene-{blueprint.scene_id}",
        name=blueprint.name,
        kind="game/scene-blueprint",
        material="authored 3D scene blueprint",
        glyphs=tuple(builder.glyphs),
        description=f"Data-driven scene: {blueprint.name}",
        splat_radius=1,
        geometry_source="engine/scene_blueprint.py:build_scene_world",
    )
    arena = world_boss.ArenaRingCollider(ax, az, 38.0, 2.2)
    world_data = world_game.WorldData(
        entity=entity,
        colliders=tuple(colliders),
        shards=(),
        destructible=world_game.DestructibleDemo(identifier=f"{blueprint.scene_id}-demo", center=(ax, az), base_y=0.0, cut_y=1.5, top_y=4.0, glyph_indexes=()),
        monster=boss,
        boss=boss,
        actors=(boss,),
        arena=arena,
        shrine=(ax, az),
        start=blueprint.start,
        stats={"scene_id": blueprint.scene_id, "glyphs": len(builder.glyphs), "colliders": len(colliders)},
        prop_geometry=tuple(prop_geometry),
    )
    atmo = chunk_culling.AtmosphereSettings(
        sky_top=blueprint.atmosphere.sky_top,
        sky_horizon=blueprint.atmosphere.sky_horizon,
        fog_color=blueprint.atmosphere.fog_color,
        fog_density=blueprint.atmosphere.fog_density,
        fog_start=blueprint.atmosphere.fog_start,
        weather=blueprint.atmosphere.weather,
        weather_intensity=blueprint.atmosphere.weather_intensity,
        point_lights=tuple(auto_lights),
    )
    chunk_index = chunk_culling.SpatialChunkIndex(
        np.asarray([g.position for g in builder.glyphs], dtype=np.float32), chunk_size=32.0
    )
    return world_data, atmo, chunk_index
