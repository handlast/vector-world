"""Unit tests for pure pixel/voxel .glb/.vrm cloth segmentation, rigging, and drape weights."""

from __future__ import annotations

import json
from pathlib import Path
import struct
import tempfile
import unittest

import numpy as np

from asset_voxelizer import _MeshPrimitive, _voxelize_primitives, voxelize_asset


def _write_two_part_cloth_glb(path: Path) -> None:
    """Write a valid .glb with a rigid Torso box and a hanging WizardCape_Cloth sheet + VRM SpringBone metadata."""
    v_torso = np.array([
        [-0.25, 0.8, 0.0],
        [ 0.25, 0.8, 0.0],
        [ 0.25, 1.6, 0.0],
        [-0.25, 1.6, 0.0],
    ], dtype=np.float32)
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
            self.assertEqual(payload["rig_source"], "auto_humanoid")
            self.assertGreater(len(payload["cloth_subgroups"]), 0)

    def test_pixel_voxel_preserves_vertex_colors_and_alpha_cutout(self) -> None:
        """Pure pixel/voxel pass must respect COLOR_0 vertex colors and RGBA MASK/BLEND cutouts."""
        def quad_tris(x0, x1, y0, y1, z):
            v = np.array([[x0, y0, z], [x1, y0, z], [x1, y1, z], [x0, y1, z]], dtype=np.float32)
            return v[np.array([[0, 1, 2], [0, 2, 3]], dtype=np.int64)]

        # Solid quad with dark COLOR_0 vertex color
        q_vcol = quad_tris(-0.2, 0.2, 0.0, 0.6, 0.0)
        vcols = np.full((len(q_vcol), 3, 3), np.array([0.10, 0.12, 0.18], dtype=np.float32))
        # Transparent BLEND shell that must be culled
        q_trans = quad_tris(-0.2, 0.2, 0.6, 1.0, 0.1)

        prims = [
            _MeshPrimitive(q_vcol, None, np.array([1.0, 1.0, 1.0], np.float32), None, np.zeros(3, np.float32), None, part_id=0, tri_color=vcols),
            _MeshPrimitive(q_trans, None, np.array([1.0, 1.0, 1.0], np.float32), None, np.zeros(3, np.float32), None, part_id=1, alpha_mode="BLEND", base_alpha=0.05),
        ]
        m = _voxelize_primitives(
            "pixel_vcol_alpha", prims, target_height=1.0, base_pitch=0.04,
            adaptive_merge=False, auto_detect_soft=False,
        )
        self.assertEqual(int((m.part_ids == 1).sum()), 0, "Transparent BLEND primitive should be culled")
        self.assertLess(float(m.colors.mean()), 0.20, "COLOR_0 dark vertex color should be preserved")


if __name__ == "__main__":
    unittest.main()
