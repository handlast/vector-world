"""3D asset (.glb, .obj, .vox) to multi-scale Vector World voxelizer.

Converts artist-authored 3D meshes (.glb with PBR baseColor/emissive textures,
.obj) and MagicaVoxel (.vox) models into Vector World multi-scale voxel arrays
with automatic 8-tier (0.02m..2.56m) classification, Shibuya material-ID
mapping, and per-voxel VEC1 actor scale-byte packing.
"""

from __future__ import annotations

from dataclasses import dataclass
import io
import json
from pathlib import Path
import struct
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

if __package__:
    from .smart_cloth_physics import (ClothVoxelSolver, SmartClothResult, bake_soft_material_shading, detect_cloth_voxels_smart)
else:
    from smart_cloth_physics import (ClothVoxelSolver, SmartClothResult, bake_soft_material_shading, detect_cloth_voxels_smart)

if __package__:
    from .voxel_scale_tiers import ACTOR_MAX_SCALE, nearest_tier
else:
    from voxel_scale_tiers import ACTOR_MAX_SCALE, nearest_tier


# Standard MagicaVoxel default 256-color palette (used when a .vox omits RGBA chunk).
_MAGICAVOXEL_DEFAULT_PALETTE_HEX = [
    0x00000000, 0xFFFFFFFF, 0xFFCCFFFF, 0xFF99FFFF, 0xFF66FFFF, 0xFF33FFFF, 0xFF00FFFF, 0xFFFFCCFF,
    0xFFCCCCFF, 0xFF99CCFF, 0xFF66CCFF, 0xFF33CCFF, 0xFF00CCFF, 0xFFFF99FF, 0xFFCC99FF, 0xFF9999FF,
    0xFF6699FF, 0xFF3399FF, 0xFF0099FF, 0xFFFF66FF, 0xFFCC66FF, 0xFF9966FF, 0xFF6666FF, 0xFF3366FF,
    0xFF0066FF, 0xFFFF33FF, 0xFFCC33FF, 0xFF9933FF, 0xFF6633FF, 0xFF3333FF, 0xFF0033FF, 0xFFFF00FF,
    0xFFCC00FF, 0xFF9900FF, 0xFF6600FF, 0xFF3300FF, 0xFF0000FF, 0xFFFFFFCC, 0xFFCCFFCC, 0xFF99FFCC,
    0xFF66FFCC, 0xFF33FFCC, 0xFF00FFCC, 0xFFFFCCCC, 0xFFCCCCCC, 0xFF99CCCC, 0xFF66CCCC, 0xFF33CCCC,
    0xFF00CCCC, 0xFFFF99CC, 0xFFCC99CC, 0xFF9999CC, 0xFF6699CC, 0xFF3399CC, 0xFF0099CC, 0xFFFF66CC,
    0xFFCC66CC, 0xFF9966CC, 0xFF6666CC, 0xFF3366CC, 0xFF0066CC, 0xFFFF33CC, 0xFFCC33CC, 0xFF9933CC,
    0xFF6633CC, 0xFF3333CC, 0xFF0033CC, 0xFFFF00CC, 0xFFCC00CC, 0xFF9900CC, 0xFF6600CC, 0xFF3300CC,
    0xFF0000CC, 0xFFFFFF99, 0xFFCCFF99, 0xFF99FF99, 0xFF66FF99, 0xFF33FF99, 0xFF00FF99, 0xFFFFCC99,
    0xFFCCCC99, 0xFF99CC99, 0xFF66CC99, 0xFF33CC99, 0xFF00CC99, 0xFFFF9999, 0xFFCC9999, 0xFF999999,
    0xFF669999, 0xFF339999, 0xFF009999, 0xFFFF6699, 0xFFCC6699, 0xFF996699, 0xFF666699, 0xFF336699,
    0xFF006699, 0xFFFF3399, 0xFFCC3399, 0xFF993399, 0xFF663399, 0xFF333399, 0xFF003399, 0xFFFF0099,
    0xFFCC0099, 0xFF990099, 0xFF660099, 0xFF330099, 0xFF000099, 0xFFFFFF66, 0xFFCCFF66, 0xFF99FF66,
    0xFF66FF66, 0xFF33FF66, 0xFF00FF66, 0xFFFFCC66, 0xFFCCCC66, 0xFF99CC66, 0xFF66CC66, 0xFF33CC66,
    0xFF00CC66, 0xFFFF9966, 0xFFCC9966, 0xFF999966, 0xFF669966, 0xFF339966, 0xFF009966, 0xFFFF6666,
    0xFFCC6666, 0xFF996666, 0xFF666666, 0xFF336666, 0xFF006666, 0xFFFF3366, 0xFFCC3366, 0xFF993366,
    0xFF663366, 0xFF333366, 0xFF003366, 0xFFFF0066, 0xFFCC0066, 0xFF990066, 0xFF660066, 0xFF330066,
    0xFF000066, 0xFFFFFF33, 0xFFCCFF33, 0xFF99FF33, 0xFF66FF33, 0xFF33FF33, 0xFF00FF33, 0xFFFFCC33,
    0xFFCCCC33, 0xFF99CC33, 0xFF66CC33, 0xFF33CC33, 0xFF00CC33, 0xFFFF9933, 0xFFCC9933, 0xFF999933,
    0xFF669933, 0xFF339933, 0xFF009933, 0xFFFF6633, 0xFFCC6633, 0xFF996633, 0xFF666633, 0xFF336633,
    0xFF006633, 0xFFFF3333, 0xFFCC3333, 0xFF993333, 0xFF663333, 0xFF333333, 0xFF003333, 0xFFFF0033,
    0xFFCC0033, 0xFF990033, 0xFF660033, 0xFF330033, 0xFF000033, 0xFFFFFF00, 0xFFCCFF00, 0xFF99FF00,
    0xFF66FF00, 0xFF33FF00, 0xFF00FF00, 0xFFFFCC00, 0xFFCCCC00, 0xFF99CC00, 0xFF66CC00, 0xFF33CC00,
    0xFF00CC00, 0xFFFF9900, 0xFFCC9900, 0xFF999900, 0xFF669900, 0xFF339900, 0xFF009900, 0xFFFF6600,
    0xFFCC6600, 0xFF996600, 0xFF666600, 0xFF336600, 0xFF006600, 0xFFFF3300, 0xFFCC3300, 0xFF993300,
    0xFF663300, 0xFF333300, 0xFF003300, 0xFFFF0000, 0xFFCC0000, 0xFF990000, 0xFF660000, 0xFF330000,
    0xFF0000EE, 0xFF0000DD, 0xFF0000BB, 0xFF0000AA, 0xFF000088, 0xFF000077, 0xFF000055, 0xFF000044,
    0xFF000022, 0xFF000011, 0xFF00EE00, 0xFF00DD00, 0xFF00BB00, 0xFF00AA00, 0xFF008800, 0xFF007700,
    0xFF005500, 0xFF004400, 0xFF002200, 0xFF001100, 0xFFEE0000, 0xFFDD0000, 0xFFBB0000, 0xFFAA0000,
    0xFF880000, 0xFF770000, 0xFF550000, 0xFF440000, 0xFF220000, 0xFF110000, 0xFFEEEEEE, 0xFFDDDDDD,
    0xFFBBBBBB, 0xFFAAAAAA, 0xFF888888, 0xFF777777, 0xFF555555, 0xFF444444, 0xFF222222, 0xFF111111,
]


def classify_voxel_materials_128(
    colors: np.ndarray,
    emissive: np.ndarray,
) -> np.ndarray:
    """Map voxel RGB + emissive arrays onto Shibuya 128-material IDs (uint16).

    Emissive voxels route into neon/ember slots (16..23, 116); metallic/dark
    neutral tones route into structural steel / aluminum / titanium (24..31);
    foliage/wood/brick tones route into nature/timber/brick (48..63); remaining
    matte tones route into ceramic/concrete (0..7, 40..47).
    """
    n = len(colors)
    mat_ids = np.full(n, 40, dtype=np.uint16)  # ceramic_0 clean matte default
    if n == 0:
        return mat_ids

    r = colors[:, 0]
    g = colors[:, 1]
    b = colors[:, 2]
    max_c = np.maximum(np.maximum(r, g), b)
    min_c = np.minimum(np.minimum(r, g), b)
    sat = np.where(max_c > 1e-4, (max_c - min_c) / np.maximum(max_c, 1e-4), 0.0)
    luma = 0.2126 * r + 0.7152 * g + 0.0722 * b

    # Neutral tones -> dark asphalt/steel/titanium/concrete/ceramic
    neutral = sat < 0.16
    mat_ids = np.where(neutral & (luma < 0.18), 32, mat_ids)    # asphalt/dark matte
    mat_ids = np.where(neutral & (luma >= 0.18) & (luma < 0.42), 24, mat_ids)  # structural_steel
    mat_ids = np.where(neutral & (luma >= 0.42) & (luma < 0.72), 27, mat_ids)  # aluminum_a
    mat_ids = np.where(neutral & (luma >= 0.72), 40, mat_ids)   # ceramic_0

    # Chromatic non-emissive tones -> foliage, timber/bronze, brick, glass/blue
    green_dom = (~neutral) & (g > r * 1.12) & (g > b * 1.12)
    warm_wood = (~neutral) & (r > b * 1.35) & (g >= b * 1.05) & (luma < 0.65)
    red_brick = (~neutral) & (r > g * 1.35) & (r > b * 1.35)
    blue_cool = (~neutral) & (b > r * 1.18) & (b > g * 1.02)

    mat_ids = np.where(green_dom, 56, mat_ids)   # foliage_deep
    mat_ids = np.where(warm_wood, 52, mat_ids)   # timber_louver
    mat_ids = np.where(red_brick, 48, mat_ids)   # brick_0
    mat_ids = np.where(blue_cool, 28, mat_ids)   # titanium_b / cool metal

    # Emissive voxels take top priority -> Neon & Ember families
    e_max = emissive.max(axis=1)
    is_emis = e_max > 0.15
    if np.any(is_emis):
        er, eg, eb = emissive[:, 0], emissive[:, 1], emissive[:, 2]
        cyan_e = is_emis & (eg > 0.25) & (eb > 0.25) & (er < np.maximum(eg, eb) * 0.85)
        blue_e = is_emis & (~cyan_e) & (eb >= er) & (eb >= eg)
        mag_e = is_emis & (er > 0.25) & (eb > 0.25) & (eg < np.minimum(er, eb) * 0.75)
        warm_e = is_emis & (~cyan_e) & (~blue_e) & (~mag_e)

        mat_ids = np.where(warm_e, 18, mat_ids)   # neon_warm
        mat_ids = np.where(blue_e, 19, mat_ids)   # neon_blue
        mat_ids = np.where(mag_e, 17, mat_ids)    # neon_magenta
        mat_ids = np.where(cyan_e, 16, mat_ids)   # neon_cyan

    return mat_ids.astype(np.uint16, copy=False)


DEFAULT_CLOTH_KEYWORDS: Tuple[str, ...] = (
    "cloth", "cape", "cloak", "coat", "haori", "kimono", "robe", "skirt",
    "sleeve", "scarf", "ribbon", "tie", "tail", "fabric", "mantle",
    "sash", "blindfold", "drape", "tassel", "banner", "flag",
)


def _is_cloth_name(text: str, keywords: Tuple[str, ...] = DEFAULT_CLOTH_KEYWORDS) -> bool:
    low = str(text or "").lower()
    return any(kw in low for kw in keywords)



DEFAULT_HAIR_KEYWORDS: Tuple[str, ...] = (
    "hair", "bangs", "ponytail", "twintail", "braid", "ahoge", "fringe", "locks",
)

DEFAULT_FACE_KEYWORDS: Tuple[str, ...] = (
    "face", "eye", "iris", "brow", "lash", "mouth", "lip", "tooth", "teeth", "tongue", "cheek",
)


def _is_hair_name(text: str, keywords: Tuple[str, ...] = DEFAULT_HAIR_KEYWORDS) -> bool:
    low = str(text or "").lower()
    return any(kw in low for kw in keywords)


def _is_face_name(text: str, keywords: Tuple[str, ...] = DEFAULT_FACE_KEYWORDS) -> bool:
    low = str(text or "").lower()
    return any(kw in low for kw in keywords)



@dataclass
class VoxelModel:
    """Multi-scale voxel representation ready for Vector World."""

    name: str
    positions: np.ndarray       # (N, 3) float32, Y-up, grounded at y=0
    sizes: np.ndarray           # (N,) float32, world-space edge length in meters
    colors: np.ndarray          # (N, 3) float32, sRGB [0, 1]
    emissive: np.ndarray        # (N, 3) float32, emissive RGB [0, 1]
    tiers: np.ndarray           # (N,) uint8, index into 8-tier 2x ladder (0..7)
    base_pitch: float           # finest voxel pitch in meters
    source_triangles: int = 0
    raw_voxel_count: int = 0
    cloth_weights: Optional[np.ndarray] = None  # (N,) float32 in [0, 1] (0=rigid, 1=loose hem)
    hair_mask: Optional[np.ndarray] = None      # (N,) bool — intelligently detected hair
    hair_weights: Optional[np.ndarray] = None   # (N,) float32 in [0, 1] (0=root, 1=tip)
    face_mask: Optional[np.ndarray] = None      # (N,) bool — detected face (0.5cm super-sampled)
    soft_class: Optional[np.ndarray] = None     # (N,) uint8 (0=rigid, 1=cloth, 2=hair, 3=face)
    part_ids: Optional[np.ndarray] = None       # (N,) int32 — primitive/material part index
    metallic: Optional[np.ndarray] = None       # (N,) float32 — PBR metallic factor
    part_summary: Optional[Dict[int, str]] = None  # {part_id: "rigid"|"cloth"|"hair"}

    def __post_init__(self) -> None:
        n = len(self.positions)
        if self.cloth_weights is None:
            self.cloth_weights = np.zeros(n, dtype=np.float32)
        if self.hair_mask is None:
            self.hair_mask = np.zeros(n, dtype=bool)
        if self.hair_weights is None:
            self.hair_weights = np.zeros(n, dtype=np.float32)
        if self.face_mask is None:
            self.face_mask = np.zeros(n, dtype=bool)
        if self.soft_class is None:
            sc = np.zeros(n, dtype=np.uint8)
            sc[self.cloth_weights > 0.0] = 1
            sc[self.hair_mask] = 2
            sc[self.face_mask] = 3
            self.soft_class = sc
        if self.part_ids is None:
            self.part_ids = np.zeros(n, dtype=np.int32)
        if self.metallic is None:
            self.metallic = np.zeros(n, dtype=np.float32)
        if self.part_summary is None:
            self.part_summary = {}

    def detect_smart_cloth_and_hair(
        self,
        detect_hair: bool = True,
        part_overrides: Optional[Dict[int, int]] = None,
        bake_shading: bool = False,
    ) -> "VoxelModel":
        """Run 3-tier cloth & hair segmentation (Rig -> Part -> Color+Solidified Geometry)."""
        hint = (self.cloth_weights > 0.0) if np.any(self.cloth_weights > 0.0) else None
        h_hint = self.hair_mask if np.any(self.hair_mask) else None
        f_hint = self.face_mask if np.any(self.face_mask) else None
        res = detect_cloth_voxels_smart(
            self.positions,
            base_pitch=self.base_pitch,
            hint_mask=hint,
            hair_hint_mask=h_hint,
            face_hint_mask=f_hint,
            colors=self.colors,
            part_ids=self.part_ids,
            metallic=self.metallic,
            part_overrides=part_overrides,
            detect_hair=detect_hair,
        )
        self.cloth_weights = res.drape_weights
        self.hair_mask = res.hair_mask
        self.face_mask = res.face_mask
        self.hair_weights = res.hair_weights
        self.soft_class = res.soft_class
        self.part_summary = res.part_summary
        if bake_shading:
            self.colors = bake_soft_material_shading(
                self.positions, self.colors, self.soft_class, self.cloth_weights, self.hair_weights
            )
        return self

    def build_cloth_solver(self, **kwargs) -> ClothVoxelSolver:
        """Build a live PBD ClothVoxelSolver directly from this VoxelModel."""
        pos = np.asarray(self.positions, dtype=np.float32)
        ijk_raw = np.floor((pos - pos.min(axis=0)) / max(1e-5, float(self.base_pitch)) + 0.25).astype(np.int32)
        ijk = ijk_raw - ijk_raw.min(axis=0)
        cloth_m = self.soft_class == 1
        hair_m = self.soft_class == 2
        anchor_m = (cloth_m & (self.cloth_weights <= 0.05)) | (hair_m & (self.hair_weights <= 0.05))
        res = SmartClothResult(
            cloth_mask=cloth_m,
            anchor_mask=anchor_m,
            drape_weights=self.cloth_weights,
            grid_ijk=ijk,
            sheet_count=int(np.any(cloth_m)),
            hair_mask=hair_m,
            hair_weights=self.hair_weights,
            soft_class=self.soft_class,
            part_summary=dict(self.part_summary or {}),
        )
        return ClothVoxelSolver(pos, res, base_pitch=self.base_pitch, **kwargs)

    def tier_counts(self) -> Dict[int, int]:
        uniq, counts = np.unique(self.tiers, return_counts=True)
        return {int(t): int(c) for t, c in zip(uniq, counts)}

    def pack_rgb24(self) -> np.ndarray:
        """Pack sRGB + emissive boost into uint32 0x00BBGGRR for Vector World rasterizer."""
        blended = np.clip(self.colors + self.emissive * 0.85, 0.0, 1.0)
        rgb8 = np.rint(blended * 255.0).astype(np.uint32)
        return rgb8[:, 0] | (rgb8[:, 1] << 8) | (rgb8[:, 2] << 16)

    def encode_actor_scale_bytes(self, actor_max_scale: float = ACTOR_MAX_SCALE) -> np.ndarray:
        """Encode per-voxel world sizes into VEC1 actor scale bytes (1..255)."""
        denom = max(1e-6, float(actor_max_scale))
        return np.clip(np.rint((self.sizes / denom) * 255.0), 1, 255).astype(np.uint8)

    def material_ids_128(self) -> np.ndarray:
        """Classify each voxel to the Shibuya 128-material catalog."""
        return classify_voxel_materials_128(self.colors, self.emissive)

    def to_actor_payload(self, actor_max_scale: float = ACTOR_MAX_SCALE) -> Dict[str, np.ndarray]:
        """Map scale_bytes to actor.glyph_scale_bytes in the same order as glyph_indexes."""
        cw = np.clip(self.cloth_weights, 0.0, 1.0).astype(np.float32, copy=False)
        return {
            "positions": self.positions.astype(np.float32, copy=False),
            "sizes": self.sizes.astype(np.float32, copy=False),
            "rgb24": self.pack_rgb24(),
            "scale_bytes": self.encode_actor_scale_bytes(actor_max_scale=actor_max_scale),
            "material_ids": self.material_ids_128(),
            "tiers": self.tiers.astype(np.uint8, copy=False),
            "cloth_mask": cw > 0.0,
            "cloth_weights": cw,
            "cloth_u8": np.rint(cw * 255.0).astype(np.uint8),
            "hair_mask": self.hair_mask.astype(bool, copy=False),
            "hair_weights": np.clip(self.hair_weights, 0.0, 1.0).astype(np.float32, copy=False),
            "face_mask": self.face_mask.astype(bool, copy=False),
            "soft_class": self.soft_class.astype(np.uint8, copy=False),
        }


def _default_vox_palette() -> np.ndarray:
    pal = np.zeros((256, 3), dtype=np.float32)
    for idx, val in enumerate(_MAGICAVOXEL_DEFAULT_PALETTE_HEX):
        r = (val & 0xFF) / 255.0
        g = ((val >> 8) & 0xFF) / 255.0
        b = ((val >> 16) & 0xFF) / 255.0
        pal[idx] = (r, g, b)
    return pal


def load_vox(
    path: str | Path,
    target_height: Optional[float] = None,
    pitch: Optional[float] = None,
) -> VoxelModel:
    """Load a MagicaVoxel (.vox) file into a Y-up VoxelModel."""
    path = Path(path)
    data = path.read_bytes()
    if len(data) < 8 or data[:4] != b"VOX ":
        raise ValueError(f"Not a valid .vox file: {path}")

    palette = _default_vox_palette()
    voxels_list: List[np.ndarray] = []

    def parse_chunks(offset: int, end: int, depth: int = 0) -> None:
        nonlocal palette
        if depth > 64:
            raise ValueError("Excessive VOX chunk nesting")
        pos = offset
        while pos < end:
            if pos + 12 > end:
                raise ValueError("Truncated VOX chunk header")
            cid = data[pos:pos + 4]
            content_size, children_size = struct.unpack_from("<II", data, pos + 4)
            content_start = pos + 12
            content_end = content_start + content_size
            children_end = content_end + children_size

            if children_end > end:
                raise ValueError("VOX chunk exceeds parent bounds")
            if cid == b"XYZI" and content_size >= 4:
                num_voxels = struct.unpack_from("<I", data, content_start)[0]
                if not num_voxels or 4 + num_voxels * 4 != content_size:
                    raise ValueError("Invalid VOX voxel count")
                if voxels_list:
                    raise ValueError("Only single-model VOX files are supported")
                arr = np.frombuffer(
                    data, dtype=np.uint8, count=num_voxels * 4, offset=content_start + 4
                ).reshape((num_voxels, 4))
                voxels_list.append(arr.copy())
            elif cid == b"RGBA" and content_size >= 1024:
                rgba = np.frombuffer(
                    data, dtype=np.uint8, count=1024, offset=content_start
                ).reshape((256, 4))
                pal = np.zeros((256, 3), dtype=np.float32)
                pal[1:256] = rgba[:255, :3].astype(np.float32) / 255.0
                palette = pal

            if children_size > 0:
                parse_chunks(content_end, children_end, depth + 1)
            pos = children_end

    parse_chunks(8, len(data))
    if not voxels_list:
        raise ValueError(f"No XYZI voxel chunks found in {path}")

    raw = voxels_list[0]
    # Convert MagicaVoxel Z-up (x, y, z) -> Vector World Y-up (x, z, -y)
    vx = raw[:, 0].astype(np.int32)
    vy = raw[:, 2].astype(np.int32)
    vz = -raw[:, 1].astype(np.int32)
    cidx = raw[:, 3]

    colors = palette[cidx]
    height_cells = max(1, int(vy.max() - vy.min() + 1))
    if pitch is not None:
        voxel_pitch = float(pitch)
    elif target_height is not None:
        voxel_pitch = float(target_height) / float(height_cells)
    else:
        voxel_pitch = 0.04  # T1 actor_fine default

    if not np.isfinite(voxel_pitch) or voxel_pitch <= 0:
        raise ValueError("VOX pitch must be finite and positive")
    tier_idx = nearest_tier(voxel_pitch)
    cx = 0.5 * (vx.min() + vx.max())
    cz = 0.5 * (vz.min() + vz.max())
    y0 = float(vy.min())

    positions = np.stack([
        (vx - cx) * voxel_pitch,
        (vy - y0 + 0.5) * voxel_pitch,
        (vz - cz) * voxel_pitch,
    ], axis=1).astype(np.float32)

    n = len(positions)
    return VoxelModel(
        name=path.stem,
        positions=positions,
        sizes=np.full(n, voxel_pitch, dtype=np.float32),
        colors=colors.astype(np.float32),
        emissive=np.zeros((n, 3), dtype=np.float32),
        tiers=np.full(n, tier_idx, dtype=np.uint8),
        base_pitch=voxel_pitch,
        source_triangles=0,
        raw_voxel_count=n,
    )


# ---------------------------------------------------------------------------
# glTF 2.0 Binary (.glb) Parser + Textured Surface Voxelizer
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


def _quat_to_mat4(q: List[float]) -> np.ndarray:
    x, y, z, w = q
    m = np.eye(4, dtype=np.float64)
    m[0, 0] = 1 - 2 * (y * y + z * z)
    m[0, 1] = 2 * (x * y - z * w)
    m[0, 2] = 2 * (x * z + y * w)
    m[1, 0] = 2 * (x * y + z * w)
    m[1, 1] = 1 - 2 * (x * x + z * z)
    m[1, 2] = 2 * (y * z - x * w)
    m[2, 0] = 2 * (x * z - y * w)
    m[2, 1] = 2 * (y * z + x * w)
    m[2, 2] = 1 - 2 * (x * x + y * y)
    return m


def _node_local_matrix(node: dict) -> np.ndarray:
    if "matrix" in node:
        return np.array(node["matrix"], dtype=np.float64).reshape((4, 4)).T
    t = node.get("translation", [0.0, 0.0, 0.0])
    r = node.get("rotation", [0.0, 0.0, 0.0, 1.0])
    s = node.get("scale", [1.0, 1.0, 1.0])
    T = np.eye(4, dtype=np.float64)
    T[:3, 3] = t
    R = _quat_to_mat4(r)
    S = np.diag([s[0], s[1], s[2], 1.0])
    return T @ R @ S


def _read_accessor(gltf: dict, bin_chunk: bytes, accessor_idx: int) -> np.ndarray:
    acc = gltf["accessors"][accessor_idx]
    if "sparse" in acc or "bufferView" not in acc:
        raise ValueError("GLB requires a dense accessor")
    bv = gltf["bufferViews"][acc["bufferView"]]
    dtype = np.dtype(_GLTF_COMPONENT_DTYPE[acc["componentType"]]).newbyteorder("<")
    ncomp = _GLTF_TYPE_COUNT[acc["type"]]
    count = acc["count"]
    elem_size = dtype.itemsize * ncomp
    stride = bv.get("byteStride", elem_size)
    start = bv.get("byteOffset", 0)
    offset = acc.get("byteOffset", 0)
    if (bv.get("buffer", 0) != 0 or start < 0 or offset < 0 or count < 1
            or stride < elem_size or start + bv["byteLength"] > len(bin_chunk)
            or offset + (count - 1) * stride + elem_size > bv["byteLength"]):
        raise ValueError("GLB accessor exceeds its embedded buffer view")
    values = np.ndarray((count, ncomp), dtype=dtype, buffer=bin_chunk,
                        offset=start + offset, strides=(stride, dtype.itemsize))
    if ncomp == 1:
        values = values[:, 0]
    if acc.get("normalized") and dtype.kind in "iu":
        return np.maximum(values.astype(np.float32) / np.iinfo(dtype).max, -1.0)
    return values


def _load_gltf_image(gltf: dict, bin_chunk: bytes, tex_index: int) -> Optional[np.ndarray]:
    tex = gltf["textures"][tex_index]
    img_def = gltf["images"][tex["source"]]
    if "bufferView" not in img_def:
        return None
    bv = gltf["bufferViews"][img_def["bufferView"]]
    offset = bv.get("byteOffset", 0)
    length = bv["byteLength"]
    if bv.get("buffer", 0) != 0 or offset < 0 or length <= 0 or offset + length > len(bin_chunk):
        raise ValueError("Invalid embedded GLB image")
    raw_bytes = bin_chunk[offset:offset + length]
    img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
    return np.asarray(img, dtype=np.float32) / 255.0


@dataclass
class _MeshPrimitive:
    tri_pos: np.ndarray            # (T, 3, 3) float32
    tri_uv: Optional[np.ndarray]   # (T, 3, 2) float32
    base_color_factor: np.ndarray  # (3,) float32
    base_texture: Optional[np.ndarray]      # (H, W, 3) float32
    emissive_factor: np.ndarray    # (3,) float32
    emissive_texture: Optional[np.ndarray]  # (H, W, 3) float32
    is_cloth: bool = False
    is_hair: bool = False
    is_face: bool = False
    metallic_factor: float = 0.0
    part_id: int = 0


def _parse_glb_primitives(path: Path) -> List[_MeshPrimitive]:
    data = path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        raise ValueError(f"Not a valid .glb file: {path}")
    if struct.unpack_from("<II", data, 4) != (2, len(data)):
        raise ValueError("Expected a complete glTF 2.0 binary")
    pos = 12
    gltf_json = None
    bin_chunk = b""
    while pos + 8 <= len(data):
        chunk_len, chunk_type = struct.unpack_from("<II", data, pos)
        if pos + 8 + chunk_len > len(data):
            raise ValueError("Truncated GLB chunk")
        chunk_data = data[pos + 8:pos + 8 + chunk_len]
        if chunk_type == 0x4E4F534A:  # JSON
            gltf_json = json.loads(chunk_data.decode("utf-8"))
        elif chunk_type == 0x004E4942:  # BIN
            bin_chunk = chunk_data
        pos += 8 + chunk_len

    if gltf_json is None:
        raise ValueError(f"Missing JSON chunk in {path}")

    tex_cache: Dict[int, Optional[np.ndarray]] = {}

    def get_tex(tex_idx: Optional[int]) -> Optional[np.ndarray]:
        if tex_idx is None:
            return None
        if tex_idx not in tex_cache:
            tex_cache[tex_idx] = _load_gltf_image(gltf_json, bin_chunk, tex_idx)
        return tex_cache[tex_idx]

    nodes = gltf_json.get("nodes", [])
    scenes = gltf_json.get("scenes", [])
    scene_idx = gltf_json.get("scene", 0)
    if scenes:
        root_nodes = scenes[scene_idx].get("nodes", [])
    else:
        children = {child for node in nodes for child in node.get("children", [])}
        root_nodes = [i for i in range(len(nodes)) if i not in children]
    visited = set()

    primitives: List[_MeshPrimitive] = []
    materials = gltf_json.get("materials", [])
    meshes = gltf_json.get("meshes", [])

    exts = gltf_json.get("extensions", {})
    # Build parent lookup to separate Head-descendant SpringBones (hair) from Torso/Limb (cloth)
    parent_of: Dict[int, int] = {}
    for ni, nd in enumerate(nodes):
        for ch in nd.get("children", []):
            parent_of[int(ch)] = ni

    head_nodes: set[int] = set()
    for hb in exts.get("VRM", {}).get("humanoid", {}).get("humanBones", []):
        if str(hb.get("bone", "")).lower() == "head" and isinstance(hb.get("node"), int):
            head_nodes.add(hb["node"])
    vrm1_head = exts.get("VRMC_vrm", {}).get("humanoid", {}).get("humanBones", {}).get("head", {})
    if isinstance(vrm1_head, dict) and isinstance(vrm1_head.get("node"), int):
        head_nodes.add(vrm1_head["node"])
    for ni, nd in enumerate(nodes):
        if "head" in str(nd.get("name", "")).lower():
            head_nodes.add(ni)

    def _is_under_head(n_idx: int) -> bool:
        cur = n_idx
        seen = set()
        while cur is not None and cur not in seen:
            if cur in head_nodes:
                return True
            seen.add(cur)
            cur = parent_of.get(cur)
        return False

    spring_cloth_nodes: set[int] = set()
    spring_hair_nodes: set[int] = set()
    for bg in exts.get("VRM", {}).get("secondaryAnimation", {}).get("boneGroups", []):
        bg_is_hair = _is_hair_name(bg.get("comment", ""))
        for b in bg.get("bones", []):
            if isinstance(b, int):
                (spring_hair_nodes if bg_is_hair or _is_under_head(b) else spring_cloth_nodes).add(b)
    for sp in exts.get("VRMC_springBone", {}).get("springs", []):
        sp_is_hair = _is_hair_name(sp.get("name", ""))
        for j in sp.get("joints", []):
            if isinstance(j, dict) and isinstance(j.get("node"), int):
                jn = j["node"]
                (spring_hair_nodes if sp_is_hair or _is_under_head(jn) else spring_cloth_nodes).add(jn)

    next_part_id = 0

    def visit(
        node_idx: int,
        parent_mat: np.ndarray,
        inherited_cloth: bool = False,
        inherited_hair: bool = False,
    ) -> None:
        nonlocal next_part_id
        if node_idx in visited or not 0 <= node_idx < len(nodes):
            raise ValueError("Invalid or repeated GLB scene node")
        visited.add(node_idx)
        node = nodes[node_idx]
        nname = node.get("name", "")
        node_is_hair = inherited_hair or (node_idx in spring_hair_nodes) or _is_hair_name(nname)
        node_is_cloth = (inherited_cloth or (node_idx in spring_cloth_nodes) or _is_cloth_name(nname)) and (not node_is_hair)
        world_mat = parent_mat @ _node_local_matrix(node)
        if "mesh" in node:
            mesh = meshes[node["mesh"]]
            mname = mesh.get("name", "")
            mesh_is_hair = node_is_hair or _is_hair_name(mname)
            mesh_is_cloth = (node_is_cloth or _is_cloth_name(mname)) and (not mesh_is_hair)
            for prim in mesh.get("primitives", []):
                if prim.get("mode", 4) != 4:
                    continue
                attrs = prim["attributes"]
                if "POSITION" not in attrs:
                    continue
                verts = _read_accessor(gltf_json, bin_chunk, attrs["POSITION"]).astype(np.float64)
                verts_h = np.concatenate([verts, np.ones((len(verts), 1), dtype=np.float64)], axis=1)
                world_verts = (verts_h @ world_mat.T)[:, :3].astype(np.float32)

                uvs = None
                if "TEXCOORD_0" in attrs:
                    uvs = _read_accessor(gltf_json, bin_chunk, attrs["TEXCOORD_0"]).astype(np.float32)

                if "indices" in prim:
                    idx = _read_accessor(gltf_json, bin_chunk, prim["indices"]).astype(np.int64).reshape((-1, 3))
                else:
                    n_tri = len(world_verts) // 3
                    idx = np.arange(n_tri * 3, dtype=np.int64).reshape((n_tri, 3))

                if not len(idx) or idx.min() < 0 or idx.max() >= len(world_verts):
                    raise ValueError("Invalid GLB triangle indices")
                if uvs is not None and (uvs.shape != (len(verts), 2) or not np.isfinite(uvs).all()):
                    raise ValueError("Invalid GLB texture coordinates")
                tri_pos = world_verts[idx]
                tri_uv = uvs[idx] if uvs is not None else None

                base_factor = np.ones(3, dtype=np.float32)
                base_tex = None
                emissive_factor = np.array([0.0, 0.0, 0.0], dtype=np.float32)
                emissive_tex = None

                mat_is_cloth = mat_is_hair = False
                metallic_val = 0.0
                if "material" in prim:
                    mat = materials[prim["material"]]
                    mat_is_hair = _is_hair_name(mat.get("name", ""))
                    mat_is_cloth = _is_cloth_name(mat.get("name", "")) and not mat_is_hair
                    pbr = mat.get("pbrMetallicRoughness", {})
                    metallic_val = float(pbr.get("metallicFactor", .85 if "metallicRoughnessTexture" in pbr else 0.0))
                    if "baseColorFactor" in pbr:
                        base_factor = np.array(pbr["baseColorFactor"][:3], dtype=np.float32)
                    if "baseColorTexture" in pbr:
                        base_tex = get_tex(pbr["baseColorTexture"]["index"])
                    if "emissiveFactor" in mat:
                        emissive_factor = np.array(mat["emissiveFactor"][:3], dtype=np.float32)
                    if "emissiveTexture" in mat:
                        emissive_tex = get_tex(mat["emissiveTexture"]["index"])

                # Morph targets (blendshapes / facial expressions) are an ultra-reliable
                # name-agnostic signal that a primitive is the character's Face!
                has_morph_targets = bool(prim.get("targets"))
                mat_name_str = materials[prim["material"]].get("name", "") if "material" in prim else ""
                prim_is_face = has_morph_targets or _is_face_name(nname) or _is_face_name(mname) or _is_face_name(mat_name_str)
                prim_is_hair = (mesh_is_hair or mat_is_hair) and (not prim_is_face)
                prim_is_cloth = (mesh_is_cloth or mat_is_cloth) and (not prim_is_hair) and (not prim_is_face)
                primitives.append(_MeshPrimitive(
                    tri_pos=tri_pos,
                    tri_uv=tri_uv,
                    base_color_factor=base_factor,
                    base_texture=base_tex,
                    emissive_factor=emissive_factor,
                    emissive_texture=emissive_tex,
                    is_cloth=prim_is_cloth,
                    is_hair=prim_is_hair,
                    is_face=prim_is_face,
                    metallic_factor=metallic_val,
                    part_id=next_part_id,
                ))
                next_part_id += 1

        for child in node.get("children", []):
            visit(child, world_mat, node_is_cloth, node_is_hair)

    identity = np.eye(4, dtype=np.float64)
    for rn in root_nodes:
        visit(rn, identity)

    return primitives


def _parse_obj_primitives(path: Path) -> List[_MeshPrimitive]:
    verts: List[Tuple[float, float, float]] = []
    tris: List[Tuple[int, int, int]] = []
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        parts = line.partition("#")[0].split()
        if not parts:
            continue
        if parts[0] == "v" and len(parts) >= 4:
            verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
        elif parts[0] == "f":
            idxs = []
            for token in parts[1:]:
                index = int(token.split("/")[0])
                resolved = index - 1 if index > 0 else len(verts) + index
                if not 0 <= resolved < len(verts):
                    raise ValueError("OBJ face references an invalid vertex")
                idxs.append(resolved)
            for i in range(1, len(idxs) - 1):
                tris.append((idxs[0], idxs[i], idxs[i + 1]))
    if not verts or not tris:
        raise ValueError(f"No valid geometry found in {path}")
    v_arr = np.array(verts, dtype=np.float32)
    t_arr = np.array(tris, dtype=np.int64)
    return [_MeshPrimitive(
        tri_pos=v_arr[t_arr],
        tri_uv=None,
        base_color_factor=np.array([0.82, 0.84, 0.88], dtype=np.float32),
        base_texture=None,
        emissive_factor=np.zeros(3, dtype=np.float32),
        emissive_texture=None,
    )]


def _sample_texture(tex: np.ndarray, uv: np.ndarray) -> np.ndarray:
    h, w, _ = tex.shape
    u = np.mod(uv[:, 0], 1.0)
    v = np.mod(uv[:, 1], 1.0)
    px = np.clip((u * w).astype(np.int32), 0, w - 1)
    py = np.clip((v * h).astype(np.int32), 0, h - 1)
    return tex[py, px]


def _voxelize_primitives(
    name: str,
    primitives: List[_MeshPrimitive],
    target_height: float = 1.60,
    base_pitch: float = 0.02,
    samples_per_voxel_area: float = 3.5,
    adaptive_merge: bool = True,
    merge_color_tol: float = 0.11,
    merge_min_children: int = 6,
    max_merge_levels: int = 2,
    *,
    auto_detect_soft: bool = False,
    part_overrides: Optional[Dict[int, int]] = None,
    bake_soft_shading: bool = False,
    face_pitch: Optional[float] = None,
    max_samples: int = 2_000_000,
) -> VoxelModel:
    """Voxelize textured 3D triangles onto a regular grid and merge dense uniform 2x2x2 blocks."""
    if not primitives or not any(len(p.tri_pos) for p in primitives):
        raise ValueError("No triangles to voxelize")
    if not np.isfinite([target_height, base_pitch]).all() or min(target_height, base_pitch) <= 0:
        raise ValueError("Target height and pitch must be finite and positive")
    if max_merge_levels < 0:
        raise ValueError("Merge levels cannot be negative")
    bmin = np.min([p.tri_pos.min(axis=(0, 1)) for p in primitives], axis=0).astype(np.float64)
    bmax = np.max([p.tri_pos.max(axis=(0, 1)) for p in primitives], axis=0).astype(np.float64)
    extent = bmax - bmin
    if not np.isfinite(extent).all() or extent.max() == 0:
        raise ValueError("Invalid mesh bounds")
    # Horizontal surfaces have no height. Fit their longest edge instead.
    scale = target_height / (extent[1] or extent.max())
    cells = extent * (scale / base_pitch)
    if not np.isfinite(cells).all() or cells.max() > np.iinfo(np.int32).max:
        raise ValueError("Voxel grid exceeds coordinate range")
    dims = np.maximum(1, np.ceil(cells - 1e-7)).astype(np.int64)
    if int(dims[0]) * int(dims[1]) * int(dims[2]) > np.iinfo(np.int64).max:
        raise ValueError("Voxel grid exceeds index range")

    rng = np.random.default_rng(42)
    sample_coords_list: List[np.ndarray] = []
    sample_colors_list: List[np.ndarray] = []
    sample_emissive_list: List[np.ndarray] = []
    sample_cloth_list: List[np.ndarray] = []
    sample_hair_list: List[np.ndarray] = []
    sample_face_list: List[np.ndarray] = []
    sample_metal_list: List[np.ndarray] = []
    sample_part_list: List[np.ndarray] = []
    total_tris = 0
    remaining_samples = int(max_samples)

    for prim in primitives:
        tri_pos = ((prim.tri_pos - bmin) * (scale / base_pitch)).astype(np.float32)
        n_tris = len(tri_pos)
        total_tris += n_tris

        e1 = tri_pos[:, 1] - tri_pos[:, 0]
        e2 = tri_pos[:, 2] - tri_pos[:, 0]
        areas = 0.5 * np.linalg.norm(np.cross(e1, e2), axis=1)

        density = max(samples_per_voxel_area, 6.0) if (prim.is_cloth or prim.is_hair) else samples_per_voxel_area
        counts = np.clip(np.ceil(areas * density), 1, 65536).astype(np.int32)
        remaining_samples -= int(counts.sum()) + 3 * n_tris
        if remaining_samples < 0:
            raise ValueError("Mesh exceeds sample budget. Increase base_pitch or simplify the mesh.")

        tri_idx = np.repeat(np.arange(n_tris, dtype=np.int32), counts)
        m = len(tri_idx)

        r1 = np.sqrt(rng.random(m, dtype=np.float32))
        r2 = rng.random(m, dtype=np.float32)
        w0 = (1.0 - r1)[:, None]
        w1 = (r1 * (1.0 - r2))[:, None]
        w2 = (r1 * r2)[:, None]

        pts = (
            w0 * tri_pos[tri_idx, 0]
            + w1 * tri_pos[tri_idx, 1]
            + w2 * tri_pos[tri_idx, 2]
        )
        pts = np.concatenate([pts, tri_pos.reshape(-1, 3)], axis=0)

        if prim.tri_uv is not None:
            uv_s = (
                w0 * prim.tri_uv[tri_idx, 0]
                + w1 * prim.tri_uv[tri_idx, 1]
                + w2 * prim.tri_uv[tri_idx, 2]
            )
            uvs = np.concatenate([uv_s, prim.tri_uv.reshape(-1, 2)], axis=0)
        else:
            uvs = None

        if prim.base_texture is not None and uvs is not None:
            cols = _sample_texture(prim.base_texture, uvs) * prim.base_color_factor[None, :]
        else:
            cols = np.broadcast_to(prim.base_color_factor[None, :], (len(pts), 3)).copy()

        if prim.emissive_texture is not None and uvs is not None:
            emis = _sample_texture(prim.emissive_texture, uvs) * prim.emissive_factor[None, :]
        elif np.any(prim.emissive_factor > 0.0):
            emis = np.broadcast_to(prim.emissive_factor[None, :], (len(pts), 3)).copy()
        else:
            emis = np.zeros((len(pts), 3), dtype=np.float32)

        # A vertex on the upper boundary belongs to the last cell, not a new layer.
        ijk = np.clip(np.floor(pts), 0, dims - 1).astype(np.int64)
        sample_coords_list.append(ijk[:, 0] + dims[0] * (ijk[:, 1] + dims[1] * ijk[:, 2]))
        sample_colors_list.append(cols)
        sample_emissive_list.append(emis)

        sample_cloth_list.append(np.full(len(pts), 1.0 if prim.is_cloth else 0.0, dtype=np.float32))
        sample_hair_list.append(np.full(len(pts), 1.0 if prim.is_hair else 0.0, dtype=np.float32))
        sample_face_list.append(np.full(len(pts), 1.0 if prim.is_face else 0.0, dtype=np.float32))
        sample_metal_list.append(np.full(len(pts), float(prim.metallic_factor), dtype=np.float32))
        sample_part_list.append(np.full(len(pts), int(prim.part_id), dtype=np.int32))

    keys = np.concatenate(sample_coords_list)
    all_cols = np.concatenate(sample_colors_list)
    all_emis = np.concatenate(sample_emissive_list)

    all_cloth = np.concatenate(sample_cloth_list, axis=0)

    all_hair = np.concatenate(sample_hair_list, axis=0)
    all_face = np.concatenate(sample_face_list, axis=0)
    all_metal = np.concatenate(sample_metal_list, axis=0)
    all_part = np.concatenate(sample_part_list, axis=0)

    uniq_keys, inv, counts = np.unique(keys, return_inverse=True, return_counts=True)
    n_vox = len(uniq_keys)

    avg_cols = np.zeros((n_vox, 3), dtype=np.float32)
    avg_emis = np.zeros((n_vox, 3), dtype=np.float32)
    for c in range(3):
        avg_cols[:, c] = np.bincount(inv, weights=all_cols[:, c], minlength=n_vox) / counts
        avg_emis[:, c] = np.bincount(inv, weights=all_emis[:, c], minlength=n_vox) / counts
    cloth_frac = np.bincount(inv, weights=all_cloth, minlength=n_vox) / counts
    hair_frac = np.bincount(inv, weights=all_hair, minlength=n_vox) / counts
    face_frac = np.bincount(inv, weights=all_face, minlength=n_vox) / counts
    avg_metal = (np.bincount(inv, weights=all_metal, minlength=n_vox) / counts).astype(np.float32)
    vox_parts = np.zeros(n_vox, dtype=np.int32)
    vox_parts[inv] = all_part

    is_face_vox = face_frac >= 0.45
    is_hair_vox = (hair_frac >= 0.45) & (~is_face_vox)
    is_cloth_vox = (cloth_frac >= 0.45) & (~is_hair_vox) & (~is_face_vox)

    gx = (uniq_keys % dims[0]).astype(np.int32)
    gy = ((uniq_keys // dims[0]) % dims[1]).astype(np.int32)
    gz = (uniq_keys // (dims[0] * dims[1])).astype(np.int32)
    grid_coords = np.stack([gx, gy, gz], axis=1)

    # Pre-merge uniform-grid 3-tier cloth & hair detection (keeps soft voxels intact at T0!)
    smart_drape: Optional[np.ndarray] = None
    smart_hair_w: Optional[np.ndarray] = None
    part_summary: Dict[int, str] = {}
    if auto_detect_soft:
        pre_pos = (grid_coords.astype(np.float32) + 0.5) * base_pitch
        sres = detect_cloth_voxels_smart(
            pre_pos,
            base_pitch=base_pitch,
            hint_mask=is_cloth_vox if np.any(is_cloth_vox) else None,
            hair_hint_mask=is_hair_vox if np.any(is_hair_vox) else None,
            face_hint_mask=is_face_vox if np.any(is_face_vox) else None,
            colors=np.clip(avg_cols, 0.0, 1.0),
            part_ids=vox_parts,
            metallic=avg_metal,
            part_overrides=part_overrides,
            detect_hair=True,
        )
        is_cloth_vox = sres.cloth_mask
        is_hair_vox = sres.hair_mask
        is_face_vox = sres.face_mask
        smart_drape = sres.drape_weights
        smart_hair_w = sres.hair_weights
        part_summary = sres.part_summary

    def _compute_drape_weights(pos_arr: np.ndarray, cloth_bool: np.ndarray) -> np.ndarray:
        w = np.zeros(len(pos_arr), dtype=np.float32)
        if np.any(cloth_bool):
            cy = pos_arr[cloth_bool, 1]
            y_top = float(cy.max())
            y_bot = float(cy.min())
            span = max(1e-4, y_top - y_bot)
            # Top shoulder/collar anchor -> ~0.04 (still tagged cloth), bottom hem -> 1.0
            norm = np.clip((y_top - cy) / span, 0.0, 1.0)
            w[cloth_bool] = 0.04 + 0.96 * np.power(norm, 1.35)
        return w


    raw_voxel_count = n_vox
    final_pos, final_size, final_col, final_emi, final_tier, final_cloth = [], [], [], [], [], []
    final_hair: List[np.ndarray] = []
    final_drape: List[np.ndarray] = []
    final_hair_w: List[np.ndarray] = []
    final_part: List[np.ndarray] = []
    final_metal: List[np.ndarray] = []

    # Optional targeted 0.5cm Face Super-Sampling: re-voxelize ONLY face triangles at `face_pitch`
    # so eyes/expression are razor-sharp while body/cloth/hair stay compact at 2cm..8cm!
    use_face_super = (
        face_pitch is not None
        and float(face_pitch) > 0.0
        and float(face_pitch) < base_pitch * 0.95
        and np.isclose(base_pitch / float(face_pitch), round(base_pitch / float(face_pitch)))
        and np.any(is_face_vox)
    )
    final_face: List[np.ndarray] = []
    if use_face_super:
        fp = float(face_pitch)
        face_tier = nearest_tier(fp)
        face_world_pos = ((grid_coords[is_face_vox]).astype(np.float32) + 0.5) * base_pitch
        f_bmin = face_world_pos.min(axis=0) - base_pitch * 0.6
        f_bmax = face_world_pos.max(axis=0) + base_pitch * 0.6
        face_part_set = {int(pid) for pid, lbl in part_summary.items() if lbl == "face"}
        f_coords_l, f_cols_l, f_emis_l, f_part_l, f_met_l = [], [], [], [], []
        f_area = fp * fp
        for prim in primitives:
            tri_pos = (prim.tri_pos - bmin) * scale
            if face_part_set:
                if prim.part_id not in face_part_set and not prim.is_face:
                    continue
                tri_mask = np.ones(len(tri_pos), dtype=bool)
            else:
                t_min = tri_pos.min(axis=1)
                t_max = tri_pos.max(axis=1)
                tri_mask = np.all((t_max >= f_bmin[None, :]) & (t_min <= f_bmax[None, :]), axis=1)
            if not np.any(tri_mask):
                continue
            tp_f = tri_pos[tri_mask]
            e1 = tp_f[:, 1] - tp_f[:, 0]
            e2 = tp_f[:, 2] - tp_f[:, 0]
            areas = 0.5 * np.linalg.norm(np.cross(e1, e2), axis=1)
            cnts = np.minimum(2500, np.maximum(1, np.ceil(areas / f_area * 3.0).astype(np.int32)))
            remaining_samples -= int(cnts.sum()) + 3 * len(tp_f)
            if remaining_samples < 0:
                raise ValueError("Mesh exceeds sample budget during face refinement.")
            t_idx = np.repeat(np.arange(len(tp_f), dtype=np.int32), cnts)
            mf = len(t_idx)
            r1 = np.sqrt(rng.random(mf, dtype=np.float32))
            r2 = rng.random(mf, dtype=np.float32)
            w0, w1, w2 = (1.0 - r1)[:, None], (r1 * (1.0 - r2))[:, None], (r1 * r2)[:, None]
            fpts = np.concatenate([w0 * tp_f[t_idx, 0] + w1 * tp_f[t_idx, 1] + w2 * tp_f[t_idx, 2], tp_f.reshape(-1, 3)], axis=0)
            in_box = np.all((fpts >= f_bmin[None, :]) & (fpts <= f_bmax[None, :]), axis=1)
            if not np.any(in_box):
                continue
            if prim.tri_uv is not None:
                uv_t = prim.tri_uv[tri_mask]
                fuv = np.concatenate([w0 * uv_t[t_idx, 0] + w1 * uv_t[t_idx, 1] + w2 * uv_t[t_idx, 2], uv_t.reshape(-1, 2)], axis=0)[in_box]
                fcols = _sample_texture(prim.base_texture, fuv) * prim.base_color_factor[None, :] if prim.base_texture is not None else np.broadcast_to(prim.base_color_factor[None, :], (int(in_box.sum()), 3)).copy()
                femis = _sample_texture(prim.emissive_texture, fuv) * prim.emissive_factor[None, :] if prim.emissive_texture is not None else (np.broadcast_to(prim.emissive_factor[None, :], (int(in_box.sum()), 3)).copy() if np.any(prim.emissive_factor > 0.0) else np.zeros((int(in_box.sum()), 3), dtype=np.float32))
            else:
                nf_in = int(in_box.sum())
                fcols = np.broadcast_to(prim.base_color_factor[None, :], (nf_in, 3)).copy()
                femis = np.broadcast_to(prim.emissive_factor[None, :], (nf_in, 3)).copy() if np.any(prim.emissive_factor > 0.0) else np.zeros((nf_in, 3), dtype=np.float32)
            factor = round(base_pitch / fp)
            fine_coords = np.clip(np.floor(fpts[in_box] / fp), 0, dims * factor - 1).astype(np.int64)
            parent = fine_coords // factor
            keys = parent[:, 0] + dims[0] * (parent[:, 1] + dims[1] * parent[:, 2])
            face_keep = np.isin(keys, uniq_keys[is_face_vox])
            if not face_keep.any():
                continue
            f_coords_l.append(fine_coords[face_keep])
            fcols, femis = fcols[face_keep], femis[face_keep]
            f_cols_l.append(fcols)
            f_emis_l.append(femis)
            f_part_l.append(np.full(len(fcols), int(prim.part_id), dtype=np.int32))
            f_met_l.append(np.full(len(fcols), float(prim.metallic_factor), dtype=np.float32))
        if f_coords_l:
            fa_ijk = np.concatenate(f_coords_l, axis=0)
            fa_cols = np.concatenate(f_cols_l, axis=0)
            fa_emis = np.concatenate(f_emis_l, axis=0)
            fa_part = np.concatenate(f_part_l, axis=0)
            fa_met = np.concatenate(f_met_l, axis=0)
            fmin = fa_ijk.min(axis=0)
            frel = fa_ijk - fmin
            fdims = frel.max(axis=0) + 1
            fkeys = frel[:, 0].astype(np.int64) + frel[:, 1].astype(np.int64) * int(fdims[0]) + frel[:, 2].astype(np.int64) * (int(fdims[0]) * int(fdims[1]))
            fu_keys, finv, fcnt = np.unique(fkeys, return_inverse=True, return_counts=True)
            nf = len(fu_keys)
            fc_avg = np.zeros((nf, 3), dtype=np.float32)
            fe_avg = np.zeros((nf, 3), dtype=np.float32)
            for c in range(3):
                fc_avg[:, c] = np.bincount(finv, weights=fa_cols[:, c], minlength=nf) / fcnt
                fe_avg[:, c] = np.bincount(finv, weights=fa_emis[:, c], minlength=nf) / fcnt
            fm_avg = (np.bincount(finv, weights=fa_met, minlength=nf) / fcnt).astype(np.float32)
            fp_arr = np.zeros(nf, dtype=np.int32)
            fp_arr[finv] = fa_part
            fgx = (fu_keys % fdims[0]).astype(np.int32) + fmin[0]
            fgy = ((fu_keys // fdims[0]) % fdims[1]).astype(np.int32) + fmin[1]
            fgz = (fu_keys // (fdims[0] * fdims[1])).astype(np.int32) + fmin[2]
            f_pos = (np.stack([fgx, fgy, fgz], axis=1).astype(np.float32) + 0.5) * fp
            final_pos.append(f_pos)
            final_size.append(np.full(nf, fp, dtype=np.float32))
            final_col.append(np.clip(fc_avg, 0.0, 1.0))
            final_emi.append(np.clip(fe_avg, 0.0, 1.0))
            final_tier.append(np.full(nf, face_tier, dtype=np.uint8))
            final_cloth.append(np.zeros(nf, dtype=bool))
            final_hair.append(np.zeros(nf, dtype=bool))
            final_face.append(np.ones(nf, dtype=bool))
            final_drape.append(np.zeros(nf, dtype=np.float32))
            final_hair_w.append(np.zeros(nf, dtype=np.float32))
            final_part.append(fp_arr)
            final_metal.append(fm_avg)

    # Emit cloth & hair voxels directly at finest base_pitch (2cm) so PBD springs stay 100% intact
    soft_vox = is_cloth_vox | is_hair_vox
    if np.any(soft_vox):
        s_coords = grid_coords[soft_vox]
        s_pos = (s_coords.astype(np.float32) + 0.5) * base_pitch
        final_pos.append(s_pos)
        final_size.append(np.full(len(s_pos), base_pitch, dtype=np.float32))
        final_col.append(np.clip(avg_cols[soft_vox], 0.0, 1.0))
        final_emi.append(np.clip(avg_emis[soft_vox], 0.0, 1.0))
        final_tier.append(np.full(len(s_pos), nearest_tier(base_pitch), dtype=np.uint8))
        final_cloth.append(is_cloth_vox[soft_vox])
        final_hair.append(is_hair_vox[soft_vox])
        final_face.append(np.zeros(len(s_pos), dtype=bool))
        if smart_drape is not None:
            final_drape.append(smart_drape[soft_vox])
        else:
            final_drape.append(_compute_drape_weights(s_pos, is_cloth_vox[soft_vox]))
        if smart_hair_w is not None:
            final_hair_w.append(smart_hair_w[soft_vox])
        else:
            final_hair_w.append(np.where(is_hair_vox[soft_vox], 0.5, 0.0).astype(np.float32))
        final_part.append(vox_parts[soft_vox])
        final_metal.append(avg_metal[soft_vox])
    # Remove coarse face cells only if a fine replacement was generated there.
    replaced = np.zeros(n_vox, dtype=bool)
    if final_face:
        fine_parents = np.floor(final_pos[0] / base_pitch).astype(np.int64)
        pk = fine_parents[:, 0] + dims[0] * (fine_parents[:, 1] + dims[1] * fine_parents[:, 2])
        replaced = is_face_vox & np.isin(uniq_keys, pk)
    rigid_mask = ~(soft_vox | replaced)
    active_parts = vox_parts[rigid_mask]
    active_metals = avg_metal[rigid_mask]
    active_face = is_face_vox[rigid_mask]
    active_coords = grid_coords[rigid_mask]
    active_cols = np.clip(avg_cols[rigid_mask], 0.0, 1.0)
    active_emis = np.clip(avg_emis[rigid_mask], 0.0, 1.0)
    min_kids = max(4, min(8, int(merge_min_children)))
    levels = max_merge_levels if adaptive_merge else 0
    required_children = 8 if soft_vox.any() or is_face_vox.any() else min_kids

    for level in range(levels + 1):
        if len(active_coords) == 0:
            break
        pitch = base_pitch * 2**level
        keep = np.ones(len(active_coords), dtype=bool)
        if level < levels:
            parents = active_coords.astype(np.int64, copy=False) // 2
            nx, ny, _ = parents.max(axis=0) + 1
            keys = parents[:, 0] + nx * (parents[:, 1] + ny * parents[:, 2])
            order = np.argsort(keys)
            _, starts, counts = np.unique(keys[order], return_index=True, return_counts=True)
            merge = (counts >= required_children) & ~np.logical_or.reduceat(active_face[order], starts)
            for values, tol in ((active_cols, merge_color_tol), (active_emis, merge_color_tol * .7)):
                ordered = values[order]
                span = np.maximum.reduceat(ordered, starts) - np.minimum.reduceat(ordered, starts)
                merge &= np.all(span <= tol, axis=1)
            keep[order] = ~np.repeat(merge, counts)

        if keep.any():
            pos = (active_coords[keep].astype(np.float32) + .5) * pitch
            final_pos.append(pos)
            final_size.append(np.full(len(pos), pitch, dtype=np.float32))
            final_col.append(active_cols[keep])
            final_emi.append(active_emis[keep])
            final_tier.append(np.full(len(pos), nearest_tier(pitch), dtype=np.uint8))
            final_cloth.append(np.zeros(len(pos), dtype=bool))
            nk = len(pos)
            final_hair.append(np.zeros(nk, dtype=bool))
            final_face.append(active_face[keep])
            final_drape.append(np.zeros(nk, dtype=np.float32))
            final_hair_w.append(np.zeros(nk, dtype=np.float32))
            final_part.append(active_parts[keep])
            final_metal.append(active_metals[keep])
        if keep.all():
            break

        active_parts = active_parts[order[starts[merge]]]
        active_metals = np.add.reduceat(active_metals[order], starts)[merge] / counts[merge]
        active_face = np.zeros(int(merge.sum()), dtype=bool)
        active_coords = parents[order[starts[merge]]]
        divisor = counts[merge, None].astype(np.float32)
        active_cols = np.add.reduceat(active_cols[order], starts)[merge] / divisor
        active_emis = np.add.reduceat(active_emis[order], starts)[merge] / divisor

    positions = np.concatenate(final_pos)
    sizes = np.concatenate(final_size)
    colors = np.concatenate(final_col)
    emissive = np.concatenate(final_emi)
    tiers = np.concatenate(final_tier)
    cloth_bool = np.concatenate(final_cloth)
    half = sizes[:, None] * .5
    lower = (positions - half).min(axis=0)
    upper = (positions + half).max(axis=0)
    positions -= [(lower[0] + upper[0]) * .5, lower[1], (lower[2] + upper[2]) * .5]

    hair_bool = np.concatenate(final_hair, axis=0).astype(bool)
    face_bool = np.concatenate(final_face, axis=0).astype(bool)
    drape_w = np.concatenate(final_drape, axis=0).astype(np.float32)
    hair_w = np.concatenate(final_hair_w, axis=0).astype(np.float32)
    parts_out = np.concatenate(final_part, axis=0).astype(np.int32)
    metals_out = np.concatenate(final_metal, axis=0).astype(np.float32)
    sc_out = np.zeros(len(positions), dtype=np.uint8)
    sc_out[cloth_bool] = 1
    sc_out[hair_bool] = 2
    sc_out[face_bool] = 3
    if bake_soft_shading:
        colors = bake_soft_material_shading(positions, colors, sc_out, drape_w, hair_w)

    return VoxelModel(
        name=name,
        positions=positions,
        sizes=sizes,
        colors=colors,
        emissive=emissive,
        tiers=tiers,
        base_pitch=base_pitch,
        source_triangles=total_tris,
        raw_voxel_count=raw_voxel_count,
        cloth_weights=drape_w,
        hair_mask=hair_bool,
        hair_weights=hair_w,
        face_mask=face_bool,
        soft_class=sc_out,
        part_ids=parts_out,
        metallic=metals_out,
        part_summary=part_summary,
    )


def voxelize_asset(
    path: str | Path,
    target_height: float = 1.60,
    base_pitch: float = 0.02,
    adaptive_merge: bool = True,
    merge_color_tol: float = 0.11,
    merge_min_children: int = 6,
    max_merge_levels: int = 2,
    *,
    auto_detect_soft: bool = False,
    part_overrides: Optional[Dict[int, int]] = None,
    bake_soft_shading: bool = False,
    face_pitch: Optional[float] = None,
    max_samples: int = 2_000_000,
) -> VoxelModel:
    """Load one VOX model or sample static GLB/OBJ triangle surfaces.

    Mesh sampling includes triangle vertices in max_samples. VOX files keep
    their authored cells and derive pitch from the requested height.
    """
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".vox":
        return load_vox(path, target_height=target_height)
    if ext in (".glb", ".vrm"):
        prims = _parse_glb_primitives(path)
    elif ext == ".obj":
        prims = _parse_obj_primitives(path)
    else:
        raise ValueError(f"Unsupported asset format: {ext} (supported: .glb, .obj, .vox)")
    return _voxelize_primitives(
        path.stem, prims, target_height=target_height, base_pitch=base_pitch,
        adaptive_merge=adaptive_merge, merge_color_tol=merge_color_tol,
        merge_min_children=merge_min_children, max_merge_levels=max_merge_levels,
        auto_detect_soft=auto_detect_soft,
        part_overrides=part_overrides,
        bake_soft_shading=bake_soft_shading,
        face_pitch=face_pitch,
        max_samples=max_samples,
    )
