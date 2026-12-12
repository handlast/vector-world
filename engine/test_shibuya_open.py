"""The opt-in open district must retain real geometry, not just camera space."""
import struct
import unittest

import numpy as np

from boss_ai import _step_vertical_physics
from scene_destruction import _ensure_state, destroy, update
from shibuya_bonded_buildings import DistrictBuilding
from vector_viaduct import DECK_TOP
from web_bridge import ArenaBridge, VEC1_MAGIC


class ShibuyaOpenTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = ArenaBridge("shibuya_crossing")
        cls.open = ArenaBridge("shibuya_open")
        cls.addClassCleanup(cls.original.close)
        cls.addClassCleanup(cls.open.close)

    @staticmethod
    def positions(bridge):
        return bridge.game.rasterizer.positions[:bridge._vector_env_count]

    @classmethod
    def corridor_width(cls, bridge):
        x, y, z = cls.positions(bridge).T
        half = bridge._vector_half_sizes
        flank = ((z + half >= -21.) & (z - half <= 21.) & bridge._vector_solid
                 & (y > .65) & (y - half < 8.))
        right = (x - half)[flank & (x > 0.)].min()
        left = (x + half)[flank & (x < 0.)].max()
        return float(right - left)

    @classmethod
    def nearby_solids(cls, bridge):
        x, y, z = cls.positions(bridge).T
        return int((bridge._vector_solid & (y > .85) & (x**2 + (z + 4.)**2 < 45.**2)).sum())

    def test_layout_opens_duel_corridor_and_keeps_same_origin(self):
        old, new = self.original.game.scene_blueprint, self.open.game.scene_blueprint
        self.assertEqual((old.start, old.arena_center, old.extent),
                         (new.start, new.arena_center, new.extent))
        self.assertEqual((old.road_half_width, new.road_half_width), (13., 24.))
        self.assertGreater(self.corridor_width(self.open), 50.)
        self.assertGreater(self.corridor_width(self.open), 3 * self.corridor_width(self.original))
        self.assertLess(self.nearby_solids(self.open), .45 * self.nearby_solids(self.original))
        self.assertLess(self.open._vector_env_count, 32_000)
        self.assertIsNone(old.playable_radius)
        self.assertEqual((new.playable_radius, new.human_body_height), (146., 5.844))

    def test_bonded_store_and_bridge_occupancy_match_original(self):
        shapes = []
        for bridge in (self.original, self.open):
            found = []
            for geom in bridge.game.world.prop_geometry:
                prop = bridge.game.scene_blueprint.props[geom.prop_index]
                if prop.get("structure") == "bonded_arcade_v1" or prop["kind"] == "viaduct":
                    found.append((prop, self.positions(bridge)[geom.start:geom.stop]))
            self.assertEqual(len(found), 50)  # one bonded storefront, 49 viaduct slices
            shapes.append(found)
        for (prop_old, coords_old), (prop_new, coords_new) in zip(*shapes):
            self.assertEqual(prop_old, prop_new)
            np.testing.assert_array_equal(coords_old, coords_new)

    def test_traversal_and_real_bridge_tile_destruction(self):
        switched = ArenaBridge()
        self.addCleanup(switched.close)
        self.assertEqual(switched.scene_id, "shibuya_crossing")
        reply = switched.apply_command({"type": "switch_scene", "scene_id": "shibuya_open"})
        self.assertTrue(reply["ok"])
        self.assertEqual(reply["scene_id"], "shibuya_open")
        game = switched.game
        actor = next(a for a in game.roster.actors.values() if a.preset == "gojo_satoru")
        actor.anchor = (32., 64.)
        actor.base_y = game.collision.support_height(32., .5, 64.)
        ground = actor.base_y
        for _ in range(56):
            switched._move_player(actor, 0., .325, slide=True)
            _step_vertical_physics(game, actor, 1 / 60)
        self.assertGreater(actor.anchor[1], 81.)
        self.assertAlmostEqual(actor.base_y, ground, places=3)
        center = (35.3, DECK_TOP - 1.84, 72.)
        self.assertAlmostEqual(game.collision.support_height(center[0], DECK_TOP, center[2]),
                               DECK_TOP, places=4)
        full = switched.vector_frame(include_actors=False, force_full=True)
        magic, flags, count, updated, *_ = struct.unpack_from("<6I", full)
        self.assertEqual((magic, flags, updated), (VEC1_MAGIC, 1, count))
        self.assertGreater(destroy(game, "erase", center, 1.9, strength=1.5,
                                   deform_ground=False, check_collapse=False), 0)
        delta = switched.vector_frame(include_actors=False)
        _, flags, _, count_changed, *_ = struct.unpack_from("<6I", delta)
        self.assertEqual(flags, 0)
        self.assertGreater(count_changed, 0)
        self.assertLess(game.collision.support_height(center[0], DECK_TOP, center[2]), 2.)

    def test_all_buildings_have_owned_material_cells_and_bonds(self):
        game = self.open.game
        _ensure_state(game)
        by_start = {a.all_ids[0]: a for a in game._bonded_assemblies}
        kinds = {"skyscraper", "midrise", "pillar"}
        groups = [geo for geo in game.world.prop_geometry if geo.collider.label in kinds]
        count = sum(p["kind"] in kinds for p in game.scene_blueprint.props)
        self.assertEqual(len(groups), count)
        self.assertGreaterEqual(count, 30)
        self.assertEqual(len(by_start), count)
        geometry = game.collision.vector_buildings
        for geo in groups:
            a = by_start[geo.start]
            self.assertTrue(geometry.owns(geo.collider))
            self.assertTrue(geometry.solid[a.all_ids].all())
            self.assertEqual(len(a.all_ids), geo.stop - geo.start)
            self.assertEqual(len(np.unique(game.rasterizer.positions[a.all_ids], axis=0)), len(a.all_ids))
            materials = {member.material for member in a.members.values()}
            self.assertEqual(materials, ({"glass", "steel", "concrete", "brick"}
                                        if isinstance(a, DistrictBuilding)
                                        else {"glass", "steel", "concrete"}))
            self.assertTrue(len(a.live_edges))
            self.assertTrue(any(m.anchored for m in a.members.values()))
        self.assertFalse(any(b["kind"] == "skyscraper" for b in self.open._serialize_buildings()))

    def test_alleys_allow_real_actor_traversal(self):
        bridge = ArenaBridge("shibuya_open")
        self.addCleanup(bridge.close)
        game = bridge.game
        actor = bridge._duelist("gojo_satoru")
        actor.anchor = (-69.5, -22.)
        actor.base_y = game.collision.support_height(-69.5, .5, -22.)
        for _ in range(110):
            bridge._move_player(actor, 0., .325, slide=True)
            _step_vertical_physics(game, actor, 1 / 60)
        self.assertGreater(actor.anchor[1], 12.)
        self.assertLess(actor.base_y, 1.)

    def test_local_opening_and_distant_structural_fall(self):
        bridge = ArenaBridge("shibuya_open")
        self.addCleanup(bridge.close)
        game = bridge.game
        _ensure_state(game)
        points = game.rasterizer.positions
        authored = [a for a in game._bonded_assemblies if isinstance(a, DistrictBuilding)]
        by_center = lambda a: ((a.authored_bounds[0] + a.authored_bounds[1]) * .5)[[0, 2]]
        near = next(a for a in authored if np.allclose(by_center(a), (-49, -4)))
        far = next(a for a in authored if np.allclose(by_center(a), (130, 3)))

        brick = near.ids["face-0-0-0-brick"]
        glass = near.ids["face-0-0-0-glass"]
        wall = near.ids["face-0-0-1-brick"]
        brick_cap = next(cap for keys, cap in near.joints.items() if "face-0-0-0-brick" in keys)
        post_cap = near.joints["foot-0", "post-0-0"]
        self.assertGreater(post_cap, 8 * brick_cap)
        self.assertEqual(destroy(game, "blast", points[brick[0]], .15, strength=.32,
                                 deform_ground=False, check_collapse=False), 0)
        self.assertEqual(destroy(game, "blast", points[brick[0]], .15, strength=.5,
                                 deform_ground=False, check_collapse=False), len(brick))
        self.assertIn(("face-0-0-0-brick",), near.groups)
        self.assertFalse(game._destruction_claimed[near.ids["slab-0"]].any())
        cx, cy, cz = points[glass[0]]
        self.assertFalse(game.collision.blocked_3d(cx, cy, cz, include_vector_buildings=False))
        self.assertTrue(game.collision.blocked_3d(cx, cy, cz))
        self.assertEqual(destroy(game, "erase", (cx, cy, cz), .2, strength=.6,
                                 deform_ground=False, check_collapse=False), len(glass))
        self.assertFalse(game.collision.blocked_3d(cx, cy, cz))
        self.assertTrue(game.collision.blocked_3d(*points[wall[0]]))
        self.assertTrue(all(len(group) == 1 for group in near.groups))  # only local infill
        self.assertFalse(game._destruction_claimed[near.ids["slab-0"]].any())

        old = points[far.ids["slab-0"]].copy()
        bridge.vector_frame(include_actors=False, force_full=True)
        for i in range(4):
            center = points[far.ids[f"post-0-{i}"][0]]
            destroy(game, "blast", center, .2, strength=3.50,
                    deform_ground=False, check_collapse=False)
            self.assertEqual(any("slab-0" in group for group in far.groups), i == 3)
        self.assertFalse(game._destruction_claimed[far.ids["base"]].any())
        self.assertTrue(game._destruction_claimed[far.ids["slab-0"]].all())
        self.assertEqual(sum("slab-0" in group for group in far.groups), 1)
        for _ in range(12):
            update(game, 1 / 60)
        self.assertGreater(float(np.linalg.norm(game.rasterizer.offsets[far.ids["slab-0"]],axis=1).mean()), .10)
        delta = bridge.vector_frame(include_actors=False)
        _, flags, _, n, *_ = struct.unpack_from("<6I", delta)
        ids = np.frombuffer(delta, "<u4", n, offset=24)
        self.assertEqual(flags, 0)
        self.assertTrue(set(far.ids["slab-0"]) <= set(ids))
        self.assertFalse(np.isin(ids, near.ids["slab-0"]).any())
        np.testing.assert_array_equal(points[far.ids["slab-0"]], old)

    def test_every_building_has_approachable_facade_from_duel_origin(self):
        from collections import deque
        from math import ceil, floor
        limit = int(self.open.game.collision.playable_radius)
        side = 2*limit + 1
        axis = np.arange(-limit, limit + 1)
        free = axis[:, None]**2 + axis[None, :]**2 <= (limit-1)**2
        positions = self.positions(self.open)
        halves = self.open._vector_half_sizes
        blocking = (self.open._vector_solid & (positions[:, 1] > .65)
                    & (positions[:, 1] - halves < 5.844 + .65))
        # Conservative continuous collision raster on a unit grid. Using the
        # sample AABBs (not full building metadata) keeps actual alleys open.
        for (x, _, z), pad in zip(positions[blocking], halves[blocking] + .55):
            x0, x1 = max(-limit, ceil(x - pad)), min(limit, floor(x + pad))
            z0, z1 = max(-limit, ceil(z - pad)), min(limit, floor(z + pad))
            if x0 <= x1 and z0 <= z1:
                free[x0+limit:x1+limit+1, z0+limit:z1+limit+1] = False
        start = (limit, limit-4)
        self.assertTrue(free[start])
        accessible = np.zeros((side, side), dtype=bool)
        accessible[start] = True
        queue = deque([start])
        while queue:
            x, z = queue.popleft()
            for nx, nz in ((x-1,z), (x+1,z), (x,z-1), (x,z+1)):
                if 0 <= nx < side and 0 <= nz < side and free[nx, nz] and not accessible[nx, nz]:
                    accessible[nx, nz] = True
                    queue.append((nx, nz))

        xx, zz = np.nonzero(accessible)
        for geo in self.open.game.world.prop_geometry:
            box = geo.collider
            if box.label not in {"skyscraper", "midrise", "pillar"}:
                continue
            dx = np.maximum(0., np.abs(xx-limit-box.x) - box.half_width)
            dz = np.maximum(0., np.abs(zz-limit-box.z) - box.half_depth)
            self.assertLess(float(np.min(np.hypot(dx, dz))), 2.5, msg=(box.x, box.z))


    def test_measured_hall_entrance_crosses_three_bays_and_keeps_floors(self):
        bridge = ArenaBridge("shibuya_open")
        self.addCleanup(bridge.close)
        game = bridge.game
        hall = next(p for p in game.scene_blueprint.props if p.get("interior") == "three_bay_hall")
        geometry = next(geo for geo in game.world.prop_geometry
                        if game.scene_blueprint.props[geo.prop_index] is hall)
        size_to_m = 1.80 / game.scene_blueprint.human_body_height
        self.assertAlmostEqual(geometry.collider.half_width * 2 * size_to_m, 13.53, places=2)
        self.assertAlmostEqual(geometry.collider.half_depth * 2 * size_to_m, 11.27, places=2)
        self.assertTrue(np.allclose(bridge._vector_half_sizes[geometry.start:geometry.stop] * 2,
                                    3.670588, atol=1e-5))
        support_a = game.collision.support_height(55., 11.37, 1.)
        support_b = game.collision.support_height(55., 22.35, 1.)
        self.assertAlmostEqual((support_b-support_a) * size_to_m, 3.38, places=2)

        for preset in ("gojo_satoru", "ryomen_sukuna"):
            with self.subTest(preset=preset):
                actor = bridge._duelist(preset)
                actor.anchor = (28., .5)
                actor.base_y = game.collision.support_height(28., .5, .5)
                actor._jump_vy = 0.
                entrance_height = actor.base_y

                def walk(dx, dz, steps):
                    for _ in range(steps):
                        bridge._move_player(actor, dx, dz, slide=True)
                        _step_vertical_physics(game, actor, 1 / 60)

                walk(.25, 0., 85)
                self.assertGreater(actor.anchor[0], 42.)
                self.assertLess(actor.anchor[0], 44.)  # intact partition at the end of bay one
                self.assertLess(actor.base_y - entrance_height, .6)
                self.assertAlmostEqual(actor.base_y, .61388, places=4)
                walk(0., .25, 39)
                self.assertAlmostEqual(actor.anchor[1], 10.25, places=3)
                walk(.25, 0., 108)
                self.assertGreater(actor.anchor[0], 69.)
                walk(0., -.25, 35)
                self.assertLess(actor.anchor[1], 2.)
                self.assertAlmostEqual(actor.base_y, .61388, places=4)
