"""Unit tests for engine.asset_voxelizer and per-voxel actor VEC1 scale packing."""

from __future__ import annotations

import io
import json
from pathlib import Path
import struct
import tempfile
import unittest

import numpy as np
from PIL import Image

from asset_voxelizer import _read_accessor, _sample_texture, classify_voxel_materials_128, voxelize_asset
from web_bridge import ACTOR_MAX_SCALE, ArenaBridge, VEC1_MAGIC


def _write_synthetic_vox(path: Path) -> None:
    """Write a minimal valid MagicaVoxel v150 file with custom RGBA palette."""
    # SIZE chunk: 2x2x2
    size_content = struct.pack("<3I", 2, 2, 2)
    size_chunk = b"SIZE" + struct.pack("<2I", len(size_content), 0) + size_content

    # XYZI chunk: 2 voxels (bottom cyan, top red)
    xyzi_content = struct.pack("<I", 2) + bytes([0, 0, 0, 1, 1, 0, 1, 2])
    xyzi_chunk = b"XYZI" + struct.pack("<2I", len(xyzi_content), 0) + xyzi_content

    # RGBA chunk: 256*4 bytes (index 1 -> RGBA[0], index 2 -> RGBA[1])
    rgba = bytearray(256 * 4)
    rgba[0:4] = bytes([0, 220, 255, 255])
    rgba[4:8] = bytes([255, 40, 30, 255])
    rgba_chunk = b"RGBA" + struct.pack("<2I", len(rgba), 0) + bytes(rgba)

    children = size_chunk + xyzi_chunk + rgba_chunk
    main_chunk = b"MAIN" + struct.pack("<2I", 0, len(children)) + children
    header = b"VOX " + struct.pack("<I", 150)
    path.write_bytes(header + main_chunk)


def _write_synthetic_glb(path: Path) -> None:
    """Write a valid glTF 2.0 binary (.glb) quad with embedded PNG baseColor + emissive texture."""
    verts = np.array([
        [0.0, 0.0, 0.0],
        [1.0, 0.0, 0.0],
        [1.0, 1.0, 0.0],
        [0.0, 1.0, 0.0],
    ], dtype=np.float32)
    uvs = np.array([
        [0.0, 1.0],
        [1.0, 1.0],
        [1.0, 0.0],
        [0.0, 0.0],
    ], dtype=np.float32)
    indices = np.array([0, 1, 2, 0, 2, 3], dtype=np.uint16)

    # 4x4 bright cyan PNG
    img = Image.new("RGB", (4, 4), (20, 210, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    png_bytes = buf.getvalue()

    def pad4(b: bytes) -> bytes:
        rem = len(b) % 4
        return b if rem == 0 else b + b"\x00" * (4 - rem)

    v_b = pad4(verts.tobytes())
    uv_b = pad4(uvs.tobytes())
    i_b = pad4(indices.tobytes())
    p_b = pad4(png_bytes)

    off_v = 0
    off_uv = off_v + len(v_b)
    off_i = off_uv + len(uv_b)
    off_p = off_i + len(i_b)
    bin_blob = v_b + uv_b + i_b + p_b

    gltf = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{
            "primitives": [{
                "attributes": {"POSITION": 0, "TEXCOORD_0": 1},
                "indices": 2,
                "material": 0,
            }]
        }],
        "materials": [{
            "pbrMetallicRoughness": {
                "baseColorFactor": [1.0, 1.0, 1.0, 1.0],
                "baseColorTexture": {"index": 0},
            },
            "emissiveFactor": [0.0, 0.8, 1.0],
        }],
        "textures": [{"source": 0}],
        "images": [{"bufferView": 3, "mimeType": "image/png"}],
        "buffers": [{"byteLength": len(bin_blob)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": off_v, "byteLength": len(verts.tobytes())},
            {"buffer": 0, "byteOffset": off_uv, "byteLength": len(uvs.tobytes())},
            {"buffer": 0, "byteOffset": off_i, "byteLength": len(indices.tobytes())},
            {"buffer": 0, "byteOffset": off_p, "byteLength": len(png_bytes)},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": 4, "type": "VEC3"},
            {"bufferView": 1, "componentType": 5126, "count": 4, "type": "VEC2"},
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


class AssetVoxelizerTests(unittest.TestCase):
    def test_load_vox_and_payload(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "mini.vox"
            _write_synthetic_vox(p)
            model = voxelize_asset(p, target_height=0.80)
            self.assertEqual(len(model.positions), 2)
            self.assertAlmostEqual(float(model.sizes[0]), 0.40, places=4)
            # First voxel cyan, second red
            self.assertGreater(model.colors[0, 2], 0.9)
            self.assertGreater(model.colors[1, 0], 0.9)
            payload = model.to_actor_payload()
            self.assertEqual(payload["scale_bytes"].shape, (2,))
            self.assertEqual(payload["material_ids"].shape, (2,))
            self.assertEqual(payload["material_ids"].dtype, np.uint16)
            np.testing.assert_array_equal(payload["rgb24"], [0xffdc00, 0x1e28ff])
            original = p.read_bytes()
            second_model = original[original.index(b"XYZI"):original.index(b"RGBA")]
            container = bytearray(original + second_model)
            struct.pack_into("<I", container, 16, len(container) - 20)
            p.write_bytes(container)
            with self.assertRaisesRegex(ValueError, "single-model"):
                voxelize_asset(p)
            p.write_bytes(original[:-1])
            with self.assertRaises(ValueError):
                voxelize_asset(p)

    def test_voxelize_glb_with_texture_and_emissive(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "quad.glb"
            _write_synthetic_glb(p)
            model = voxelize_asset(p, target_height=0.40, base_pitch=0.04, adaptive_merge=True)
            self.assertEqual(model.source_triangles, 2)
            self.assertAlmostEqual((model.positions[:, 1] + model.sizes / 2).max(), 0.40)
            self.assertAlmostEqual((model.positions[:, 1] - model.sizes / 2).min(), 0.0)
            self.assertTrue(np.allclose(model.colors, np.array([20, 210, 255]) / 255))
            self.assertGreater(len(model.positions), 40)
            # Cyan emissive should map to neon_cyan (slot 16)
            mats = model.material_ids_128()
            self.assertTrue(np.all(mats == 16))
            # Scale bytes stay strictly within [1, 255]
            sb = model.encode_actor_scale_bytes()
            self.assertTrue(np.all((sb >= 1) & (sb <= 255)))

    def test_voxelize_obj(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "tri.obj"
            p.write_text(
                "v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n",
                encoding="utf-8",
            )
            model = voxelize_asset(p, target_height=0.50, base_pitch=0.05, adaptive_merge=False)
            self.assertEqual(model.source_triangles, 1)
            self.assertGreater(len(model.positions), 20)

    def test_normalized_uv_stride_and_texture_edges(self):
        data = bytes([0, 0, 255, 255, 240, 240, 0, 0])
        gltf = {"accessors": [{"componentType": 5121, "type": "VEC2", "bufferView": 0,
                               "count": 2, "normalized": True}],
                "bufferViews": [{"byteStride": 4, "byteLength": 8}]}
        uv = _read_accessor(gltf, data, 0)
        tex = np.arange(12).reshape(2, 2, 3)
        np.testing.assert_array_equal(_sample_texture(tex, uv), [tex[0, 0], tex[1, 1]])
        gltf["bufferViews"][0]["byteLength"] = 5
        with self.assertRaises(ValueError):
            _read_accessor(gltf, data, 0)

    def test_horizontal_obj_relative_indices_and_invalid_pitch(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "floor.obj"
            vertices = "v 0 0 0\nv 1 0 0\nv 1 0 1\nv 0 0 1\n"
            p.write_text(vertices + "f -4 -3 -2 -1 # floor\n")
            model = voxelize_asset(p, target_height=1, base_pitch=.1)
            self.assertLessEqual(len(model.positions), 100)
            np.testing.assert_allclose(model.positions[:, 1], .05)
            np.testing.assert_allclose(np.ptp(model.positions, axis=0), [.9, 0, .9])
            with self.assertRaisesRegex(ValueError, "sample budget"):
                voxelize_asset(p, max_samples=4)
            for pitch in (0, -1, float("nan")):
                with self.assertRaises(ValueError):
                    voxelize_asset(p, base_pitch=pitch)
            p.write_text(vertices + "f 0 1 2\n")
            with self.assertRaises(ValueError):
                voxelize_asset(p)

    def test_real_tower_multiscale_bounds_and_alignment(self):
        model = voxelize_asset(Path(__file__).resolve().parents[1] / "web/assets/models/shibuya_tower.glb")
        self.assertGreater(len(model.tier_counts()), 1)
        self.assertLess(len(model.positions), model.raw_voxel_count)
        lo = (model.positions - model.sizes[:, None] / 2).min(axis=0)
        hi = (model.positions + model.sizes[:, None] / 2).max(axis=0)
        np.testing.assert_allclose([lo[1], hi[1], lo[0] + hi[0], lo[2] + hi[2]], [0, 1.6, 0, 0], atol=1e-6)
        np.testing.assert_allclose(model.sizes, .02 * (2 ** model.tiers))

    def test_material_classifier_families(self) -> None:
        colors = np.array([
            [0.08, 0.08, 0.08],  # dark matte -> 32
            [0.20, 0.70, 0.22],  # foliage -> 56
            [0.85, 0.20, 0.18],  # red brick -> 48
            [0.10, 0.90, 0.95],  # cyan emissive -> 16
        ], dtype=np.float32)
        emissive = np.array([
            [0.0, 0.0, 0.0],
            [0.0, 0.0, 0.0],
            [0.0, 0.0, 0.0],
            [0.0, 0.9, 1.0],
        ], dtype=np.float32)
        mids = classify_voxel_materials_128(colors, emissive)
        self.assertEqual(int(mids[0]), 32)
        self.assertEqual(int(mids[1]), 56)
        self.assertEqual(int(mids[2]), 48)
        self.assertEqual(int(mids[3]), 16)

    def test_web_bridge_per_voxel_actor_scales(self) -> None:
        bridge = ArenaBridge(scene_id="shibuya_crossing")
        self.addCleanup(bridge.close)
        actors = [a for a in bridge.game.roster.actors.values() if a.roster_visible and a.alive and len(getattr(a, "glyph_indexes", [])) > 4]
        self.assertTrue(actors, "Expected at least one visible alive actor in shibuya_crossing")
        target = actors[0]
        n = len(target.glyph_indexes)

        # Assign alternating T0 (0.02m) and T2 (0.08m) per-voxel sizes on target actor
        per_sizes = np.where(np.arange(n) % 2 == 0, 0.02, 0.08).astype(np.float32)
        target.glyph_voxel_sizes = per_sizes

        bridge.vector_frame(force_full=True, include_actors=False)
        frame = bridge.vector_frame(force_full=False, include_actors=True)
        magic, flags, env_count, delta_count, actor_count, env_destroyed = struct.unpack_from("<6I", frame, 0)
        self.assertEqual(magic, VEC1_MAGIC)
        self.assertGreaterEqual(actor_count, n)

        # Actor RGBA starts right after header (24) + actor_pos (actor_count * 12)
        self.assertEqual(delta_count, 0)
        rgba_offset = 24 + actor_count * 12
        actor_rgba = np.frombuffer(frame, dtype="<u4", count=actor_count, offset=rgba_offset)
        scale_bytes = (actor_rgba >> 24) & 0xFF

        expected_t0 = int(round((0.02 / ACTOR_MAX_SCALE) * 255.0))
        expected_t2 = int(round((0.08 / ACTOR_MAX_SCALE) * 255.0))
        self.assertIn(expected_t0, scale_bytes)
        self.assertIn(expected_t2, scale_bytes)

        # The bridge must apply both masks to the original scale order.
        raster = bridge.game.rasterizer
        ids = [i for i in target.glyph_indexes if raster.active[i]][:3]
        target.glyph_indexes = (-1, *ids, len(raster.positions))
        raster.active[ids[1]] = False
        target.glyph_scale_bytes = bytes([99, 4, 100, 16, 101])
        target.glyph_voxel_sizes = [1, .04, 1, .16, 1]

        def first_pair():
            frame = bridge.vector_frame(include_actors=True)
            _, _, _, delta, count, _ = struct.unpack_from("<6I", frame)
            return np.frombuffer(frame, "<u4", 2, 24 + delta * 20 + count * 12) >> 24

        np.testing.assert_array_equal(first_pair(), [4, 16])
        target.glyph_scale_bytes = [0, -2, 0, 300, 0]
        np.testing.assert_array_equal(first_pair(), [1, 255])
        target.glyph_scale_bytes = np.zeros((5, 1))
        np.testing.assert_array_equal(first_pair(), [8, 33])
        target.glyph_voxel_sizes = [1, np.nan, 1, .16, 1]
        fallback = round(.27 * max(.5, min(2.6, target.size)) / ACTOR_MAX_SCALE * 255)
        np.testing.assert_array_equal(first_pair(), [fallback, fallback])


if __name__ == "__main__":
    unittest.main()
