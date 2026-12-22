"""Universal data-driven 3D scene creation engine (SceneBlueprint -> WorldData).

Allows authoring completely new playable battlefields (e.g. Shibuya Crossing, Shinjuku,
ancient temples, or custom .obj/.glb arenas) purely in JSON under engine/data/scenes/,
with automatic BoxCollider generation, material durability tags (glass/wood/concrete/steel),
baked local point lights, depth fog, weather, and 32m spatial chunk frustum indexing.
"""

from __future__ import annotations

import json
import math
from collections import OrderedDict
from dataclasses import dataclass, field, replace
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
    procedural_city: dict = field(default_factory=dict)
    shrine_radius_metres: float | None = None
    survey_playable_bounds: tuple[float, float, float, float] | None = None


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

    shrine_radius_metres = positive_optional("shrine_radius_metres", extent)
    if shrine_radius_metres is not None and unit_system != "metre":
        raise ValueError("shrine_radius_metres requires a metric scene")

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
        procedural_city=dict(raw.get("procedural_city") or {}),
        shrine_radius_metres=shrine_radius_metres,
    )


def discover_scenes(scenes_dir=DEFAULT_SCENES_DIR) -> dict[str, Path]:
    directory = Path(scenes_dir)
    if not directory.exists():
        return {}
    return {p.stem: p for p in sorted(directory.glob("*.json"))}


# ---------------------------------------------------------------------------
# Procedural Urban / Architectural Prefabs (Hollow Shells + Material Tags)
# ---------------------------------------------------------------------------

def _hash2(ix: int, iz: int, seed: int) -> float:
    h = (ix * 374761393 + iz * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFFFF) / 16777216.0


def _vnoise2(x: float, z: float, seed: int) -> float:
    ix, iz = math.floor(x), math.floor(z)
    fx, fz = x - ix, z - iz
    ux, uz = fx * fx * (3.0 - 2.0 * fx), fz * fz * (3.0 - 2.0 * fz)
    a, b = _hash2(ix, iz, seed), _hash2(ix + 1, iz, seed)
    c, d = _hash2(ix, iz + 1, seed), _hash2(ix + 1, iz + 1, seed)
    return (a + (b - a) * ux) * (1.0 - uz) + (c + (d - c) * ux) * uz


def _fbm2(x: float, z: float, seed: int, octaves: int = 3) -> float:
    total, amp, freq, norm = 0.0, 0.55, 1.0, 0.0
    for o in range(octaves):
        total += amp * _vnoise2(x * freq, z * freq, seed + o * 97)
        norm += amp
        amp *= 0.5
        freq *= 2.03
    return total / max(1e-6, norm)


# Zone / facade families retain their established materials; only the visual
# colors vary. Neighboring parcels inherit more of the street than the site.
_DISTRICT_WALL_TONES = {
    "river_park": "#7a583c",
    "commercial_neon": "#525864",
    "office_ceramic": "#6b665d",
    "residential_brick": "#5f4138",
}
_RESIDENTIAL_CLADDING_TONES = {"ceramic": "#6e6960", "miyashita_park": "#7a583c"}


def _procedural_building_palette(prop, gx, gz, seed, *, anchor=None):
    x, z = prop["x"], prop["z"]
    district = _fbm2(x / 240, z / 240, seed + 1097, octaves=2)
    district = (district - .5) * 2
    parcel = 2 * _hash2(gx, gz, seed + 1171) - 1
    warm = 10 * district + 3 * parcel
    value = 9 * district + 8 * parcel
    if anchor is None:
        anchor = _DISTRICT_WALL_TONES[prop["zone"]]
        if prop["zone"] == "residential_brick":
            anchor = _RESIDENTIAL_CLADDING_TONES.get(prop["style"], anchor)
    r, g, b = _rgb_tuple(anchor)
    def tint(rgb):
        return _rgb_to_hex(tuple(round(c) for c in rgb))
    body = (r + value + warm, g + value, b + value - warm)
    return {
        "wall_color": tint(body),
        "glass_color": tint((32 + value * .35 + warm * .5,
                             48 + value * .5, 66 + value * .6 - warm * .6)),
        "plinth_color": tint((body[0] * .69 + 15, body[1] * .69 + 13, body[2] * .69 + 13)),
        "roof_color": tint((body[0] * .47 + 12, body[1] * .47 + 14, body[2] * .47 + 19)),
        "facade_accent": tint((body[0] * .66 + 92, body[1] * .66 + 79, body[2] * .66 + 63)),
        "facade_pattern": ("plain", "edge_bays", "belt")[int(_hash2(gx, gz, seed + 1237) * 3)],
    }


def _facade_cladding(prop, wall):
    """Map existing facade cells to one palette; callers still own their geometry."""
    plinth = prop.get("plinth_color", wall)
    accent = prop.get("facade_accent", wall)
    pattern = prop.get("facade_pattern")

    def color(base, edge, belt):
        if base:
            return plinth
        if (pattern == "edge_bays" and edge) or (pattern == "belt" and belt):
            return accent
        return wall
    return color


def _road_coords(extent: float, spacing: float) -> list[float]:
    if spacing <= 0.0:
        return [0.0]
    k_max = int((extent - 24.0) // spacing)
    return [float(k) * spacing for k in range(-k_max, k_max + 1)]


def _river_center_x(z: float, seed: int, river_cfg: dict | None) -> float | None:
    if not river_cfg:
        return None
    base_x = float(river_cfg.get("base_x", 265.0))
    amp = float(river_cfg.get("meander_amp", 46.0))
    wobble = (_vnoise2(z * 0.0045, 3.7, seed + 701) - 0.5) * (amp * 0.65)
    return base_x + math.sin(z * 0.0075) * amp + wobble


def _sample_urban_zone(x: float, z: float, seed: int, cfg: dict) -> str:
    """Partition 1km city into 4 organic noise districts: river_park, commercial_neon, office_ceramic, residential_brick."""
    river_cfg = cfg.get("river")
    rx = _river_center_x(z, seed, river_cfg)
    if rx is not None:
        r_hw = float(river_cfg.get("half_width", 16.0))
        p_band = float(river_cfg.get("park_band", 38.0))
        d_riv = abs(x - rx)
        if d_riv <= r_hw:
            return "river_channel"
        if d_riv <= r_hw + p_band:
            return "river_park"
    # Macro 2D fBm zoning field + realistic Tokyo directional urban gradients
    z_comm = _fbm2(x * 0.0028 + 11.4, z * 0.0028 - 6.2, seed + 809) + (-0.16 if x > 80.0 else 0.14) + (0.08 if z < 40.0 else -0.06)
    z_res = _fbm2(x * 0.0030 - 8.7, z * 0.0030 + 14.1, seed + 911) + (0.18 if z > 70.0 else -0.08)
    if z_res > 0.56 and z_res >= z_comm:
        return "residential_brick"
    if z_comm >= 0.50:
        return "commercial_neon"
    return "office_ceramic"


def _add_flat_city_ground(builder, extent: float, crosswalks: list[dict], y: float = 0.0,
                          *, road_half_width: float = 13.0, road_spacing: float = 0.0,
                          avenue_half_width: float = 9.5, river_cfg: dict | None = None,
                          seed: int = 2026):
    """Multi-tier LOD wet asphalt + procedural arterial road grid + granite sidewalks."""
    step = 1.30
    n = int(extent / step)
    roads = _road_coords(extent, road_spacing)
    outer_roads = [r for r in roads if abs(r) > 1.0]
    for ix in range(-n, n + 1):
        x = ix * step
        ax = abs(x)
        if ax > 160.0 and (ix % 9) != 0:
            continue
        if ax > 42.0 and ax <= 160.0 and (ix % 3) != 0:
            continue
        dx_main = ax
        dx_ave = min((abs(x - r) for r in outer_roads), default=1e9)
        on_x_main = dx_main <= road_half_width
        on_x_ave = dx_ave <= avenue_half_width
        curb_x = (abs(dx_main - road_half_width) <= 2.2) or (abs(dx_ave - avenue_half_width) <= 2.4)
        for iz in range(-n, n + 1):
            z = iz * step
            az = abs(z)
            if (ax > 160.0 or az > 160.0) and ((ix % 9) != 0 or (iz % 9) != 0):
                continue
            if (ax > 42.0 or az > 42.0) and ((ix % 3) != 0 or (iz % 3) != 0):
                continue
            in_stripe = False
            if ax <= 90.0 and az <= 90.0:
                for cw in crosswalks:
                    cx, cz = float(cw["x"]), float(cw["z"])
                    w, d = float(cw.get("width", 14.0)), float(cw.get("depth", 5.0))
                    if abs(x - cx) <= w * 0.5 and abs(z - cz) <= d * 0.5:
                        stripe_coord = (x - cx) if cw.get("axis", "x") == "x" else (z - cz)
                        if int(math.floor(stripe_coord / 1.4)) % 2 == 0:
                            in_stripe = True
                            break
            if in_stripe:
                builder.add((x, y + 0.02, z), (0.0, 1.0, 0.0), "#", "#e2e9f6", "road")
                continue
            dz_main = az
            dz_ave = min((abs(z - r) for r in outer_roads), default=1e9)
            on_z_road = (dz_main <= road_half_width) or (dz_ave <= avenue_half_width)
            on_road = on_x_main or on_z_road or on_x_ave
            rx = _river_center_x(z, seed, river_cfg) if river_cfg else None
            d_riv = abs(x - rx) if rx is not None else 1e9
            r_hw = float(river_cfg.get("half_width", 16.0)) if river_cfg else 0.0
            p_band = float(river_cfg.get("park_band", 38.0)) if river_cfg else 0.0

            if rx is not None and d_riv <= r_hw and not on_z_road:
                # Reflective midnight canal / river channel
                col = "#112840" if (ix + iz) % 2 == 0 else "#16324e"
                builder.add((x, y - 0.32, z), (0.0, 1.0, 0.0), "~", col, "river-water")
            elif on_road:
                is_lane = (
                    (dx_ave <= 1.2 and (iz // 2) % 2 == 0 and dz_ave > avenue_half_width and dz_main > road_half_width)
                    or (dz_ave <= 1.2 and (ix // 2) % 2 == 0 and dx_ave > avenue_half_width and dx_main > road_half_width)
                )
                col = "#cfd6e2" if is_lane else ("#181c24" if (ix * 7 + iz * 13) % 5 else "#1e232d")
                builder.add((x, y, z), (0.0, 1.0, 0.0), "." if not is_lane else "-", col, "road")
                # Steel bridge parapet rails where east-west avenues cross the river
                if rx is not None and d_riv <= r_hw + 4.0 and on_z_road and (
                    abs(dz_main - road_half_width) <= 2.4 or abs(dz_ave - avenue_half_width) <= 2.4
                ):
                    builder.add((x, y + 1.35, z), (0.0, 1.0, 0.0), "-", "#707a8a", "steel-viaduct-rail")
            elif rx is not None and r_hw + 3.5 < d_riv <= r_hw + p_band:
                # Lush riverfront park belt lawn
                col = "#244c36" if (ix * 3 + iz * 5) % 3 else "#2c5a40"
                builder.add((x, y + 0.14, z), (0.0, 1.0, 0.0), "*", col, "park-ground")
            elif rx is not None and abs(d_riv - r_hw) <= 3.8:
                builder.add((x, y + 0.24, z), (0.0, 1.0, 0.0), "#", "#70757f", "stone-embankment")
            else:
                is_curb = curb_x or (abs(dz_main - road_half_width) <= 2.2) or (abs(dz_ave - avenue_half_width) <= 2.4)
                col = "#646a76" if is_curb else ("#505560" if (ix + iz) % 2 == 0 else "#464b56")
                builder.add((x, y + 0.18, z), (0.0, 1.0, 0.0), ".", col, "path")


def _face_pt(cx: float, cz: float, hw: float, hd: float, face: str, t: float, y: float, pad: float = 0.55):
    if face == "+z": return (cx + t, y, cz + hd + pad), (0.0, 0.0, 1.0)
    if face == "-z": return (cx + t, y, cz - hd - pad), (0.0, 0.0, -1.0)
    if face == "+x": return (cx + hw + pad, y, cz + t), (1.0, 0.0, 0.0)
    return (cx - hw - pad, y, cz + t), (-1.0, 0.0, 0.0)


def _add_rooftop_crown(builder, cx: float, cz: float, hw: float, hd: float, h: float, seed: int, accent: str):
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



def _add_cylinder_tower(builder, colliders, prop: dict, box_collider_cls, auto_lights: list, *, solid_roof=False, stride: float = 3.6, add_light: bool = True):
    cx, cz = float(prop["x"]), float(prop["z"])
    r = min(max(20.0, min(42.0, float(prop.get("width", 28.0)))), max(20.0, min(42.0, float(prop.get("depth", 28.0))))) * 0.5
    h = max(48.0, min(160.0, float(prop.get("height", 96.0))))
    wall_col, glass_col = prop.get("wall_color", "#1d2740"), prop.get("glass_color", "#274c7a")
    clad_color = _facade_cladding(prop, wall_col)
    roof_col = prop.get("roof_color", "#1b2436")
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
                # On cylindrical bands, repeat edge bays at four compass breaks.
                edge = k in (0, ring_n // 4, ring_n // 2, 3 * ring_n // 4)
                col = clad_color(iy == 3, edge, iy == ny // 2)
                builder.add(pos, nrm, "-", col, "concrete-wall")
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
                    builder.add((cx + gx * 3.6, h, cz + gz * 3.6), (0.0, 1.0, 0.0), "=", roof_col, "concrete-roof")
    _add_rooftop_crown(builder, cx, cz, r * 0.7, r * 0.7, h, seed, accent)
    if add_light:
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


def _add_legacy_skyscraper(builder, colliders, prop: dict, box_collider_cls, auto_lights: list, *, solid_roof=False):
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



def _add_skyscraper(builder, colliders, prop: dict, box_collider_cls, auto_lights: list, *, solid_roof=False, stride: float = 3.6, add_light: bool = True):
    style = str(prop.get("style", "tower")).lower()
    if style == "cylinder_109":
        return _add_cylinder_tower(builder, colliders, prop, box_collider_cls, auto_lights, solid_roof=solid_roof, stride=stride, add_light=add_light)
    cx, cz = float(prop["x"]), float(prop["z"])
    w = max(18.0, min(52.0, float(prop.get("width", 26.0))))
    d = max(16.0, min(46.0, float(prop.get("depth", 24.0))))
    h = max(48.0, min(168.0, float(prop.get("height", 88.0))))
    wall_col, glass_col = prop.get("wall_color", "#4c525e"), prop.get("glass_color", "#202e42")
    clad_color = _facade_cladding(prop, wall_col)
    roof_col = prop.get("roof_color", "#1b2436")
    clad_part = "ceramic-tile" if style == "ceramic_tower" else ("brick-wall" if style == "brick_zakkyo" else ("aluminum-clad" if style == "stepped_tower" else "concrete-wall"))
    lit_pal = prop.get("lit_colors", ["#e8c488", "#d9b070", "#f4e1be", "#c2d6e8"])
    pod_pal = prop.get("podium_colors", ["#ebb96e", "#f5d7a0", "#d89c56", "#e4cfa8"])
    seed = int(prop.get("seed", int(abs(cx * 31 + cz * 17))))
    hw, hd, ny = w * 0.5, d * 0.5, max(8, int(round(h / stride)))
    podium_rows = 4 if style == "stepped_tower" else 0
    screen_face = (prop.get("neon") or {}).get("face", "+z") if style == "qfront_screen" else ""

    belt = 3 * max(1, round(ny / 6))

    def _emit(x, y, z, nrm, is_c, is_slab, row_i, col_i, ftag, edge):
        if style == "qfront_screen" and ftag == screen_face and 4 <= row_i <= 11 and not is_c:
            builder.add((x, y, z), nrm, "=", ("#f05a4f", "#f2b857", "#e8eef5", "#48b8e0")[(seed + row_i * 3 + col_i * 5) % 4], "neon-sign-wall")
        elif is_c:
            builder.add((x, y, z), nrm, "|", "#3b4250", "steel-pillar")
        elif row_i in (1, 2):
            shop = (seed + col_i) % 3 != 0
            builder.add((x, y, z), nrm, "#" if shop else "+", pod_pal[(seed + col_i + row_i) % len(pod_pal)] if shop else glass_col,
                        "lit-window" if shop else "glass-wall")
        elif is_slab:
            p_tag = "stone-masonry" if (style == "ceramic_tower" and row_i in (0, 3)) else clad_part
            col = clad_color(row_i == 0, edge, row_i == belt)
            builder.add((x, y, z), nrm, "-", col, p_tag)
        else:
            lit = ((seed * 131 + row_i * 73 + col_i * 37) % 100) < 24 and row_i >= 3
            builder.add((x, y, z), nrm, "#" if lit else "+", lit_pal[(seed + row_i + col_i) % len(lit_pal)] if lit else glass_col,
                        "lit-window" if lit else "glass-wall")

    for iy in range(ny + 1):
        y = iy * (h / ny)
        shrink = 0.70 if (podium_rows and iy > podium_rows) else 1.0
        cw, cd = w * shrink, d * shrink
        chw, chd = cw * 0.5, cd * 0.5
        nx, nz = max(3, int(round(cw / stride))), max(3, int(round(cd / stride)))
        slab = iy in (0, ny, podium_rows) or iy % 3 == 0
        for ix in range(nx + 1):
            x = cx - chw + ix * (cw / nx)
            is_c = ix in (0, nx)
            _emit(x, y, cz + chd, (0.0, 0.0, 1.0), is_c, slab, iy, ix, "+z", ix in (1, nx - 1))
            _emit(x, y, cz - chd, (0.0, 0.0, -1.0), is_c, slab, iy, ix + 5, "-z", ix in (1, nx - 1))
        for iz in range(1, nz):
            z = cz - chd + iz * (cd / nz)
            _emit(cx + chw, y, z, (1.0, 0.0, 0.0), False, slab, iy, iz + 9, "+x", iz in (1, nz - 1))
            _emit(cx - chw, y, z, (-1.0, 0.0, 0.0), False, slab, iy, iz + 13, "-x", iz in (1, nz - 1))
        if podium_rows and iy == podium_rows:
            for ix in range(1, nx):
                x = cx - chw + ix * (cw / nx)
                for dz in (chd, -chd):
                    builder.add((x, y, cz + dz), (0.0, 1.0, 0.0), "=", "#667080", "steel-girder")

    top_s = 0.70 if podium_rows else 1.0
    tw, td = w * top_s, d * top_s
    thw, thd = tw * 0.5, td * 0.5
    tnx, tnz = max(3, int(round(tw / stride))), max(3, int(round(td / stride)))
    for ix in range(1, tnx):
        x = cx - thw + ix * (tw / tnx)
        for dz in (thd, -thd):
            builder.add((x, h, cz + dz), (0.0, 1.0, 0.0), "=", roof_col, "concrete-roof")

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
        if add_light:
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
                builder.add((cx - thw + ix * tw / tnx, h, cz - thd + iz * td / tnz), (0.0, 1.0, 0.0), "=", roof_col, "concrete-roof")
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




def _add_midrise_block(builder, colliders, prop: dict, box_collider_cls, auto_lights: list, *, solid_roof=False, stride: float = 3.4):
    """Compact 12m-28m Shibuya commercial block with glowing storefront/neon accents & solid BoxCollider."""
    cx, cz = float(prop["x"]), float(prop["z"])
    w = max(12.0, min(42.0, float(prop.get("width", 20.0))))
    d = max(12.0, min(36.0, float(prop.get("depth", 18.0))))
    h = max(12.0, min(44.0, float(prop.get("height", 24.0))))
    style = str(prop.get("style", "ceramic")).lower()
    wall_col = prop.get("wall_color", "#6e6960" if style == "ceramic" else ("#604138" if style == "brick_zakkyo" else "#505662"))
    clad_color = _facade_cladding(prop, wall_col)
    roof_col = prop.get("roof_color", "#1b2436")
    win_col = prop.get("glass_color", "#223044")
    neon_col = prop.get("neon_color", "#e89c4a")
    lit_palette = prop.get("lit_colors", ["#ebb96e", "#f5d7a0", "#d89c56", "#c2d6e8"])
    clad_part = "brick-wall" if style == "brick_zakkyo" else ("timber-louver" if style == "miyashita_park" else "ceramic-tile")
    seed = int(prop.get("seed", int(abs(cx * 19 + cz * 29))))
    hw, hd = w * 0.5, d * 0.5
    nx = max(3, int(round(w / stride)))
    nz = max(3, int(round(d / stride)))
    ny = max(3, int(round(h / stride)))
    belt = 2 * max(1, round(ny / 4))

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
                col, ch, part = clad_color(iy == 0, ix in (0, nx), iy == belt), "#", clad_part
            else:
                lit = ((seed + iy * 17 + ix * 31) % 10) < 3
                col = lit_palette[(seed + iy + ix) % len(lit_palette)] if lit else win_col
                ch, part = ("#", "lit-window") if lit else ("+", "glass-window")
            builder.add((x, y, cz + hd), (0.0, 0.0, 1.0), ch, col, part)
            builder.add((x, y, cz - hd), (0.0, 0.0, -1.0), ch, col, part)
        for iz in range(1, nz):
            z = cz - hd + iz * (d / nz)
            col = clad_color(iy == 0, iz in (1, nz - 1), iy == belt) if is_slab else win_col
            ch = "#" if is_slab else "+"
            part = "concrete-wall" if is_slab else "glass-window"
            builder.add((cx + hw, y, z), (1.0, 0.0, 0.0), ch, col, part)
            builder.add((cx - hw, y, z), (-1.0, 0.0, 0.0), ch, col, part)
    if solid_roof:
        for ix in range(1, nx):
            for iz in range(1, nz):
                builder.add((cx - hw + ix * w / nx, h, cz - hd + iz * d / nz),
                            (0.0, 1.0, 0.0), "=", roof_col, "concrete-roof")
    if style == "miyashita_park":
        for gx in range(1, nx):
            for gz in range(1, nz):
                px, pz = cx - hw + gx * (w / nx), cz - hd + gz * (d / nz)
                builder.add((px, h + 0.4, pz), (0.0, 1.0, 0.0), "*", "#2c5a3e", "park-grass")
                if (gx + gz) % 3 == 0:
                    builder.add((px, h + 2.4, pz), (0.0, 1.0, 0.0), "*", "#255036", "wood-tree")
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

# The 10 km map uses metre-scale street props, not 3.68 m facade cells.
# Both pitches survive VEC1's 6/255 m quantization exactly (codes 34 and 17).
TRAIN_PITCH = 0.8
GANTRY_PITCH = 0.4
SIGNAL_WIDTH = 0.6
GATE_PANEL_PITCH = 2.0  # VEC1 code 85
GATE_POST_PITCH = 54 * 6.0 / 255  # 7 rows reach the lintel on the 9.8 m Tokyo gates


def _train_axis(origin, span, legacy_step, metric):
    if metric:
        count = max(2, round(span / TRAIN_PITCH))
        return [origin + (i - (count - 1) * .5) * TRAIN_PITCH for i in range(count)]
    steps = int(span / legacy_step)
    return [origin - span * .5 + i * (span / max(1, steps)) for i in range(steps + 1)]


def _add_train_car(builder, colliders, prop: dict, box_collider_cls, *, metric=False):
    cx, cz = float(prop["x"]), float(prop["z"])
    y0 = float(prop.get("y", 0.4))
    length = float(prop.get("length", 14.0))
    width = float(prop.get("width", 3.4))
    height = float(prop.get("height", 3.6))
    body_col = prop.get("color", "#b8c8d8")
    stripe_col = prop.get("stripe_color", "#70e040")  # Yamanote line green!
    hl, hw = length * 0.5, width * 0.5
    xs = _train_axis(cx, length, .9, metric)
    ys = _train_axis(y0 + height * .5, height, .85, metric)
    zs = _train_axis(cz, width, .9, metric)
    for ix, x in enumerate(xs):
        for iy, y in enumerate(ys):
            is_win = (1 <= iy <= 2) and (ix % 3 != 0)
            is_stripe = (iy == 1) and (ix % 3 == 0)
            part = "glass-window-accent" if is_win else "steel-train"
            col = "#ffe6a0" if is_win else (stripe_col if is_stripe else body_col)
            ch = "#" if is_win else ("=" if is_stripe else "@")
            builder.add((x, y, zs[-1]), (0.0, 0.0, 1.0), ch, col, part)
            builder.add((x, y, zs[0]), (0.0, 0.0, -1.0), ch, col, part)
        # The side columns already own both roof edges. Never stamp another
        # coplanar, differently coloured roof sample on top of those cells.
        for z in (zs[1:-1] if metric else zs):
            builder.add((x, ys[-1], z), (0.0, 1.0, 0.0), "=", "#7e8a9c", "steel-train")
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


def _add_arcade_gate(builder, colliders, prop: dict, box_collider_cls, auto_lights: list, *, metric=False):
    cx, cz = float(prop["x"]), float(prop["z"])
    span, h = float(prop.get("width", 16.0)), float(prop.get("height", 9.6))
    color, accent, hw = prop.get("color", "#ff4da6"), prop.get("accent_color", "#ffd870"), span * 0.5
    first = len(builder.glyphs)
    if metric:
        # Flush against the underside of the lower panel, never inside it.
        underside = h - GATE_PANEL_PITCH * .5
        rows = math.ceil(underside / GATE_POST_PITCH)
        post_y = [underside - (rows - i - .5) * GATE_POST_PITCH for i in range(rows)]
        cols = max(1, round(span / GATE_PANEL_PITCH))
        dx = dy = GATE_PANEL_PITCH
    else:
        post_y = [iy * 1.6 for iy in range(int(h // 1.6) + 1)]
        cols = max(6, int(round(span / 2.0)))
        dx, dy = span / cols, 1.8
    for sx in (-hw, hw):
        for y in post_y:
            builder.add((cx + sx, y, cz), (0.0, 0.0, 1.0), "|", "#2c364d", "steel-pillar")
    panels = len(builder.glyphs)
    for i in range(cols + 1):
        tx = cx + (i - cols * .5) * dx if metric else cx - hw + i * dx
        c1, c2 = (color, accent) if i % 2 == 0 else (accent, color)
        builder.add((tx, h, cz), (0.0, 0.0, 1.0), "=", c1, "neon-sign-wall")
        builder.add((tx, h + dy, cz), (0.0, 0.0, 1.0), "#", c2, "neon-sign-wall")
    auto_lights.append(chunk_culling.PointLight((cx, h, cz), _rgb_tuple(color, (255, 77, 166)), radius=24.0, intensity=0.80))
    if metric:
        return ((first, panels, GATE_POST_PITCH), (panels, len(builder.glyphs), GATE_PANEL_PITCH))
    return ()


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


def _add_traffic_gantry(builder, colliders, prop: dict, circle_collider_cls, auto_lights: list, *, metric=False):
    cx, cz, span = float(prop["x"]), float(prop["z"]), float(prop.get("span", 11.0))
    axis, h = str(prop.get("axis", "x")).lower(), float(prop.get("height", 6.2))
    if metric:
        # Start at the elbow so the pole and horizontal arm meet exactly.
        pole = (h - i * GANTRY_PITCH for i in range(round(h / GANTRY_PITCH)))
        step = math.copysign(GANTRY_PITCH, span)
        count = max(1, round(abs(span) / GANTRY_PITCH))
    else:
        pole = (iy * 1.1 for iy in range(int(h // 1.1) + 1))
        step = 1.8 if span >= 0 else -1.8
        count = max(2, int(abs(span) // 1.8))
    for y in pole:
        builder.add((cx, y, cz), (0.0, 0.0, 1.0), "|", "#606a78", "steel-gantry")
    for i in range(1, count + 1):
        px, pz = (cx + i * step, cz) if axis == "x" else (cx, cz + i * step)
        builder.add((px, h, pz), (0.0, 1.0, 0.0), "-", "#6c7686", "steel-gantry")
    sx, sz = (cx + span * 0.55, cz) if axis == "x" else (cx, cz + span * 0.55)
    for k, col in enumerate(("#ff3b4a", "#f5b841", "#35d67a")):
        dx, dz = (k * 0.7, 0.0) if axis == "x" else (0.0, k * 0.7)
        builder.add((sx + dx, h - 0.5, sz + dz), (0.0, 0.0, 1.0), "@", col, "neon-signal")
    colliders.append(circle_collider_cls(cx, cz, 0.45, "gantry"))


def _add_street_kiosk(builder, colliders, prop: dict, box_collider_cls, auto_lights: list):
    cx, cz = float(prop["x"]), float(prop["z"])
    hw, hd, h = float(prop.get("width", 5.4)) * 0.5, float(prop.get("depth", 3.2)) * 0.5, float(prop.get("height", 3.2))
    sign_col = prop.get("color", "#f2c16b")
    for sx in (-hw, 0.0, hw):
        builder.add((cx + sx, 1.4, cz + hd), (0.0, 0.0, 1.0), "#", sign_col, "storefront-kiosk")
        builder.add((cx + sx, 1.4, cz - hd), (0.0, 0.0, -1.0), "#", "#6e5038", "timber-louver")
        builder.add((cx + sx, h, cz), (0.0, 1.0, 0.0), "=", "#586272", "steel-girder")
    auto_lights.append(chunk_culling.PointLight((cx, 2.2, cz + hd + 1.0), _rgb_tuple(sign_col, (242, 193, 107)), radius=12.0, intensity=0.55))
    colliders.append(box_collider_cls(cx, cz, hw, hd, "kiosk", height=h))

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

def _add_procedural_expressway(builder, colliders, prop_geometry, props_out: list[dict],
                               cfg: dict, box_collider_cls, *, road_coords: list[float]):
    """Shuto Expressway elevated concrete viaduct: asphalt deck, T-piers, steel rails & lamps."""
    axis = str(cfg.get("axis", "x")).lower()
    coord = float(cfg.get("coord", -140.0))
    t0, t1 = float(cfg.get("start", -460.0)), float(cfg.get("end", 460.0))
    base_h = float(cfg.get("height", 15.5))
    width = float(cfg.get("width", 14.0))
    hw = width * 0.5
    pier_spacing = float(cfg.get("pier_spacing", 36.0))
    arch_amp = float(cfg.get("arch_amp", 1.8))
    ramp_len = float(cfg.get("ramp_len", 52.0))
    step = float(cfg.get("deck_step", 5.2))
    n_steps = max(2, int(round((t1 - t0) / step)))

    def _deck_y(t: float) -> float:
        d_edge = min(t - t0, t1 - t)
        if ramp_len > 1.0 and d_edge < ramp_len:
            u = max(0.0, d_edge / ramp_len)
            return 0.6 + (base_h - 0.6) * (u * u * (3.0 - 2.0 * u))
        return base_h + arch_amp * math.sin(t * 0.015)

    for i in range(n_steps + 1):
        t = t0 + i * ((t1 - t0) / n_steps)
        yd = _deck_y(t)
        for s_idx, side in enumerate((-hw, -hw * 0.48, 0.0, hw * 0.48, hw)):
            px, pz = (t, coord + side) if axis == "x" else (coord + side, t)
            if s_idx in (0, 4):
                builder.add((px, yd, pz), (0.0, 1.0, 0.0), "=", "#525a68", "concrete-viaduct-deck")
                builder.add((px, yd + 1.5, pz), (0.0, 1.0, 0.0), "-", "#6c7686", "steel-viaduct-rail")
                if i % 6 == 0 and yd > 6.0:
                    builder.add((px, yd + 4.4, pz), (0.0, -1.0, 0.0), "@", "#ffe09a", "neon-lamp-accent")
            else:
                col = "#cfd6e2" if (s_idx == 2 and i % 2 == 0) else "#1b2029"
                builder.add((px, yd + 0.12, pz), (0.0, 1.0, 0.0), "." if s_idx != 2 else "-", col, "road-viaduct")

    # Reinforced concrete T-piers along corridor (skipping arterial intersections & low ramps)
    pier_t = t0 + ramp_len + 12.0
    while pier_t <= t1 - ramp_len - 12.0:
        if all(abs(pier_t - rc) > 16.0 for rc in road_coords):
            yd = _deck_y(pier_t)
            px, pz = (pier_t, coord) if axis == "x" else (coord, pier_t)
            start_g = len(builder.glyphs)
            ny = max(3, int(round((yd - 1.0) / 3.4)))
            for iy in range(ny + 1):
                py = iy * ((yd - 0.8) / ny)
                for off in (-1.6, 1.6):
                    bx, bz = (px, pz + off) if axis == "x" else (px + off, pz)
                    builder.add((bx, py, bz), (0.0, 0.0, 1.0), "#", "#4d5564", "concrete-viaduct-pier")
            # Crosshead beam supporting the elevated deck
            for off in (-hw * 0.65, 0.0, hw * 0.65):
                bx, bz = (px, pz + off) if axis == "x" else (px + off, pz)
                builder.add((bx, yd - 1.2, bz), (0.0, 1.0, 0.0), "=", "#586070", "concrete-viaduct-pier")
            col_w, col_d = (2.6, 3.6) if axis == "x" else (3.6, 2.6)
            box = box_collider_cls(px, pz, col_w, col_d, "viaduct-pier", height=yd)
            colliders.append(box)
            p_idx = len(props_out)
            props_out.append({"kind": "pillar", "x": px, "z": pz, "height": yd, "procedural": True, "vector_only": True})
            prop_geometry.append(PropGeometry(p_idx, box, start_g, len(builder.glyphs)))
        pier_t += pier_spacing


def _add_procedural_noise_city(builder, colliders, prop_geometry,
                               blueprint: SceneBlueprint, box_collider_cls, auto_lights: list,
                               *, solid_roofs: bool = False):
    """2D fBm noise-driven non-repetitive outer city: varied heights, 6 Tokyo styles, roads & expressways."""
    cfg = blueprint.procedural_city
    if not cfg:
        return
    seed = int(cfg.get("seed", 2026))
    extent = float(blueprint.extent)
    core_radius = float(cfg.get("core_radius", 122.0))
    road_spacing = float(cfg.get("road_spacing", 140.0))
    ave_hw = float(cfg.get("avenue_half_width", 9.5))
    parcel_step = float(cfg.get("parcel_step", 46.0))
    lod_stride = float(cfg.get("outer_lod_stride", 5.8))
    roads = _road_coords(extent, road_spacing)
    expressways = list(cfg.get("expressways", ()))

    # 1) Elevated expressways / viaducts
    for ew in expressways:
        _add_procedural_expressway(
            builder, colliders, prop_geometry, blueprint.props, ew, box_collider_cls, road_coords=roads
        )

    # 2) 2D fBm noise-driven buildings filling outer districts with zero road/expressway overlap
    wall_pal = ("#525864", "#6b665d", "#5e646e", "#5f4138", "#4a515e", "#726c62", "#7a583c")
    glass_pal = ("#1d2b3e", "#223247", "#192638", "#25364a")
    neon_pal = ("#e8544e", "#f0a848", "#e8eef5", "#48b8e0", "#f2c864")
    limit = extent - 26.0
    n_cells = int(limit // parcel_step)

    for gx in range(-n_cells, n_cells + 1):
        for gz in range(-n_cells, n_cells + 1):
            bx, bz = gx * parcel_step, gz * parcel_step
            if max(abs(bx), abs(bz)) <= core_radius:
                continue
            # Organic parcel jitter prevents sterile grid alignment
            jx = (_hash2(gx, gz, seed + 11) - 0.5) * (parcel_step * 0.24)
            jz = (_hash2(gx, gz, seed + 29) - 0.5) * (parcel_step * 0.24)
            cx, cz = bx + jx, bz + jz
            if max(abs(cx), abs(cz)) > limit:
                continue

            # Urban zone partitioning: river_channel / river_park / commercial_neon / office_ceramic / residential_brick
            zone = _sample_urban_zone(cx, cz, seed, cfg)
            if zone == "river_channel":
                continue

            # Noise channel 1: urban density / pocket plaza openings
            density = _fbm2(cx * 0.0055, cz * 0.0055, seed + 101)
            if zone != "river_park" and density < 0.24:
                continue

            # Noise channel 2: zone-calibrated organic height field
            h_n = _fbm2(cx * 0.0042 + 7.3, cz * 0.0042 - 4.1, seed + 211)
            dist_factor = max(0.45, 1.0 - max(abs(cx), abs(cz)) / (extent * 1.45))
            if zone == "commercial_neon":
                h_raw = 64.0 + (h_n ** 1.15) * 104.0 * (0.72 + 0.35 * dist_factor)
            elif zone == "office_ceramic":
                h_raw = 52.0 + (h_n ** 1.2) * 92.0 * (0.70 + 0.35 * dist_factor)
            elif zone == "residential_brick":
                h_raw = 16.0 + h_n * 28.0
            else:  # river_park
                h_raw = 14.0 + h_n * 10.0

            # Noise channel 3: zone-calibrated footprint dimensions
            s_n = _fbm2(cx * 0.0085 - 3.1, cz * 0.0085 + 9.4, seed + 307)
            if zone == "residential_brick":
                w, d = 16.0 + s_n * 14.0, 14.0 + _hash2(gx, gz, seed + 409) * 14.0
            elif zone == "river_park":
                w, d = 16.0 + s_n * 10.0, 14.0 + _hash2(gx, gz, seed + 409) * 8.0
            else:
                w, d = 22.0 + s_n * 20.0, 18.0 + _hash2(gx, gz, seed + 409) * 18.0
            hw, hd = w * 0.5, d * 0.5

            # Strict clearance from all arterial roads & elevated expressways
            if any(abs(cx - r) < (hw + (blueprint.road_half_width if abs(r) < 1.0 else ave_hw) + 4.0) for r in roads):
                continue
            if any(abs(cz - r) < (hd + (blueprint.road_half_width if abs(r) < 1.0 else ave_hw) + 4.0) for r in roads):
                continue
            blocked_ew = False
            for ew in expressways:
                ew_axis = str(ew.get("axis", "x")).lower()
                ew_c = float(ew.get("coord", 0.0))
                ew_hw = float(ew.get("width", 14.0)) * 0.5 + 4.5
                if ew_axis == "x" and abs(cz - ew_c) < hd + ew_hw:
                    blocked_ew = True
                    break
                if ew_axis == "z" and abs(cx - ew_c) < hw + ew_hw:
                    blocked_ew = True
                    break
            if blocked_ew:
                continue
            # Clearance from existing colliders (hand-authored core & viaduct piers)
            if any(
                abs(cx - getattr(c, "x", 0.0)) < hw + getattr(c, "hw", getattr(c, "radius", 2.0)) + 3.0
                and abs(cz - getattr(c, "z", 0.0)) < hd + getattr(c, "hd", getattr(c, "radius", 2.0)) + 3.0
                for c in colliders
            ):
                continue

            # Noise channel 4: zone-specific architectural typology & Tokyo material palette
            style_n = _fbm2(cx * 0.007 + 19.2, cz * 0.007 + 5.8, seed + 521)
            b_seed = int(abs(gx * 73 + gz * 137 + seed))
            glass_col = glass_pal[(b_seed // 3) % len(glass_pal)]
            neon_col = neon_pal[(b_seed // 5) % len(neon_pal)]
            face = "+z" if cz < 0.0 else "-z"

            # Riverfront park belt: mostly lush tree groves + occasional cedar timber pavilions
            if zone == "river_park":
                if (b_seed % 3) != 0:
                    for tx, tz in ((-7.0, -5.0), (6.5, -4.0), (0.0, 6.5)):
                        leaf = "#d4a838" if (b_seed + int(tx)) % 3 == 0 else "#2d6b4e"
                        builder.add((cx + tx, 2.2, cz + tz), (0.0, 0.0, 1.0), "|", "#4e3b2e", "wood-trunk")
                        for dy in (4.5, 6.5):
                            builder.add((cx + tx, dy, cz + tz), (0.0, 1.0, 0.0), "*", leaf, "wood-tree")
                    continue
                prop = {
                    "kind": "midrise", "zone": zone, "x": cx, "z": cz, "width": w, "depth": d,
                    "height": max(13.0, min(22.0, h_raw)), "style": "miyashita_park", "seed": b_seed,
                    "wall_color": "#7a583c", "glass_color": "#203044", "neon_color": "#f0c478",
                }
            elif zone == "commercial_neon":
                if style_n > 0.68:
                    style = "cylinder_109"
                elif style_n > 0.48:
                    style = "qfront_screen"
                elif style_n > 0.28:
                    style = "stepped_tower"
                else:
                    style = "tower"
                wall_col = ("#4a515e", "#525864", "#5e646e")[b_seed % 3]
                prop = {
                    "kind": "skyscraper", "zone": zone, "x": cx, "z": cz, "width": w, "depth": d,
                    "height": min(168.0, h_raw), "style": style, "seed": b_seed,
                    "wall_color": wall_col, "glass_color": glass_col,
                    "neon": {"color": neon_col, "y": h_raw * 0.36, "width": w * 0.72, "face": face},
                    "vertical_neon_color": neon_pal[(b_seed + 2) % len(neon_pal)],
                }
            elif zone == "office_ceramic":
                style = "ceramic_tower" if style_n > 0.35 else "stepped_tower"
                wall_col = ("#726c62", "#6b665d", "#5e646e")[b_seed % 3]
                prop = {
                    "kind": "skyscraper", "zone": zone, "x": cx, "z": cz, "width": w, "depth": d,
                    "height": min(146.0, h_raw), "style": style, "seed": b_seed,
                    "wall_color": wall_col, "glass_color": glass_col,
                    "vertical_neon_color": "#e8eef5",
                }
                if b_seed % 4 == 0:
                    prop["neon"] = {"color": "#e8eef5", "y": h_raw * 0.42, "width": w * 0.55, "face": face}
            else:  # residential_brick
                style = "brick_zakkyo" if style_n > 0.34 else ("miyashita_park" if style_n < 0.16 else "ceramic")
                wall_col = "#5f4138" if style == "brick_zakkyo" else ("#7a583c" if style == "miyashita_park" else "#6e6960")
                prop = {
                    "kind": "midrise", "zone": zone, "x": cx, "z": cz, "width": w, "depth": d,
                    "height": max(15.0, min(42.0, h_raw)), "style": style, "seed": b_seed,
                    "wall_color": wall_col, "glass_color": glass_col, "neon_color": "#f0b868",
                }
            if blueprint.scene_id == "tokyo_10km":
                prop.update(_procedural_building_palette(prop, gx, gz, seed))
            start_g, col_start = len(builder.glyphs), len(colliders)
            if prop["kind"] == "midrise":
                _add_midrise_block(builder, colliders, prop, box_collider_cls, auto_lights,
                                   solid_roof=solid_roofs, stride=lod_stride)
            else:
                _add_skyscraper(builder, colliders, prop, box_collider_cls, auto_lights,
                                solid_roof=solid_roofs, stride=lod_stride, add_light=False)
            if len(colliders) == col_start + 1 and len(builder.glyphs) > start_g:
                prop["procedural"] = True
                prop["vector_only"] = True
                p_idx = len(blueprint.props)
                blueprint.props.append(prop)
                prop_geometry.append(PropGeometry(p_idx, colliders[-1], start_g, len(builder.glyphs)))


def build_macro_metropolis_manifest(blueprint: SceneBlueprint) -> dict | None:
    """Build deterministic 10km x 10km (100 km^2) Greater Shibuya + Whole Shinjuku Ward GPU manifest.

    The manifest is indexed into a permanent skyline and streamed local chunks.
    Approximate Tokyo layout: Shibuya at (0,0),
    Yoyogi Park at (-550,-1600), Shinjuku Station & Nishi-Shinjuku 243m Twin Towers at z=-3400m.
    """
    cfg = blueprint.procedural_city
    macro_ext = float(cfg.get("macro_extent", 0.0)) if cfg else 0.0
    if macro_ext <= float(blueprint.extent) + 100.0:
        return None
    seed = int(cfg.get("seed", 2026))
    inner_cut = float(blueprint.extent) - 10.0

    # Real Tokyo relative coordinates (1 unit = 1 meter, North = -Z)
    landmarks = [
        {"id": "shibuya_crossing", "name": "涩谷十字路口 (Shibuya Crossing)", "x": 0.0, "z": 0.0, "h": 0.0},
        {"id": "yoyogi_park", "name": "代代木公园 & 明治神宫 (Yoyogi Park)", "x": -550.0, "z": -1600.0, "h": 0.0},
        {"id": "ntt_docomo_yoyogi", "name": "NTT DoCoMo 代代木大厦 (240m)", "x": 140.0, "z": -2520.0, "h": 240.0},
        {"id": "shinjuku_station", "name": "新宿站枢纽 (Shinjuku Station Hub)", "x": -120.0, "z": -3420.0, "h": 42.0},
        {"id": "tokyo_metro_gov", "name": "东京都厅双塔 (Tokyo Metropolitan Gov, 243m)", "x": -980.0, "z": -3480.0, "h": 243.0},
        {"id": "shinjuku_park_tower", "name": "新宿公园塔 (Shinjuku Park Tower, 235m)", "x": -1180.0, "z": -3050.0, "h": 235.0},
        {"id": "tokyo_opera_city", "name": "东京歌剧城 (Tokyo Opera City, 234m)", "x": -1680.0, "z": -3120.0, "h": 234.0},
        {"id": "tokyu_kabukicho", "name": "东急歌舞伎町塔 (Tokyu Kabukicho Tower, 225m)", "x": 460.0, "z": -3820.0, "h": 225.0},
        {"id": "shinjuku_mitsui", "name": "新宿三井大厦 (Shinjuku Mitsui, 225m)", "x": -820.0, "z": -3650.0, "h": 225.0},
        {"id": "shinjuku_center", "name": "新宿中心大厦 (Shinjuku Center, 223m)", "x": -760.0, "z": -3520.0, "h": 223.0},
        {"id": "shinjuku_sumitomo", "name": "新宿住友大厦 (Shinjuku Sumitomo, 210m)", "x": -980.0, "z": -3680.0, "h": 210.0},
        {"id": "mode_gakuen_cocoon", "name": "Mode 学园蚕茧塔 (Cocoon Tower, 204m)", "x": -460.0, "z": -3500.0, "h": 204.0},
        {"id": "shinjuku_gyoen", "name": "新宿御苑 (Shinjuku Gyoen)", "x": 1350.0, "z": -2950.0, "h": 0.0},
    ]

    parks = [
        {"name": "Yoyogi Park & Meiji Shrine", "x": -550.0, "z": -1600.0, "w": 920.0, "d": 980.0},
        {"name": "Shinjuku Gyoen", "x": 1350.0, "z": -2950.0, "w": 980.0, "d": 700.0},
        {"name": "Shinjuku Central Park", "x": -1220.0, "z": -3520.0, "w": 260.0, "d": 360.0},
        {"name": "Toyama Park", "x": 920.0, "z": -4450.0, "w": 520.0, "d": 420.0},
    ]

    corridors = [
        # JR Yamanote / Chuo rail spine: Shibuya -> Harajuku -> Yoyogi -> Shinjuku -> Ikebukuro
        {"kind": "rail", "x": -80.0, "z": -2400.0, "w": 36.0, "d": 9600.0, "y": -0.35},
        # Shuto Expressway Route 4 (Shinjuku Line, East-West)
        {"kind": "expressway", "x": 0.0, "z": -3180.0, "w": 9600.0, "d": 28.0, "y": -0.30},
        # Koshu-Kaido (Route 20) & Ome-Kaido & Meiji-dori & Yamate-dori
        {"kind": "road", "x": 0.0, "z": -3380.0, "w": 9600.0, "d": 32.0, "y": -0.40},
        {"kind": "road", "x": 0.0, "z": -3740.0, "w": 9600.0, "d": 28.0, "y": -0.40},
        {"kind": "road", "x": 260.0, "z": 0.0, "w": 28.0, "d": 9600.0, "y": -0.40},
        {"kind": "road", "x": -1560.0, "z": 0.0, "w": 32.0, "d": 9600.0, "y": -0.40},
    ]

    # Hero Shinjuku architectural silhouettes: [x, z, w, d, h, zoneId, seed]
    buildings: list[list[float]] = [
        # Tokyo Metropolitan Government Building (Base + North Tower + South Tower = 243m)
        [-980.0, -3480.0, 92.0, 74.0, 148.0, 0, 0.12],
        [-980.0, -3504.0, 42.0, 34.0, 243.0, 0, 0.14],
        [-980.0, -3456.0, 42.0, 34.0, 243.0, 0, 0.16],
        # Shinjuku Park Tower (3 stepped tiers: 235m / 209m / 182m)
        [-1180.0, -3050.0, 46.0, 44.0, 235.0, 0, 0.22],
        [-1180.0, -3096.0, 46.0, 42.0, 209.0, 0, 0.24],
        [-1180.0, -3138.0, 46.0, 40.0, 182.0, 0, 0.26],
        # Tokyo Opera City (234m)
        [-1680.0, -3120.0, 56.0, 52.0, 234.0, 0, 0.31],
        # NTT DoCoMo Yoyogi Building (240m stepped spire)
        [140.0, -2520.0, 52.0, 52.0, 185.0, 5, 0.35],
        [140.0, -2520.0, 26.0, 26.0, 240.0, 5, 0.36],
        # Tokyu Kabukicho Tower (225m vibrant neon landmark)
        [460.0, -3820.0, 52.0, 48.0, 225.0, 1, 0.44],
        # Shinjuku Mitsui (225m), Shinjuku Center (223m), Shinjuku Sumitomo (210m), Cocoon (204m)
        [-820.0, -3650.0, 58.0, 42.0, 225.0, 0, 0.51],
        [-760.0, -3520.0, 54.0, 42.0, 223.0, 0, 0.56],
        [-980.0, -3680.0, 56.0, 56.0, 210.0, 0, 0.62],
        [-460.0, -3500.0, 46.0, 46.0, 204.0, 0, 0.68],
        # Shinjuku Station South/West/East Super-Hub Deck
        [-120.0, -3420.0, 160.0, 380.0, 42.0, 2, 0.74],
        [-120.0, -3300.0, 68.0, 56.0, 170.0, 2, 0.78],  # JR Shinjuku Miraina Tower
    ]

    # Procedural 10km x 10km Greater Shibuya + Shinjuku skyline outside +-490m core
    step = 96.0
    n = int((macro_ext - 120.0) // step)
    for gx in range(-n, n + 1):
        for gz in range(-n, n + 1):
            bx, bz = gx * step, gz * step
            if max(abs(bx), abs(bz)) < inner_cut + 35.0:
                continue
            jx = (_hash2(gx, gz, seed + 19) - 0.5) * 32.0
            jz = (_hash2(gx, gz, seed + 37) - 0.5) * 32.0
            cx, cz = bx + jx, bz + jz
            if max(abs(cx), abs(cz)) > macro_ext - 80.0:
                continue

            # Keep major parks, rail spine & expressways clear
            if any(abs(cx - pk["x"]) < pk["w"] * 0.52 and abs(cz - pk["z"]) < pk["d"] * 0.52 for pk in parks):
                continue
            if abs(cx + 80.0) < 42.0 or abs(cz + 3180.0) < 34.0 or abs(cz + 3380.0) < 34.0:
                continue
            # Keep hero Shinjuku landmark footprints clear
            if any(abs(cx - hb[0]) < hb[2] * 0.65 + 24.0 and abs(cz - hb[1]) < hb[3] * 0.65 + 24.0 for hb in buildings[:16]):
                continue

            # Classify into real Shinjuku & Greater Tokyo districts
            d_nishi = math.hypot(cx + 860.0, cz + 3500.0)
            d_kabu = math.hypot(cx - 520.0, cz + 3820.0)
            d_east = math.hypot(cx - 340.0, cz + 3350.0)
            h_n = _fbm2(cx * 0.0014 + 3.1, cz * 0.0014 - 5.7, seed + 613)
            dens = _fbm2(cx * 0.0022 - 9.1, cz * 0.0022 + 4.3, seed + 719)
            if dens < 0.24:
                continue

            if d_nishi < 720.0:
                zone_id = 0  # Nishi-Shinjuku super-high-rise canyon
                h = 105.0 + h_n * 115.0 * max(0.35, 1.0 - d_nishi / 820.0)
                w, d = 38.0 + h_n * 24.0, 34.0 + _hash2(gx, gz, seed + 81) * 24.0
            elif d_kabu < 540.0:
                zone_id = 1  # Kabukicho dense neon district
                h = 38.0 + h_n * 88.0
                w, d = 32.0 + h_n * 20.0, 28.0 + _hash2(gx, gz, seed + 83) * 18.0
            elif d_east < 680.0:
                zone_id = 2  # East Shinjuku / Isetan commercial
                h = 42.0 + h_n * 76.0
                w, d = 34.0 + h_n * 22.0, 30.0 + _hash2(gx, gz, seed + 89) * 20.0
            elif math.hypot(cx, cz) < 1600.0 or (abs(cx) < 850.0 and -3200.0 < cz < 600.0):
                zone_id = 5  # Omotesando / Aoyama / Harajuku / Yoyogi commercial-office belt
                h = 32.0 + (h_n ** 1.2) * 86.0
                w, d = 34.0 + h_n * 22.0, 30.0 + _hash2(gx, gz, seed + 97) * 22.0
            else:
                zone_id = 6  # Greater Tokyo residential & sub-center sprawl
                sub_center = _fbm2(cx * 0.0007 + 12.0, cz * 0.0007 - 8.0, seed + 991)
                h = 18.0 + (h_n ** 1.3) * (108.0 if sub_center > 0.62 else 44.0)
                w, d = 30.0 + h_n * 24.0, 28.0 + _hash2(gx, gz, seed + 103) * 22.0

            b_seed = round(_hash2(gx, gz, seed + 131), 3)
            buildings.append([round(cx, 1), round(cz, 1), round(w, 1), round(d, 1), round(h, 1), zone_id, b_seed])

    return {
        "extent": macro_ext,
        "seed": seed,
        "landmarks": landmarks,
        "parks": parks,
        "corridors": corridors,
        "buildings": buildings,
    }



class MacroDistrictStreamer:
    """Streams 10km x 10km Greater Shibuya + Shinjuku buildings in 512m x 512m district chunks.

    - Permanent skyline: keep mid-rises and towers visible across the full 10 km map.
    - Visual chunks: 5x5 window around player plus a bounded unload margin.
    - Physics colliders: 3x3 local chunks dynamically mounted into WorldCollision as player moves.
    """

    def __init__(self, manifest: dict, *, chunk_size: float = 512.0, view_radius: int = 2, col_radius: int = 1, unload_margin: float = 48.0):
        self.manifest = manifest
        self.chunk_size = float(chunk_size)
        self.view_radius = int(view_radius)
        self.col_radius = int(col_radius)
        self.unload_margin = min(max(0.0, float(unload_margin)), self.chunk_size * 0.25)
        self.skyline: list[list[float]] = []
        self.chunks: dict[tuple[int, int], list[list[float]]] = {}
        survey_skyline = manifest.get("survey_skyline_count")
        for number, b in enumerate(manifest.get("buildings", ())):
            if (number < survey_skyline if survey_skyline is not None else b[4] >= 30.0):
                self.skyline.append(b)
            else:
                key = (math.floor(b[0] / self.chunk_size), math.floor(b[1] / self.chunk_size))
                self.chunks.setdefault(key, []).append(b)
        self.all_by_chunk: dict[tuple[int, int], list[list[float]]] = {}
        if "survey" not in manifest:
            for b in manifest.get("buildings", ()):
                self.all_by_chunk.setdefault(self._point_chunk(b[0], b[1]), []).append(b)
        self.loaded_keys: frozenset[tuple[int, int]] = frozenset()
        self.focus_chunk: tuple[int, int] | None = None
        self.col_chunks: frozenset[tuple[int, int]] = frozenset()
        self._nominal_keys = set()
        self._focus_position = None
        self._actor_chunks = frozenset()
        self._last_points = None
        self._active_colliders = {}
        # One diagonal seam's outgoing strip (five groups for 3x3).
        # These immutable boxes are NOT mounted in WorldCollision.
        self._warm_limit = 4 * self.col_radius + 1
        self._warm_colliders = OrderedDict()
        self._published_visual = None

    def _key_str(self, key: tuple[int, int]) -> str:
        return f"{key[0]},{key[1]}"

    def _window(self, cx: int, cz: int, r: int) -> set[tuple[int, int]]:
        return {(cx + dx, cz + dz) for dx in range(-r, r + 1) for dz in range(-r, r + 1)}

    def _point_chunk(self, x, z):
        return math.floor(x / self.chunk_size), math.floor(z / self.chunk_size)

    def _build_group(self, key):
        return tuple(
            self._box_collider_cls(b[0], b[1], b[2]*0.5, b[3]*0.5, "macro-building", height=b[4])
            for b in self.all_by_chunk[key]
        )

    def _remember_group(self, key, group):
        self._warm_colliders[key] = group
        if len(self._warm_colliders) > self._warm_limit:
            self._warm_colliders.popitem(last=False)

    def collision_group(self, key, *, swept_move):
        """Probing a distant movement sample never shifts another actor's window."""
        group = self._active_colliders.get(key)
        if group is None and swept_move:
            group = self._warm_colliders.get(key)
            if group is None:
                group = self._build_group(key)
                self._remember_group(key, group)
        return group

    def _collision_update(self, points, box_collider_cls):
        if "survey" in self.manifest:
            return None  # Geographic AABBs are visual only.
        self._box_collider_cls = box_collider_cls
        actor_chunks = frozenset(self._point_chunk(x, z) for x, z in points)
        if actor_chunks == self._actor_chunks:
            return None
        self._actor_chunks = actor_chunks
        desired = frozenset(
            k for cx, cz in actor_chunks for k in self._window(cx, cz, self.col_radius)
            if k in self.all_by_chunk
        )
        if desired == self.col_chunks:
            return None
        active = {}
        for k in sorted(desired):
            active[k] = self._active_colliders.get(k)
            if active[k] is None:
                active[k] = self._warm_colliders.pop(k, None) or self._build_group(k)
        for k in self.col_chunks - desired:
            self._remember_group(k, self._active_colliders[k])
        self._active_colliders = active
        self.col_chunks = desired
        return [c for group in active.values() for c in group]

    def _visual_delta(self, previous_keys):
        return {
            "focus_chunk": list(self.focus_chunk),
            "add": {self._key_str(k): self.chunks[k] for k in sorted(self.loaded_keys - previous_keys)},
            "remove": [self._key_str(k) for k in sorted(previous_keys - self.loaded_keys)],
        }

    def _visual_snapshot(self):
        return {
            "extent": self.manifest["extent"],
            "seed": self.manifest["seed"],
            "chunk_size": self.chunk_size,
            "landmarks": self.manifest["landmarks"],
            "parks": self.manifest["parks"],
            "corridors": self.manifest["corridors"],
            "skyline": self.skyline,
            "chunks": {self._key_str(k): self.chunks[k] for k in sorted(self.loaded_keys)},
            "focus_chunk": list(self.focus_chunk),
            "total_buildings": len(self.manifest["buildings"]),
            **({"survey": self.manifest["survey"]} if "survey" in self.manifest else {}),
        }

    def consume_visual(self, *, force_full=False):
        """Serialize what the client needs now, not every intermediate focus move."""
        current = self.focus_chunk, self.loaded_keys
        previous = self._published_visual
        if not force_full and current == previous:
            return {}
        if force_full or previous is None:
            payload = {"macro_city": self._visual_snapshot()}
        else:
            payload = {"macro_chunks": self._visual_delta(previous[1])}
        self._published_visual = current
        return payload

    def initial_payload(self, x: float, z: float, box_collider_cls, extra_points=()) -> tuple[dict, list]:
        cx, cz = self.focus_chunk = self._point_chunk(x, z)
        self._nominal_keys = frozenset(self._window(cx, cz, self.view_radius).intersection(self.chunks))
        self.loaded_keys = self._nominal_keys
        self._focus_position = (x, z)
        self.col_chunks = self._actor_chunks = frozenset()
        self._active_colliders = {}
        self._warm_colliders.clear()
        self._published_visual = None
        self._last_points = ((x, z), *extra_points)
        cols = self._collision_update(self._last_points, box_collider_cls)
        return self._visual_snapshot(), cols or []

    def update_focus(self, x: float, z: float, box_collider_cls, extra_points=(), *, emit_delta=True):
        points = ((x, z), *extra_points)
        if points == self._last_points:
            return None, None
        self._last_points = points
        cx, cz = self._point_chunk(x, z)
        previous_focus = self.focus_chunk
        previous_keys = self.loaded_keys
        self.focus_chunk = (cx, cz)
        if self.focus_chunk != previous_focus:
            self._nominal_keys = frozenset(self._window(cx, cz, self.view_radius).intersection(self.chunks))
        if (x, z) != self._focus_position:
            self._focus_position = (x, z)
            if self.unload_margin and previous_keys - self._nominal_keys:
                # Load the nominal window immediately. Hold only neighboring
                # strips already in memory while near their departure edge.
                size = self.chunk_size
                limit = self.view_radius * size + self.unload_margin
                self.loaded_keys = self._nominal_keys | {
                    (kx, kz) for kx, kz in previous_keys - self._nominal_keys
                    if max(kx * size - x, x - (kx + 1) * size,
                           kz * size - z, z - (kz + 1) * size) <= limit
                }
            else:
                self.loaded_keys = self._nominal_keys
        cols = self._collision_update(points, box_collider_cls)
        changed = self.focus_chunk != previous_focus or self.loaded_keys != previous_keys
        return (self._visual_delta(previous_keys) if emit_delta and changed else None), cols


def _compile_tokyo_footings(builder, prop_geometry, cell_pitch_ranges):
    # The VEC1 shallow ground band (-.35 < Y < .45) also thins legacy
    # structure cells centered on Y=0. Their top was buried in the pavement,
    # leaving a horizontal gap to the next façade course. Re-author those
    # existing structural cells, not a non-destructible skirt or collider.
    # These widths match ArenaBridge's core/outer Tokyo façade budgets.
    core_wall, outer_wall, lod_edge = 3.68, 5.85, 160.
    for geo in prop_geometry:
        if geo.collider.label not in ("midrise", "skyscraper"):
            continue
        rows = range(geo.start, geo.stop)
        glyphs = builder.glyphs
        footing = [i for i in rows if abs(glyphs[i].position[1]) < 1.e-6]
        if not footing:
            continue  # Already-grounded authored structures use their own pitch.
        next_y = min((glyphs[i].position[1] for i in rows if glyphs[i].position[1] > .5), default=None)
        if next_y is None:
            continue
        # Quantization can change either face by centimetres. A small real
        # overlap makes footing stable under the same packed width as collision.
        runs = []
        for i in footing:
            x, _, z = glyphs[i].position
            outer = max(abs(x), abs(z)) > lod_edge
            upper_width = outer_wall if outer else core_wall
            top = next_y - upper_width * .5 + .12
            width = outer_wall if outer or top + .13 > 3.98 else 3.98
            center_y = max(.48, top - width * .5)
            glyphs[i] = replace(glyphs[i], position=(x, center_y, z))
            if runs and runs[-1][1] == i and runs[-1][2] == width:
                a, _, pitch = runs.pop()
                runs.append((a, i + 1, pitch))
            else:
                runs.append((i, i + 1, width))
        cell_pitch_ranges.extend(runs)


def build_scene_world(blueprint: SceneBlueprint, *, boss_preset: str | None = None, solid_roofs=False):
    """Compile a SceneBlueprint into a full WorldData + AtmosphereSettings + SpatialChunkIndex."""
    import world_game

    builder = world_game._GeometryBuilder()
    colliders = []
    prop_geometry = []
    cell_pitch_ranges = []
    auto_lights: list[chunk_culling.PointLight] = list(blueprint.atmosphere.point_lights)
    flat_ground = lambda _x, _z: 0.0

    tokyo = blueprint.scene_id == TOKYO_SCENE_ID
    pcfg = blueprint.procedural_city
    ward_streamer = None
    ward_initial_arrs = None
    if blueprint.scene_id == "rift_7000":
        import sweep_course
        _add_flat_city_ground(builder,32.,[],0.)
        sweep_course.compile_lane(builder,colliders,prop_geometry,cell_pitch_ranges,
                                  world_game.BoxCollider,PropGeometry)
    elif blueprint.scene_id == "shibuya_ward_2025":
        import shibuya_ward_battle as shibuya_ward
        ward_streamer, ward_initial_arrs = shibuya_ward.compile_initial_pool(builder, blueprint)
        ward_props = []
        for idx, (cx, cz, hw, hd, ch, start, stop, label) in enumerate(ward_initial_arrs["colliders_meta"]):
            bc = world_game.BoxCollider(cx, cz, hw, hd, label, height=ch)
            colliders.append(bc)
            prop_geometry.append(PropGeometry(idx, bc, start, stop))
            ward_props.append({"kind": "survey_shell", "vector_only": True})
        blueprint.props[:] = ward_props
    elif blueprint.scene_id == "shibuya_scramble":
        import shibuya_scramble_battle as scramble
        cell_pitch_ranges.append(scramble.compile_ground(builder, blueprint))
    elif tokyo:
        _add_tokyo_flat_city_ground(builder, blueprint.extent, blueprint.crosswalks, blueprint.floor_center_y, road_half_width=blueprint.road_half_width)
    else:
        _add_flat_city_ground(
            builder, blueprint.extent, blueprint.crosswalks, blueprint.floor_center_y,
            road_half_width=blueprint.road_half_width,
            road_spacing=float(pcfg.get("road_spacing", 0.0)),
            avenue_half_width=float(pcfg.get("avenue_half_width", 9.5)),
            river_cfg=pcfg.get("river"),
            seed=int(pcfg.get("seed", 2026)),
        )

    # Opt-in experimental skyline; legacy maps retain their authored builders.
    metric_props = blueprint.scene_id == "tokyo_10km"
    macro = blueprint.scene_id == "shibuya_metropolis"
    tower_builder = _add_tokyo_skyscraper if tokyo else (_add_macro_skyscraper if macro else (_add_skyscraper if pcfg else _add_legacy_skyscraper))
    midrise_builder = _add_tokyo_midrise_block if tokyo else (_add_macro_midrise_block if macro else _add_midrise_block)

    # 2) Props (procedural + external .obj/.glb)
    for prop_index, prop in enumerate(blueprint.props):
        start, collider_start = len(builder.glyphs), len(colliders)
        kind = str(prop.get("kind", "skyscraper")).lower()
        if kind == "survey_shell" and blueprint.scene_id == "shibuya_scramble":
            scramble.add_shell(builder, colliders, prop, world_game.BoxCollider)
            cell_pitch_ranges.append((start, len(builder.glyphs), scramble.CELL))
        elif solid_roofs and prop.get("structure") == "bonded_shibuya_v1":
            import shibuya_bonded_buildings
            shibuya_bonded_buildings.add_building(builder, colliders, prop, world_game.BoxCollider)
        elif kind == "skyscraper":
            tower_builder(builder, colliders, prop, world_game.BoxCollider, auto_lights, solid_roof=solid_roofs)
        elif kind == "streetlamp":
            _add_streetlamp(builder, colliders, prop, world_game.CircleCollider, auto_lights)
        elif kind == "train_car":
            _add_train_car(builder, colliders, prop, world_game.BoxCollider, metric=metric_props)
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
            cell_pitch_ranges.extend(_add_arcade_gate(
                builder, colliders, prop, world_game.BoxCollider, auto_lights, metric=metric_props,
            ))
        elif kind == "subway_entrance":
            _add_subway_entrance(builder, colliders, prop, world_game.BoxCollider, auto_lights)
        elif kind == "street_tree":
            _add_street_tree(builder, colliders, prop, world_game.CircleCollider)
        elif tokyo and kind == "traffic_gantry":
            _add_tokyo_traffic_gantry(builder, colliders, prop, world_game.CircleCollider, auto_lights)
        elif tokyo and kind == "street_kiosk":
            _add_tokyo_street_kiosk(builder, colliders, prop, world_game.BoxCollider, auto_lights)
        elif kind == "traffic_gantry":
            _add_traffic_gantry(builder, colliders, prop, world_game.CircleCollider, auto_lights, metric=metric_props)
        elif kind == "street_kiosk":
            _add_street_kiosk(builder, colliders, prop, world_game.BoxCollider, auto_lights)
        elif kind == "mesh":
            _add_mesh_prop(builder, colliders, prop, world_game.BoxCollider, blueprint.source_dir)
        if len(colliders) == collider_start + 1 and len(builder.glyphs) > start:
            prop_geometry.append(PropGeometry(prop_index, colliders[-1], start, len(builder.glyphs)))

    # 2b) Procedural 1km noise-driven outer city + elevated expressways
    macro = None
    if pcfg:
        _add_procedural_noise_city(
            builder, colliders, prop_geometry,
            blueprint, world_game.BoxCollider, auto_lights, solid_roofs=solid_roofs,
        )
        macro = build_macro_metropolis_manifest(blueprint)
        if macro:
            for hb in macro["buildings"][:16]:
                colliders.append(world_game.BoxCollider(hb[0], hb[1], hb[2] * 0.5, hb[3] * 0.5, "shinjuku-landmark", height=hb[4]))

    if metric_props:
        _compile_tokyo_footings(builder, prop_geometry, cell_pitch_ranges)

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

    macro_promo_span = None
    if solid_roofs and blueprint.scene_id == "shibuya_scramble":
        import impact_subcells
        impact_subcells.reserve(builder)
    elif blueprint.scene_id == "tokyo_10km":
        import macro_proxy_promoter
        macro_promo_span = macro_proxy_promoter.reserve(builder)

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
        cell_pitch_ranges=tuple(cell_pitch_ranges),
        macro_metropolis=macro,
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
    if ward_streamer is not None:
        import shibuya_ward_battle as shibuya_ward
        shibuya_ward.register_runtime(world_data, ward_streamer, ward_initial_arrs)
    if macro_promo_span is not None:
        import macro_proxy_promoter
        macro_proxy_promoter.register_runtime(world_data, macro_promo_span[0], macro_promo_span[1])
    chunk_index = chunk_culling.SpatialChunkIndex(
        np.asarray([g.position for g in builder.glyphs], dtype=np.float32), chunk_size=32.0
    )
    return world_data, atmo, chunk_index
