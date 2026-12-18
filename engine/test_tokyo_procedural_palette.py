"""Facades vary by parcel and local neighborhood, not streaming order."""
import math
import struct
import unittest
from unittest.mock import patch

import numpy as np
import scene_blueprint
from web_bridge import ArenaBridge


def _sample(pos, seed=2026):
    gx, gz = pos
    return scene_blueprint._procedural_building_palette({
        "x": gx * 46, "z": gz * 46, "zone": "residential_brick", "style": "brick_zakkyo",
    }, gx, gz, seed)


def _color_delta(a, b):
    rgb = scene_blueprint._rgb_tuple
    return math.dist(rgb(a["wall_color"]), rgb(b["wall_color"]))


class TokyoProceduralPaletteTest(unittest.TestCase):
    def test_parcel_is_stable_but_neighboring_palettes_are_related(self):
        coords = [(x, z) for x in range(-10, 11) for z in range(-10, 11)]
        palette = {p: _sample(p) for p in coords}
        self.assertEqual(palette, {p: _sample(p) for p in reversed(coords)})
        self.assertNotEqual(palette[0, 0], _sample((0, 0), 2027))
        self.assertGreater(len({row["wall_color"] for row in palette.values()}), 60)
        neighbor = [_color_delta(palette[x, z], palette[x+1, z]) for x,z in coords if x < 10]
        distant = [_color_delta(palette[x, z], palette[x+8, z]) for x,z in coords if x <= 2]
        self.assertLess(np.mean(neighbor), .85 * np.mean(distant))
        for row in palette.values():
            rgb = scene_blueprint._rgb_tuple
            self.assertLess(sum(rgb(row["roof_color"])), sum(rgb(row["wall_color"])))
            self.assertLess(sum(rgb(row["plinth_color"])), sum(rgb(row["wall_color"])))

    def test_10km_frame_changes_only_generated_building_rgb(self):
        with patch.object(scene_blueprint, "_procedural_building_palette", return_value={}):
            old = ArenaBridge("tokyo_10km", materials1024=True)
        self.addCleanup(old.close)
        new = ArenaBridge("tokyo_10km", materials1024=True)
        self.addCleanup(new.close)
        a, b = [x.vector_frame(force_full=True, include_actors=False) for x in (old,new)]
        _, flags, n, *_ = struct.unpack_from("<6I", a)
        self.assertTrue(flags & 32)
        self.assertEqual(len(a), len(b))
        # Byte-identical header, positions, extents and all material/finish IDs.
        self.assertEqual(a[:24+12*n], b[:24+12*n])
        self.assertEqual(a[-2*n:], b[-2*n:])
        ca, cb = (np.frombuffer(x, dtype=np.uint8, count=n*4, offset=24+12*n).reshape(n,4) for x in (a,b))
        np.testing.assert_array_equal(ca[:,3], cb[:,3])
        np.testing.assert_array_equal(old._vector_solid, new._vector_solid)

        marked = np.zeros(n, dtype=bool)
        world = new.game.world
        before_colors, after_colors = set(), set()
        patterns = set()
        for i, geo in enumerate(world.prop_geometry):
            prop = new.game.scene_blueprint.props[geo.prop_index]
            old_geo = old.game.world.prop_geometry[i]
            self.assertEqual(geo.collider, old_geo.collider)
            if prop.get("procedural") and prop.get("kind") in ("midrise","skyscraper"):
                marked[geo.start:geo.stop] = True
                if prop["style"] == "brick_zakkyo" and prop["zone"] == "residential_brick":
                    before_colors.add(old.game.scene_blueprint.props[geo.prop_index]["wall_color"])
                    after_colors.add(prop["wall_color"])
                    patterns.add(prop["facade_pattern"])
                    rows = world.entity.glyphs[geo.start:geo.stop]
                    marked_slots = [g for g in rows if g.part in ("brick-wall", "concrete-wall") and g.color == prop["facade_accent"]]
                    self.assertEqual(bool(marked_slots), prop["facade_pattern"] != "plain")
        self.assertEqual(len(before_colors), 1)
        self.assertEqual(patterns, {"plain", "edge_bays", "belt"})
        self.assertGreater(len(after_colors), 25)
        self.assertGreater(np.count_nonzero(np.any(ca[marked,:3] != cb[marked,:3], axis=1)), 1000)
        np.testing.assert_array_equal(ca[~marked], cb[~marked])
