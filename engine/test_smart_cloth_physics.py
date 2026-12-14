"""Regression tests for V2 3-tier cloth & hair detection, PBD physics, and engine hook."""

from __future__ import annotations

import math
import time
import unittest
from types import SimpleNamespace

import numpy as np

from smart_cloth_physics import (
    ClothVoxelSolver,
    apply_actor_cloth_physics,
    bake_soft_material_shading,
    detect_cloth_voxels_smart,
)


def _build_unnamed_caped_character(pitch: float = 0.04) -> tuple[np.ndarray, np.ndarray]:
    """Synthetic 3D character with ZERO names/metadata: solid body + hanging cape."""
    pts = []
    is_cape = []
    for iy in range(18):
        y = (iy + 0.5) * pitch
        for side in (-2, -1, 1, 2):
            for iz in (-1, 0, 1):
                pts.append((side * pitch, y, iz * pitch))
                is_cape.append(False)
    for iy in range(18, 35):
        y = (iy + 0.5) * pitch
        for ix in range(-4, 5):
            for iz in range(-2, 3):
                pts.append((ix * pitch, y, iz * pitch))
                is_cape.append(False)
    for iy in range(35, 43):
        y = (iy + 0.5) * pitch
        for ix in range(-3, 4):
            for iz in range(-3, 4):
                pts.append((ix * pitch, y, iz * pitch))
                is_cape.append(False)
    for iy in range(5, 35):
        y = (iy + 0.5) * pitch
        for ix in range(-5, 6):
            z = 4 * pitch if iy < 26 else 3 * pitch
            pts.append((ix * pitch, y, z))
            is_cape.append(True)
    return np.array(pts, dtype=np.float32), np.array(is_cape, dtype=bool)


def _build_hollow_anime_character_neg_z(pitch: float = 0.04):
    """Hollow .glb-like anime character facing -Z with ZERO mesh names:
    - Part 0: Hollow torso + head (skin + dark suit)
    - Part 1: Special hairstyle (crown + eye-covering bangs on -Z + waist-length twin-tails)
    - Part 2: Back-hugging cape on +Z
    """
    pts, cols, parts, gt_hair, gt_cloth = [], [], [], [], []
    for iy in range(44):
        rx, rz = (4, 3) if iy < 34 else (3, 3)
        for ix in range(-rx, rx + 1):
            for iz in range(-rz, rz + 1):
                if abs(ix) == rx or abs(iz) == rz or iy in (0, 34, 43):
                    pts.append([ix * pitch, iy * pitch, iz * pitch])
                    cols.append([0.92, 0.76, 0.66] if iy >= 34 else [0.15, 0.16, 0.22])
                    parts.append(0)
                    gt_hair.append(False)
                    gt_cloth.append(False)
    # Crown + heavy bangs on -Z + waist-length twin-tails down to iy=16
    for ix in range(-4, 5):
        for iz in range(-4, 5):
            if abs(ix) <= 4 and abs(iz) <= 4 and not (abs(ix) <= 2 and abs(iz) <= 2):
                for iy in range(39, 45):
                    pts.append([ix * pitch, iy * pitch, iz * pitch])
                    cols.append([0.95, 0.96, 1.0])
                    parts.append(1)
                    gt_hair.append(True)
                    gt_cloth.append(False)
    for ix in range(-3, 4):
        for iy in range(35, 41):
            pts.append([ix * pitch, iy * pitch, -4 * pitch])
            cols.append([0.95, 0.96, 1.0])
            parts.append(1)
            gt_hair.append(True)
            gt_cloth.append(False)
    for side in (-5, 5):
        for iy in range(16, 40):
            pts.append([side * pitch, iy * pitch, 1 * pitch])
            cols.append([0.95, 0.96, 1.0])
            parts.append(1)
            gt_hair.append(True)
            gt_cloth.append(False)
    for iy in range(8, 34):
        for ix in range(-5, 6):
            pts.append([ix * pitch, iy * pitch, 4 * pitch])
            cols.append([0.12, 0.14, 0.25])
            parts.append(2)
            gt_hair.append(False)
            gt_cloth.append(True)
    return (
        np.array(pts, dtype=np.float32),
        np.array(cols, dtype=np.float32),
        np.array(parts, dtype=np.int32),
        np.array(gt_hair, dtype=bool),
        np.array(gt_cloth, dtype=bool),
    )


class SmartClothPhysicsTests(unittest.TestCase):
    def test_detects_cloth_purely_from_geometry_without_names(self) -> None:
        pos, gt_cape = _build_unnamed_caped_character(pitch=0.04)
        res = detect_cloth_voxels_smart(pos, base_pitch=0.04)

        self.assertGreaterEqual(res.sheet_count, 1)
        tp = int(np.sum(res.cloth_mask & gt_cape))
        fp = int(np.sum(res.cloth_mask & ~gt_cape))
        fn = int(np.sum(~res.cloth_mask & gt_cape))
        precision = tp / max(1, tp + fp)
        recall = tp / max(1, tp + fn)
        self.assertGreater(precision, 0.85)
        self.assertGreater(recall, 0.85)

        cloth_y = pos[res.cloth_mask, 1]
        cloth_w = res.drape_weights[res.cloth_mask]
        self.assertEqual(float(cloth_w[np.argmax(cloth_y)]), 0.0)
        self.assertGreater(float(cloth_w[np.argmin(cloth_y)]), 0.85)

    def test_hollow_torso_not_misclassified_as_cloth(self) -> None:
        pitch = 0.04
        pts = []
        for iy in range(45):
            for ix in range(-5, 6):
                for iz in range(-3, 4):
                    if abs(ix) == 5 or abs(iz) == 3 or iy in (0, 44):
                        pts.append([ix * pitch, iy * pitch, iz * pitch])
        pos = np.array(pts, dtype=np.float32)
        cols = np.tile(np.array([0.85, 0.72, 0.62], dtype=np.float32), (len(pos), 1))
        res = detect_cloth_voxels_smart(pos, base_pitch=pitch, colors=cols)
        self.assertEqual(int(res.cloth_mask.sum()), 0)
        self.assertEqual(int(res.hair_mask.sum()), 0)

    def test_special_anime_hairstyle_neg_z_multipart_and_single_mesh(self) -> None:
        pos, cols, parts, gt_hair, gt_cloth = _build_hollow_anime_character_neg_z(pitch=0.04)

        # Tier 2: Multi-part (zero mesh names) -> 100% precision & recall on bangs + twin-tails + cape
        res_mp = detect_cloth_voxels_smart(pos, base_pitch=0.04, colors=cols, part_ids=parts)
        self.assertEqual(res_mp.part_summary.get(1), "hair")
        self.assertEqual(res_mp.part_summary.get(2), "cloth")
        self.assertEqual(int((res_mp.hair_mask & gt_hair).sum()), int(gt_hair.sum()))
        self.assertEqual(int((res_mp.cloth_mask & gt_cloth).sum()), int(gt_cloth.sum()))

        # Tier 3: Single-mesh color-guided hair fallback -> zero face bleed
        res_sm = detect_cloth_voxels_smart(pos, base_pitch=0.04, colors=cols, part_ids=None)
        h_tp = int((res_sm.hair_mask & gt_hair).sum())
        h_fp = int((res_sm.hair_mask & ~gt_hair).sum())
        self.assertEqual(h_fp, 0)
        self.assertGreater(h_tp / int(gt_hair.sum()), 0.60)

        # User 1-click part override
        res_ov = detect_cloth_voxels_smart(pos, base_pitch=0.04, colors=cols, part_ids=parts, part_overrides={1: 0})
        self.assertEqual(res_ov.part_summary.get(1), "rigid")
        self.assertEqual(int(res_ov.hair_mask.sum()), 0)

        # Hair & cloth shading bake stays valid in [0, 1]
        shaded = bake_soft_material_shading(pos, cols, res_mp.soft_class, res_mp.drape_weights, res_mp.hair_weights)
        self.assertEqual(shaded.shape, cols.shape)
        self.assertTrue(np.all((shaded >= 0.0) & (shaded <= 1.0)))

    def test_metallic_helmet_rejected_from_hair_and_cloth(self) -> None:
        pos, cols, parts, _, _ = _build_hollow_anime_character_neg_z(pitch=0.04)
        metal = np.ones(len(pos), dtype=np.float32) * 0.9
        res = detect_cloth_voxels_smart(pos, base_pitch=0.04, colors=cols, part_ids=parts, metallic=metal)
        self.assertEqual(int(res.hair_mask.sum()), 0)
        self.assertEqual(int(res.cloth_mask.sum()), 0)

    def test_pbd_solver_yaw_rotation_collision_tear_and_engine_hook(self) -> None:
        pos, _ = _build_unnamed_caped_character(pitch=0.04)
        res = detect_cloth_voxels_smart(pos, base_pitch=0.04)
        solver = ClothVoxelSolver(pos, res, base_pitch=0.04)

        t0 = time.perf_counter()
        for _ in range(60):
            solver.step(1 / 60, actor_vel=(0.0, 0.0, 14.0), actor_yaw=0.0)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0 / 60.0
        self.assertLess(elapsed_ms, 15.0)
        self.assertTrue(np.all(np.isfinite(solver.pos)))

        hem_mask = solver.drape_weights > 0.75
        self.assertLess(float(solver.pos[hem_mask, 2].mean()), float(solver.rest_local[hem_mask, 2].mean()))

        # Turning 180 deg with -Z velocity should still billow behind the character in local space
        solver_rot = ClothVoxelSolver(pos, res, base_pitch=0.04)
        for _ in range(40):
            solver_rot.step(1 / 60, actor_vel=(0.0, 0.0, -14.0), actor_yaw=math.pi)
        self.assertLess(float(solver_rot.pos[hem_mask, 2].mean()), float(solver_rot.rest_local[hem_mask, 2].mean()))

        # Live rasterizer.offsets engine hook
        n = len(pos)
        rasterizer = SimpleNamespace(
            positions=pos.copy(),
            offsets=np.zeros((n, 3), dtype=np.float32),
        )
        actor = SimpleNamespace(
            glyph_indexes=np.arange(n, dtype=np.int32),
            cloth_solver=solver,
            facing_yaw=0.0,
        )
        self.assertTrue(apply_actor_cloth_physics(actor, rasterizer, 1 / 60))
        self.assertGreater(float(np.linalg.norm(rasterizer.offsets[solver.cloth_indices], axis=1).max()), 0.01)

        # Combat tear
        cut_center = tuple(float(v) for v in solver.pos[hem_mask].mean(axis=0))
        cut_n = solver.tear_sphere(cut_center, radius=0.16)
        self.assertGreater(cut_n, 5)


if __name__ == "__main__":
    unittest.main()
