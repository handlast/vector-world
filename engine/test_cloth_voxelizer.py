"""Unit tests for automatic .glb/.vrm cloth voxel segmentation and drape weights."""

from __future__ import annotations

import json
from pathlib import Path
import struct
import tempfile
import unittest

import numpy as np

from asset_voxelizer import voxelize_asset


def _write_two_part_cloth_glb(path: Path) -> None:
    """Write a valid .glb with a rigid Torso box and a hanging WizardCape_Cloth sheet + VRM SpringBone metadata."""
    # Mesh 0: rigid torso quad (y=0.8..1.6)
    v_torso = np.array([
        [-0.25, 0.8, 0.0],
        [ 0.25, 0.8, 0.0],
        [ 0.25, 1.6, 0.0],
        [-0.25, 1.6, 0.0],
    ], dtype=np.float32)
    # Mesh 1: hanging cape sheet (y=0.1..1.5, behind torso at z=-0.2)
    v_cape = np.array([
        [-0.30, 0.1, -0.2],
        [ 0.30, 0.1, -0.2],
        [ 0.26, 1.5, -0.2],
        [-0.26, 1.5, -0.2],
    ], dtype=np.float32)
    idx = np.array([0, 1, 2, 0, 2, 3], dtype=np.uint16)

    def pad4(b: bytes) -> bytes:
        rem = len(b) % 4
        return b if rem == 0 else b + b"\x00" * (4 - rem)

    b0 = pad4(v_torso.tobytes())
    b1 = pad4(v_cape.tobytes())
    b2 = pad4(idx.tobytes())
    bin_blob = b0 + b1 + b2

    gltf = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0, 1]}],
        "nodes": [
            {"name": "Torso_Body", "mesh": 0},
            {"name": "WizardCape_Cloth", "mesh": 1},
        ],
        "meshes": [
            {
                "name": "TorsoMesh",
                "primitives": [{"attributes": {"POSITION": 0}, "indices": 2, "material": 0}],
            },
            {
                "name": "CapeClothMesh",
                "primitives": [{"attributes": {"POSITION": 1}, "indices": 2, "material": 1}],
            },
        ],
        "materials": [
            {"name": "ArmorMetal", "pbrMetallicRoughness": {"baseColorFactor": [0.3, 0.35, 0.4, 1.0]}},
            {"name": "CapeFabric", "pbrMetallicRoughness": {"baseColorFactor": [0.75, 0.12, 0.18, 1.0]}},
        ],
        "extensions": {
            "VRM": {
                "secondaryAnimation": {
                    "boneGroups": [{"bones": [1]}],
                }
            }
        },
        "buffers": [{"byteLength": len(bin_blob)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(v_torso.tobytes())},
            {"buffer": 0, "byteOffset": len(b0), "byteLength": len(v_cape.tobytes())},
            {"buffer": 0, "byteOffset": len(b0) + len(b1), "byteLength": len(idx.tobytes())},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": 4, "type": "VEC3"},
            {"bufferView": 1, "componentType": 5126, "count": 4, "type": "VEC3"},
            {"bufferView": 2, "componentType": 5123, "count": 6, "type": "SCALAR"},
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


class ClothVoxelizerTests(unittest.TestCase):
    def test_glb_separates_rigid_body_and_cloth_with_drape_gradient(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "wizard_cape.glb"
            _write_two_part_cloth_glb(p)
            model = voxelize_asset(p, target_height=1.50, base_pitch=0.04, adaptive_merge=True)

            cloth_mask = model.cloth_weights > 0.0
            rigid_mask = ~cloth_mask
            self.assertGreater(int(cloth_mask.sum()), 30, "Expected cloth cape voxels")
            self.assertGreater(int(rigid_mask.sum()), 30, "Expected rigid torso voxels")

            # Cloth voxels must stay at finest base pitch (never coarsened)
            self.assertTrue(np.allclose(model.sizes[cloth_mask], 0.04, atol=1e-5))

            # Top shoulder anchor of cloth has low drape weight; bottom hem has high drape weight (~1.0)
            cloth_y = model.positions[cloth_mask, 1]
            cloth_w = model.cloth_weights[cloth_mask]
            top_w = float(cloth_w[np.argmax(cloth_y)])
            bot_w = float(cloth_w[np.argmin(cloth_y)])
            self.assertLess(top_w, 0.15)
            self.assertGreater(bot_w, 0.85)

            payload = model.to_actor_payload()
            self.assertEqual(payload["cloth_u8"].shape, (len(model.positions),))
            self.assertEqual(int(payload["cloth_u8"][rigid_mask].max()), 0)
            self.assertGreater(int(payload["cloth_u8"][cloth_mask].max()), 215)



    def test_hybrid_05cm_face_and_2cm_hair_cloth_budget(self) -> None:
        from asset_voxelizer import _MeshPrimitive, _voxelize_primitives
        import numpy as np

        def box_tris(x0, x1, y0, y1, z0, z1):
            v = np.array([
                [x0,y0,z0],[x1,y0,z0],[x1,y1,z0],[x0,y1,z0],
                [x0,y0,z1],[x1,y0,z1],[x1,y1,z1],[x0,y1,z1],
            ], dtype=np.float32)
            f = np.array([
                [0,1,2],[0,2,3],[4,6,5],[4,7,6],
                [0,4,5],[0,5,1],[2,6,7],[2,7,3],
                [0,3,7],[0,7,4],[1,5,6],[1,6,2],
            ], dtype=np.int64)
            return v[f]

        def quad_tris(x0, x1, y0, y1, z):
            v = np.array([[x0,y0,z],[x1,y0,z],[x1,y1,z],[x0,y1,z]], dtype=np.float32)
            return v[np.array([[0,1,2],[0,2,3]], dtype=np.int64)]

        prims = [
            _MeshPrimitive(box_tris(-0.22, 0.22, 0.0, 1.45, -0.14, 0.14), None, np.array([0.14,0.16,0.22], np.float32), None, np.zeros(3, np.float32), None, part_id=0),
            _MeshPrimitive(box_tris(-0.11, 0.11, 1.45, 1.72, -0.11, 0.11), None, np.array([0.94,0.78,0.68], np.float32), None, np.zeros(3, np.float32), None, is_face=True, part_id=1),
            _MeshPrimitive(box_tris(-0.13, 0.13, 1.66, 1.80, -0.13, 0.13), None, np.array([0.96,0.97,1.00], np.float32), None, np.zeros(3, np.float32), None, part_id=2),
            _MeshPrimitive(quad_tris(-0.26, 0.26, 0.28, 1.42, 0.18), None, np.array([0.12,0.14,0.26], np.float32), None, np.zeros(3, np.float32), None, part_id=3),
        ]
        m = _voxelize_primitives(
            "hybrid_test", prims, target_height=1.80, base_pitch=0.02,
            face_pitch=0.005, adaptive_merge=True, auto_detect_soft=True, bake_soft_shading=True,
        )
        self.assertEqual(m.part_summary.get(0), "rigid")
        self.assertEqual(m.part_summary.get(1), "face")
        self.assertEqual(m.part_summary.get(2), "hair")
        self.assertEqual(m.part_summary.get(3), "cloth")
        self.assertGreater(int((m.soft_class == 3).sum()), 1000)
        self.assertAlmostEqual(float(m.sizes[m.soft_class == 3].min()), 0.005, places=4)
        self.assertEqual(int(m.encode_actor_scale_bytes()[m.soft_class == 3][0]), 1)


if __name__ == "__main__":
    unittest.main()
