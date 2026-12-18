"""Command-path regressions on generated Tokyo geometry; no stand-in box worlds."""
import math
import unittest

import numpy as np

import boss_ai
import scene_destruction as sd
from web_bridge import ArenaBridge


class CityContacts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = ArenaBridge("tokyo_10km", materials1024=True)
        cls.addClassCleanup(cls.bridge.close)
        cls.game = cls.bridge.game
        cls.raster = cls.game.rasterizer
        cls.stairs = np.array([i for i, glyph in enumerate(cls.game.world.entity.glyphs)
                               if "approach" in glyph.part])
        cls.tower = cls.bridge._building_geometry[0][1]

    def setUp(self):
        sd.reset(self.game)
        self.game.combat_feel.projectiles.clear()
        self.bridge.director.active_chant = None

    def shoot(self, actor, key, yaw):
        ack = self.bridge.apply_command(dict(type="player_control", actor_id=actor.identifier,
                 skill_key=key, yaw=yaw, pitch=0., view="first_person", active=True))
        self.assertTrue(ack["ok"], ack)
        director = self.bridge.director
        if director.active_chant:
            director._release_chant(self.bridge, director.active_chant)
            director.active_chant = None

    def advance(self, count):
        for _ in range(count):
            self.game.combat_feel.step_projectiles(self.game, 1/60)
            sd.update(self.game, 1/60)

    def test_direct_red_opens_local_breach_not_entire_tower(self):
        vectors = self.game.collision.vector_buildings
        actor = self.bridge._duelist("gojo_satoru")
        actor.anchor, actor.base_y = (-10., -16.), .56
        def blocked():
            return vectors.blocked(-29., 2., -16., radius=.1, height=.5)
        self.assertTrue(blocked())
        self.shoot(actor, "2", math.pi/2)
        self.advance(22)
        hit = self.game._destruction_claimed[self.tower]
        self.assertTrue(hit.any())
        self.assertFalse(hit.all())
        self.assertFalse(blocked())
        self.assertFalse(self.game._destruction_claimed[self.stairs].any())
        self.assertFalse(hit[self.raster.positions[self.tower, 1] > 15].any())

    def test_stair_surface_hit_displaces_the_actual_step(self):
        actor = self.bridge._duelist("ryomen_sukuna")
        actor.anchor, actor.base_y = (-20., 84.), .56
        points = self.raster.positions[self.stairs]
        nearest = points[np.argmin(np.linalg.norm((points - [-20., 0., 72.])*[1, 0, 1], axis=1))]
        origin = boss_ai.slash_release_point(actor, metric_height=self.bridge._metric_height())
        self.shoot(actor, "", 0.)
        self.game.elapsed += .4
        for phase in ("start", "release"):
            ack = self.bridge.apply_command(dict(type="slash_charge", phase=phase,
                actor_id=actor.identifier, skill="dismantle", yaw=0.,
                pitch=math.atan2(nearest[1] - origin[1], 12.), view="first_person"))
            self.assertTrue(ack["ok"], ack)
        self.advance(35)
        moved = np.linalg.norm(self.raster.offsets[self.stairs], axis=1) > .025
        self.assertTrue((moved & self.game._destruction_claimed[self.stairs]).any())
        self.assertFalse(self.game._destruction_claimed[self.tower].any())

    def test_red_misses_high_then_repeated_support_hits_detach_upper_storeys(self):
        actor = self.bridge._duelist("gojo_satoru")
        target = self.bridge._building_geometry[17][1]
        actor.anchor, actor.base_y = (46., 8.), 150.
        self.shoot(actor, "2", math.pi)
        self.advance(40)
        self.assertFalse(self.game._destruction_claimed[target].any())
        self.game.combat_feel.projectiles.clear()
        actor.base_y = .56
        for x in (46., 41., 51., 36., 56.):
            actor.anchor = (x, 8.)
            self.shoot(actor, "2", math.pi)
            self.advance(60)
        self.assertTrue(self.game._destruction_claimed[target].all())
        self.assertFalse(self.game._destruction_claimed[self.tower].any())


class CityWideArea(unittest.TestCase):
    def setUp(self):
        self.bridge = ArenaBridge("tokyo_10km", materials1024=True)
        self.addCleanup(self.bridge.close)
        self.game = self.bridge.game
        self.raster = self.game.rasterizer
        self.tower = self.bridge._building_geometry[0][1]
        actor = self.bridge._duelist("ryomen_sukuna")
        actor.anchor, actor.base_y = (7., -4.), 0.
        ack = self.bridge.apply_command({"type": "cast_skill", "skill": "malevolent_shrine"})
        self.assertTrue(ack["ok"])
        self.dom = self.game.domain_manager.active[actor.identifier]

    def test_furnace_reaches_steel_only_as_front_passes(self):
        # Isolate the release from earlier cutting pulses: all 112 steel
        # members of this real tower were once skipped by the annulus.
        steel = np.array([i for i in self.tower
            if sd.classify_material(self.game.world.entity.glyphs[i].part) == "steel"])
        self.assertGreater(len(steel), 0)
        self.dom.dust_fuel = 100.
        self.game.domain_manager._release_furnace(
            self.game, self.dom, list(self.game.roster.actors.values()), self.game.elapsed)
        for _ in range(20):
            sd.update(self.game, 1/60)
        self.assertFalse(self.game._destruction_claimed[self.tower].any())
        for _ in range(80):
            sd.update(self.game, 1/60)
        self.assertTrue(self.game._destruction_claimed[steel].all())
        self.assertTrue((np.linalg.norm(self.raster.offsets[steel], axis=1) > .025).any())
        self.assertFalse(self.game.collision.vector_buildings.blocked(
            -29., 50., -16., radius=.1, height=.5))

    def test_shrine_pulses_recut_the_fallen_structure_and_stairs(self):
        stairs = np.array([i for i, glyph in enumerate(self.game.world.entity.glyphs)
                           if "approach" in glyph.part])
        for _ in range(11):
            self.game.elapsed += .65
            self.game.domain_manager.update(self.game, .65)
            for _ in range(39):
                sd.update(self.game, 1/60)
        for idx in (self.tower, stairs):
            self.assertGreater(len(idx), 0)
            self.assertGreater(np.mean(~self.raster.active[idx]), .9)
        self.assertFalse(self.game.collision.vector_buildings.blocked(
            -29., 50., -16., radius=.1, height=.5))
