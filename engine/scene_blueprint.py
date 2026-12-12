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
    floor_center_y: float = 0.0
    road_half_width: float = 13.0
    playable_radius: float | None = None
    human_body_height: float | None = None
    unit_system: str = "legacy"


TOKYO_SCENE_ID = "shibuya_tokyo"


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
    extent = float(raw.get("extent", 78.0))
    def positive_optional(key, maximum=math.inf):
        if raw.get(key) is None:
            return None
        value = float(raw[key])
        if not math.isfinite(value) or not 0 < value <= maximum:
            raise ValueError(f"{key} must be finite, positive and within its bounds")
        return value

    unit_system = raw.get("unit_system", "legacy")
    body_height = positive_optional("human_body_height")
    if unit_system not in ("legacy", "metre") or (unit_system == "metre" and body_height is None):
        raise ValueError("metric scenes must declare human_body_height")

    return SceneBlueprint(
        scene_id=str(raw.get("scene_id") or p.stem),
        name=str(raw.get("name") or p.stem),
        terrain=str(raw.get("terrain", "flat_city")),
        extent=extent,
        start=(float(start[0]), float(start[1])),
        arena_center=(float(arena[0]), float(arena[1])),
        boss_preset=str(raw.get("boss_preset", "mahoraga")),
        atmosphere=atmosphere,
        props=list(raw.get("props", ())),
        crosswalks=list(raw.get("crosswalks", ())),
        source_dir=p.parent,
        floor_center_y=float(raw.get("floor_center_y", 0.0)),
        road_half_width=float(raw.get("road_half_width", 13.0)),
        playable_radius=positive_optional("playable_radius", extent),
        human_body_height=body_height,
        unit_system=unit_system,
    )


def discover_scenes(scenes_dir=DEFAULT_SCENES_DIR) -> dict[str, Path]:
    directory = Path(scenes_dir)
    if not directory.exists():
        return {}
    return {p.stem: p for p in sorted(directory.glob("*.json"))}


# ---------------------------------------------------------------------------
# Procedural Urban / Architectural Prefabs (Hollow Shells + Material Tags)
# ---------------------------------------------------------------------------

def _add_flat_city_ground(builder, extent: float, crosswalks: list[dict], y: float = 0.0,
                          *, road_half_width: float = 13.0):
    """Wet night asphalt + crisp white crosswalk stripes (100% crater/trench deformable!)."""
    step = 1.30
    n = int(extent / step)
    for ix in range(-n, n + 1):
        x = ix * step
        for iz in range(-n, n + 1):
            z = iz * step
            # Keep 0.95m ultra-dense asphalt in core battle district (<=48m), 2x stride in outer blocks
            if (abs(x) > 42.0 or abs(z) > 42.0) and ((ix % 3) != 0 or (iz % 3) != 0):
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
                builder.add((x, y + 0.02, z), (0.0, 1.0, 0.0), "#", "#e2e9f6", "road")
            else:
                # Subtle wet asphalt sheen variation
                on_road = abs(x) <= road_half_width or abs(z) <= road_half_width
                if on_road:
                    ch = "."
                    col = "#101520" if (ix * 7 + iz * 13) % 5 else "#141b29"
                    builder.add((x, y, z), (0.0, 1.0, 0.0), ch, col, "road")
                else:
                    col = "#2a3140" if (ix + iz) % 2 == 0 else "#232a38"
                    builder.add((x, y + 0.14, z), (0.0, 1.0, 0.0), ".", "#161c28", "path")


def _face_pt(cx: float, cz: float, hw: float, hd: float, face: str, t: float, y: float, pad: float = 0.55):
    if face == "+z": return (cx + t, y, cz + hd + pad), (0.0, 0.0, 1.0)
    if face == "-z": return (cx + t, y, cz - hd - pad), (0.0, 0.0, -1.0)
    if face == "+x": return (cx + hw + pad, y, cz + t), (1.0, 0.0, 0.0)
    return (cx - hw - pad, y, cz + t), (-1.0, 0.0, 0.0)


def _add_rooftop_crown(builder, cx: float, cz: float, hw: float, hd: float, h: float, seed: int, accent: str):
    kind = seed % 3
    if kind in (0, 2):
        pw, pd = min(hw * 0.45, 7.2), min(hd * 0.45, 7.2)
        for dy in (3.6, 7.2):
            for sx in (-pw, 0.0, pw):
                for sz in (-pd, 0.0, pd):
                    if dy > 7.0 or abs(sx) > 0.1 or abs(sz) > 0.1:
                        builder.add((cx + sx, h + dy, cz + sz), (0.0, 1.0, 0.0), "#", "#1b2438", "concrete-roof")
    if kind in (0, 1):
        top_i = int((14.0 + (seed % 4) * 3.6) // 3.6)
        for sy in range(1, top_i + 1):
            builder.add((cx, h + sy * 3.6, cz), (0.0, 0.0, 1.0), "@" if sy == top_i else "|",
                        "#ff3b5c" if sy == top_i else "#6d7d96", "neon-lamp-accent" if sy == top_i else "steel-pillar")
    if kind in (1, 2):
        span = min(hw * 0.72, 11.0)
        steps = max(3, int(span * 2 / 3.6))
        for i in range(steps + 1):
            tx = cx - span + i * (span * 2 / steps)
            for dy in (3.6, 7.2):
                builder.add((tx, h + dy, cz + hd * 0.7), (0.0, 0.0, 1.0), "=", accent, "neon-sign-wall")


def _add_cylinder_tower(builder, colliders, prop: dict, box_collider_cls, auto_lights: list, *, solid_roof=False):
    cx, cz = float(prop["x"]), float(prop["z"])
    r = min(max(20.0, min(42.0, float(prop.get("width", 28.0)))), max(20.0, min(42.0, float(prop.get("depth", 28.0))))) * 0.5
    h = max(48.0, min(160.0, float(prop.get("height", 96.0))))
    wall_col, glass_col = prop.get("wall_color", "#1d2740"), prop.get("glass_color", "#274c7a")
    lit_pal = prop.get("lit_colors", ["#ff5ca8", "#5ce8ff", "#ffd870", "#fff0b8"])
    accent = (prop.get("neon") or {}).get("color", "#ff4da6")
    seed = int(prop.get("seed", int(abs(cx * 31 + cz * 17))))
    ny, ring_n = max(12, int(round(h / 3.6))), max(14, int(round(math.tau * r / 3.6)))
    for iy in range(ny + 1):
        y = iy * (h / ny)
        for k in range(ring_n):
            ang = (k / ring_n) * math.tau
            nx_v, nz_v = math.cos(ang), math.sin(ang)
            pos, nrm = (cx + nx_v * r, y, cz + nz_v * r), (nx_v, 0.0, nz_v)
            if iy >= ny - 1:
                builder.add(pos, nrm, "=", accent if k % 2 == 0 else "#ffe49a", "neon-sign-wall")
            elif iy in (1, 2):
                builder.add(pos, nrm, "#", lit_pal[(seed + k + iy) % len(lit_pal)], "lit-window")
            elif iy in (3, ny // 2, ny - 2):
                builder.add(pos, nrm, "-", wall_col, "concrete-wall")
            elif k % 4 == 0:
                builder.add(pos, nrm, "|", "#131b2e", "steel-pillar")
            else:
                lit = ((seed * 41 + iy * 19 + k * 23) % 10) < 4
                builder.add(pos, nrm, "#" if lit else "+", lit_pal[(seed + iy + k) % len(lit_pal)] if lit else glass_col,
                            "lit-window" if lit else "glass-wall")
    if solid_roof:
        lim = int(r // 3.6)
        for gx in range(-lim, lim + 1):
            for gz in range(-lim, lim + 1):
                if math.hypot(gx * 3.6, gz * 3.6) <= r - 1.5:
                    builder.add((cx + gx * 3.6, h, cz + gz * 3.6), (0.0, 1.0, 0.0), "=", "#1b2436", "concrete-roof")
    _add_rooftop_crown(builder, cx, cz, r * 0.7, r * 0.7, h, seed, accent)
    auto_lights.append(chunk_culling.PointLight((cx, h * 0.35, cz), _rgb_tuple(accent, (255, 92, 168)), radius=32.0, intensity=0.85))
    colliders.append(box_collider_cls(cx, cz, r, r, "skyscraper", height=h))


def _add_macro_skyscraper(builder, colliders, prop: dict, box_collider_cls, auto_lights: list, *, solid_roof=False):
    style = str(prop.get("style", "tower")).lower()
    if style == "cylinder_109":
        return _add_cylinder_tower(builder, colliders, prop, box_collider_cls, auto_lights, solid_roof=solid_roof)
    cx, cz = float(prop["x"]), float(prop["z"])
    w = max(18.0, min(52.0, float(prop.get("width", 26.0))))
    d = max(16.0, min(46.0, float(prop.get("depth", 24.0))))
    h = max(48.0, min(168.0, float(prop.get("height", 88.0))))
    wall_col, glass_col = prop.get("wall_color", "#172034"), prop.get("glass_color", "#1f3250")
    lit_pal = prop.get("lit_colors", ["#ffd870", "#5ce8ff", "#ff6eb4", "#fff0b8"])
    pod_pal = prop.get("podium_colors", ["#ffe49a", "#5ce8ff", "#ff6eb4", "#7effc2"])
    seed = int(prop.get("seed", int(abs(cx * 31 + cz * 17))))
    hw, hd, ny = w * 0.5, d * 0.5, max(13, int(round(h / 3.6)))
    podium_rows = 4 if style == "stepped_tower" else 0
    screen_face = (prop.get("neon") or {}).get("face", "+z") if style == "qfront_screen" else ""

    def _emit(x, y, z, nrm, is_c, is_slab, row_i, col_i, ftag):
        if style == "qfront_screen" and ftag == screen_face and 4 <= row_i <= 11 and not is_c:
            builder.add((x, y, z), nrm, "=", pod_pal[(seed + row_i * 3 + col_i * 5) % len(pod_pal)], "neon-sign-wall")
        elif is_c:
            builder.add((x, y, z), nrm, "|", "#121a2c", "steel-pillar")
        elif row_i in (1, 2):
            shop = (seed + col_i) % 3 != 0
            builder.add((x, y, z), nrm, "#" if shop else "+", pod_pal[(seed + col_i + row_i) % len(pod_pal)] if shop else glass_col,
                        "lit-window" if shop else "glass-wall")
        elif is_slab:
            builder.add((x, y, z), nrm, "-", wall_col, "concrete-wall")
        else:
            lit = ((seed * 131 + row_i * 73 + col_i * 37) % 100) < 34 and row_i >= 3
            builder.add((x, y, z), nrm, "#" if lit else "+", lit_pal[(seed + row_i + col_i) % len(lit_pal)] if lit else glass_col,
                        "lit-window" if lit else "glass-wall")

    for iy in range(ny + 1):
        y = iy * (h / ny)
        shrink = 0.70 if (podium_rows and iy > podium_rows) else 1.0
        cw, cd = w * shrink, d * shrink
        chw, chd = cw * 0.5, cd * 0.5
        nx, nz = max(4, int(round(cw / 3.6))), max(4, int(round(cd / 3.6)))
        slab = iy in (0, ny, podium_rows) or iy % 3 == 0
        for ix in range(nx + 1):
            x = cx - chw + ix * (cw / nx)
            is_c = ix in (0, nx)
            _emit(x, y, cz + chd, (0.0, 0.0, 1.0), is_c, slab, iy, ix, "+z")
            _emit(x, y, cz - chd, (0.0, 0.0, -1.0), is_c, slab, iy, ix + 5, "-z")
        for iz in range(1, nz):
            z = cz - chd + iz * (cd / nz)
            _emit(cx + chw, y, z, (1.0, 0.0, 0.0), False, slab, iy, iz + 9, "+x")
            _emit(cx - chw, y, z, (-1.0, 0.0, 0.0), False, slab, iy, iz + 13, "-x")
        if podium_rows and iy == podium_rows:
            for ix in range(1, nx):
                x = cx - chw + ix * (cw / nx)
                for dz in (chd, -chd):
                    builder.add((x, y, cz + dz), (0.0, 1.0, 0.0), "=", pod_pal[seed % len(pod_pal)], "neon-sign-wall")

    top_s = 0.70 if podium_rows else 1.0
    tw, td = w * top_s, d * top_s
    thw, thd = tw * 0.5, td * 0.5
    tnx, tnz = max(4, int(round(tw / 3.6))), max(4, int(round(td / 3.6)))
    for ix in range(1, tnx):
        x = cx - thw + ix * (tw / tnx)
        for dz in (thd, -thd):
            builder.add((x, h, cz + dz), (0.0, 1.0, 0.0), "=", "#1b2436", "concrete-roof")

    neon = prop.get("neon")
    accent = "#5ce8ff"
    if isinstance(neon, dict):
        accent = neon.get("color", "#00f0ff")
        ny0, nw, face = float(neon.get("y", h * 0.42)), float(neon.get("width", tw * 0.75)), neon.get("face", "+z")
        fhw, fhd = (thw, thd) if (podium_rows and ny0 > podium_rows * 3.6) else (hw, hd)
        nx_s = max(4, int(nw / 2.8))
        for iy in range(2):
            for ix in range(nx_s):
                pos, nrm = _face_pt(cx, cz, fhw, fhd, face, -nw * 0.5 + ix * (nw / max(1, nx_s - 1)), ny0 + iy * 2.6)
                builder.add(pos, nrm, "=" if iy == 0 else "-", accent, "neon-sign-wall")
        auto_lights.append(chunk_culling.PointLight(
            (cx, ny0 + float(neon.get("height", 3.6)) * 0.5, cz + (fhd + 1.5 if face == "+z" else -fhd - 1.5)),
            _rgb_tuple(accent, (80, 230, 255)), radius=28.0, intensity=0.85,
        ))
        v_col = prop.get("vertical_neon_color", lit_pal[(seed + 2) % len(lit_pal)])
        v_t = (thw - 1.8) if face in ("+z", "+x") else (-thw + 1.8)
        for vy in range(4, int(min(h - 7.2, max(24.0, h * 0.58)) // 3.6) + 1):
            pos, nrm = _face_pt(cx, cz, thw, thd, face, v_t, vy * 3.6, pad=0.65)
            builder.add(pos, nrm, "|", v_col, "neon-sign-wall")

    if solid_roof:
        for ix in range(1, tnx):
            for iz in range(1, tnz):
                builder.add((cx - thw + ix * tw / tnx, h, cz - thd + iz * td / tnz), (0.0, 1.0, 0.0), "=", "#1b2436", "concrete-roof")
    _add_rooftop_crown(builder, cx, cz, thw, thd, h, seed, accent)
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




def _add_macro_midrise_block(builder, colliders, prop: dict, box_collider_cls, auto_lights: list, *, solid_roof=False):
    """Compact 12m-28m Shibuya commercial block with glowing storefront/neon accents & solid BoxCollider."""
    cx, cz = float(prop["x"]), float(prop["z"])
    w = max(12.0, min(42.0, float(prop.get("width", 20.0))))
    d = max(12.0, min(36.0, float(prop.get("depth", 18.0))))
    h = max(12.0, min(44.0, float(prop.get("height", 24.0))))
    wall_col = prop.get("wall_color", "#1d263b")
    win_col = prop.get("glass_color", "#2b4268")
    neon_col = prop.get("neon_color", "#ff5ca8")
    lit_palette = prop.get("lit_colors", ["#ffe49a", "#5ce8ff", "#ff6eb4", "#fff0b8"])
    seed = int(prop.get("seed", int(abs(cx * 19 + cz * 29))))
    hw, hd = w * 0.5, d * 0.5
    step_xy, step_y = 3.4, 3.4
    nx = max(4, int(round(w / step_xy)))
    nz = max(4, int(round(d / step_xy)))
    ny = max(4, int(round(h / step_y)))
    for iy in range(ny + 1):
        y = iy * (h / max(1, ny))
        is_slab = (iy == 0 or iy == ny or iy % 2 == 0)
        for ix in range(nx + 1):
            x = cx - hw + ix * (w / nx)
            is_neon = (iy in (2, ny - 1) and 1 <= ix <= nx - 1)
            is_shop = (iy == 1 and 1 <= ix <= nx - 1)
            if is_neon:
                col, ch, part = neon_col, "=", "neon-sign-wall"
            elif is_shop:
                col = lit_palette[(seed + ix) % len(lit_palette)]
                ch, part = "#", "lit-window"
            elif is_slab:
                col, ch, part = wall_col, "#", "concrete-wall"
            else:
                lit = ((seed + iy * 17 + ix * 31) % 10) < 4
                col = lit_palette[(seed + iy + ix) % len(lit_palette)] if lit else win_col
                ch, part = ("#", "lit-window") if lit else ("+", "glass-window")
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



def _add_skybridge(builder, colliders, prop: dict, box_collider_cls, auto_lights: list):
    cx, cz, y0 = float(prop["x"]), float(prop["z"]), float(prop.get("y", 12.0))
    length, width, axis = float(prop.get("length", 30.0)), float(prop.get("width", 5.2)), str(prop.get("axis", "x")).lower()
    neon_col, steps = prop.get("neon_color", "#5ce8ff"), max(5, int(round(length / 3.0)))
    for i in range(steps + 1):
        t = -length * 0.5 + i * (length / steps)
        for side in (-width * 0.5, 0.0, width * 0.5):
            px, pz = (cx + t, cz + side) if axis == "x" else (cx + side, cz + t)
            builder.add((px, y0, pz), (0.0, 1.0, 0.0), "=", "#3a4860", "steel-girder")
            builder.add((px, y0 + 3.4, pz), (0.0, 1.0, 0.0), "=", "#243048", "concrete-roof")
            if abs(side) > 0.1:
                nrm = (0.0, 0.0, 1.0 if side > 0 else -1.0) if axis == "x" else (1.0 if side > 0 else -1.0, 0.0, 0.0)
                builder.add((px, y0 + 1.7, pz), nrm, "+", "#70d6ff", "glass-window")
                if i % 2 == 0:
                    builder.add((px, y0 + 3.4, pz), nrm, "-", neon_col, "neon-sign-wall")
    auto_lights.append(chunk_culling.PointLight((cx, y0 + 1.5, cz), _rgb_tuple(neon_col, (92, 232, 255)), radius=22.0, intensity=0.55))


def _add_arcade_gate(builder, colliders, prop: dict, box_collider_cls, auto_lights: list):
    cx, cz = float(prop["x"]), float(prop["z"])
    span, h = float(prop.get("width", 16.0)), float(prop.get("height", 9.6))
    color, accent, hw = prop.get("color", "#ff4da6"), prop.get("accent_color", "#ffd870"), span * 0.5
    for sx in (-hw, hw):
        for iy in range(int(h // 1.6) + 1):
            builder.add((cx + sx, iy * 1.6, cz), (0.0, 0.0, 1.0), "|", "#2c364d", "steel-pillar")
    cols = max(6, int(round(span / 2.0)))
    for i in range(cols + 1):
        tx = cx - hw + i * (span / cols)
        c1, c2 = (color, accent) if i % 2 == 0 else (accent, color)
        builder.add((tx, h, cz), (0.0, 0.0, 1.0), "=", c1, "neon-sign-wall")
        builder.add((tx, h + 1.8, cz), (0.0, 0.0, 1.0), "#", c2, "neon-sign-wall")
    auto_lights.append(chunk_culling.PointLight((cx, h, cz), _rgb_tuple(color, (255, 77, 166)), radius=24.0, intensity=0.80))


def _add_subway_entrance(builder, colliders, prop: dict, box_collider_cls, auto_lights: list):
    cx, cz = float(prop["x"]), float(prop["z"])
    hw, hd, h = float(prop.get("width", 6.0)) * 0.5, float(prop.get("depth", 4.2)) * 0.5, float(prop.get("height", 3.4))
    sign_col = prop.get("color", "#4de2ff")
    for sx in (-hw, hw):
        for sz in (-hd, hd):
            for y in (0.6, 2.0, h):
                builder.add((cx + sx, y, cz + sz), (0.0, 0.0, 1.0), "|", "#5e6e88", "steel-pillar")
    for ix in (-1, 0, 1):
        for iz in (-1, 0, 1):
            builder.add((cx + ix * hw * 0.8, h + 0.3 + iz * 0.25, cz + iz * hd * 0.75), (0.0, 1.0, 0.0), "+", "#78c8e8", "glass-roof")
        builder.add((cx + ix * hw * 0.7, h + 0.9, cz + hd), (0.0, 0.0, 1.0), "=", sign_col, "neon-sign-wall")
    auto_lights.append(chunk_culling.PointLight((cx, h, cz), _rgb_tuple(sign_col, (77, 226, 255)), radius=14.0, intensity=0.55))
    colliders.append(box_collider_cls(cx, cz, hw, hd, "subway", height=h))


def _add_street_tree(builder, colliders, prop: dict, circle_collider_cls):
    cx, cz, h, leaf_col = float(prop["x"]), float(prop["z"]), float(prop.get("height", 7.2)), prop.get("color", "#2d6b4e")
    for iy in range(1, int(h * 0.55 // 1.1) + 1):
        builder.add((cx, iy * 1.1, cz), (0.0, 0.0, 1.0), "|", "#4e3b2e", "wood-trunk")
    for dx in (-1.6, 0.0, 1.6):
        for dy in (-1.0, 0.5, 1.8):
            for dz in (-1.6, 0.0, 1.6):
                if abs(dx) + abs(dy) + abs(dz) <= 3.6:
                    builder.add((cx + dx, h * 0.68 + dy, cz + dz), (0.0, 1.0, 0.0), "*", leaf_col, "wood-tree")
    colliders.append(circle_collider_cls(cx, cz, 0.65, "tree"))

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


# The 12-material prototype is a selectable scene, not a replacement for Shibuya.
def _add_tokyo_flat_city_ground(builder, extent: float, crosswalks: list[dict], y: float = 0.0,
                          *, road_half_width: float = 13.0):
    """Wet night asphalt + crisp white crosswalk stripes (100% crater/trench deformable!)."""
    step = 1.30
    n = int(extent / step)
    for ix in range(-n, n + 1):
        x = ix * step
        for iz in range(-n, n + 1):
            z = iz * step
            # Keep 0.95m ultra-dense asphalt in core battle district (<=48m), 2x stride in outer blocks
            if (abs(x) > 42.0 or abs(z) > 42.0) and ((ix % 3) != 0 or (iz % 3) != 0):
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
                builder.add((x, y + 0.02, z), (0.0, 1.0, 0.0), "#", "#e2e9f6", "road")
            else:
                # Subtle wet asphalt sheen variation
                on_road = abs(x) <= road_half_width or abs(z) <= road_half_width
                if on_road:
                    col = "#181c24" if (ix * 7 + iz * 13) % 5 else "#1e232d"
                    builder.add((x, y, z), (0.0, 1.0, 0.0), ".", col, "road")
                else:
                    is_curb = abs(abs(x) - road_half_width) <= 2.2 or abs(abs(z) - road_half_width) <= 2.2
                    col = "#646a76" if is_curb else ("#505560" if (ix + iz) % 2 == 0 else "#464b56")
                    builder.add((x, y + 0.18, z), (0.0, 1.0, 0.0), ".", col, "path")


def _add_tokyo_rooftop_crown(builder, cx: float, cz: float, hw: float, hd: float, h: float, seed: int, accent: str):
    pw, pd = min(hw * 0.42, 6.8), min(hd * 0.42, 6.8)
    for dy in (3.4, 6.6):
        for sx in (-pw, 0.0, pw):
            for sz in (-pd, 0.0, pd):
                if dy > 6.0 or abs(sx) > 0.1 or abs(sz) > 0.1:
                    builder.add((cx + sx, h + dy, cz + sz), (0.0, 1.0, 0.0), "#", "#474d58", "concrete-roof")
    # Galvanized steel HVAC chiller units
    for hx in (-pw * 0.7, pw * 0.7):
        builder.add((cx + hx, h + 2.4, cz - pd * 0.7), (0.0, 1.0, 0.0), "#", "#6e7785", "steel-hvac")
    if seed % 2 == 0:
        top_i = int((12.0 + (seed % 3) * 3.6) // 3.6)
        for sy in range(1, top_i + 1):
            is_top = sy == top_i
            builder.add((cx, h + sy * 3.6, cz), (0.0, 0.0, 1.0), "@" if is_top else "|",
                        "#ff3b4a" if is_top else "#727c8c", "neon-beacon" if is_top else "steel-pillar")


def _add_tokyo_cylinder_tower(builder, colliders, prop: dict, box_collider_cls, auto_lights: list, *, solid_roof=False):
    cx, cz = float(prop["x"]), float(prop["z"])
    r = min(max(20.0, min(42.0, float(prop.get("width", 28.0)))), max(20.0, min(42.0, float(prop.get("depth", 28.0))))) * 0.5
    h = max(48.0, min(160.0, float(prop.get("height", 96.0))))
    wall_col, glass_col = prop.get("wall_color", "#1d2740"), prop.get("glass_color", "#274c7a")
    lit_pal = prop.get("lit_colors", ["#e8c488", "#d9b070", "#f4e1be", "#c2d6e8"])
    accent = (prop.get("neon") or {}).get("color", "#ff4da6")
    seed = int(prop.get("seed", int(abs(cx * 31 + cz * 17))))
    ny, ring_n = max(12, int(round(h / 3.6))), max(14, int(round(math.tau * r / 3.6)))
    for iy in range(ny + 1):
        y = iy * (h / ny)
        for k in range(ring_n):
            ang = (k / ring_n) * math.tau
            nx_v, nz_v = math.cos(ang), math.sin(ang)
            pos, nrm = (cx + nx_v * r, y, cz + nz_v * r), (nx_v, 0.0, nz_v)
            if iy >= ny - 1:
                builder.add(pos, nrm, "=", accent if k % 2 == 0 else "#ffe49a", "neon-sign-wall")
            elif iy in (1, 2):
                builder.add(pos, nrm, "#", lit_pal[(seed + k + iy) % len(lit_pal)], "lit-window")
            elif iy in (3, ny // 2, ny - 2):
                builder.add(pos, nrm, "-", wall_col, "concrete-wall")
            elif k % 4 == 0:
                builder.add(pos, nrm, "|", "#131b2e", "steel-pillar")
            else:
                lit = ((seed * 41 + iy * 19 + k * 23) % 10) < 4
                builder.add(pos, nrm, "#" if lit else "+", lit_pal[(seed + iy + k) % len(lit_pal)] if lit else glass_col,
                            "lit-window" if lit else "glass-wall")
    if solid_roof:
        lim = int(r // 3.6)
        for gx in range(-lim, lim + 1):
            for gz in range(-lim, lim + 1):
                if math.hypot(gx * 3.6, gz * 3.6) <= r - 1.5:
                    builder.add((cx + gx * 3.6, h, cz + gz * 3.6), (0.0, 1.0, 0.0), "=", "#1b2436", "concrete-roof")
    _add_tokyo_rooftop_crown(builder, cx, cz, r * 0.7, r * 0.7, h, seed, accent)
    auto_lights.append(chunk_culling.PointLight((cx, h * 0.35, cz), _rgb_tuple(accent, (255, 92, 168)), radius=32.0, intensity=0.85))
    colliders.append(box_collider_cls(cx, cz, r, r, "skyscraper", height=h))


def _add_tokyo_skyscraper(builder, colliders, prop: dict, box_collider_cls, auto_lights: list, *, solid_roof=False):
    style = str(prop.get("style", "tower")).lower()
    if style == "cylinder_109":
        return _add_tokyo_cylinder_tower(builder, colliders, prop, box_collider_cls, auto_lights, solid_roof=solid_roof)
    cx, cz = float(prop["x"]), float(prop["z"])
    w = max(18.0, min(52.0, float(prop.get("width", 26.0))))
    d = max(16.0, min(46.0, float(prop.get("depth", 24.0))))
    h = max(48.0, min(168.0, float(prop.get("height", 88.0))))
    wall_col, glass_col = prop.get("wall_color", "#4c525e"), prop.get("glass_color", "#202e42")
    clad_part = "ceramic-tile" if style == "ceramic_tower" else ("brick-wall" if style == "brick_zakkyo" else "concrete-wall")
    lit_pal = prop.get("lit_colors", ["#e8c488", "#d9b070", "#f4e1be", "#c2d6e8"])
    pod_pal = prop.get("podium_colors", ["#ebb96e", "#f5d7a0", "#d89c56", "#e4cfa8"])
    seed = int(prop.get("seed", int(abs(cx * 31 + cz * 17))))
    hw, hd, ny = w * 0.5, d * 0.5, max(13, int(round(h / 3.6)))
    podium_rows = 4 if style == "stepped_tower" else 0
    screen_face = (prop.get("neon") or {}).get("face", "+z") if style == "qfront_screen" else ""

    def _emit(x, y, z, nrm, is_c, is_slab, row_i, col_i, ftag):
        if style == "qfront_screen" and ftag == screen_face and 4 <= row_i <= 11 and not is_c:
            builder.add((x, y, z), nrm, "=", ("#f05a4f", "#f2b857", "#e8eef5", "#48b8e0")[(seed + row_i * 3 + col_i * 5) % 4], "neon-sign-wall")
        elif is_c:
            builder.add((x, y, z), nrm, "|", "#3b4250", "steel-pillar")
        elif row_i in (1, 2):
            shop = (seed + col_i) % 3 != 0
            builder.add((x, y, z), nrm, "#" if shop else "+", pod_pal[(seed + col_i + row_i) % len(pod_pal)] if shop else glass_col,
                        "lit-window" if shop else "glass-wall")
        elif is_slab:
            builder.add((x, y, z), nrm, "-", wall_col, clad_part)
        else:
            lit = ((seed * 131 + row_i * 73 + col_i * 37) % 100) < 24 and row_i >= 3
            builder.add((x, y, z), nrm, "#" if lit else "+", lit_pal[(seed + row_i + col_i) % len(lit_pal)] if lit else glass_col,
                        "lit-window" if lit else "glass-wall")

    for iy in range(ny + 1):
        y = iy * (h / ny)
        shrink = 0.70 if (podium_rows and iy > podium_rows) else 1.0
        cw, cd = w * shrink, d * shrink
        chw, chd = cw * 0.5, cd * 0.5
        nx, nz = max(4, int(round(cw / 3.6))), max(4, int(round(cd / 3.6)))
        slab = iy in (0, ny, podium_rows) or iy % 3 == 0
        for ix in range(nx + 1):
            x = cx - chw + ix * (cw / nx)
            is_c = ix in (0, nx)
            _emit(x, y, cz + chd, (0.0, 0.0, 1.0), is_c, slab, iy, ix, "+z")
            _emit(x, y, cz - chd, (0.0, 0.0, -1.0), is_c, slab, iy, ix + 5, "-z")
        for iz in range(1, nz):
            z = cz - chd + iz * (cd / nz)
            _emit(cx + chw, y, z, (1.0, 0.0, 0.0), False, slab, iy, iz + 9, "+x")
            _emit(cx - chw, y, z, (-1.0, 0.0, 0.0), False, slab, iy, iz + 13, "-x")
        if podium_rows and iy == podium_rows:
            for ix in range(1, nx):
                x = cx - chw + ix * (cw / nx)
                for dz in (chd, -chd):
                    builder.add((x, y, cz + dz), (0.0, 1.0, 0.0), "=", "#667080", "steel-girder")

    top_s = 0.70 if podium_rows else 1.0
    tw, td = w * top_s, d * top_s
    thw, thd = tw * 0.5, td * 0.5
    tnx, tnz = max(4, int(round(tw / 3.6))), max(4, int(round(td / 3.6)))
    for ix in range(1, tnx):
        x = cx - thw + ix * (tw / tnx)
        for dz in (thd, -thd):
            builder.add((x, h, cz + dz), (0.0, 1.0, 0.0), "=", "#1b2436", "concrete-roof")

    neon = prop.get("neon")
    accent = "#5ce8ff"
    if isinstance(neon, dict):
        accent = neon.get("color", "#00f0ff")
        ny0, nw, face = float(neon.get("y", h * 0.42)), float(neon.get("width", tw * 0.75)), neon.get("face", "+z")
        fhw, fhd = (thw, thd) if (podium_rows and ny0 > podium_rows * 3.6) else (hw, hd)
        nx_s = max(4, int(nw / 2.8))
        for iy in range(2):
            for ix in range(nx_s):
                pos, nrm = _face_pt(cx, cz, fhw, fhd, face, -nw * 0.5 + ix * (nw / max(1, nx_s - 1)), ny0 + iy * 2.6)
                builder.add(pos, nrm, "=" if iy == 0 else "-", accent, "neon-sign-wall")
        auto_lights.append(chunk_culling.PointLight(
            (cx, ny0 + float(neon.get("height", 3.6)) * 0.5, cz + (fhd + 1.5 if face == "+z" else -fhd - 1.5)),
            _rgb_tuple(accent, (80, 230, 255)), radius=28.0, intensity=0.85,
        ))
        v_col = prop.get("vertical_neon_color", lit_pal[(seed + 2) % len(lit_pal)])
        v_t = (thw - 1.8) if face in ("+z", "+x") else (-thw + 1.8)
        for vy in range(4, int(min(h - 7.2, max(24.0, h * 0.58)) // 3.6) + 1):
            pos, nrm = _face_pt(cx, cz, thw, thd, face, v_t, vy * 3.6, pad=0.65)
            builder.add(pos, nrm, "|", v_col, "neon-sign-wall")

    if solid_roof:
        for ix in range(1, tnx):
            for iz in range(1, tnz):
                builder.add((cx - thw + ix * tw / tnx, h, cz - thd + iz * td / tnz), (0.0, 1.0, 0.0), "=", "#1b2436", "concrete-roof")
    _add_tokyo_rooftop_crown(builder, cx, cz, thw, thd, h, seed, accent)
    colliders.append(box_collider_cls(cx, cz, hw, hd, "skyscraper", height=h))


def _add_tokyo_midrise_block(builder, colliders, prop: dict, box_collider_cls, auto_lights: list, *, solid_roof=False):
    """Compact 12m-28m Shibuya commercial block with glowing storefront/neon accents & solid BoxCollider."""
    cx, cz = float(prop["x"]), float(prop["z"])
    w = max(12.0, min(42.0, float(prop.get("width", 20.0))))
    d = max(12.0, min(36.0, float(prop.get("depth", 18.0))))
    h = max(12.0, min(44.0, float(prop.get("height", 24.0))))
    style = str(prop.get("style", "ceramic")).lower()
    wall_col = prop.get("wall_color", "#6e6960" if style == "ceramic" else ("#604138" if style == "brick_zakkyo" else "#505662"))
    win_col = prop.get("glass_color", "#223044")
    neon_col = prop.get("neon_color", "#e89c4a")
    lit_palette = prop.get("lit_colors", ["#ebb96e", "#f5d7a0", "#d89c56", "#c2d6e8"])
    clad_part = "brick-wall" if style == "brick_zakkyo" else ("timber-louver" if style == "miyashita_park" else "ceramic-tile")
    seed = int(prop.get("seed", int(abs(cx * 19 + cz * 29))))
    hw, hd = w * 0.5, d * 0.5
    step_xy, step_y = 3.4, 3.4
    nx = max(4, int(round(w / step_xy)))
    nz = max(4, int(round(d / step_xy)))
    ny = max(4, int(round(h / step_y)))
    for iy in range(ny + 1):
        y = iy * (h / max(1, ny))
        is_slab = (iy == 0 or iy == ny or iy % 2 == 0)
        for ix in range(nx + 1):
            x = cx - hw + ix * (w / nx)
            is_neon = (iy == 2 and style != "miyashita_park" and 1 <= ix <= nx - 1 and (ix % 2 == 1))
            is_shop = (iy == 1 and 1 <= ix <= nx - 1)
            if is_neon:
                col, ch, part = neon_col, "=", "neon-sign-wall"
            elif is_shop:
                col = lit_palette[(seed + ix) % len(lit_palette)]
                ch, part = "#", "lit-window"
            elif is_slab:
                col, ch, part = wall_col, "#", clad_part
            else:
                lit = ((seed + iy * 17 + ix * 31) % 10) < 3
                col = lit_palette[(seed + iy + ix) % len(lit_palette)] if lit else win_col
                ch, part = ("#", "lit-window") if lit else ("+", "glass-window")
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
    if style == "miyashita_park":
        for gx in range(1, nx):
            for gz in range(1, nz):
                px, pz = cx - hw + gx * (w / nx), cz - hd + gz * (d / nz)
                builder.add((px, h + 0.4, pz), (0.0, 1.0, 0.0), "*", "#2c5a3e", "park-grass")
                if (gx + gz) % 3 == 0:
                    builder.add((px, h + 2.4, pz), (0.0, 1.0, 0.0), "*", "#255036", "wood-tree")
    colliders.append(box_collider_cls(cx, cz, hw, hd, "midrise", height=h))


def _add_tokyo_traffic_gantry(builder, colliders, prop: dict, circle_collider_cls, auto_lights: list):
    cx, cz, span = float(prop["x"]), float(prop["z"]), float(prop.get("span", 11.0))
    axis, h = str(prop.get("axis", "x")).lower(), float(prop.get("height", 6.2))
    for iy in range(int(h // 1.1) + 1):
        builder.add((cx, iy * 1.1, cz), (0.0, 0.0, 1.0), "|", "#606a78", "steel-gantry")
    step = 1.8 if span >= 0 else -1.8
    for i in range(1, max(2, int(abs(span) // 1.8)) + 1):
        px, pz = (cx + i * step, cz) if axis == "x" else (cx, cz + i * step)
        builder.add((px, h, pz), (0.0, 1.0, 0.0), "-", "#6c7686", "steel-gantry")
    sx, sz = (cx + span * 0.55, cz) if axis == "x" else (cx, cz + span * 0.55)
    for k, col in enumerate(("#ff3b4a", "#f5b841", "#35d67a")):
        dx, dz = (k * 0.7, 0.0) if axis == "x" else (0.0, k * 0.7)
        builder.add((sx + dx, h - 0.5, sz + dz), (0.0, 0.0, 1.0), "@", col, "neon-signal")
    colliders.append(circle_collider_cls(cx, cz, 0.45, "gantry"))


def _add_tokyo_street_kiosk(builder, colliders, prop: dict, box_collider_cls, auto_lights: list):
    cx, cz = float(prop["x"]), float(prop["z"])
    hw, hd, h = float(prop.get("width", 5.4)) * 0.5, float(prop.get("depth", 3.2)) * 0.5, float(prop.get("height", 3.2))
    sign_col = prop.get("color", "#f2c16b")
    for sx in (-hw, 0.0, hw):
        builder.add((cx + sx, 1.4, cz + hd), (0.0, 0.0, 1.0), "#", sign_col, "storefront-kiosk")
        builder.add((cx + sx, 1.4, cz - hd), (0.0, 0.0, -1.0), "#", "#6e5038", "timber-louver")
        builder.add((cx + sx, h, cz), (0.0, 1.0, 0.0), "=", "#586272", "steel-girder")
    auto_lights.append(chunk_culling.PointLight((cx, 2.2, cz + hd + 1.0), _rgb_tuple(sign_col, (242, 193, 107)), radius=12.0, intensity=0.55))
    colliders.append(box_collider_cls(cx, cz, hw, hd, "kiosk", height=h))


def build_scene_world(blueprint: SceneBlueprint, *, boss_preset: str | None = None, solid_roofs=False):
    """Compile a SceneBlueprint into a full WorldData + AtmosphereSettings + SpatialChunkIndex."""
    import world_game

    builder = world_game._GeometryBuilder()
    colliders = []
    prop_geometry = []
    auto_lights: list[chunk_culling.PointLight] = list(blueprint.atmosphere.point_lights)
    flat_ground = lambda _x, _z: 0.0

    # 1) Terrain
    tokyo = blueprint.scene_id == TOKYO_SCENE_ID
    ground_builder = _add_tokyo_flat_city_ground if tokyo else _add_flat_city_ground
    ground_builder(builder, blueprint.extent, blueprint.crosswalks, blueprint.floor_center_y,
                          road_half_width=blueprint.road_half_width)

    # Opt-in experimental skyline; legacy maps retain their authored builders.
    macro = blueprint.scene_id == "shibuya_metropolis"
    tower_builder = _add_tokyo_skyscraper if tokyo else (_add_macro_skyscraper if macro else _add_skyscraper)
    midrise_builder = _add_tokyo_midrise_block if tokyo else (_add_macro_midrise_block if macro else _add_midrise_block)

    # 2) Props (procedural + external .obj/.glb)
    for prop_index, prop in enumerate(blueprint.props):
        start, collider_start = len(builder.glyphs), len(colliders)
        kind = str(prop.get("kind", "skyscraper")).lower()
        if solid_roofs and prop.get("structure") == "bonded_shibuya_v1":
            import shibuya_bonded_buildings
            shibuya_bonded_buildings.add_building(builder, colliders, prop, world_game.BoxCollider)
        elif kind == "skyscraper":
            tower_builder(builder, colliders, prop, world_game.BoxCollider, auto_lights, solid_roof=solid_roofs)
        elif kind == "streetlamp":
            _add_streetlamp(builder, colliders, prop, world_game.CircleCollider, auto_lights)
        elif kind == "train_car":
            _add_train_car(builder, colliders, prop, world_game.BoxCollider)
        elif kind == "midrise" and solid_roofs and prop.get("structure") == "bonded_arcade_v1":
            import bonded_structure
            bonded_structure.add_arcade(builder, colliders, prop, world_game.BoxCollider)
        elif kind == "midrise":
            midrise_builder(builder, colliders, prop, world_game.BoxCollider, auto_lights, solid_roof=solid_roofs)
        elif kind == "pillar":
            _add_overpass_pillar(builder, colliders, prop, world_game.BoxCollider)
        elif kind == "viaduct" and solid_roofs:
            import vector_viaduct
            for marker, first, stop in vector_viaduct.add_viaduct(builder, colliders, prop, world_game.BoxCollider):
                prop_geometry.append(PropGeometry(prop_index, marker, first, stop))
            continue
        elif kind == "vehicle":
            _add_vehicle(builder, colliders, prop, world_game.BoxCollider)
        elif kind == "skybridge":
            _add_skybridge(builder, colliders, prop, world_game.BoxCollider, auto_lights)
        elif kind == "arcade_gate":
            _add_arcade_gate(builder, colliders, prop, world_game.BoxCollider, auto_lights)
        elif kind == "subway_entrance":
            _add_subway_entrance(builder, colliders, prop, world_game.BoxCollider, auto_lights)
        elif kind == "street_tree":
            _add_street_tree(builder, colliders, prop, world_game.CircleCollider)
        elif tokyo and kind == "traffic_gantry":
            _add_tokyo_traffic_gantry(builder, colliders, prop, world_game.CircleCollider, auto_lights)
        elif tokyo and kind == "street_kiosk":
            _add_tokyo_street_kiosk(builder, colliders, prop, world_game.BoxCollider, auto_lights)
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
