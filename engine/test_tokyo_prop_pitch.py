"""Traffic lights, train windows and arcade gates must not share overlapping VEC1 faces."""
import struct
import unittest

import numpy as np

from web_bridge import ArenaBridge, ENV_MAX_SCALE, VEC1_MAGIC


class TokyoPropPitchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = ArenaBridge("tokyo_10km", materials1024=True)
        cls.addClassCleanup(cls.bridge.close)
        cls.targets = [g for g in cls.bridge.game.world.prop_geometry
                       if g.collider.label in ("train", "gantry")]

    def test_authored_proxies(self):
        cars = [g.collider for g in self.targets if g.collider.label == "train"]
        lights = [g.collider for g in self.targets if g.collider.label == "gantry"]
        self.assertCountEqual([(c.x, c.z, c.half_width, c.half_depth, c.height) for c in cars],
                              [(-22, -12, 9, 1.6, 0), (26, -10, 9, 1.6, 0)])
        self.assertCountEqual([(c.x, c.z, c.radius) for c in lights],
                              [(x, z, .45) for x in (-14, 14) for z in (-14, 14)])

    def test_metric_faces_match_collision_and_do_not_fight(self):
        b = self.bridge
        frame = b.vector_frame(force_full=True, include_actors=False)
        magic, flags, n, count, actors, _ = struct.unpack_from("<6I", frame)
        self.assertEqual((magic, flags, count, actors), (VEC1_MAGIC, 53, n, 0))
        xyz = np.frombuffer(frame, "<f4", count=n * 3, offset=24).reshape(n, 3)
        rgba = np.frombuffer(frame, np.uint8, count=n * 4, offset=24 + n * 12).reshape(n, 4)
        for geo in self.targets:
            with self.subTest(label=geo.collider.label, start=geo.start):
                cells = slice(geo.start, geo.stop)
                widths = rgba[cells, 3].astype(float) * ENV_MAX_SCALE / 255
                parts = [g.part for g in b.game.world.entity.glyphs[cells]]
                np.testing.assert_allclose(widths / 2, b._vector_half_sizes[cells])
                if geo.collider.label == "train":
                    self.assertIn("glass-window-accent", parts)
                    np.testing.assert_allclose(widths, .8)
                else:
                    lamps = np.array(parts) == "neon-signal"
                    self.assertEqual(len(np.unique(rgba[cells][lamps, :3], axis=0)), 3)
                    np.testing.assert_allclose(widths[lamps], .6, atol=ENV_MAX_SCALE / 510)
                    np.testing.assert_allclose(widths[~lamps], .4)
                # Touching grid neighbours are fine. A lamp can sit slightly
                # inside its support, but cannot share a coplanar surface.
                i, j = np.triu_indices(len(widths), 1)
                delta = np.abs(xyz[cells][i] - xyz[cells][j])
                overlap = (widths[i] + widths[j])[:, None] / 2 - delta
                same_face = np.abs(widths[i] - widths[j])[:, None] / 2
                self.assertFalse(np.any(np.all(overlap > 1e-4, axis=1) &
                                        np.any(np.abs(delta - same_face) < 1e-4, axis=1)))

    def test_arcade_gates_have_flush_posts_and_disjoint_panels(self):
        b = self.bridge
        ranges = b.game.world.cell_pitch_ranges
        self.assertEqual(len(ranges), 4)
        packet = b.vector_frame(force_full=True, include_actors=False)
        n = struct.unpack_from("<6I", packet)[2]
        xyz = np.frombuffer(packet, "<f4", count=n * 3, offset=24).reshape(n, 3)
        widths = np.frombuffer(packet, "<u4", count=n, offset=24 + n * 12) >> 24
        for posts, panels in zip(ranges[::2], ranges[1::2]):
            start, mid, post_pitch = posts
            panel_start, stop, panel_pitch = panels
            self.assertEqual((mid, mid - start, stop - mid), (panel_start, 14, 20))
            self.assertFalse(any(g.start < stop and start < g.stop
                                 for g in b.game.world.prop_geometry))
            parts = [g.part for g in b.game.world.entity.glyphs[start:stop]]
            self.assertEqual(parts, ["steel-pillar"] * 14 + ["neon-sign-wall"] * 20)
            w = widths[start:stop] * ENV_MAX_SCALE / 255
            np.testing.assert_allclose(w[:14], post_pitch)
            np.testing.assert_allclose(w[14:], panel_pitch)
            np.testing.assert_allclose(w / 2, b._vector_half_sizes[start:stop])
            pos = xyz[start:stop]
            np.testing.assert_allclose(np.diff(pos[14::2, 0]), panel_pitch)
            np.testing.assert_allclose(pos[15::2, 1] - pos[14::2, 1], panel_pitch)
            np.testing.assert_allclose(pos[[6, 13], 1] + post_pitch / 2,
                                       pos[14, 1] - panel_pitch / 2, atol=1e-5)
            i, j = np.triu_indices(len(w), 1)
            overlap = (w[i] + w[j])[:, None] / 2 - np.abs(pos[i] - pos[j])
            self.assertFalse(np.any(np.all(overlap > 1e-4, axis=1)))

    def test_moving_cell_keeps_width(self):
        b = self.bridge
        b.vector_frame(force_full=True, include_actors=False)
        i = next(g.stop - 1 for g in self.targets if g.collider.label == "gantry")
        b.game.rasterizer.offsets[i, 1] += .1
        try:
            packet = b.vector_frame(include_actors=False)
            _, flags, _, changed, actors, _ = struct.unpack_from("<6I", packet)
            self.assertEqual((flags, changed, actors), (0, 1, 0))
            self.assertEqual(struct.unpack_from("<I", packet, 24)[0], i)
            self.assertEqual(packet[24 + 4 + 12 + 3], 26)
        finally:
            b.game.rasterizer.offsets[i, 1] -= .1
