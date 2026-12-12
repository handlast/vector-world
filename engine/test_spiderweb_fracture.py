"""End-to-end web charge -> imprint -> delayed real vector floor changes."""
import math
import unittest

import numpy as np

import web_bridge


class SpiderwebFractureTest(unittest.TestCase):
    def setUp(self):
        self.bridge = web_bridge.ArenaBridge("shinjuku_ruins")
        self.addCleanup(self.bridge.close)
        self.game = self.bridge.game
        self.game.time_scale = 1.0
        self.caster = self.bridge._duelist("ryomen_sukuna")
        self.other = self.bridge._duelist("gojo_satoru")
        self.feel = self.game.combat_feel
        for actor in (self.caster, self.other):
            actor.ai_cooldown = 900.0
            actor._player_controlled = True
            actor._last_player_input_at = 10000.0
        self.other.anchor = (62.0, 56.0)

    def cast(self, anchor, height, *, pitch):
        self.caster.anchor = anchor
        self.caster.base_y = self.game.collision.support_height(anchor[0], height, anchor[1])
        command = {
            "type": "slash_charge", "actor_id": self.caster.identifier,
            "skill": "cleave", "view": "first_person", "yaw": -math.pi / 2, "pitch": pitch,
        }
        self.assertTrue(self.bridge.apply_command(dict(command, phase="start"))["ok"])
        self.game.elapsed += 1.2
        release = self.bridge.apply_command(dict(command, phase="release"))
        self.assertEqual(release["outcome"], "spiderweb", release)
        web = self.bridge.public_state()["skill_contacts"][-1]
        self.assertEqual(web["kind"], "spiderweb")
        self.assertEqual(web["burst_delay"], 0.3)
        return web

    def advance_to_before_burst(self):
        for dt in (0.075, 0.075, 0.075, 0.074):
            self.bridge.advance(dt)

    def test_shinjuku_roof_real_slabs_detach_on_second_beat_only(self):
        g, feel = self.game, self.feel
        roof, body = next((c, ids) for c, ids in self.bridge._building_geometry if (c.x, c.z) == (-68., 18.))
        underside = body[g.rasterizer.positions[body, 1] < roof.height - 4.]
        baseline = g.rasterizer.offsets.copy()
        hp = self.caster.hp, self.other.hp
        web = self.cast((roof.x - 1.8, roof.z), roof.height + 4., pitch=-.94)
        self.assertGreater(web["point"][1], roof.height)
        self.assertFalse(g.debris_chunks)
        self.advance_to_before_burst()
        self.assertEqual([e["kind"] for e in feel.skill_contacts], ["spiderweb"])
        self.assertTrue(np.array_equal(g.rasterizer.offsets[body], baseline[body]))
        self.bridge.advance(.0011)
        burst = self.bridge.public_state()["skill_contacts"][-1]
        self.assertEqual(burst["kind"], "spiderweb_burst")
        self.assertEqual(burst["web_seq"], web["seq"])
        self.assertEqual(burst["segments"], web["segments"])
        self.assertGreaterEqual(burst["at"], burst["scheduled_at"])
        self.assertGreater(burst["fractured_cells"], 0)
        self.assertLessEqual(burst["fractured_cells"], 4)
        self.assertEqual(burst["deformed_cells"], 0)
        self.assertEqual(burst["affected_count"], len(burst["affected_cells"]))
        self.assertTrue(set(burst["affected_cells"]).issubset(body))
        self.assertTrue(all(g.world.entity.glyphs[i].part == "concrete-roof" for i in burst["affected_cells"]))
        self.assertTrue(all(g._destruction_claimed[i] for i in burst["affected_cells"]))
        self.assertTrue(g.debris_chunks)
        vectors = g.collision.vector_buildings
        for x, y, z in g.rasterizer.positions[burst["affected_cells"]]:
            self.assertLess(vectors.roof_height(roof, x, y + 2.0, z), roof.height)
        for _ in range(5):
            self.bridge.advance(.05)
        self.assertEqual([e["kind"] for e in feel.skill_contacts], ["spiderweb", "spiderweb_burst"])
        self.assertEqual((self.caster.hp, self.other.hp), hp)
        self.assertTrue(np.array_equal(g.rasterizer.offsets[underside], baseline[underside]))
        self.assertFalse(g.collision.terrain_craters)
        self.assertLessEqual(int(g._destruction_claimed[body].sum()), burst["fractured_cells"])

    def test_ground_forms_shallow_real_trenches_without_removal(self):
        g = self.game
        web = self.cast((0., 0.), 0., pitch=0.)
        self.assertGreater(len(web["segments"]), 0)
        terrain = np.flatnonzero(g._terrain_env_mask)
        before = g.rasterizer.offsets[terrain].copy()
        samples = [tuple(x + (y - x) * t for x, y in zip(a, b))
                   for a, b in web["segments"] for t in (.28, .52, .76)]
        support = [g.collision.support_height(x, y, z) for x, y, z in samples]
        self.advance_to_before_burst()
        self.assertTrue(np.array_equal(g.rasterizer.offsets[terrain], before))
        self.bridge.advance(.0011)
        burst = self.feel.skill_contacts[-1]
        self.assertEqual(burst["kind"], "spiderweb_burst")
        self.assertGreater(burst["deformed_cells"], 0)
        self.assertEqual(burst["fractured_cells"], 0)
        ids = np.asarray(burst["affected_cells"])
        self.assertTrue(np.all(g.rasterizer.active[ids]))
        self.assertTrue(np.all(g._terrain_env_mask[ids]))
        self.assertTrue(np.all(g.rasterizer.offsets[ids, 1] < -.15))
        self.assertTrue(np.all(g.rasterizer.offsets[ids, 1] > -.34))
        self.assertTrue(set(ids).issubset(g.displaced_env_indexes))
        new_support = [g.collision.support_height(x, y, z) for x, y, z in samples]
        self.assertGreater(max(a - b for a, b in zip(support, new_support)), .15)
        self.assertGreaterEqual(min(new_support), 0.)
        self.assertFalse(g.collision.terrain_craters)
        self.assertFalse(g.collision.holes)
        self.assertFalse(g.debris_chunks)

    def test_reset_cancels_scheduled_burst(self):
        self.cast((0., 0.), 0., pitch=0.)
        self.game.reset()
        for _ in range(7):
            self.bridge.advance(.05)
        self.assertFalse(self.feel.skill_contacts)
        self.assertFalse(self.game.displaced_env_indexes)

    def test_lost_support_during_delay_does_not_invent_fracture(self):
        web = self.cast((0., 0.), 0., pitch=0.)
        self.game.rasterizer.active[self.game._terrain_env_mask.nonzero()[0]] = False
        self.advance_to_before_burst()
        self.bridge.advance(.0011)
        burst = self.feel.skill_contacts[-1]
        self.assertEqual(burst["kind"], "spiderweb_burst")
        self.assertEqual(burst["web_seq"], web["seq"])
        self.assertEqual(burst["affected_count"], 0)
        self.assertFalse(self.game.displaced_env_indexes)
