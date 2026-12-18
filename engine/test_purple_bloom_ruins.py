"""Purple follows a moving carrier and leaves a persistent ruin after its true end."""
import unittest

import numpy as np

import scene_destruction as sd
import surface_cut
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
        self.assertEqual(burst["radius"], 16.)
        self.assertEqual(burst["target_kind"], "actor")
        hp_after_hit = self.target.hp
        self.assertGreater(self.target.max_hp - hp_after_hit, 150.)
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
        self.assertEqual(self.target.hp, hp_after_hit, "the expanding front must not double-hit")
        crater, = self.game.collision.terrain_craters
        self.assertGreater(crater[2], 7.)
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
        for _ in range(20):
            sd.update(self.game, .04)
        self.assertFalse(self.game.collision.terrain_craters)
        self.assertEqual(self.target.hp, self.target.max_hp)

    def test_downward_fps_cast_meets_street_then_pays_only_when_front_arrives(self):
        self.target.anchor = (-4.6, -24.8)
        before = self.target.hp
        ack = self.bridge.apply_command(dict(type="player_control", actor_id=self.gojo.identifier,
                    active=True, skill_key="3", view="first_person", yaw=0., pitch=-.5))
        self.assertTrue(ack["ok"], ack)
        self.bridge.director._release_chant(self.bridge, self.bridge.director.active_chant)
        self.feel.step_projectiles(self.game, .12)
        burst, = self.feel.projectile_events
        self.assertEqual((burst["kind"], burst["target_kind"]), ("purple_burst", "terrain"))
        self.assertGreaterEqual(burst["point"][1], 0.)
        self.assertEqual(self.target.hp,before)
        for _ in range(14):
            sd.update(self.game,1/60)
        self.assertEqual(self.target.hp,before)
        self.assertFalse(self.game.collision.terrain_craters)
        for _ in range(3):
            sd.update(self.game,1/60)
        after = self.target.hp
        self.assertLess(after,before)
        for _ in range(24):
            sd.update(self.game,1/60)
        self.assertEqual(self.target.hp,after)
        self.assertEqual(len(self.game.collision.terrain_craters),1)
        self.assertEqual(self.gojo.hp,self.gojo.max_hp)

    def test_red_hits_real_street_instead_of_expiring_underground(self):
        ack = self.bridge.apply_command(dict(type="player_control", actor_id=self.gojo.identifier,
                    active=True, skill_key="2", view="first_person", yaw=0., pitch=-.5))
        self.assertTrue(ack["ok"], ack)
        self.bridge.director._release_chant(self.bridge, self.bridge.director.active_chant)
        self.feel.step_projectiles(self.game, .08)
        self.assertFalse(self.feel.projectiles)
        hit, = self.feel.projectile_events
        self.assertEqual((hit["kind"],hit["target_kind"]),("red_impact","terrain"))
        self.assertAlmostEqual(hit["point"][1],.2,delta=.005)
        marks = self.bridge.public_state()["surface_relief"]
        self.assertTrue(any(m[3] and m[0]=="dent" for m in marks))
        self.assertEqual(len(self.game.collision.terrain_craters),1)
        self.assertEqual(self.target.hp,self.target.max_hp)

    def test_red_rechecks_close_intact_face_and_exposed_body(self):
        g = self.game
        sd._ensure_state(g)
        def cast():
            return self.feel.spawn_projectile(
                self.gojo.identifier, self.gojo.faction, "reversal_red",
                (-12.6,1.7,-27.), (-12.6,1.7,-40.),power=44.,
                dest_mode="blast", dest_radius=6.8, strength=1.35, fps_metric_height=1.9)
        shot = cast()
        impact, idx = surface_cut.pressure_face(g.collision.vector_buildings,
                                               shot.position, (-12.6,1.7,-35.))
        shot._last_pierce_pos = (impact[0],impact[2]+1.8)
        original = g._material_min_strength.copy()
        g._material_min_strength[:] = 100.
        self.feel.step_projectiles(g,.12)
        self.assertFalse(self.feel.projectiles)
        self.assertFalse(g.slash_system.claimed[idx])
        self.assertEqual(self.target.hp,self.target.max_hp)
        np.testing.assert_allclose(shot.position, impact)
        g._material_min_strength[:] = original
        self.feel.reset()
        cast()
        self.feel.step_projectiles(g,.12)
        self.assertEqual([r["kind"] for r in self.feel.projectile_events],["red_pierce","red_impact"])
        self.assertTrue(g.slash_system.claimed[idx])
        self.assertLess(self.target.hp,self.target.max_hp)
