"""Real renderer packets and actor collision for retained vector rubble."""

import unittest
from unittest.mock import patch

import numpy as np

import scene_destruction as sd
from test_web_wall_passage import vector_records
import web_bridge


class StructuralDebrisReplay(unittest.TestCase):
    def arena(self, scene="shibuya_crossing"):
        bridge = web_bridge.ArenaBridge(scene)
        self.addCleanup(bridge.close)
        sd._ensure_state(bridge.game)
        return bridge

    def simulate(self, game, limit=560):
        for _ in range(limit):
            sd.update(game, 1/60)
            if not game.debris_chunks:
                return
        self.fail("debris did not come to rest")

    def fixture_block(self, game, ids, points, *, velocity=(0, 0, 0), fracture=False):
        # Real destructible structural IDs, staged at an open test location
        # so every contact/fall is earned without a hidden collision fixture.
        idx = np.asarray(ids, dtype=np.intp)
        base = game.rasterizer.positions[idx].copy()
        points = np.asarray(points, dtype=np.float32)
        center = points.mean(axis=0)
        block = sd.RigidBlock(idx, base, points - center, center,
                              np.asarray(velocity, dtype=np.float32), np.zeros(3, np.float32),
                              float(max(.35, center[1]-points[:,1].min())), can_shatter=fracture)
        game._destruction_claimed[idx] = True
        game.slash_system.claimed[idx] = True
        sd._publish_block_pose(game, block)
        sd._push(game, sd.DebrisChunk(idx, [block], 3., "collapse", tuple(center)))
        return block

    def material(self, bridge, ids):
        field = bridge.game.collision.vector_buildings
        wire = vector_records(bridge.vector_frame(force_full=True, include_actors=False))
        raster = bridge.game.rasterizer
        for i in ids:
            pos = raster.positions[i] + raster.offsets[i]
            np.testing.assert_allclose(pos, wire[int(i)][0], atol=1.e-4)
            self.assertGreater(wire[int(i)][1], 0)
            self.assertTrue(field.blocked(*pos, radius=.005, height=.10))

    def test_nearby_structure_supports_upper_rubble_until_removed(self):
        bridge = self.arena()
        game = bridge.game
        first, second = (body[1] for body in bridge._building_geometry[:2])
        lower = self.fixture_block(game, first[-1:], [(10, 2, 28)])
        self.simulate(game)
        upper = self.fixture_block(game, second[-1:], [(10, 13, 28)])
        self.simulate(game)
        source = lower.centroid.copy()
        resting = upper.centroid.copy()
        half = game.collision.vector_buildings.half_sizes
        self.assertAlmostEqual(resting[1] - source[1],
                               half[lower.indices[0]] + half[upper.indices[0]], places=3)
        self.material(bridge, [*lower.indices, *upper.indices])
        self.assertEqual(sd.destroy(game, "erase", source, .12, deform_ground=False, check_collapse=False), 1)
        self.assertTrue(upper.settled)
        self.simulate(game)
        self.assertLess(float(upper.centroid[1]), float(resting[1]) - 3.)
        self.assertFalse(game.rasterizer.active[lower.indices].any())
        self.material(bridge, upper.indices)

    def test_impact_fractures_but_budget_and_repeat_blast_do_not_delete_structure(self):
        bridge = self.arena()
        game = bridge.game
        ids = bridge._building_geometry[0][1][-8:]
        points = [(6.0 + i * 3.6, 18., 28.0) for i in range(8)]
        falling = self.fixture_block(game, ids, points, fracture=True)
        original_y = falling.centroid[1]
        for _ in range(150):
            sd.update(game, 1/60)
            if falling.settled:
                break
        self.assertTrue(falling.settled)
        self.assertLess(falling.centroid[1], original_y - 10.)
        children = [b for ch in game.debris_chunks for b in ch.blocks if set(b.indices) <= set(ids)]
        self.assertEqual(sorted(len(b.indices) for b in children), [4, 4])
        self.assertEqual(set(np.concatenate([b.indices for b in children])), set(ids))
        self.simulate(game)

        landed = next(b for b in game._settled_debris.values() if len(b.indices) == 4)
        point = landed.centroid + landed.local_pts[0]
        self.assertEqual(sd.destroy(game, "blast", point, .1, strength=.8,
                                    deform_ground=False, check_collapse=False), 0)
        self.assertIs(game._settled_debris[int(landed.indices[0])], landed)
        sd.destroy(game, "blast", point, .1, strength=2.0, deform_ground=False, check_collapse=False)
        self.assertFalse(any(block is landed for block in game._settled_debris.values()))
        with patch.object(sd, "MAX_ACTIVE_CHUNKS", 1):
            third = bridge._building_geometry[2][1][-1:]
            self.fixture_block(game, third, [(-6, 15, 28)])
        self.simulate(game)
        self.assertTrue(game.rasterizer.active[ids].all())
        self.assertFalse(set(ids) & game.erased_env_indexes)
        self.assertEqual(set(i for b in game._settled_debris.values()
                             for i in b.indices if i in ids), set(ids))
        self.material(bridge, ids)

    def test_cut_load_paths_in_both_published_shibuya_maps(self):
        for scene in ("shibuya_crossing", "shibuya_open"):
            with self.subTest(scene=scene):
                bridge = self.arena(scene)
                game = bridge.game
                raster = game.rasterizer
                if scene == "shibuya_crossing":
                    box, ids = next(body for body in bridge._building_geometry if body[0].height > 60)
                    top = ids[raster.positions[ids,1] > box.height * .80]
                    self.assertGreater(sd.destroy(game, "blast", (box.x, 1., box.z), 16.,
                                                  strength=2.2, deform_ground=False, bound_outer=True), 0)
                else:
                    assembly = next(a for a in game._bonded_assemblies if "slab-0" in a.ids)
                    ids = assembly.all_ids
                    top = assembly.ids["slab-0"]
                    for name, own in assembly.ids.items():
                        if assembly.members[name].anchored:
                            positions = raster.positions[own]
                            i = int(np.argmin(np.linalg.norm(positions-positions.mean(axis=0), axis=1)))
                            sd.destroy(game, "blast", positions[i], .14, strength=6., deform_ground=False)
                self.assertTrue(game._destruction_claimed[top].all())
                self.simulate(game)
                self.assertTrue(raster.active[ids].all())
                self.assertGreater(float(np.linalg.norm(raster.offsets[top], axis=1).mean()), .1)
                self.material(bridge, top[:12])

    def test_hard_contact_can_break_real_bonded_compound(self):
        bridge = self.arena()
        game = bridge.game
        assembly, = game._bonded_assemblies
        points = game.rasterizer.positions
        for key in ("Lpost", "Rpost"):
            sd.destroy(game, "blast", points[assembly.ids[key][7]], .2,
                       strength=2.5, deform_ground=False)
        roof = tuple(sorted(("beam0", "beam1", "beam2", "wide", "narrow")))
        parent = next(blk for ch in game.debris_chunks for blk in ch.blocks if blk.member_keys == roof)
        initial = set(parent.indices)
        self.assertIn(roof, assembly.groups)
        # Lift the real detached compound to make the reproduced contact
        # hard. Gravity, fracture witnesses, geometry and IDs are not mocked.
        parent.centroid[1] += 27.
        sd._publish_block_pose(game, parent)
        self.simulate(game)
        self.assertNotIn(roof, assembly.groups)
        children = [blk for blk in game._settled_debris.values()
                    if blk.assembly is assembly and set(blk.indices) <= initial]
        self.assertGreater(len(children), 1)
        self.assertEqual(initial, {i for blk in children for i in blk.indices})
        self.material(bridge, list(initial)[:12])

    def test_upper_stairs_and_bridge_deck_share_a_real_load_path(self):
        for scene in ("shibuya_crossing", "shibuya_open"):
            with self.subTest(scene=scene):
                bridge = self.arena(scene)
                game = bridge.game
                raster = game.rasterizer
                field = game.collision.vector_buildings
                groups = [(box, ids) for box, ids in bridge._building_geometry if box.label == "viaduct"]
                main, treads = groups[0], groups[1:]
                self.assertEqual(len(treads), 48)
                foot = main[1][np.isclose(raster.positions[main[1], 1], 1.12)]
                self.assertEqual(len(foot), 6)
                deck = [int(i) for i in main[1] if game.world.entity.glyphs[i].part == "concrete-viaduct-deck"]
                upper = treads[1][1]
                self.assertEqual(len(field.affected_buildings(np.concatenate((main[1][:1],upper)))), 1)
                cut_step = min(treads, key=lambda item: abs(item[0].height-5.0))[1]
                # Deck can still be supported through its approach after the
                # three physical feet are blasted through.
                for i in foot:
                    sd.destroy(game, "erase", raster.positions[i], .09, deform_ground=False)
                self.assertFalse(game._destruction_claimed[deck].any())
                for i in cut_step:
                    sd.destroy(game, "erase", raster.positions[i], .09, deform_ground=False)
                self.assertTrue(game._destruction_claimed[deck].all())
                self.assertTrue(game._destruction_claimed[upper].all())
                whole = next(blk for ch in game.debris_chunks for blk in ch.blocks
                             if set(upper) <= set(blk.indices) and set(deck) <= set(blk.indices))
                sd.update(game, .075)
                self.assertGreater(float(np.linalg.norm(raster.offsets[whole.indices],axis=1).mean()), .05)
                self.simulate(game)
                self.material(bridge, [deck[0], upper[0]])


if __name__ == "__main__":
    unittest.main()
