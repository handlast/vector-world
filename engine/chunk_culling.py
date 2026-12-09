"""Universal 32m x 32m spatial chunk frustum culler + atmospheric depth fog, point lights & weather.

Designed to scale the ASCII engine from 25,000-voxel valleys to 100,000-500,000+ voxel
urban districts (e.g. Shibuya) while maintaining 60 FPS and rich night/depth atmosphere.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class SpatialChunk:
    key: tuple[int, int]
    indices: np.ndarray          # (M,) intp glyph indices
    center: np.ndarray           # (3,) float32 AABB center
    half_extents: np.ndarray     # (3,) float32 AABB half-size
    radius: float                # bounding sphere radius


@dataclass(frozen=True)
class PointLight:
    position: tuple[float, float, float]
    rgb: tuple[int, int, int]
    radius: float = 18.0
    intensity: float = 0.85


@dataclass(frozen=True)
class AtmosphereSettings:
    sky_top: tuple[int, int, int] = (10, 14, 28)
    sky_horizon: tuple[int, int, int] = (28, 36, 58)
    fog_color: tuple[int, int, int] = (18, 24, 42)
    fog_density: float = 0.0        # 0.0 = disabled (preserves legacy Sunfall Vale look)
    fog_start: float = 18.0
    weather: str = "none"           # "none" | "rain" | "ash" | "embers" | "dust"
    weather_intensity: float = 0.6
    point_lights: tuple[PointLight, ...] = ()


class SpatialChunkIndex:
    """Scene-agnostic 2D-grid spatial chunk index for fast frustum & distance culling."""

    def __init__(self, positions: np.ndarray, *, chunk_size: float = 32.0):
        self.chunk_size = max(8.0, float(chunk_size))
        self.total_glyphs = len(positions)
        self.chunks: list[SpatialChunk] = []
        if self.total_glyphs == 0:
            return
        pos = np.asarray(positions, dtype=np.float32)
        cx = np.floor(pos[:, 0] / self.chunk_size).astype(np.int32)
        cz = np.floor(pos[:, 2] / self.chunk_size).astype(np.int32)
        buckets: dict[tuple[int, int], list[int]] = {}
        for idx in range(self.total_glyphs):
            buckets.setdefault((int(cx[idx]), int(cz[idx])), []).append(idx)
        for key, member_list in buckets.items():
            arr = np.asarray(member_list, dtype=np.intp)
            sub = pos[arr]
            vmin = sub.min(axis=0)
            vmax = sub.max(axis=0)
            center = ((vmin + vmax) * 0.5).astype(np.float32)
            half_ext = ((vmax - vmin) * 0.5 + 1.0).astype(np.float32)
            radius = float(np.linalg.norm(half_ext))
            self.chunks.append(SpatialChunk(key=key, indices=arr, center=center, half_extents=half_ext, radius=radius))

        self._centers = np.stack([ch.center for ch in self.chunks], axis=0)
        self._radii = np.asarray([ch.radius for ch in self.chunks], dtype=np.float32)
        self._glyph_chunk_id = np.empty(self.total_glyphs, dtype=np.int32)
        for cid, ch in enumerate(self.chunks):
            self._glyph_chunk_id[ch.indices] = cid

    def visible_chunk_mask(
        self,
        cam_pos,
        cam_forward,
        *,
        fov_cos: float = 0.35,
        max_distance: float = 190.0,
    ) -> np.ndarray:
        """Vectorized bounding-sphere frustum & distance test across all spatial chunks (< 0.03 ms)."""
        if not self.chunks:
            return np.empty(0, dtype=np.bool_)
        cpos = np.asarray(cam_pos, dtype=np.float32)
        cfwd = np.asarray(cam_forward, dtype=np.float32)
        cfwd = cfwd / max(1e-5, float(np.linalg.norm(cfwd)))

        delta = self._centers - cpos[None, :]
        dist = np.linalg.norm(delta, axis=1)
        # Always keep chunks overlapping or very close to the camera
        near = dist <= (self._radii + 6.0)
        in_range = dist <= (float(max_distance) + self._radii)
        proj_fwd = delta @ cfwd
        # Sphere is in front of near plane or intersects frustum cone
        in_cone = proj_fwd + self._radii >= 0.0
        # Cone angular check: dot(dir, fwd) >= cos(half_fov) adjusted by angular radius
        safe_dist = np.maximum(1e-3, dist)
        sin_pad = np.minimum(1.0, self._radii / safe_dist)
        in_cone &= (proj_fwd / safe_dist + sin_pad) >= float(fov_cos)
        return near | (in_range & in_cone)

    def visible_glyph_mask(
        self,
        cam_pos,
        cam_forward,
        *,
        fov_cos: float = -0.15,
        max_distance: float = 280.0,
    ) -> np.ndarray:
        """O(1)-loop vectorized boolean mask of length `total_glyphs` for visible chunks."""
        if not self.chunks:
            return np.zeros(self.total_glyphs, dtype=np.bool_)
        cmask = self.visible_chunk_mask(cam_pos, cam_forward, fov_cos=fov_cos, max_distance=max_distance)
        return cmask[self._glyph_chunk_id]


def bake_point_lights_into_colors(
    positions: np.ndarray,
    normals: np.ndarray,
    base_rgb: np.ndarray,
    lights: tuple[PointLight, ...],
) -> np.ndarray:
    """Apply static/scene local point lights (neon signs, streetlamps, fires) to glyph RGBs."""
    if not lights or len(positions) == 0:
        return base_rgb
    pos = np.asarray(positions, dtype=np.float32)
    nrm = np.asarray(normals, dtype=np.float32)
    out = base_rgb.astype(np.float32).copy()
    for lt in lights:
        lpos = np.asarray(lt.position, dtype=np.float32)
        diff = lpos[None, :] - pos
        dist = np.linalg.norm(diff, axis=1)
        r = max(1.0, float(lt.radius))
        mask = dist < r
        if not np.any(mask):
            continue
        sub_d = dist[mask]
        atten = (1.0 - sub_d / r) ** 1.8 * float(lt.intensity)
        l_dir = diff[mask] / np.maximum(1e-4, sub_d[:, None])
        ndotl = 0.35 + 0.65 * np.clip(np.sum(nrm[mask] * l_dir, axis=1), 0.0, 1.0)
        contrib = (atten * ndotl)[:, None] * np.asarray(lt.rgb, dtype=np.float32)[None, :]
        out[mask] = np.clip(out[mask] + contrib, 0.0, 255.0)
    return out.astype(np.uint8)


def apply_atmosphere_and_weather(
    grid,
    depth_buffer: np.ndarray | None,
    atmosphere: AtmosphereSettings,
    elapsed: float,
    *,
    columns: int | None = None,
    rows: int | None = None,
):
    """Apply fast vectorized exponential depth fog + animated weather overlay to CompactGrid."""
    if grid is None:
        return
    cols = int(columns or getattr(grid, "columns", getattr(grid, "cols", getattr(grid, "width", 0))))
    rows = int(rows or getattr(grid, "rows", getattr(grid, "height", 0)))
    if cols <= 0 or rows <= 0:
        return
    total = cols * rows

    # 1) Exponential depth fog (separates foreground combat from distant city skyline!)
    if atmosphere.fog_density > 0.0 and depth_buffer is not None and len(depth_buffer) == total:
        d = np.asarray(depth_buffer, dtype=np.float32)
        valid = np.isfinite(d) & (d > atmosphere.fog_start) & (d < 1e6)
        if np.any(valid):
            fog_f = 1.0 - np.exp(-float(atmosphere.fog_density) * (d[valid] - float(atmosphere.fog_start)))
            fog_f = np.clip(fog_f, 0.0, 0.88)
            fr, fg, fb = (float(c) for c in atmosphere.fog_color)
            idx_v = np.flatnonzero(valid)

            # Blend both foreground glyph colors and background cell colors toward fog_color
            for buf_name in ("_colors", "_bg_colors"):
                buf = getattr(grid, buf_name, None)
                if buf is None:
                    continue
                arr = np.frombuffer(buf, dtype=np.uint32)
                vals = arr[idx_v]
                nonzero = vals > 0
                if not np.any(nonzero):
                    continue
                sub_idx = idx_v[nonzero]
                sub_val = vals[nonzero]
                sub_f = fog_f[nonzero]
                inv_f = 1.0 - sub_f
                # CompactGrid stores 0x00BBGGRR (COLORREF)
                r = (sub_val & 255).astype(np.float32) * inv_f + fr * sub_f
                g = ((sub_val >> 8) & 255).astype(np.float32) * inv_f + fg * sub_f
                b = ((sub_val >> 16) & 255).astype(np.float32) * inv_f + fb * sub_f
                packed = (
                    np.clip(r, 0, 255).astype(np.uint32)
                    | (np.clip(g, 0, 255).astype(np.uint32) << 8)
                    | (np.clip(b, 0, 255).astype(np.uint32) << 16)
                )
                arr[sub_idx] = packed

    # 2) Lightweight animated weather overlay (rain / ash / embers / dust)
    weather = str(atmosphere.weather or "none").lower()
    if weather == "none":
        return
    count = max(18, int(cols * rows * 0.0045 * max(0.2, float(atmosphere.weather_intensity))))
    t = float(elapsed)
    if weather == "rain":
        glyph, color = "/", "#6ea8d8"
        vy, vx = 42.0, -9.0
    elif weather == "embers":
        glyph, color = "*", "#ff8b3d"
        vy, vx = -7.5, 4.5
    elif weather == "ash":
        glyph, color = ".", "#a8b2c4"
        vy, vx = 6.5, 3.2
    else:  # dust
        glyph, color = ":", "#b8a890"
        vy, vx = 2.0, 11.0

    for i in range(count):
        # Deterministic fast hash per weather streak
        h1 = (i * 73856093) ^ 0x5A3C
        h2 = (i * 19349663) ^ 0x2F1B
        x0 = (h1 % cols) + vx * t + math.sin(t * 1.5 + i) * (0.4 if weather == "rain" else 1.5)
        y0 = (h2 % rows) + vy * t
        c = int(x0) % cols
        r = int(y0) % rows
        # Only draw weather on sky/empty/distant cells so it never obscures close foreground text
        if 1 < r < rows - 2:
            if grid._chars[r * cols + c] == " " or (depth_buffer is not None and depth_buffer[r * cols + c] > 18.0):
                grid.put(c, r, glyph, color)
