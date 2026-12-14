"""Purple follows a moving carrier and leaves a persistent ruin after its true end."""
import unittest

import numpy as np

import scene_destruction as sd
import web_bridge


class PurpleBloomRuinsTest(unittest.TestCase):
    def setUp(self):
        self.bridge = web_bridge.ArenaBridge("shibuya_scramble", materials1024=True)
        self.addCleanup(self.bridge.close)
        self.game = self.bridge.game
        self.feel = self.game.combat_feel
        self.gojo = self.bridge._duelist("gojo_satoru")
        self.target = self.bridge._duelist("ryomen_sukuna")
        self.gojo.anchor, self.target.anchor = (-12.6, -22.), (-12.6, -32.)
        self.gojo.base_y = self.target.base_y = 0.

    def test_flight_contact_has_one_terminal_and_expands_real_erasure(self):
        ack = self.bridge.apply_command(dict(
            type="player_control", actor_id=self.gojo.identifier, active=True,
            skill_key="3", view="first_person", yaw=0., pitch=0.,
        ))
        self.assertTrue(ack["ok"], ack)
        self.bridge.director._release_chant(self.bridge, self.bridge.director.active_chant)
        shot, = self.feel.projectiles
        self.assertEqual(shot.skill_name, "hollow_purple")
        self.assertFalse(self.feel.projectile_events)
        for _ in range(60):
            self.feel.step_projectiles(self.game, 1/60)
            if not self.feel.projectiles:
                break
        burst, = [x for x in self.feel.projectile_events if x["kind"] == "purple_burst"]
        self.assertEqual(burst["id"], shot.identifier)
        self.assertEqual(burst["radius"], 12.)
        self.assertEqual(burst["target_kind"], "actor")
        wave, = self.game.destruction_waves
        np.testing.assert_allclose(wave.center, burst["point"], atol=.001)
        # Sample only previously unclaimed solid building cells well inside the
        # blast; the crater and detached scenic props aren't shortcuts.
        vectors = self.game.collision.vector_buildings
        r = self.game.rasterizer
        positions = r.positions[:len(vectors.solid)]
        dist = np.linalg.norm(positions-np.asarray(wave.center), axis=1)
        core = vectors.solid & (dist <= 7.) & (dist > 3.5) & ~self.game._destruction_claimed[:len(vectors.solid)]
        self.assertGreater(int(core.sum()), 30)
        for _ in range(55):
            sd.update(self.game, 1/60)
            self.feel.step_projectiles(self.game, 1/60)
        self.assertGreater(float(np.mean(self.game._destruction_claimed[:len(core)][core])), .8)
        self.assertGreater(float(np.mean(~r.active[:len(core)][core])), .8)
        self.assertEqual([x for x in self.feel.projectile_events if x["kind"] == "purple_burst"], [burst])

    def test_final_lifetime_segment_owns_an_airburst_without_imagined_hit(self):
        self.target.anchor = (45., 47.)
        shot = self.feel.spawn_projectile(
            self.gojo.identifier, self.gojo.faction, "hollow_purple",
            (-12.6, 25., -22.), (-12.6, 25., -23.), power=88., dest_mode="erase", dest_radius=7.5, strength=1.5,
            fps_metric_height=1.9)
        shot.remaining = .01
        self.feel.step_projectiles(self.game, .02)
        e, = self.feel.projectile_events
        self.assertEqual((e["kind"], e["target_kind"]), ("purple_burst", "lifetime"))
        self.assertAlmostEqual(e["point"][2], -22.58, places=3)
        self.assertEqual(self.target.hp, self.target.max_hp)
