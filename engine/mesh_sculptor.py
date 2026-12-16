"""High-fidelity 3D Boss pipeline:
1. Smooth-Union 3D SDF Sculptor (ZBrush/Clayxels-style organic anatomy + studio lighting)
2. Standard .obj (+ .mtl & UV texture) and .glb (glTF 2.0 binary + embedded textures)
   3D Mesh-to-ASCII-Glyph Compiler + auto-discovery in engine/data/bosses/.
"""

from __future__ import annotations

import io
import json
import math
import struct
from collections import defaultdict
from functools import lru_cache
from dataclasses import dataclass
from pathlib import Path

import numpy as np

import world_boss
import world_runtime

try:
    from PIL import Image as _PILImage
except Exception:  # pragma: no cover - Pillow is optional at runtime
    _PILImage = None

SUPPORTED_MESH_SUFFIXES = (".obj", ".glb")


@dataclass(frozen=True)
class MeshBossSpec:
    preset: str
    display_name: str
    mesh_path: Path
    hp: float = 1400.0
    poise: float = 450.0
    target_height: float = 18.0
    sample_count: int = 8000
    base_rgb: tuple[int, int, int] = (218, 228, 242)


MESH_BOSS_REGISTRY: dict[str, MeshBossSpec] = {}


# ---------------------------------------------------------------------------
# Smooth-Union 3D SDF primitives & studio lighting
# ---------------------------------------------------------------------------

def _smin(a: np.ndarray, b: np.ndarray, k: float) -> np.ndarray:
    """Polynomial smooth minimum for organic muscle/armor blending."""
    h = np.maximum(k - np.abs(a - b), 0.0) / k
    return np.minimum(a, b) - h * h * k * 0.25


def _sd_capsule(p: np.ndarray, a, b, r0: float, r1: float) -> np.ndarray:
    """Tapered 3D capsule SDF evaluated across (N, 3) points."""
    a_v = np.asarray(a, dtype=np.float32)
    b_v = np.asarray(b, dtype=np.float32)
    ba = b_v - a_v
    pa = p - a_v[None, :]
    h = np.clip((pa @ ba) / max(1e-6, float(ba @ ba)), 0.0, 1.0)
    r = r0 + (r1 - r0) * h
    return np.linalg.norm(pa - h[:, None] * ba[None, :], axis=1) - r


def _sd_ellipsoid(p: np.ndarray, c, r) -> np.ndarray:
    c_v = np.asarray(c, dtype=np.float32)
    r_v = np.asarray(r, dtype=np.float32)
    q = (p - c_v[None, :]) / r_v[None, :]
    k0 = np.linalg.norm(q, axis=1)
    k1 = np.linalg.norm(q / r_v[None, :], axis=1)
    return k0 * (k0 - 1.0) / np.maximum(1e-5, k1)


def _sd_torus_xy(p: np.ndarray, c, r_major: float, r_minor: float, tilt_x: float = 0.22) -> np.ndarray:
    """Upright torus in the XY plane (halo behind head), optionally tilted slightly back."""
    q = p - np.asarray(c, dtype=np.float32)[None, :]
    if tilt_x != 0.0:
        ct, st = math.cos(tilt_x), math.sin(tilt_x)
        y = q[:, 1] * ct - q[:, 2] * st
        z = q[:, 1] * st + q[:, 2] * ct
        q = np.stack((q[:, 0], y, z), axis=1)
    xy = np.sqrt(q[:, 0] ** 2 + q[:, 1] ** 2) - r_major
    return np.sqrt(xy * xy + q[:, 2] ** 2) - r_minor


def _sculpt_shade_hex_array(
    base_rgb: np.ndarray,
    normals: np.ndarray,
    *,
    rim_rgb=(180, 220, 255),
    emissive: float = 0.0,
) -> list[str]:
    """Per-point 3-point studio lighting tuned to work cleanly with visual_director."""
    key = np.asarray([0.42, 0.70, 0.58], dtype=np.float32)
    key /= np.linalg.norm(key)
    fill = np.asarray([-0.65, 0.25, 0.72], dtype=np.float32)
    fill /= np.linalg.norm(fill)
    view = np.asarray([0.0, 0.12, 0.99], dtype=np.float32)

    ndotl = np.clip(normals @ key, 0.0, 1.0)
    ndotf = np.clip(normals @ fill, 0.0, 1.0)
    hemi = 0.5 + 0.5 * np.clip(normals[:, 1], -1.0, 1.0)
    half_v = key + view
    half_v /= np.linalg.norm(half_v)
    spec = np.clip(normals @ half_v, 0.0, 1.0) ** 16.0
    fresnel = (1.0 - np.clip(np.abs(normals @ view), 0.0, 1.0)) ** 2.4

    lit = (0.54 + 0.36 * ndotl + 0.14 * ndotf + 0.12 * hemi + emissive)[:, None]
    rim = np.asarray(rim_rgb, dtype=np.float32)[None, :]
    rgb = base_rgb.astype(np.float32) * lit + spec[:, None] * np.array([[65.0, 65.0, 72.0]], np.float32) + fresnel[:, None] * rim * 0.36
    rgb_i = np.clip(rgb, 0, 255).astype(np.int32)
    return [f"#{rv:02x}{gv:02x}{bv:02x}" for rv, gv, bv in rgb_i]


def _sculpt_shade_hex(
    base_rgb: tuple[int, int, int],
    normals: np.ndarray,
    *,
    rim_rgb=(180, 220, 255),
    emissive: float = 0.0,
) -> list[str]:
    arr = np.broadcast_to(np.asarray(base_rgb, dtype=np.float32)[None, :], (len(normals), 3))
    return _sculpt_shade_hex_array(arr, normals, rim_rgb=rim_rgb, emissive=emissive)


def _extract_sdf_surface(sdf_fn, bounds_min, bounds_max, res_xyz, *, band=0.20):
    """Extract dense 3D surface points & exact finite-difference normals from an SDF."""
    xs = np.linspace(bounds_min[0], bounds_max[0], res_xyz[0], dtype=np.float32)
    ys = np.linspace(bounds_min[1], bounds_max[1], res_xyz[1], dtype=np.float32)
    zs = np.linspace(bounds_min[2], bounds_max[2], res_xyz[2], dtype=np.float32)
    gx, gy, gz = np.meshgrid(xs, ys, zs, indexing="ij")
    pts = np.stack((gx.ravel(), gy.ravel(), gz.ravel()), axis=1)
    d, part_ids = sdf_fn(pts)
    surf = np.abs(d) <= band
    pts, part_ids = pts[surf], part_ids[surf]

    eps = 0.12
    nx = sdf_fn(pts + np.array([[eps, 0, 0]], np.float32))[0] - sdf_fn(pts - np.array([[eps, 0, 0]], np.float32))[0]
    ny = sdf_fn(pts + np.array([[0, eps, 0]], np.float32))[0] - sdf_fn(pts - np.array([[0, eps, 0]], np.float32))[0]
    nz = sdf_fn(pts + np.array([[0, 0, eps]], np.float32))[0] - sdf_fn(pts - np.array([[0, 0, eps]], np.float32))[0]
    normals = np.stack((nx, ny, nz), axis=1)
    normals /= np.maximum(1e-5, np.linalg.norm(normals, axis=1, keepdims=True))
    return pts, normals, part_ids


@lru_cache(maxsize=1)
def _mahoraga_surface():
    def mahoraga_sdf(p: np.ndarray):
        d_chest = _sd_ellipsoid(p, (0.0, 12.8, 0.25), (2.75, 2.05, 1.75))
        d_pec_l = _sd_ellipsoid(p, (-1.25, 12.9, 1.25), (1.28, 1.02, 0.92))
        d_pec_r = _sd_ellipsoid(p, (1.25, 12.9, 1.25), (1.28, 1.02, 0.92))
        d_abs = _sd_capsule(p, (0.0, 7.8, 0.1), (0.0, 11.8, 0.35), 1.22, 1.95)
        d_neck = _sd_capsule(p, (0.0, 14.2, 0.15), (0.0, 15.9, 0.40), 0.95, 0.72)
        d_body = _smin(_smin(_smin(d_chest, d_pec_l, 0.55), d_pec_r, 0.55), d_abs, 0.75)
        d_body = _smin(d_body, d_neck, 0.45)

        d_head = _smin(
            _sd_ellipsoid(p, (0.0, 16.8, 0.45), (0.98, 1.28, 1.18)),
            _sd_capsule(p, (0.0, 17.0, 0.15), (0.0, 18.4, -1.9), 0.68, 0.22),
            0.38,
        )
        d_wings = _sd_capsule(p, (-0.75, 17.0, 0.35), (-4.4, 18.7, -1.0), 0.42, 0.08)
        d_wings = np.minimum(d_wings, _sd_capsule(p, (0.75, 17.0, 0.35), (4.4, 18.7, -1.0), 0.42, 0.08))
        d_wings = np.minimum(d_wings, _sd_capsule(p, (-0.75, 16.2, 0.35), (-3.5, 16.5, -0.8), 0.34, 0.07))
        d_wings = np.minimum(d_wings, _sd_capsule(p, (0.75, 16.2, 0.35), (3.5, 16.5, -0.8), 0.34, 0.07))
        d_head = _smin(d_head, d_wings, 0.20)

        d_arm_l = _smin(
            _sd_ellipsoid(p, (-3.25, 13.5, 0.2), (1.32, 1.25, 1.22)),
            _sd_capsule(p, (-3.25, 13.3, 0.2), (-5.0, 11.1, 1.3), 0.96, 0.78),
            0.45,
        )
        d_arm_l = _smin(d_arm_l, _sd_capsule(p, (-5.0, 11.1, 1.3), (-3.8, 12.1, 3.9), 0.80, 0.65), 0.40)
        d_arm_r = _smin(
            _sd_ellipsoid(p, (3.25, 13.5, 0.1), (1.32, 1.25, 1.22)),
            _sd_capsule(p, (3.25, 13.3, 0.1), (5.1, 10.1, 0.7), 0.96, 0.80),
            0.45,
        )
        d_arm_r = _smin(d_arm_r, _sd_capsule(p, (5.1, 10.1, 0.7), (5.9, 7.2, 2.0), 0.82, 0.66), 0.40)
        d_body = _smin(_smin(d_body, d_arm_l, 0.48), d_arm_r, 0.48)

        d_pants = _smin(
            _sd_ellipsoid(p, (0.0, 7.1, 0.0), (1.95, 1.35, 1.55)),
            _sd_capsule(p, (-1.25, 6.9, 0.0), (-2.65, 3.3, 1.1), 1.25, 0.95),
            0.48,
        )
        d_pants = _smin(d_pants, _sd_capsule(p, (1.25, 6.9, 0.0), (2.45, 3.1, -0.7), 1.25, 0.95), 0.48)
        d_shins = np.minimum(
            _sd_capsule(p, (-2.65, 3.3, 1.1), (-2.95, 0.2, 1.4), 0.86, 0.58),
            _sd_capsule(p, (2.45, 3.1, -0.7), (2.85, 0.2, -0.35), 0.86, 0.58),
        )
        d_blade = _sd_capsule(p, (5.7, 7.6, 1.9), (10.9, 2.2, 4.4), 0.62, 0.10)

        wc = (0.0, 20.8, -2.0)
        tilt = 0.18
        d_wheel = _sd_torus_xy(p, wc, 3.1, 0.28, tilt_x=tilt)
        ct, st = math.cos(tilt), math.sin(tilt)
        for sp in range(8):
            a = math.tau * sp / 8.0
            ca, sa = math.cos(a), math.sin(a)
            tip = (wc[0] + 4.05 * ca, wc[1] + 4.05 * sa * ct, wc[2] + 4.05 * sa * st)
            d_wheel = np.minimum(d_wheel, _sd_capsule(p, wc, tip, 0.16, 0.15))
            d_wheel = np.minimum(d_wheel, _sd_ellipsoid(p, tip, (0.40, 0.40, 0.40)))

        stack = np.stack((d_body, d_head, d_pants, d_shins, d_blade, d_wheel), axis=1)
        part_ids = np.argmin(stack, axis=1)
        return np.min(stack, axis=1), part_ids

    pts, normals, pids = _extract_sdf_surface(
        mahoraga_sdf, (-6.8, -0.4, -5.0), (11.5, 25.4, 5.2), (62, 82, 36), band=0.19
    )
    # Only read-only rest geometry is reused by live actors.
    for array in (pts, normals, pids):
        array.setflags(write=False)
    return pts, normals, pids


def add_sculpted_sdf_mahoraga(
    builder,
    ground_fn,
    x=world_boss.ARENA_CENTER[0],
    z=world_boss.ARENA_CENTER[1],
    identifier="mahoraga-sdf",
):
    """ZBrush-grade Smooth-SDF Sculpted Mahoraga in heroic dynamic combat pose (~6,500+ surface voxels)."""
    start, base, parts = len(builder.glyphs), ground_fn(x, z), defaultdict(list)

    pts, normals, pids = _mahoraga_surface()

    part_meta = {
        0: ("mahoraga-torso", (226, 234, 246), (175, 218, 255), 0.0),
        1: ("mahoraga-head", (242, 247, 255), (205, 232, 255), 0.06),
        2: ("mahoraga-pants", (48, 54, 74), (115, 138, 185), 0.0),
        3: ("mahoraga-leg-left", (208, 220, 236), (165, 205, 248), 0.0),
        4: ("mahoraga-blade", (255, 220, 112), (255, 250, 210), 0.25),
        5: ("mahoraga-wheel", (255, 212, 84), (255, 246, 185), 0.30),
    }
    density_chars = " .:-=+*#%@"
    for pid, (pname, rgb, rim, emissive) in part_meta.items():
        mask = pids == pid
        if not np.any(mask):
            continue
        sub_pts, sub_norm = pts[mask], normals[mask]
        colors = _sculpt_shade_hex(rgb, sub_norm, rim_rgb=rim, emissive=emissive)
        key_lit = np.clip(sub_norm @ np.array([0.42, 0.70, 0.58], np.float32), 0.0, 1.0)
        for i in range(len(sub_pts)):
            ch = density_chars[min(9, max(4, int(key_lit[i] * 6) + 4))]
            if pid == 5:
                ch = "O" if i % 4 == 0 else "="
            elif pid == 4:
                ch = "/" if i % 2 == 0 else "|"
            world_boss._add_glyph(
                builder,
                parts,
                (x + float(sub_pts[i, 0]), base + float(sub_pts[i, 1]), z + float(sub_pts[i, 2])),
                (float(sub_norm[i, 0]), float(sub_norm[i, 1]), float(sub_norm[i, 2])),
                ch,
                colors[i],
                pname,
            )

    return world_boss._make_boss_actor(
        builder, start, base, x, z, "mahoraga", identifier,
        1200.0, 420.0, 1.25, 9.5, (1.0, 0.0), 3.2, parts,
    )


# ---------------------------------------------------------------------------
# Texture & Material helpers (.mtl + embedded glTF textures)
# ---------------------------------------------------------------------------

def _load_image_rgb_array(source) -> np.ndarray | None:
    """Load a texture file path or raw PNG/JPEG bytes into an (H, W, 3) uint8 array."""
    if _PILImage is None:
        return None
    try:
        if isinstance(source, (bytes, bytearray, memoryview)):
            img = _PILImage.open(io.BytesIO(bytes(source)))
        else:
            img = _PILImage.open(Path(source))
        return np.asarray(img.convert("RGB"), dtype=np.uint8)
    except Exception:
        return None


def _sample_texture_uv(tex_rgb: np.ndarray, uvs: np.ndarray, flip_v: bool = True) -> np.ndarray:
    """Bilinear-nearest UV texture lookup for (N, 2) UV coordinates -> (N, 3) uint8 RGB."""
    h, w, _ = tex_rgb.shape
    u = np.mod(uvs[:, 0], 1.0)
    v = np.mod(uvs[:, 1], 1.0)
    if flip_v:
        v = 1.0 - v
    px = np.clip((u * (w - 1)).astype(np.int32), 0, w - 1)
    py = np.clip((v * (h - 1)).astype(np.int32), 0, h - 1)
    return tex_rgb[py, px]


def _parse_mtl_file(mtl_path: Path) -> dict[str, dict]:
    """Parse Wavefront .mtl material library for Kd diffuse colors and map_Kd textures."""
    materials: dict[str, dict] = {}
    if not mtl_path.exists():
        return materials
    cur_name = None
    for raw in mtl_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("newmtl "):
            cur_name = line.split(maxsplit=1)[1].strip()
            materials[cur_name] = {"kd": None, "tex": None}
        elif cur_name is not None and line.startswith("Kd "):
            parts = line.split()
            if len(parts) >= 4:
                kd = tuple(int(max(0, min(255, round(float(parts[k]) * 255.0)))) for k in (1, 2, 3))
                materials[cur_name]["kd"] = kd
        elif cur_name is not None and line.startswith("map_Kd "):
            # Take last token to skip optional -bm / -s flags
            tex_rel = line.split()[-1].strip().strip('"')
            tex_path = (mtl_path.parent / tex_rel).resolve()
            if tex_path.exists():
                materials[cur_name]["tex"] = _load_image_rgb_array(tex_path)
    return materials


# ---------------------------------------------------------------------------
# Unified Triangle-Mesh Sampling -> MonsterActor
# ---------------------------------------------------------------------------

def _compile_triangles_to_boss(
    tri_v0: np.ndarray,
    tri_v1: np.ndarray,
    tri_v2: np.ndarray,
    tri_groups: list[str],
    tri_rgb0: np.ndarray,
    tri_rgb1: np.ndarray,
    tri_rgb2: np.ndarray,
    *,
    tri_uv0: np.ndarray | None = None,
    tri_uv1: np.ndarray | None = None,
    tri_uv2: np.ndarray | None = None,
    tri_tex_ids: np.ndarray | None = None,
    textures: list[np.ndarray] | None = None,
    flip_v: bool = True,
    builder,
    ground_fn,
    preset: str,
    identifier: str,
    x: float,
    z: float,
    target_height: float,
    sample_count: int,
    hp: float,
    poise: float,
):
    """Area-weighted surface sampler that turns any colored/textured triangle soup into a Boss."""
    if len(tri_v0) == 0:
        raise ValueError("3D mesh contains no triangles")

    # Normalize model scale to target_height, centered at X=0, Z=0, standing on Y=0
    all_v = np.concatenate((tri_v0, tri_v1, tri_v2), axis=0)
    vmin = all_v.min(axis=0)
    vmax = all_v.max(axis=0)
    height = max(1e-4, float(vmax[1] - vmin[1]))
    scale = float(target_height) / height
    cx_m = float((vmin[0] + vmax[0]) * 0.5)
    cz_m = float((vmin[2] + vmax[2]) * 0.5)
    offset = np.array([cx_m, float(vmin[1]), cz_m], dtype=np.float32)

    v0 = (tri_v0 - offset) * scale
    v1 = (tri_v1 - offset) * scale
    v2 = (tri_v2 - offset) * scale

    cross = np.cross(v1 - v0, v2 - v0)
    areas = 0.5 * np.linalg.norm(cross, axis=1)
    area_sum = float(areas.sum())
    if area_sum <= 1e-8:
        raise ValueError("3D mesh has zero total surface area")
    probs = areas / area_sum
    f_normals = cross / np.maximum(1e-6, np.linalg.norm(cross, axis=1, keepdims=True))

    count = max(256, int(sample_count))
    rng = np.random.default_rng(42)
    chosen = rng.choice(len(v0), size=count, p=probs)
    u = rng.random(count).astype(np.float32)
    w = rng.random(count).astype(np.float32)
    flip = (u + w) > 1.0
    u[flip] = 1.0 - u[flip]
    w[flip] = 1.0 - w[flip]
    b0 = 1.0 - u - w

    s_pts = b0[:, None] * v0[chosen] + u[:, None] * v1[chosen] + w[:, None] * v2[chosen]
    s_nrm = f_normals[chosen]
    s_rgb = b0[:, None] * tri_rgb0[chosen] + u[:, None] * tri_rgb1[chosen] + w[:, None] * tri_rgb2[chosen]

    if (
        textures
        and tri_tex_ids is not None
        and tri_uv0 is not None
        and tri_uv1 is not None
        and tri_uv2 is not None
    ):
        s_uv = b0[:, None] * tri_uv0[chosen] + u[:, None] * tri_uv1[chosen] + w[:, None] * tri_uv2[chosen]
        s_tid = tri_tex_ids[chosen]
        for tid, tex_arr in enumerate(textures):
            mask = s_tid == tid
            if np.any(mask):
                tex_col = _sample_texture_uv(tex_arr, s_uv[mask], flip_v=flip_v).astype(np.float32)
                # Modulate texture by material tint (s_rgb / 255)
                s_rgb[mask] = np.clip(tex_col * (s_rgb[mask] / 255.0), 0.0, 255.0)

    colors = _sculpt_shade_hex_array(s_rgb, s_nrm)
    start, base, parts_map = len(builder.glyphs), ground_fn(x, z), defaultdict(list)
    chars = ".:-=+*#%@"
    lit = np.clip(s_nrm @ np.array([0.42, 0.70, 0.58], np.float32), 0.0, 1.0)
    for i in range(count):
        pname = tri_groups[int(chosen[i])]
        ch = chars[min(8, max(3, int(lit[i] * 5) + 3))]
        world_boss._add_glyph(
            builder,
            parts_map,
            (x + float(s_pts[i, 0]), base + float(s_pts[i, 1]), z + float(s_pts[i, 2])),
            (float(s_nrm[i, 0]), float(s_nrm[i, 1]), float(s_nrm[i, 2])),
            ch,
            colors[i],
            pname,
        )
    return world_boss._make_boss_actor(
        builder,
        start,
        base,
        x,
        z,
        preset,
        identifier,
        hp,
        poise,
        1.2,
        target_height * 0.5,
        (1.0, 0.0),
        3.5,
        parts_map,
    )


# ---------------------------------------------------------------------------
# Wavefront .OBJ (+ .MTL & UV Texture) Loader
# ---------------------------------------------------------------------------

def _parse_obj_index(tok: str, length: int) -> int:
    idx = int(tok)
    return idx - 1 if idx > 0 else length + idx


def load_obj_as_boss(
    obj_path,
    builder,
    ground_fn,
    *,
    preset="custom_mesh",
    identifier=None,
    x=world_boss.ARENA_CENTER[0],
    z=world_boss.ARENA_CENTER[1],
    target_height=18.0,
    sample_count=8000,
    base_rgb=(218, 228, 242),
    hp=1400.0,
    poise=450.0,
):
    """Compile a Wavefront .obj (+ optional .mtl / map_Kd texture) into an ASCII Boss."""
    path = Path(obj_path)
    verts, uvs = [], []
    materials: dict[str, dict] = {}
    textures: list[np.ndarray] = []
    tex_index_by_mtl: dict[str, int] = {}

    f_v, f_uv, f_groups, f_rgb, f_tid = [], [], [], [], []
    cur_group = f"{preset}-body"
    cur_mtl = None

    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("mtllib "):
            mtl_rel = line.split(maxsplit=1)[1].strip()
            parsed = _parse_mtl_file(path.parent / mtl_rel)
            for mname, mdata in parsed.items():
                materials[mname] = mdata
                if mdata["tex"] is not None:
                    tex_index_by_mtl[mname] = len(textures)
                    textures.append(mdata["tex"])
        elif line.startswith("usemtl "):
            cur_mtl = line.split(maxsplit=1)[1].strip()
        elif line.startswith(("g ", "o ")):
            cur_group = line.split(maxsplit=1)[1].strip() or cur_group
        elif line.startswith("v "):
            p = line.split()
            verts.append((float(p[1]), float(p[2]), float(p[3])))
        elif line.startswith("vt "):
            p = line.split()
            uvs.append((float(p[1]), float(p[2])))
        elif line.startswith("f "):
            toks = line.split()[1:]
            v_idx, uv_idx = [], []
            for tok in toks:
                pieces = tok.split("/")
                v_idx.append(_parse_obj_index(pieces[0], len(verts)))
                if len(pieces) >= 2 and pieces[1]:
                    uv_idx.append(_parse_obj_index(pieces[1], len(uvs)))
                else:
                    uv_idx.append(-1)
            mdata = materials.get(cur_mtl) if cur_mtl else None
            rgb = mdata["kd"] if (mdata and mdata["kd"] is not None) else base_rgb
            tid = tex_index_by_mtl.get(cur_mtl, -1) if cur_mtl else -1
            if tid >= 0 and mdata and mdata["kd"] is None:
                rgb = (255, 255, 255)
            for i in range(1, len(v_idx) - 1):
                f_v.append((v_idx[0], v_idx[i], v_idx[i + 1]))
                f_uv.append((uv_idx[0], uv_idx[i], uv_idx[i + 1]))
                f_groups.append(cur_group)
                f_rgb.append(rgb)
                f_tid.append(tid)

    if not verts or not f_v:
        raise ValueError(f"OBJ mesh has no geometry: {path}")

    v_arr = np.asarray(verts, dtype=np.float32)
    fv = np.asarray(f_v, dtype=np.int32)
    tri_rgb = np.asarray(f_rgb, dtype=np.float32)

    tri_uv0 = tri_uv1 = tri_uv2 = None
    if uvs and textures:
        uv_arr = np.asarray(uvs, dtype=np.float32)
        fuv = np.asarray(f_uv, dtype=np.int32)
        safe = np.maximum(fuv, 0)
        tri_uv0, tri_uv1, tri_uv2 = uv_arr[safe[:, 0]], uv_arr[safe[:, 1]], uv_arr[safe[:, 2]]
        has_uv = (fuv[:, 0] >= 0) & (fuv[:, 1] >= 0) & (fuv[:, 2] >= 0)
        tid_arr = np.where(has_uv, np.asarray(f_tid, dtype=np.int32), -1)
    else:
        tid_arr = None

    return _compile_triangles_to_boss(
        v_arr[fv[:, 0]], v_arr[fv[:, 1]], v_arr[fv[:, 2]],
        f_groups,
        tri_rgb, tri_rgb, tri_rgb,
        tri_uv0=tri_uv0, tri_uv1=tri_uv1, tri_uv2=tri_uv2,
        tri_tex_ids=tid_arr, textures=textures, flip_v=True,
        builder=builder, ground_fn=ground_fn,
        preset=preset, identifier=identifier or preset,
        x=x, z=z, target_height=target_height, sample_count=sample_count,
        hp=hp, poise=poise,
    )


# ---------------------------------------------------------------------------
# Pure-Python glTF 2.0 Binary (.GLB) Loader (with embedded textures!)
# ---------------------------------------------------------------------------

_GLTF_COMPONENT_DTYPE = {
    5120: np.int8,
    5121: np.uint8,
    5122: np.int16,
    5123: np.uint16,
    5125: np.uint32,
    5126: np.float32,
}
_GLTF_TYPE_COUNT = {
    "SCALAR": 1,
    "VEC2": 2,
    "VEC3": 3,
    "VEC4": 4,
    "MAT4": 16,
}


def _read_glb_chunks(glb_path: Path) -> tuple[dict, bytes]:
    raw = Path(glb_path).read_bytes()
    if len(raw) < 20 or raw[:4] != b"glTF":
        raise ValueError(f"Not a valid GLB file: {glb_path}")
    version, _total_len = struct.unpack_from("<II", raw, 4)
    if version != 2:
        raise ValueError(f"Unsupported glTF version {version}: {glb_path}")
    offset = 12
    gltf_json = None
    bin_blob = b""
    while offset + 8 <= len(raw):
        chunk_len, chunk_type = struct.unpack_from("<II", raw, offset)
        offset += 8
        chunk_data = raw[offset : offset + chunk_len]
        offset += chunk_len
        if chunk_type == 0x4E4F534A:  # JSON
            gltf_json = json.loads(chunk_data.decode("utf-8"))
        elif chunk_type == 0x004E4942:  # BIN
            bin_blob = chunk_data
    if gltf_json is None:
        raise ValueError(f"GLB missing JSON chunk: {glb_path}")
    return gltf_json, bin_blob


def _read_gltf_accessor(gltf: dict, bin_blob: bytes, accessor_idx: int) -> np.ndarray:
    acc = gltf["accessors"][accessor_idx]
    bv = gltf["bufferViews"][acc["bufferView"]]
    dtype = np.dtype(_GLTF_COMPONENT_DTYPE[acc["componentType"]])
    num_comp = _GLTF_TYPE_COUNT[acc["type"]]
    count = int(acc["count"])
    byte_offset = int(bv.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
    byte_stride = int(bv.get("byteStride", 0))
    elem_bytes = dtype.itemsize * num_comp
    if byte_stride in (0, elem_bytes):
        arr = np.frombuffer(bin_blob, dtype=dtype, count=count * num_comp, offset=byte_offset)
        return arr.reshape((count, num_comp)) if num_comp > 1 else arr.copy()
    out = np.empty((count, num_comp), dtype=dtype)
    for i in range(count):
        off = byte_offset + i * byte_stride
        out[i] = np.frombuffer(bin_blob, dtype=dtype, count=num_comp, offset=off)
    return out[:, 0] if num_comp == 1 else out


def _node_local_matrix(node: dict) -> np.ndarray:
    if "matrix" in node:
        return np.asarray(node["matrix"], dtype=np.float32).reshape((4, 4)).T
    t = np.asarray(node.get("translation", (0.0, 0.0, 0.0)), dtype=np.float32)
    s = np.asarray(node.get("scale", (1.0, 1.0, 1.0)), dtype=np.float32)
    qx, qy, qz, qw = (float(v) for v in node.get("rotation", (0.0, 0.0, 0.0, 1.0)))
    rot = np.array([
        [1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy - qz * qw), 2 * (qx * qz + qy * qw), 0.0],
        [2 * (qx * qy + qz * qw), 1 - 2 * (qx * qx + qz * qz), 2 * (qy * qz - qx * qw), 0.0],
        [2 * (qx * qz - qy * qw), 2 * (qy * qz + qx * qw), 1 - 2 * (qx * qx + qy * qy), 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ], dtype=np.float32)
    mat = np.eye(4, dtype=np.float32)
    mat[:3, :3] = rot[:3, :3] * s[None, :]
    mat[:3, 3] = t
    return mat


def load_glb_as_boss(
    glb_path,
    builder,
    ground_fn,
    *,
    preset="custom_mesh",
    identifier=None,
    x=world_boss.ARENA_CENTER[0],
    z=world_boss.ARENA_CENTER[1],
    target_height=18.0,
    sample_count=8000,
    base_rgb=(218, 228, 242),
    hp=1400.0,
    poise=450.0,
):
    """Compile ANY glTF 2.0 binary (.glb) from Blender / Tripo3D / Meshy into an ASCII Boss."""
    gltf, bin_blob = _read_glb_chunks(Path(glb_path))
    nodes = gltf.get("nodes", [])
    meshes = gltf.get("meshes", [])
    materials = gltf.get("materials", [])
    textures_meta = gltf.get("textures", [])
    images_meta = gltf.get("images", [])
    buffer_views = gltf.get("bufferViews", [])

    # Decode embedded textures once
    decoded_images: dict[int, int] = {}
    textures: list[np.ndarray] = []
    for img_idx, img_info in enumerate(images_meta):
        if "bufferView" in img_info:
            bv = buffer_views[img_info["bufferView"]]
            off = int(bv.get("byteOffset", 0))
            length = int(bv["byteLength"])
            arr = _load_image_rgb_array(bin_blob[off : off + length])
            if arr is not None:
                decoded_images[img_idx] = len(textures)
                textures.append(arr)

    # Traverse scene graph to collect world transforms for every mesh node
    world_mats: list[tuple[int, str, np.ndarray]] = []
    scenes = gltf.get("scenes", [])
    root_nodes = scenes[gltf.get("scene", 0)].get("nodes", []) if scenes else list(range(len(nodes)))

    def _walk(node_idx: int, parent_mat: np.ndarray):
        node = nodes[node_idx]
        cur_mat = parent_mat @ _node_local_matrix(node)
        if "mesh" in node:
            m_idx = int(node["mesh"])
            gname = str(node.get("name") or meshes[m_idx].get("name") or f"{preset}-part-{m_idx}")
            world_mats.append((m_idx, gname, cur_mat))
        for child in node.get("children", ()):
            _walk(int(child), cur_mat)

    if root_nodes:
        for rn in root_nodes:
            _walk(int(rn), np.eye(4, dtype=np.float32))
    else:
        for m_idx, m in enumerate(meshes):
            world_mats.append((m_idx, str(m.get("name") or f"{preset}-part-{m_idx}"), np.eye(4, dtype=np.float32)))

    v0_list, v1_list, v2_list = [], [], []
    rgb0_list, rgb1_list, rgb2_list = [], [], []
    uv0_list, uv1_list, uv2_list = [], [], []
    tid_list, grp_list = [], []

    for m_idx, gname, mat in world_mats:
        mesh = meshes[m_idx]
        for prim in mesh.get("primitives", ()):
            if prim.get("mode", 4) != 4:
                continue  # Only TRIANGLES
            attrs = prim.get("attributes", {})
            if "POSITION" not in attrs:
                continue
            pos = _read_gltf_accessor(gltf, bin_blob, int(attrs["POSITION"])).astype(np.float32)
            # Apply node world transform
            pos_h = np.concatenate((pos, np.ones((len(pos), 1), dtype=np.float32)), axis=1)
            pos_w = (pos_h @ mat.T)[:, :3]

            if "indices" in prim:
                idx = _read_gltf_accessor(gltf, bin_blob, int(prim["indices"])).astype(np.int32).ravel()
            else:
                idx = np.arange(len(pos_w), dtype=np.int32)
            n_tri = len(idx) // 3
            if n_tri <= 0:
                continue
            tri = idx[: n_tri * 3].reshape((n_tri, 3))

            # Resolve PBR baseColorFactor & embedded baseColorTexture
            mat_rgb = np.asarray(base_rgb, dtype=np.float32)
            tid = -1
            if "material" in prim and int(prim["material"]) < len(materials):
                pbr = materials[int(prim["material"])].get("pbrMetallicRoughness", {})
                if "baseColorFactor" in pbr:
                    bcf = pbr["baseColorFactor"]
                    mat_rgb = np.array([bcf[0] * 255.0, bcf[1] * 255.0, bcf[2] * 255.0], dtype=np.float32)
                elif "baseColorTexture" in pbr:
                    mat_rgb = np.array([255.0, 255.0, 255.0], dtype=np.float32)
                if "baseColorTexture" in pbr:
                    tex_idx = int(pbr["baseColorTexture"]["index"])
                    if tex_idx < len(textures_meta):
                        src_img = textures_meta[tex_idx].get("source")
                        if src_img in decoded_images:
                            tid = decoded_images[src_img]

            if "COLOR_0" in attrs:
                vc = _read_gltf_accessor(gltf, bin_blob, int(attrs["COLOR_0"])).astype(np.float32)[:, :3]
                if vc.max() <= 1.05:
                    vc = vc * 255.0
                c0, c1, c2 = vc[tri[:, 0]], vc[tri[:, 1]], vc[tri[:, 2]]
            else:
                c0 = np.broadcast_to(mat_rgb[None, :], (n_tri, 3)).copy()
                c1, c2 = c0.copy(), c0.copy()

            if "TEXCOORD_0" in attrs and tid >= 0:
                uv = _read_gltf_accessor(gltf, bin_blob, int(attrs["TEXCOORD_0"])).astype(np.float32)[:, :2]
                u0, u1, u2 = uv[tri[:, 0]], uv[tri[:, 1]], uv[tri[:, 2]]
                t_arr = np.full(n_tri, tid, dtype=np.int32)
            else:
                u0 = np.zeros((n_tri, 2), dtype=np.float32)
                u1, u2 = u0, u0
                t_arr = np.full(n_tri, -1, dtype=np.int32)

            v0_list.append(pos_w[tri[:, 0]])
            v1_list.append(pos_w[tri[:, 1]])
            v2_list.append(pos_w[tri[:, 2]])
            rgb0_list.append(c0)
            rgb1_list.append(c1)
            rgb2_list.append(c2)
            uv0_list.append(u0)
            uv1_list.append(u1)
            uv2_list.append(u2)
            tid_list.append(t_arr)
            grp_list.extend([gname] * n_tri)

    if not v0_list:
        raise ValueError(f"GLB mesh has no triangle geometry: {glb_path}")

    return _compile_triangles_to_boss(
        np.concatenate(v0_list, axis=0),
        np.concatenate(v1_list, axis=0),
        np.concatenate(v2_list, axis=0),
        grp_list,
        np.concatenate(rgb0_list, axis=0),
        np.concatenate(rgb1_list, axis=0),
        np.concatenate(rgb2_list, axis=0),
        tri_uv0=np.concatenate(uv0_list, axis=0),
        tri_uv1=np.concatenate(uv1_list, axis=0),
        tri_uv2=np.concatenate(uv2_list, axis=0),
        tri_tex_ids=np.concatenate(tid_list, axis=0),
        textures=textures,
        flip_v=False,  # glTF 2.0 UV origin is top-left
        builder=builder,
        ground_fn=ground_fn,
        preset=preset,
        identifier=identifier or preset,
        x=x,
        z=z,
        target_height=target_height,
        sample_count=sample_count,
        hp=hp,
        poise=poise,
    )


# ---------------------------------------------------------------------------
# Unified Mesh Dispatcher + Directory Auto-Discovery
# ---------------------------------------------------------------------------

def load_mesh_as_boss(mesh_path, builder, ground_fn, **kwargs):
    """Load either .obj (+ .mtl/texture) or .glb (glTF 2.0) as an ASCII Boss MonsterActor."""
    path = Path(mesh_path)
    suffix = path.suffix.lower()
    if suffix == ".obj":
        return load_obj_as_boss(path, builder, ground_fn, **kwargs)
    if suffix == ".glb":
        return load_glb_as_boss(path, builder, ground_fn, **kwargs)
    raise ValueError(f"Unsupported 3D mesh format {suffix!r}; expected .obj or .glb")


def inspect_mesh(mesh_path) -> dict:
    """Quickly validate and summarize a .obj or .glb file for monster_console.pyw."""
    path = Path(mesh_path)
    if not path.exists():
        raise FileNotFoundError(f"Mesh file not found: {path}")

    class _DummyGlyph:
        __slots__ = ("position", "normal", "char", "color", "part")
        def __init__(self, pos, normal, char, color, part):
            self.position, self.normal, self.char, self.color, self.part = pos, normal, char, color, part

    class _DummyBuilder:
        def __init__(self):
            self.glyphs = []

        def add(self, pos, normal, char, color, part):
            self.glyphs.append(_DummyGlyph(pos, normal, char, color, part))

    dummy = _DummyBuilder()
    actor = load_mesh_as_boss(path, dummy, lambda _x, _z: 0.0, preset=f"mesh:{path.stem}", sample_count=1024)
    return {
        "name": path.stem,
        "format": path.suffix.lower(),
        "path": str(path),
        "parts": sorted(actor.part_glyphs.keys()),
        "preview_voxels": len(dummy.glyphs),
    }


def discover_mesh_bosses(bosses_dir) -> dict[str, MeshBossSpec]:
    """Scan engine/data/bosses/ for *.obj and *.glb files and register them as Boss presets."""
    directory = Path(bosses_dir)
    if not directory.exists():
        return {}
    discovered: dict[str, MeshBossSpec] = {}
    for path in sorted(directory.iterdir()):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_MESH_SUFFIXES:
            continue
        stem = path.stem
        preset = f"mesh:{stem}"
        meta_path = path.with_suffix(".meta.json")
        meta = {}
        if meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                meta = {}
        rgb = meta.get("base_rgb", (218, 228, 242))
        spec = MeshBossSpec(
            preset=preset,
            display_name=str(meta.get("display_name") or f"3D模型 · {stem}"),
            mesh_path=path.resolve(),
            hp=float(meta.get("hp", 1400.0)),
            poise=float(meta.get("poise", 450.0)),
            target_height=float(meta.get("target_height", 18.0)),
            sample_count=int(meta.get("sample_count", 8000)),
            base_rgb=(int(rgb[0]), int(rgb[1]), int(rgb[2])),
        )
        MESH_BOSS_REGISTRY[preset] = spec
        world_runtime.register_boss_preset(preset, spec.hp)
        discovered[preset] = spec
    return discovered


def build_registered_mesh_boss(preset: str, builder, ground_fn, x: float, z: float, *, identifier: str | None = None):
    """Instantiate a Boss discovered from engine/data/bosses/*.obj|*.glb."""
    spec = MESH_BOSS_REGISTRY[preset]
    return load_mesh_as_boss(
        spec.mesh_path,
        builder,
        ground_fn,
        preset=spec.preset,
        identifier=identifier or spec.preset,
        x=x,
        z=z,
        target_height=spec.target_height,
        sample_count=spec.sample_count,
        base_rgb=spec.base_rgb,
        hp=spec.hp,
        poise=spec.poise,
    )
