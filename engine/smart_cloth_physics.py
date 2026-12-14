"""3-Tier Intelligent Cloth & Hair Voxel Detection + Real-Time PBD Physics (V2).

Solves the real-world pitfalls of imported 3D assets (.glb / .vrm / .obj):
  1. Hollow-shell cavity solidification (3D + per-Y-slice 2D hole filling) so
     hollow surface-voxelized .glb torsos/helmets are NEVER misclassified as cloth.
  2. 3-Tier signal fusion for arbitrary anime hairstyles (waist-length hair,
     twin-tails, bangs covering eyes, spiky hair, braids, any facing direction):
       - Tier 1: Skeleton / VRM SpringBone hints (Head-descendant -> hair,
                 Torso/Limb-descendant -> cloth).
       - Tier 2: Name-agnostic Material/Primitive part-level classification
                 (keeps bangs/twin-tails/long hair intact as one semantic part
                 and rejects metallic helmets/armor).
       - Tier 3: Color-guided crown region growing for single-mesh "dead
                 sculptures" (facing-agnostic, stops at skin color boundary).
       - Override: Explicit `part_overrides` dict for 1-click user correction.
  3. Averaged-Jacobi PBD solver with actor yaw rotation, live anchor tracking,
     separate torso-cylinder (cloth) vs head-sphere (hair) colliders, combat
     tearing, and direct `rasterizer.offsets` engine integration.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import math
from typing import Dict, List, Optional, Tuple

import numpy as np
from scipy import ndimage


@dataclass
class SmartClothResult:
    cloth_mask: np.ndarray        # (N,) bool — True for detected cloth voxels
    anchor_mask: np.ndarray       # (N,) bool — True for cloth/hair voxels pinned to rigid body
    drape_weights: np.ndarray     # (N,) float32 in [0, 1] — BFS topological distance from anchor
    grid_ijk: np.ndarray          # (N, 3) int32 — integer voxel grid coordinates
    sheet_count: int              # number of coherent cloth sheets detected
    hair_mask: Optional[np.ndarray] = None     # (N,) bool — detected hair voxels
    hair_weights: Optional[np.ndarray] = None  # (N,) float32 in [0, 1] — skull root -> hair tip
    face_mask: Optional[np.ndarray] = None     # (N,) bool — detected face voxels (for 0.5cm super-res)
    soft_class: Optional[np.ndarray] = None    # (N,) uint8 — 0=rigid, 1=cloth, 2=hair, 3=face
    part_summary: Dict[int, str] = field(default_factory=dict)  # {part_id: "rigid"|"cloth"|"hair"|"face"}

    def __post_init__(self) -> None:
        n = len(self.cloth_mask)
        if self.hair_mask is None:
            self.hair_mask = np.zeros(n, dtype=bool)
        if self.hair_weights is None:
            self.hair_weights = np.zeros(n, dtype=np.float32)
        if self.face_mask is None:
            self.face_mask = np.zeros(n, dtype=bool)
        if self.soft_class is None:
            sc = np.zeros(n, dtype=np.uint8)
            sc[self.cloth_mask] = 1
            sc[self.hair_mask] = 2
            sc[self.face_mask] = 3
            self.soft_class = sc


def _solidify_closed_shells(occ: np.ndarray) -> np.ndarray:
    """Fill closed 3D cavities AND closed horizontal 2D cross-sections (Y-slices).

    For vertical humanoids (gy >= max(gx, gz) * 0.85), Y-slice filling solidifies
    hollow torsos, limbs, and heads WITHOUT bridging the air gap between a hanging
    cape and the back. For horizontal/compact objects (quadrupeds, helmets), also
    fill X/Z cross-sections.
    """
    # Seal only true 1-voxel surface pinholes (>= 4 of 6 face neighbors occupied),
    # which closes rasterization holes WITHOUT bridging the air gap between a cape and back!
    nb6 = (
        occ[2:, 1:-1, 1:-1].astype(np.uint8) + occ[:-2, 1:-1, 1:-1].astype(np.uint8)
        + occ[1:-1, 2:, 1:-1].astype(np.uint8) + occ[1:-1, :-2, 1:-1].astype(np.uint8)
        + occ[1:-1, 1:-1, 2:].astype(np.uint8) + occ[1:-1, 1:-1, :-2].astype(np.uint8)
    )
    sealed = occ.copy()
    sealed[1:-1, 1:-1, 1:-1] |= (nb6 >= 4)
    solid = ndimage.binary_fill_holes(sealed)
    gx, gy, gz = occ.shape
    for y in range(1, gy - 1):
        if np.any(solid[:, y, :]):
            solid[:, y, :] = ndimage.binary_fill_holes(solid[:, y, :])
    if max(gx, gz) > gy * 0.95:
        for x in range(1, gx - 1):
            if np.any(solid[x, :, :]):
                solid[x, :, :] = ndimage.binary_fill_holes(solid[x, :, :])
        for z in range(1, gz - 1):
            if np.any(solid[:, :, z]):
                solid[:, :, z] = ndimage.binary_fill_holes(solid[:, :, z])
    return solid


def _perceptual_color_dist(rgb: np.ndarray, ref: np.ndarray) -> np.ndarray:
    """Fast redmean-like perceptual RGB distance in [0, ~1.73]."""
    d = rgb - ref[None, :]
    return np.sqrt(2.0 * d[:, 0] ** 2 + 4.0 * d[:, 1] ** 2 + 3.0 * d[:, 2] ** 2) / 3.0


def _measure_solid_thin_sheet(
    solid: np.ndarray,
    ox: np.ndarray,
    oy: np.ndarray,
    oz: np.ndarray,
    max_shell_thickness: int,
) -> np.ndarray:
    """Measure X/Z ray thickness on the solidified occupancy grid."""
    n = len(ox)
    gx_pad, _, gz_pad = solid.shape
    reach = max_shell_thickness + 1
    thick_x = np.ones(n, dtype=np.int32)
    thick_z = np.ones(n, dtype=np.int32)
    air_xp = np.zeros(n, dtype=bool)
    air_xm = np.zeros(n, dtype=bool)
    air_zp = np.zeros(n, dtype=bool)
    air_zm = np.zeros(n, dtype=bool)

    for step in range(1, reach + 1):
        xp = ox + step < gx_pad
        xm = ox - step >= 0
        zp = oz + step < gz_pad
        zm = oz - step >= 0

        oxp = np.zeros(n, dtype=bool)
        oxm = np.zeros(n, dtype=bool)
        ozp = np.zeros(n, dtype=bool)
        ozm = np.zeros(n, dtype=bool)

        oxp[xp] = solid[ox[xp] + step, oy[xp], oz[xp]]
        oxm[xm] = solid[ox[xm] - step, oy[xm], oz[xm]]
        ozp[zp] = solid[ox[zp], oy[zp], oz[zp] + step]
        ozm[zm] = solid[ox[zm], oy[zm], oz[zm] - step]

        thick_x += (~air_xp & oxp).astype(np.int32)
        thick_x += (~air_xm & oxm).astype(np.int32)
        thick_z += (~air_zp & ozp).astype(np.int32)
        thick_z += (~air_zm & ozm).astype(np.int32)

        air_xp |= ~oxp
        air_xm |= ~oxm
        air_zp |= ~ozp
        air_zm |= ~ozm

    thin_x = (thick_x <= max_shell_thickness) & air_xp & air_xm
    thin_z = (thick_z <= max_shell_thickness) & air_zp & air_zm
    return thin_x | thin_z


def detect_cloth_voxels_smart(
    positions: np.ndarray,
    base_pitch: float,
    hint_mask: Optional[np.ndarray] = None,
    hair_hint_mask: Optional[np.ndarray] = None,
    face_hint_mask: Optional[np.ndarray] = None,
    colors: Optional[np.ndarray] = None,
    part_ids: Optional[np.ndarray] = None,
    metallic: Optional[np.ndarray] = None,
    part_overrides: Optional[Dict[int, int]] = None,
    max_shell_thickness: int = 2,
    min_sheet_voxels: int = 18,
    detect_hair: bool = True,
    hair_color_tol: float = 0.22,
) -> SmartClothResult:
    """Detect cloth & hair voxels using 3-tier fusion (Rig -> Part -> Color+Geometry).

    Works cleanly on hollow .glb/.vrm surface meshes, arbitrary anime hairstyles
    (long waist-length hair, twin-tails, bangs, spiky hair), and any facing axis.
    """
    n = len(positions)
    if n == 0:
        empty_b = np.zeros(0, dtype=bool)
        empty_f = np.zeros(0, dtype=np.float32)
        return SmartClothResult(empty_b, empty_b, empty_f, np.zeros((0, 3), dtype=np.int32), 0)

    pitch = max(1e-5, float(base_pitch))
    pos = np.asarray(positions, dtype=np.float32)
    cells = (pos.astype(np.float64) - pos.min(axis=0)) / pitch
    if not np.isfinite(cells).all() or float(cells.max()) >= np.iinfo(np.int32).max - 3:
        raise ValueError("Invalid smart cloth voxel coordinates")
    ijk_raw = np.floor(cells + 0.25).astype(np.int32)
    ijk = ijk_raw - ijk_raw.min(axis=0)
    dims = ijk.max(axis=0) + 1

    gx, gy, gz = int(dims[0]), int(dims[1]), int(dims[2])
    if (gx + 2) * (gy + 2) * (gz + 2) > 8_000_000:
        raise ValueError("Smart cloth exceeds dense grid budget; increase base_pitch.")
    occ = np.zeros((gx + 2, gy + 2, gz + 2), dtype=bool)
    ox, oy, oz = ijk[:, 0] + 1, ijk[:, 1] + 1, ijk[:, 2] + 1
    occ[ox, oy, oz] = True

    # 0. Solidify closed hollow cavities BEFORE measuring thin shells!
    solid = _solidify_closed_shells(occ)
    thin_sheet = _measure_solid_thin_sheet(solid, ox, oy, oz, max_shell_thickness)

    occ_up = occ[ox, oy + 1, oz]
    occ_dn = occ[ox, oy - 1, oz]
    exposed_surface = (
        (~solid[ox + 1, oy, oz]) | (~solid[ox - 1, oy, oz]) |
        (~solid[ox, oy + 1, oz]) | (~solid[ox, oy - 1, oz]) |
        (~solid[ox, oy, oz + 1]) | (~solid[ox, oy, oz - 1])
    )
    all_idx_grid = np.full(occ.shape, -1, dtype=np.int32)
    all_idx_grid[ox, oy, oz] = np.arange(n, dtype=np.int32)

    y_min = float(pos[:, 1].min())
    y_max = float(pos[:, 1].max())
    y_span = max(1e-4, y_max - y_min)
    y_norm = (pos[:, 1] - y_min) / y_span
    body_band = (y_norm >= 0.04) & (y_norm <= 0.86)

    metal = (
        np.asarray(metallic, dtype=np.float32)
        if metallic is not None and len(metallic) == n
        else np.zeros(n, dtype=np.float32)
    )
    cols = (
        np.asarray(colors, dtype=np.float32)
        if colors is not None and len(colors) == n
        else None
    )
    pids = (
        np.asarray(part_ids, dtype=np.int32)
        if part_ids is not None and len(part_ids) == n
        else None
    )
    overrides = dict(part_overrides or {})

    cloth_mask = np.zeros(n, dtype=bool)
    hair_mask = np.zeros(n, dtype=bool)
    face_mask = np.zeros(n, dtype=bool)
    locked_rigid = np.zeros(n, dtype=bool)
    part_summary: Dict[int, str] = {}

    # ------------------------------------------------------------------
    # TIER 1: Explicit Rig / VRM SpringBone / Morph-Target Face Hints
    # ------------------------------------------------------------------
    has_face_hint = face_hint_mask is not None and len(face_hint_mask) == n and bool(np.any(face_hint_mask))
    has_hair_hint = hair_hint_mask is not None and len(hair_hint_mask) == n and bool(np.any(hair_hint_mask))
    has_cloth_hint = hint_mask is not None and len(hint_mask) == n and bool(np.any(hint_mask))
    if has_face_hint:
        face_mask |= np.asarray(face_hint_mask, dtype=bool)
        locked_rigid |= face_mask
    if has_hair_hint and detect_hair:
        hair_mask |= np.asarray(hair_hint_mask, dtype=bool) & (~face_mask)
    if has_cloth_hint:
        cloth_mask |= np.asarray(hint_mask, dtype=bool) & (~hair_mask) & (~face_mask)

    # ------------------------------------------------------------------
    # TIER 2: Name-Agnostic Material/Primitive Part-Level Classification
    # ------------------------------------------------------------------
    resolved_by_parts = False
    if pids is not None:
        uniq_parts = [int(p) for p in np.unique(pids)]
        if len(uniq_parts) >= 2:
            resolved_by_parts = True
            # First apply explicit user overrides
            for pid in uniq_parts:
                pmask = pids == pid
                if pid in overrides:
                    ov = int(overrides[pid])
                    if ov == 3:
                        face_mask |= pmask
                        locked_rigid |= pmask
                        cloth_mask &= ~pmask
                        hair_mask &= ~pmask
                        part_summary[pid] = "face"
                    elif ov == 2 and detect_hair:
                        hair_mask |= pmask
                        cloth_mask &= ~pmask
                        face_mask &= ~pmask
                        part_summary[pid] = "hair"
                    elif ov == 1:
                        cloth_mask |= pmask
                        hair_mask &= ~pmask
                        face_mask &= ~pmask
                        part_summary[pid] = "cloth"
                    else:
                        locked_rigid |= pmask
                        cloth_mask &= ~pmask
                        hair_mask &= ~pmask
                        face_mask &= ~pmask
                        part_summary[pid] = "rigid"

            # Score remaining parts as coherent units (preserves bangs, twin-tails, long hair)
            crown_candidates: List[Tuple[float, int]] = []
            for pid in uniq_parts:
                if pid in part_summary:
                    continue
                pmask = pids == pid
                cnt = int(pmask.sum())
                if cnt == 0:
                    part_summary[pid] = "rigid"
                    continue
                # Respect Tier-1 hints if majority of this part is hinted (Morph-target Face first!)
                if float(face_mask[pmask].mean()) >= 0.45:
                    face_mask |= pmask
                    locked_rigid |= pmask
                    part_summary[pid] = "face"
                    continue
                if detect_hair and float(hair_mask[pmask].mean()) >= 0.45:
                    hair_mask |= pmask
                    part_summary[pid] = "hair"
                    continue
                if float(cloth_mask[pmask].mean()) >= 0.45:
                    cloth_mask |= pmask & (~hair_mask)
                    part_summary[pid] = "cloth"
                    continue

                p_yn = y_norm[pmask]
                p_ymax = float(p_yn.max())
                p_ymin = float(p_yn.min())
                p_span = p_ymax - p_ymin
                p_top_frac = float((p_yn >= 0.78).mean())
                p_metal = float(metal[pmask].mean())
                p_thin = float(thin_sheet[pmask].mean())

                # Hair part: low metal, reaches crown (>=0.88), upper mass in head, NOT full-body mesh
                if (
                    detect_hair
                    and p_metal < 0.45
                    and p_ymax >= 0.88
                    and p_top_frac >= 0.20
                    and p_span <= 0.74
                    and cnt >= 12
                ):
                    # Prefer parts sitting higher / thinner / more exterior (hair sits outside skull)
                    crown_score = p_ymax * 2.0 + p_thin * 0.8 + (1.0 - p_span) * 0.3
                    crown_candidates.append((crown_score, pid))
                    continue

                # Cloth part: evaluate thinness on THIS part's own solidified grid so
                # a cape/coat hugging the torso back isn't masked by the solid body behind it.
                p_own_thin = p_thin
                if p_metal < 0.55 and cnt >= min_sheet_voxels and p_ymin < 0.85 and p_own_thin < 0.42:
                    p_occ = np.zeros_like(occ, dtype=bool)
                    p_ox, p_oy, p_oz = ox[pmask], oy[pmask], oz[pmask]
                    p_occ[p_ox, p_oy, p_oz] = True
                    p_solid = _solidify_closed_shells(p_occ)
                    p_own_thin = float(_measure_solid_thin_sheet(p_solid, p_ox, p_oy, p_oz, max_shell_thickness).mean())

                if p_metal < 0.55 and p_own_thin >= 0.42 and cnt >= min_sheet_voxels and p_ymin < 0.85:
                    cloth_mask |= pmask
                    part_summary[pid] = "cloth"
                else:
                    part_summary[pid] = "rigid"

            if crown_candidates:
                crown_candidates.sort(reverse=True)
                # If multiple parts sit at crown (e.g. bangs + back hair, or hair + head skin),
                # select hair parts that either sit at very top or are thin/spiky; avoid marking
                # a solid inner face/head block when a higher/thinner hair part already covers crown.
                best_score, best_pid = crown_candidates[0]
                for sc_val, pid in crown_candidates:
                    pmask = pids == pid
                    p_thin = float(thin_sheet[pmask].mean())
                    p_ymax = float(y_norm[pmask].max())
                    if pid == best_pid or (p_ymax >= 0.92 and sc_val >= best_score - 0.35) or p_thin >= 0.35:
                        hair_mask |= pmask
                        part_summary[pid] = "hair"
                    else:
                        part_summary[pid] = "rigid"
        elif len(uniq_parts) == 1:
            pid = uniq_parts[0]
            if pid in overrides:
                ov = int(overrides[pid])
                resolved_by_parts = True
                if ov == 2 and detect_hair:
                    hair_mask[:] = True
                    part_summary[pid] = "hair"
                elif ov == 1:
                    cloth_mask[:] = True
                    part_summary[pid] = "cloth"
                else:
                    locked_rigid[:] = True
                    part_summary[pid] = "rigid"

    # ------------------------------------------------------------------
    # TIER 3: Solidified Thin-Shell Cloth + Color-Guided Hair Fallback
    # Tier-3 Hair Fallback (only if Tier 1 & Tier 2 did not already classify hair)
    if detect_hair and not np.any(hair_mask) and not resolved_by_parts:
        crown_seeds_mask = (y_norm >= 0.92) & exposed_surface & (~cloth_mask) & (~locked_rigid)
        if np.any(crown_seeds_mask) and float(metal[crown_seeds_mask].mean()) < 0.45:
            if cols is not None:
                # Color-guided surface region growing from crown (facing-agnostic!)
                # Automatically follows bangs, twin-tails, and waist-length hair,
                # and stops cleanly at the skin/face color boundary.
                crown_rgb = np.median(cols[crown_seeds_mask], axis=0)
                mid_head_mask = (y_norm >= 0.82) & (y_norm < 0.90) & exposed_surface & (~cloth_mask)
                color_contrast = 1.0
                if np.any(mid_head_mask):
                    mid_dist = _perceptual_color_dist(cols[mid_head_mask], crown_rgb)
                    # Require real color distinction between crown hair and face/body
                    # so uniform monochrome objects (e.g. a single-color helmet/statue) aren't hair
                    color_contrast = float(np.percentile(mid_dist, 75))

                if color_contrast >= 0.12:
                    all_dist = _perceptual_color_dist(cols, crown_rgb)
                    seed_idx = np.where(crown_seeds_mask & (all_dist <= hair_color_tol))[0]
                    if len(seed_idx) > 0:
                        q_col: deque[int] = deque(int(i) for i in seed_idx)
                        hair_mask[seed_idx] = True
                        while q_col:
                            u = q_col.popleft()
                            ux, uy, uz = int(ox[u]), int(oy[u]), int(oz[u])
                            for dx in (-1, 0, 1):
                                for dy in (-1, 0, 1):
                                    for dz in (-1, 0, 1):
                                        if dx == 0 and dy == 0 and dz == 0:
                                            continue
                                        nb = int(all_idx_grid[ux + dx, uy + dy, uz + dz])
                                        if (
                                            nb >= 0
                                            and not hair_mask[nb]
                                            and not cloth_mask[nb]
                                            and not locked_rigid[nb]
                                            and exposed_surface[nb]
                                            and y_norm[nb] >= 0.35
                                            and metal[nb] < 0.45
                                            and all_dist[nb] <= hair_color_tol
                                        ):
                                            hair_mask[nb] = True
                                            q_col.append(nb)
            else:
                # Pure geometry-only fallback (no colors & no parts provided)
                head_band = y_norm >= 0.84
                if np.any(head_band):
                    thin_y = (~occ_up) & (~occ_dn)
                    head_spikes = (y_norm >= 0.78) & (thin_sheet | thin_y) & (~cloth_mask)
                    crown_cap = (y_norm >= 0.92) & exposed_surface & (~cloth_mask)
                    hair_mask = (head_spikes | crown_cap) & (~locked_rigid)
                    q_hair = deque(int(i) for i in np.where(hair_mask & (y_norm >= 0.82))[0])
                    while q_hair:
                        u = q_hair.popleft()
                        ux, uy, uz = int(ox[u]), int(oy[u]), int(oz[u])
                        for dx, dy, dz in ((0, -1, 0), (1, -1, 0), (-1, -1, 0), (0, -1, 1), (0, -1, -1)):
                            nb = int(all_idx_grid[ux + dx, uy + dy, uz + dz])
                            if nb >= 0 and not hair_mask[nb] and not cloth_mask[nb] and thin_sheet[nb] and y_norm[nb] >= 0.55:
                                hair_mask[nb] = True
                                q_hair.append(nb)

    # ------------------------------------------------------------------
    struct26 = np.ones((3, 3, 3), dtype=np.int32)
    cand = (thin_sheet & body_band & (metal < 0.55) & (~hair_mask) & (~locked_rigid)) | cloth_mask
    cand_grid = np.zeros_like(occ, dtype=bool)
    cand_grid[ox[cand], oy[cand], oz[cand]] = True
    labeled, num_comp = ndimage.label(cand_grid, structure=struct26)
    voxel_comp = labeled[ox, oy, oz]

    kept_sheets = 0
    for cid in range(1, num_comp + 1):
        members = np.where(voxel_comp == cid)[0]
        if len(members) < min_sheet_voxels and not np.any(cloth_mask[members]):
            continue
        m_pos = pos[members]
        ext = m_pos.max(axis=0) - m_pos.min(axis=0)
        if float(ext.max()) < pitch * 3.5 and not np.any(cloth_mask[members]):
            continue
        # Reject skinny vertical rods/limbs (narrow in BOTH X and Z): a true cloth sheet
        # must be wide along at least one horizontal axis (>= 4 voxels) while thin in the other.
        if not np.any(cloth_mask[members]) and max(float(ext[0]), float(ext[2])) < pitch * 3.5:
            continue
        cloth_mask[members] = True
        kept_sheets += 1

        # Grow coplanar outer-shell cloth upward to shoulder/collar without leaking into torso
        if not resolved_by_parts:
            span_x = float(ext[0])
            span_z = float(ext[2])
            if span_z <= pitch * (max_shell_thickness + 0.5) and span_x > pitch * 2.5:
                sheet_z_vals = set(int(z) for z in oz[members])
                q_grow = deque(int(m) for m in members)
                while q_grow:
                    u = q_grow.popleft()
                    ux, uy, uz = int(ox[u]), int(oy[u]), int(oz[u])
                    for dx, dy in ((0, 1), (1, 0), (-1, 0), (1, 1), (-1, 1)):
                        nb = int(all_idx_grid[ux + dx, uy + dy, uz])
                        if (
                            nb >= 0
                            and not cloth_mask[nb]
                            and not hair_mask[nb]
                            and not locked_rigid[nb]
                            and body_band[nb]
                            and exposed_surface[nb]
                            and int(oz[nb]) in sheet_z_vals
                        ):
                            cloth_mask[nb] = True
                            voxel_comp[nb] = cid
                            q_grow.append(nb)
            elif span_x <= pitch * (max_shell_thickness + 0.5) and span_z > pitch * 2.5:
                sheet_x_vals = set(int(x) for x in ox[members])
                q_grow = deque(int(m) for m in members)
                while q_grow:
                    u = q_grow.popleft()
                    ux, uy, uz = int(ox[u]), int(oy[u]), int(oz[u])
                    for dz, dy in ((0, 1), (1, 0), (-1, 0), (1, 1), (-1, 1)):
                        nb = int(all_idx_grid[ux, uy + dy, uz + dz])
                        if (
                            nb >= 0
                            and not cloth_mask[nb]
                            and not hair_mask[nb]
                            and not locked_rigid[nb]
                            and body_band[nb]
                            and exposed_surface[nb]
                            and int(ox[nb]) in sheet_x_vals
                        ):
                            cloth_mask[nb] = True
                            voxel_comp[nb] = cid
                            q_grow.append(nb)

    # ------------------------------------------------------------------
    # 3. Compute Anchor Seams & Topological BFS Drape/Hair Weights
    # ------------------------------------------------------------------
    rigid_mask = (~cloth_mask) & (~hair_mask)
    rigid_grid = np.zeros_like(occ, dtype=bool)
    rigid_grid[ox[rigid_mask], oy[rigid_mask], oz[rigid_mask]] = True
    rigid_dilated = ndimage.binary_dilation(rigid_grid, structure=struct26)

    anchor_mask = (cloth_mask | hair_mask) & rigid_dilated[ox, oy, oz]

    # Cloth drape weights [0..1]
    drape_weights = np.zeros(n, dtype=np.float32)
    if np.any(cloth_mask):
        cloth_grid = np.zeros_like(occ, dtype=bool)
        cloth_grid[ox[cloth_mask], oy[cloth_mask], oz[cloth_mask]] = True
        c_labeled, c_num = ndimage.label(cloth_grid, structure=struct26)
        c_comp = c_labeled[ox, oy, oz]
        kept_sheets = int(c_num)

        cloth_idx_grid = np.full(occ.shape, -1, dtype=np.int32)
        c_indices = np.where(cloth_mask)[0]
        cloth_idx_grid[ox[c_indices], oy[c_indices], oz[c_indices]] = c_indices

        for cid in range(1, c_num + 1):
            members = np.where(c_comp == cid)[0]
            if len(members) == 0:
                continue
            seeds = members[anchor_mask[members]]
            if len(seeds) == 0:
                top_y = oy[members].max()
                seeds = members[oy[members] >= top_y - 1]
                anchor_mask[seeds] = True

            dist: Dict[int, int] = {int(s): 0 for s in seeds}
            q: deque[int] = deque(int(s) for s in seeds)
            while q:
                u = q.popleft()
                du = dist[u]
                ux, uy, uz = int(ox[u]), int(oy[u]), int(oz[u])
                for dx, dy, dz in (
                    (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1),
                    (1, -1, 0), (-1, -1, 0), (0, -1, 1), (0, -1, -1),
                    (1, 1, 0), (-1, 1, 0), (0, 1, 1), (0, 1, -1),
                ):
                    nb = int(cloth_idx_grid[ux + dx, uy + dy, uz + dz])
                    if nb >= 0 and nb not in dist:
                        dist[nb] = du + 1
                        q.append(nb)

            max_d = max(1, max(dist.values()))
            for idx_i, d_val in dist.items():
                drape_weights[idx_i] = 0.0 if d_val == 0 else float(np.power(d_val / float(max_d), 1.25))

    # Hair root-to-tip weights [0..1]
    hair_weights = np.zeros(n, dtype=np.float32)
    if np.any(hair_mask):
        h_indices = np.where(hair_mask)[0]
        hair_idx_grid = np.full(occ.shape, -1, dtype=np.int32)
        hair_idx_grid[ox[h_indices], oy[h_indices], oz[h_indices]] = h_indices

        h_seeds = h_indices[anchor_mask[h_indices]]
        if len(h_seeds) == 0:
            top_y = oy[h_indices].max()
            h_seeds = h_indices[oy[h_indices] >= top_y - 1]
            anchor_mask[h_seeds] = True

        h_dist: Dict[int, int] = {int(s): 0 for s in h_seeds}
        hq: deque[int] = deque(int(s) for s in h_seeds)
        while hq:
            u = hq.popleft()
            du = h_dist[u]
            ux, uy, uz = int(ox[u]), int(oy[u]), int(oz[u])
            for dx, dy, dz in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
                nb = int(hair_idx_grid[ux + dx, uy + dy, uz + dz])
                if nb >= 0 and nb not in h_dist:
                    h_dist[nb] = du + 1
                    hq.append(nb)

        max_hd = max(1, max(h_dist.values()))
        for idx_i, d_val in h_dist.items():
            hair_weights[idx_i] = 0.0 if d_val == 0 else float(min(1.0, d_val / float(max_hd)))

    # 4. Separate Face Region (soft_class=3) from Hair & Cloth for targeted 0.5cm super-sampling
    if not np.any(face_mask) and np.any(hair_mask):
        # Head skin/face sits in the head band (0.80..0.95) on exposed non-hair, non-cloth, non-metallic voxels
        head_non_hair = (y_norm >= 0.80) & (y_norm <= 0.95) & exposed_surface & (~hair_mask) & (~cloth_mask) & (metal < 0.45)
        if np.any(head_non_hair):
            face_mask |= head_non_hair
            if pids is not None:
                for pid in np.unique(pids[head_non_hair]):
                    ip = int(pid)
                    if part_summary.get(ip) == "rigid":
                        pm = pids == ip
                        if float((y_norm[pm] >= 0.78).mean()) >= 0.75:
                            face_mask |= pm
                            part_summary[ip] = "face"

    soft_class = np.zeros(n, dtype=np.uint8)
    soft_class[cloth_mask] = 1
    soft_class[hair_mask] = 2
    soft_class[face_mask] = 3

    return SmartClothResult(
        cloth_mask=cloth_mask,
        anchor_mask=anchor_mask,
        drape_weights=drape_weights,
        grid_ijk=ijk,
        sheet_count=kept_sheets,
        hair_mask=hair_mask,
        hair_weights=hair_weights,
        face_mask=face_mask,
        soft_class=soft_class,
        part_summary=part_summary,
    )


def bake_soft_material_shading(
    positions: np.ndarray,
    colors: np.ndarray,
    soft_class: np.ndarray,
    drape_weights: np.ndarray,
    hair_weights: np.ndarray,
) -> np.ndarray:
    """Enhance voxel colors with anime hair crown sheen + subtle cloth drape depth."""
    out = np.asarray(colors, dtype=np.float32).copy()
    if len(out) == 0:
        return out

    hair_m = soft_class == 2
    if np.any(hair_m):
        hy = positions[hair_m, 1]
        y0, y1 = float(hy.min()), float(hy.max())
        y_rel = (hy - y0) / max(1e-4, y1 - y0)
        # Anime angel-ring specular band around upper-middle crown (y_rel ~ 0.72)
        ring = np.exp(-((y_rel - 0.72) / 0.13) ** 2).astype(np.float32)
        hw = np.clip(hair_weights[hair_m], 0.0, 1.0)
        # Subtle deeper roots (0.90) -> crisp tips (1.06) + cool-white specular highlight
        grad = (0.90 + 0.16 * hw)[:, None]
        out[hair_m] = np.clip(out[hair_m] * grad + ring[:, None] * 0.14, 0.0, 1.0)

    cloth_m = soft_class == 1
    if np.any(cloth_m):
        cw = np.clip(drape_weights[cloth_m], 0.0, 1.0)
        # Gentle velvet/matte falloff from shoulder (1.02) to hem (0.92)
        out[cloth_m] = np.clip(out[cloth_m] * (1.02 - 0.10 * cw)[:, None], 0.0, 1.0)

    return out


# ---------------------------------------------------------------------------
# Real-Time Vectorized PBD / Verlet Cloth & Hair Voxel Physics Solver (V2)
# ---------------------------------------------------------------------------

class ClothVoxelSolver:
    """Lightweight vectorized Averaged-Jacobi PBD solver for cloth & hair voxels.

    V2 upgrades:
      - Rotates world `actor_vel` into actor-local space via `actor_yaw` so
        turning 180 degrees never blows the cape into the actor's face.
      - Supports live `anchor_deltas` from skeleton animation so pinned collar
        and scalp anchors follow punches, leaps, and tilts.
      - Separates torso-cylinder collision (cloth only) from head-sphere
        collision (hair only) so hair never clips skull or explodes off torso.
      - Supports live combat tearing (`tear_sphere`) and direct world-space
        offset export (`world_displacements`) for Vector World's `rasterizer.offsets`.
    """

    def __init__(
        self,
        local_positions: np.ndarray,
        cloth_result: SmartClothResult,
        base_pitch: float,
        gravity: float = -9.8,
        damping: float = 0.94,
        stiffness: float = 0.78,
        constraint_iters: int = 3,
    ) -> None:
        self.base_pitch = float(base_pitch)
        self.gravity = float(gravity)
        self.damping = float(damping)
        self.stiffness = float(stiffness)
        self.constraint_iters = max(1, int(constraint_iters))

        soft_mask = cloth_result.cloth_mask | cloth_result.hair_mask
        self.cloth_indices = np.where(soft_mask)[0].astype(np.int32)
        self.rigid_indices = np.where(~soft_mask)[0].astype(np.int32)
        self.is_hair = cloth_result.hair_mask[self.cloth_indices].copy()
        self.is_cloth = ~self.is_hair
        m = len(self.cloth_indices)

        self.rest_local = np.asarray(local_positions[self.cloth_indices], dtype=np.float32).copy()
        self.pos = self.rest_local.copy()
        self.prev_pos = self.rest_local.copy()
        self.pinned = cloth_result.anchor_mask[self.cloth_indices].copy()
        self.drape_weights = cloth_result.drape_weights[self.cloth_indices].copy()
        self.hair_weights = cloth_result.hair_weights[self.cloth_indices].copy()
        self.torn_mask = np.zeros(m, dtype=bool)

        # Separate colliders: torso cylinder (for cloth) + head sphere (for hair)
        if len(self.rigid_indices) > 0:
            rpos = local_positions[self.rigid_indices]
            ry_min, ry_max = float(rpos[:, 1].min()), float(rpos[:, 1].max())
            ry_span = max(1e-4, ry_max - ry_min)
            torso_pts = rpos[(rpos[:, 1] >= ry_min + 0.25 * ry_span) & (rpos[:, 1] <= ry_min + 0.82 * ry_span)]
            if len(torso_pts) == 0:
                torso_pts = rpos
            self.body_cx = float(0.5 * (torso_pts[:, 0].min() + torso_pts[:, 0].max()))
            self.body_cz = float(0.5 * (torso_pts[:, 2].min() + torso_pts[:, 2].max()))
            rx = 0.5 * (torso_pts[:, 0].max() - torso_pts[:, 0].min())
            rz = 0.5 * (torso_pts[:, 2].max() - torso_pts[:, 2].min())
            self.body_radius = max(base_pitch * 2.0, float(min(rx, rz)) * 0.72)
            self.body_y_min = ry_min
            self.body_y_max = ry_min + 0.85 * ry_span

            head_pts = rpos[rpos[:, 1] >= ry_min + 0.84 * ry_span]
            if len(head_pts) > 0:
                self.head_center = np.array([
                    0.5 * (head_pts[:, 0].min() + head_pts[:, 0].max()),
                    0.5 * (head_pts[:, 1].min() + head_pts[:, 1].max()),
                    0.5 * (head_pts[:, 2].min() + head_pts[:, 2].max()),
                ], dtype=np.float32)
                hr = 0.5 * float(np.min(head_pts.max(axis=0) - head_pts.min(axis=0)))
                self.head_radius = max(base_pitch * 1.5, hr * 0.82)
            else:
                self.head_center = np.zeros(3, dtype=np.float32)
                self.head_radius = 0.0
        else:
            self.body_cx = 0.0
            self.body_cz = 0.0
            self.body_radius = 0.0
            self.body_y_min = 0.0
            self.body_y_max = 0.0
            self.head_center = np.zeros(3, dtype=np.float32)
            self.head_radius = 0.0

        # Build structural + shear springs ONLY within same soft class (cloth-cloth, hair-hair)
        ijk = cloth_result.grid_ijk[self.cloth_indices]
        coord_to_local: Dict[Tuple[int, int, int], int] = {
            (int(c[0]), int(c[1]), int(c[2])): idx for idx, c in enumerate(ijk)
        }
        e_a: List[int] = []
        e_b: List[int] = []
        e_rest: List[float] = []

        neighbor_offsets = (
            (1, 0, 0), (0, 1, 0), (0, 0, 1),
            (1, 1, 0), (1, -1, 0), (0, 1, 1), (0, 1, -1),
        )
        for idx, c in enumerate(ijk):
            cx, cy, cz = int(c[0]), int(c[1]), int(c[2])
            cls_i = bool(self.is_hair[idx])
            for dx, dy, dz in neighbor_offsets:
                nb = coord_to_local.get((cx + dx, cy + dy, cz + dz))
                if nb is not None and bool(self.is_hair[nb]) == cls_i:
                    e_a.append(idx)
                    e_b.append(nb)
                    dist = float(np.linalg.norm(self.rest_local[nb] - self.rest_local[idx]))
                    e_rest.append(max(1e-4, dist))

        self.edge_a = np.array(e_a, dtype=np.int32)
        self.edge_b = np.array(e_b, dtype=np.int32)
        self.edge_rest = np.array(e_rest, dtype=np.float32)
        self.edge_active = np.ones(len(e_a), dtype=bool)
        self.time = 0.0
        self._last_world_anchor: Optional[np.ndarray] = None

    def step(
        self,
        dt: float,
        actor_vel: Tuple[float, float, float] = (0.0, 0.0, 0.0),
        shockwave: Optional[Tuple[float, float, float, float]] = None,
        actor_yaw: float = 0.0,
        anchor_deltas: Optional[np.ndarray] = None,
    ) -> np.ndarray:
        """Advance cloth & hair voxels by `dt` seconds in actor-local space."""
        m = len(self.pos)
        if m == 0:
            return self.pos

        h = max(0.001, min(0.033, float(dt)))
        self.time += h

        # Rotate world velocity into actor-local coordinates using -actor_yaw
        wvx, wvy, wvz = float(actor_vel[0]), float(actor_vel[1]), float(actor_vel[2])
        if abs(actor_yaw) > 1e-5:
            cy = math.cos(-actor_yaw)
            sy = math.sin(-actor_yaw)
            vx = wvx * cy - wvz * sy
            vz = wvx * sy + wvz * cy
        else:
            vx, vz = wvx, wvz
        vy = wvy

        # Target anchor positions (static rest_local or live skeleton-tracked rest_local + delta)
        if anchor_deltas is not None and len(anchor_deltas) == m:
            target_rest = self.rest_local + np.asarray(anchor_deltas, dtype=np.float32)
        else:
            target_rest = self.rest_local

        vel = (self.pos - self.prev_pos) * self.damping
        self.prev_pos = self.pos.copy()

        speed = float(np.hypot(vx, vz))
        hair_scale = np.where(self.is_hair, 0.35, 1.0).astype(np.float32)
        grav_vec = np.where(self.is_hair, self.gravity * 0.18, self.gravity).astype(np.float32)
        wind_x = (-vx * 2.8 + np.sin(self.time * 6.5 + self.pos[:, 1] * 4.5) * (0.65 + 0.18 * speed)) * hair_scale
        wind_y = grav_vec - vy * 0.4 + min(3.6, speed * 0.28) * hair_scale
        wind_z = (-vz * 2.8 + np.cos(self.time * 5.3 + self.pos[:, 0] * 4.2) * (0.55 + 0.15 * speed)) * hair_scale

        if np.any(self.is_hair):
            rest_pull = (target_rest - self.pos) * np.where(self.is_hair, 38.0, 0.0)[:, None]
            wind_x = wind_x + rest_pull[:, 0]
            wind_y = wind_y + rest_pull[:, 1]
            wind_z = wind_z + rest_pull[:, 2]

        accel = np.stack([wind_x, wind_y, wind_z], axis=1).astype(np.float32)

        if shockwave is not None and abs(shockwave[3]) > 1e-3:
            origin = np.array(shockwave[:3], dtype=np.float32)
            strength = float(shockwave[3])
            delta = self.pos - origin[None, :]
            dist = np.maximum(0.25, np.linalg.norm(delta, axis=1))
            falloff = 1.0 / (1.0 + dist * dist * 1.2)
            accel += (delta / dist[:, None]) * (strength * 28.0 * falloff[:, None])

        free = ~self.pinned
        self.pos[free] += vel[free] + accel[free] * (h * h)
        self.pos[self.pinned] = target_rest[self.pinned]

        # Averaged-Jacobi PBD distance constraints (unconditionally stable)
        if len(self.edge_a) > 0 and np.any(self.edge_active):
            ea = self.edge_a[self.edge_active]
            eb = self.edge_b[self.edge_active]
            rest = self.edge_rest[self.edge_active]
            w_a = np.where(self.pinned[ea], 0.0, 1.0).astype(np.float32)
            w_b = np.where(self.pinned[eb], 0.0, 1.0).astype(np.float32)
            w_sum = np.maximum(1e-5, w_a + w_b)

            deg = np.zeros(m, dtype=np.float32)
            np.add.at(deg, ea, 1.0)
            np.add.at(deg, eb, 1.0)
            inv_deg = np.where(deg > 0.0, 1.0 / np.maximum(1.0, deg), 0.0).astype(np.float32)

            delta_acc = np.zeros_like(self.pos)
            for _ in range(self.constraint_iters):
                diff = self.pos[eb] - self.pos[ea]
                dist = np.maximum(1e-5, np.linalg.norm(diff, axis=1))
                corr = ((dist - rest) / dist) * self.stiffness
                corr_vec = diff * corr[:, None]

                delta_acc.fill(0.0)
                np.add.at(delta_acc, ea, corr_vec * (w_a / w_sum)[:, None])
                np.add.at(delta_acc, eb, -corr_vec * (w_b / w_sum)[:, None])
                self.pos[free] += delta_acc[free] * inv_deg[free, None]
                self.pos[self.pinned] = target_rest[self.pinned]

        # 3a. Torso cylinder push-out (cloth voxels ONLY)
        if self.body_radius > 0.0:
            in_y = free & self.is_cloth & (self.pos[:, 1] >= self.body_y_min) & (self.pos[:, 1] <= self.body_y_max)
            if np.any(in_y):
                dx = self.pos[in_y, 0] - self.body_cx
                dz = self.pos[in_y, 2] - self.body_cz
                r = np.hypot(dx, dz)
                inside = r < self.body_radius
                if np.any(inside):
                    idx_in = np.where(in_y)[0][inside]
                    rr = np.maximum(1e-4, r[inside])
                    push = (self.body_radius + self.base_pitch * 0.5) / rr
                    self.pos[idx_in, 0] = self.body_cx + dx[inside] * push
                    self.pos[idx_in, 2] = self.body_cz + dz[inside] * push

        # 3b. Head sphere push-out (hair voxels ONLY — prevents hair clipping into skull)
        if self.head_radius > 0.0 and np.any(self.is_hair):
            h_free = free & self.is_hair
            if np.any(h_free):
                hd = self.pos[h_free] - self.head_center[None, :]
                hr = np.linalg.norm(hd, axis=1)
                h_in = hr < self.head_radius
                if np.any(h_in):
                    idx_h = np.where(h_free)[0][h_in]
                    rr = np.maximum(1e-4, hr[h_in])
                    push = (self.head_radius + self.base_pitch * 0.25) / rr
                    self.pos[idx_h] = self.head_center[None, :] + hd[h_in] * push[:, None]

        # 4. Floor clamp
        self.pos[:, 1] = np.maximum(self.pos[:, 1], 0.5 * self.base_pitch)
        return self.pos

    def world_displacements(self, actor_yaw: float = 0.0) -> np.ndarray:
        """Return world-space displacement vectors (M, 3) relative to rest_local."""
        disp = (self.pos - self.rest_local).astype(np.float32, copy=True)
        if abs(actor_yaw) > 1e-5 and len(disp) > 0:
            cy = math.cos(actor_yaw)
            sy = math.sin(actor_yaw)
            rx = disp[:, 0] * cy - disp[:, 2] * sy
            rz = disp[:, 0] * sy + disp[:, 2] * cy
            disp[:, 0] = rx
            disp[:, 2] = rz
        return disp

    def tear_sphere(self, center: Tuple[float, float, float], radius: float) -> int:
        """Snap cloth/hair springs intersecting a slash/blast sphere."""
        if len(self.edge_a) == 0:
            return 0
        c = np.array(center, dtype=np.float32)
        r2 = float(radius) * float(radius)
        mid = 0.5 * (self.pos[self.edge_a] + self.pos[self.edge_b])
        d2 = np.sum((mid - c[None, :]) ** 2, axis=1)
        hit = self.edge_active & (d2 <= r2)
        cut_count = int(hit.sum())
        if cut_count > 0:
            self.edge_active[hit] = False
            p_d2 = np.sum((self.pos - c[None, :]) ** 2, axis=1)
            self.pinned[p_d2 <= r2] = False
            self.torn_mask[p_d2 <= r2] = True
        return cut_count


def apply_actor_cloth_physics(
    actor: object,
    rasterizer: object,
    dt: float,
    shockwave: Optional[Tuple[float, float, float, float]] = None,
) -> bool:
    """Zero-protocol-change hook to apply live VoxelRigAnimator + PBD cloth/hair offsets onto rasterizer.offsets.

    - If `actor.rig_animator` is attached, computes live Forward Kinematics bone offsets
      for rigid voxels and feeds bone-driven `anchor_deltas` into `ClothVoxelSolver` so
      sleeves follow arm swings, coat hem follows hip/spine, and hair follows head turns.
    - Returns True if rig or cloth/hair offsets were updated.
    """
    solver = getattr(actor, "cloth_solver", None)
    rig_anim = getattr(actor, "rig_animator", None)
    if solver is None and rig_anim is None:
        return False
    glyph_indexes = getattr(actor, "glyph_indexes", None)
    if glyph_indexes is None or len(glyph_indexes) == 0:
        return False

    idx_arr = np.asarray(glyph_indexes, dtype=np.intp)
    h = max(0.001, min(0.05, float(dt)))
    actor_yaw = float(getattr(actor, "facing_yaw", 0.0) or 0.0)

    # Derive live actor world velocity from actual rendered center / rigid offsets
    anchor_pos = rasterizer.positions[idx_arr[0]] + rasterizer.offsets[idx_arr[0]]
    prev_holder = solver if solver is not None else rig_anim
    prev = getattr(prev_holder, "_last_world_anchor", None)
    if prev is None:
        vel = (0.0, 0.0, 0.0)
    else:
        dv = (anchor_pos - prev) / h
        vel = (float(dv[0]), float(dv[1]), float(dv[2]))
    prev_holder._last_world_anchor = anchor_pos.astype(np.float32, copy=True)

    updated = False
    anchor_deltas = None
    if rig_anim is not None:
        bone_euler = getattr(actor, "bone_euler", None)
        if bone_euler is None:
            try:
                from engine.voxel_rig import procedural_humanoid_pose
            except ImportError:
                from voxel_rig import procedural_humanoid_pose
            t_anim = float(getattr(actor, "anim_time", 0.0)) + h
            setattr(actor, "anim_time", t_anim)
            spd = float(np.linalg.norm(np.asarray(vel, dtype=np.float32)))
            mode = str(getattr(actor, "action_mode", "idle"))
            bone_euler = procedural_humanoid_pose(t_anim, speed=spd, action_mode=mode)
        rig_offsets = rig_anim.evaluate_offsets(bone_euler)
        n_lim = min(len(idx_arr), len(rig_offsets))
        if solver is not None and len(solver.cloth_indices) > 0:
            soft_local_idx = solver.cloth_indices
            rigid_m = np.ones(n_lim, dtype=bool)
            c_in = soft_local_idx[soft_local_idx < n_lim]
            rigid_m[c_in] = False
            if np.any(rigid_m):
                rasterizer.offsets[idx_arr[:n_lim][rigid_m]] += rig_offsets[:n_lim][rigid_m]
                updated = True
            # Feed live bone-driven anchor deltas into ClothVoxelSolver (cloth/hair local order)
            anchor_deltas = np.zeros((len(soft_local_idx), 3), dtype=np.float32)
            c_valid = soft_local_idx < len(rig_offsets)
            anchor_deltas[c_valid] = rig_offsets[soft_local_idx[c_valid]]
        else:
            rasterizer.offsets[idx_arr[:n_lim]] += rig_offsets[:n_lim]
            updated = True

    if solver is not None:
        soft_local_idx = solver.cloth_indices
        if len(soft_local_idx) > 0 and int(soft_local_idx.max()) < len(idx_arr):
            soft_world_idx = idx_arr[soft_local_idx]
            solver.step(
                h,
                actor_vel=vel,
                shockwave=shockwave,
                actor_yaw=actor_yaw,
                anchor_deltas=anchor_deltas,
            )
            disp = solver.world_displacements(actor_yaw=actor_yaw)
            rasterizer.offsets[soft_world_idx] += disp
            updated = True

    return updated
