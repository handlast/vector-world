"""Unit tests for VoxelRig (绑骨), bone-guided cloth splitting (布料拆算),
real glTF skinning parsing, and live FK + PBD cloth physics integration."""

from __future__ import annotations

import json
from pathlib import Path
import struct
import tempfile
import types
import unittest

import numpy as np

from asset_voxelizer import _MeshPrimitive, _voxelize_primitives, voxelize_asset
from smart_cloth_physics import apply_actor_cloth_physics
from voxel_rig import CANONICAL_BONES, VoxelRigAnimator, build_voxel_rig, map_joint_name_to_canonical


def _box_tris(x0, x1, y0, y1, z0, z1):
    v = np.array([
        [x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
        [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1],
    ], dtype=np.float32)
    f = np.array([
        [0, 1, 2], [0, 2, 3], [4, 6, 5], [4, 7, 6],
        [0, 4, 5], [0, 5, 1], [2, 6, 7], [2, 7, 3],
        [0, 3, 7], [0, 7, 4], [1, 5, 6], [1, 6, 2],
    ], dtype=np.int64)
    return v[f]


def _quad_tris(x0, x1, y0, y1, z):
    v = np.array([[x0, y0, z], [x1, y0, z], [x1, y1, z], [x0, y1, z]], dtype=np.float32)
    return v[np.array([[0, 1, 2], [0, 2, 3]], dtype=np.int64)]


def _write_skinned_glb(path: Path) -> None:
    """Write a minimal valid glTF 2.0 .glb with real skins (JOINTS_0 + WEIGHTS_0)."""
    # 2 quads: lower quad bound to Mixamo LeftUpLeg (joint 0), upper quad bound to Head (joint 1)
    verts = np.array([
        [-0.15, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.7, 0.0], [-0.15, 0.7, 0.0],
        [-0.10, 1.4, 0.0], [0.10, 1.4, 0.0], [0.10, 1.75, 0.0], [-0.10, 1.75, 0.0],
    ], dtype=np.float32)
    joints = np.array([
        [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0],
        [1, 0, 0, 0], [1, 0, 0, 0], [1, 0, 0, 0], [1, 0, 0, 0],
    ], dtype=np.uint8)
    weights = np.array([[1.0, 0.0, 0.0, 0.0]] * 8, dtype=np.float32)
    idx = np.array([0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7], dtype=np.uint16)

    def pad4(b: bytes) -> bytes:
        rem = len(b) % 4
        return b if rem == 0 else b + b"\x00" * (4 - rem)

    b0 = pad4(verts.tobytes())
    b1 = pad4(joints.tobytes())
    b2 = pad4(weights.tobytes())
    b3 = pad4(idx.tobytes())
    bin_blob = b0 + b1 + b2 + b3

    gltf = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0, 1, 2]}],
        "nodes": [
            {"name": "SkinnedMeshNode", "mesh": 0, "skin": 0},
            {"name": "mixamorig:LeftUpLeg"},
            {"name": "mixamorig:Head"},
        ],
        "skins": [{"joints": [1, 2]}],
        "meshes": [
            {
                "name": "HeroMesh",
                "primitives": [{
                    "attributes": {"POSITION": 0, "JOINTS_0": 1, "WEIGHTS_0": 2},
                    "indices": 3,
                }],
            }
        ],
        "buffers": [{"byteLength": len(bin_blob)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(verts.tobytes())},
            {"buffer": 0, "byteOffset": len(b0), "byteLength": len(joints.tobytes())},
            {"buffer": 0, "byteOffset": len(b0) + len(b1), "byteLength": len(weights.tobytes())},
            {"buffer": 0, "byteOffset": len(b0) + len(b1) + len(b2), "byteLength": len(idx.tobytes())},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": 8, "type": "VEC3"},
            {"bufferView": 1, "componentType": 5121, "count": 8, "type": "VEC4"},
            {"bufferView": 2, "componentType": 5126, "count": 8, "type": "VEC4"},
            {"bufferView": 3, "componentType": 5123, "count": 12, "type": "SCALAR"},
        ],
    }

    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(json_bytes) % 4 != 0:
        json_bytes += b" "

    total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_blob)
    header = struct.pack("<4sII", b"glTF", 2, total_len)
    json_chunk = struct.pack("<II", len(json_bytes), 0x4E4F534A) + json_bytes
    bin_chunk = struct.pack("<II", len(bin_blob), 0x004E4942) + bin_blob
    path.write_bytes(header + json_chunk + bin_chunk)


class VoxelRigTests(unittest.TestCase):
    def test_joint_name_mapping(self) -> None:
        self.assertEqual(CANONICAL_BONES[map_joint_name_to_canonical("mixamorig:Hips")], "hips")
        self.assertEqual(CANONICAL_BONES[map_joint_name_to_canonical("J_Bip_C_Chest")], "spine")
        self.assertEqual(CANONICAL_BONES[map_joint_name_to_canonical("J_Bip_C_Head")], "head")
        self.assertEqual(CANONICAL_BONES[map_joint_name_to_canonical("J_Bip_L_UpperArm")], "left_arm")
        self.assertEqual(CANONICAL_BONES[map_joint_name_to_canonical("mixamorig:RightForeArm")], "right_arm")
        self.assertEqual(CANONICAL_BONES[map_joint_name_to_canonical("LeftUpLeg")], "left_leg")
        self.assertEqual(CANONICAL_BONES[map_joint_name_to_canonical("RightFoot")], "right_leg")

    def test_automatic_head_turn_keeps_high_collar_still(self) -> None:
        # Upright 2 cm rows, no labels or skin. A shoulder-level hand outlier
        # should not push the split up into an otherwise narrow face.
        for collar_top in (81, 85):
            rows = [(0, 0, 0)]
            for y in range(79, 101):
                half_width = 14 if y <= collar_top else 6
                rows.extend((x, y, 0) for x in range(-half_width, half_width + 1))
            rows.append((22, 87, 0))
            for scale in (0.02, 0.04):
                with self.subTest(top=collar_top, scale=scale):
                    pos = np.array(rows, np.float32) * scale
                    rig = build_voxel_rig(pos)
                    labels = rig.voxel_bone_ids[:-1]
                    face = np.array(rows[:-1])[:, 1] > collar_top
                    np.testing.assert_array_equal(labels == 2, face)
                    offsets = VoxelRigAnimator(pos, rig).evaluate_offsets(
                        {"head": (-0.055, 0.37, 0.04)}
                    )[:-1]
                    np.testing.assert_allclose(offsets[~face], 0, atol=1e-6)
                    self.assertGreater(np.linalg.norm(offsets[face], axis=1).max(), scale)

    def test_partial_skin_keeps_authored_collar_and_sleeve(self) -> None:
        # Both are closer to the head than the corresponding rigid torso or arm.
        # Only the unskinned cloth should need a nearest-bone lookup.
        pos = np.array([
            [0, 0, 0], [0, 1.9, 0], [0.24, 1.1, 0], [0, 1, 0],
            [0, 1.85, 0], [0.14, 1.85, 0], [0.25, 1.1, 0],
        ], np.float32)
        sc = np.array([0, 0, 0, 0, 1, 1, 1], np.uint8)
        rig = build_voxel_rig(
            pos, sc, raw_bone_ids=np.array([0, 1, 2, 3, 3, 2, -1]),
            raw_joint_names=["Hips", "Head", "RightArm", "Spine"],
        )
        self.assertEqual(rig.cloth_subgroups["cloth_spine"], (4,))
        self.assertEqual(rig.cloth_subgroups["cloth_right_arm"], (5, 6))
        self.assertEqual(rig.part_voxel_indices["head"], (1,))

    def test_sparse_auto_rig_uses_legacy_split_and_keeps_tagged_chin(self) -> None:
        pos = np.array([[0, 0, 0], [0, 0.77, 0], [0, 0.78, 0], [0, 0.80, 0], [0, 1, 0]])
        rig = build_voxel_rig(pos, soft_class=np.array([0, 0, 3, 0, 0]))
        self.assertEqual(rig.part_voxel_indices["head"], (2, 3, 4))

    def test_auto_rig_and_bone_guided_cloth_splitting(self) -> None:
        """Static humanoid (no skeleton) gets auto-rigged into 7 bones + per-bone cloth subgroups."""
        prims = [
            # Torso + Hips
            _MeshPrimitive(_box_tris(-0.15, 0.15, 0.82, 1.44, -0.10, 0.10), None, np.array([0.14, 0.16, 0.22], np.float32), None, np.zeros(3, np.float32), None, part_id=0),
            # Head
            _MeshPrimitive(_box_tris(-0.10, 0.10, 1.45, 1.72, -0.10, 0.10), None, np.array([0.92, 0.78, 0.68], np.float32), None, np.zeros(3, np.float32), None, part_id=1),
            # Hair
            _MeshPrimitive(_box_tris(-0.12, 0.12, 1.66, 1.80, -0.12, 0.12), None, np.array([0.96, 0.97, 1.0], np.float32), None, np.zeros(3, np.float32), None, is_hair=True, part_id=2),
            # Left Arm & Right Arm
            _MeshPrimitive(_box_tris(-0.34, -0.18, 0.90, 1.38, -0.06, 0.06), None, np.array([0.16, 0.18, 0.24], np.float32), None, np.zeros(3, np.float32), None, part_id=3),
            _MeshPrimitive(_box_tris(0.18, 0.34, 0.90, 1.38, -0.06, 0.06), None, np.array([0.16, 0.18, 0.24], np.float32), None, np.zeros(3, np.float32), None, part_id=4),
            # Left Leg & Right Leg
            _MeshPrimitive(_box_tris(-0.14, -0.02, 0.0, 0.80, -0.08, 0.08), None, np.array([0.12, 0.13, 0.18], np.float32), None, np.zeros(3, np.float32), None, part_id=5),
            _MeshPrimitive(_box_tris(0.02, 0.14, 0.0, 0.80, -0.08, 0.08), None, np.array([0.12, 0.13, 0.18], np.float32), None, np.zeros(3, np.float32), None, part_id=6),
            # Right sleeve cloth flap (adjacent to right_arm)
            _MeshPrimitive(_quad_tris(0.24, 0.38, 0.88, 1.34, 0.09), None, np.array([0.15, 0.18, 0.35], np.float32), None, np.zeros(3, np.float32), None, is_cloth=True, part_id=7),
            # Back cape cloth sheet (adjacent to spine/hips)
            _MeshPrimitive(_quad_tris(-0.16, 0.16, 0.40, 1.38, -0.16), None, np.array([0.15, 0.18, 0.35], np.float32), None, np.zeros(3, np.float32), None, is_cloth=True, part_id=8),
        ]
        m = _voxelize_primitives(
            "humanoid_rig_test", prims, target_height=1.80, base_pitch=0.025,
            adaptive_merge=True, auto_detect_soft=True, build_rig=True,
        )
        self.assertIsNotNone(m.rig)
        assert m.rig is not None
        self.assertEqual(m.rig.rig_source, "auto_humanoid")
        # All 6 dismemberment parts populated
        for part_name in ("head", "torso", "left_arm", "right_arm", "left_leg", "right_leg"):
            self.assertIn(part_name, m.rig.part_voxel_indices)
            self.assertGreater(len(m.rig.part_voxel_indices[part_name]), 5)
        # Bone-guided cloth splitting: right sleeve bound to right_arm, hair bound to head
        self.assertIn("cloth_right_arm", m.rig.cloth_subgroups)
        self.assertIn("hair_head", m.rig.cloth_subgroups)
        self.assertGreater(len(m.rig.cloth_subgroups["cloth_right_arm"]), 5)

        # Live FK + PBD cloth integration via apply_actor_cloth_physics
        solver = m.build_cloth_solver()
        rig_anim = m.build_rig_animator()
        n = len(m.positions)
        rasterizer = types.SimpleNamespace(
            positions=m.positions.copy(),
            offsets=np.zeros((n, 3), dtype=np.float32),
        )
        actor = types.SimpleNamespace(
            cloth_solver=solver,
            rig_animator=rig_anim,
            glyph_indexes=tuple(range(n)),
            facing_yaw=0.0,
            bone_euler={"right_arm": (-1.1, 0.0, 0.2)},
        )
        ok = apply_actor_cloth_physics(actor, rasterizer, dt=0.016)
        self.assertTrue(ok)
        rarm_idx = np.array(m.rig.part_voxel_indices["right_arm"], dtype=np.intp)
        larm_idx = np.array(m.rig.part_voxel_indices["left_arm"], dtype=np.intp)
        # Right arm moved strongly under FK rotation; unrotated left arm stayed still
        self.assertGreater(float(np.linalg.norm(rasterizer.offsets[rarm_idx], axis=1).mean()), 0.05)
        self.assertLess(float(np.linalg.norm(rasterizer.offsets[larm_idx], axis=1).mean()), 1e-4)

    def test_gltf_real_skinning_parsed_into_voxel_rig(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "skinned_hero.glb"
            _write_skinned_glb(p)
            m = voxelize_asset(p, target_height=1.75, base_pitch=0.05, adaptive_merge=True, auto_detect_soft=False)
            self.assertIsNotNone(m.rig)
            assert m.rig is not None
            self.assertEqual(m.rig.rig_source, "gltf_skin")
            # Lower quad -> left_leg (5), upper quad -> head (2)
            self.assertGreater(int((m.rig.voxel_bone_ids == 5).sum()), 5)
            self.assertGreater(int((m.rig.voxel_bone_ids == 2).sum()), 5)


if __name__ == "__main__":
    unittest.main()
