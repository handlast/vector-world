import sys
import unittest
from pathlib import Path

engine = Path(__file__).resolve().parent
if str(engine) not in sys.path:
    sys.path.insert(0, str(engine))

import blue_field
import combat_feel
import web_bridge


class LimitlessFusionBalanceTest(unittest.TestCase):
    def setUp(self):
        self.bridge = web_bridge.ArenaBridge()
        self.addCleanup(self.bridge.close)
        self.director = self.bridge.director
        self.gojo = self.bridge._duelist("gojo_satoru")
        self.enemy = self.bridge._duelist("ryomen_sukuna")
        self.gojo.anchor = (0.0, -40.0)
        self.enemy.anchor = (48.0, -40.0)

    def _fuse(self):
        # Put the physical Blue on the hand-to-chest lane, then fire Red
        # through the same target-directed command used outside FPS.
        ack = self.bridge.apply_command({"type": "player_control", "actor_id": self.gojo.identifier,
                                         "skill_key": "2", "active": True})
        self.assertTrue(ack["ok"], ack)
        origin_y = self.gojo.base_y + .80 * self.bridge._body_dims(self.gojo)[1]
        self.director._seq_id += 1
        blue_field.create(self.director, self.bridge, self.gojo, (9., origin_y, -40.),
                          placement=(9., origin_y, -40.))
        self.director._release_chant(self.bridge, self.director.active_chant)
        feel = self.bridge.game.combat_feel
        for _ in range(100):
            feel.step_projectiles(self.bridge.game, 0.02)
            self.director._step_limitless_orbs(self.bridge, 0.02)
            for orb in self.director.limitless_orbs:
                if orb["kind"] == "unlimited_purple":
                    self.assertFalse(any(p.skill_name == "reversal_red" for p in feel.projectiles))
                    burst, = [e for e in feel.projectile_events if e["kind"] == "purple_burst"]
                    self.assertEqual((burst["id"], burst["target_kind"], burst["radius"]),
                                     (orb["id"], "fusion", 24.))
                    wave, = self.bridge.game.destruction_waves
                    self.assertEqual((wave.mode, wave.max_radius), ("erase", 24.))
                    return orb
        self.fail("Red did not reach Blue and create a real fusion")

    def test_fusion_reaches_a_later_nearby_enemy_once_and_does_not_hit_globally(self):
        starting_hp = self.enemy.hp
        orb = self._fuse()
        self.assertEqual(self.enemy.hp, starting_hp, "Distant, off-screen fighter took arena-wide damage")
        x, _y, z = orb["pos"]
        self.enemy.anchor = (x + 10.0, z)
        self.enemy.base_y = 0.0
        self.director._step_limitless_orbs(self.bridge, 0.02)
        self.assertEqual(self.enemy.hp, starting_hp, "The orb had not reached this fighter yet")
        for _ in range(60):
            self.director._step_limitless_orbs(self.bridge, 0.02)
        self.assertAlmostEqual(self.enemy.hp, starting_hp - 320.0)
        for _ in range(100):
            self.director._step_limitless_orbs(self.bridge, 0.02)
        self.assertAlmostEqual(self.enemy.hp, starting_hp - 320.0)
        self.assertFalse(self.director.limitless_orbs)

    def test_fusion_leaves_an_ally_and_a_fighter_far_above_its_sphere_unharmed(self):
        orb = self._fuse()
        x, y, z = orb["pos"]
        self.enemy.anchor = (x, z)
        self.enemy.base_y = y + 24.0
        ally = self.bridge._spawn_rule_actor("warden", "gojo")
        self.assertIsNotNone(ally)
        ally.anchor = (x, z)
        ally.base_y = 0.0
        enemy_hp, ally_hp = self.enemy.hp, ally.hp
        for _ in range(150):
            self.director._step_limitless_orbs(self.bridge, 0.02)
        self.assertEqual(self.enemy.hp, enemy_hp)
        self.assertEqual(ally.hp, ally_hp)

    def test_player_cannot_overwrite_blue_windup_or_skip_recovery_to_red(self):
        def press(key):
            return self.bridge.apply_command({
                "type": "player_control", "actor_id": self.gojo.identifier,
                "skill_key": str(key), "active": True,
            })

        self.assertTrue(press(1)["ok"])
        blue = self.director.active_chant
        self.assertEqual(blue.spec.skill, "lapse_blue")
        for key in (1, 2):
            self.assertEqual(press(key)["reason"], "cast_busy")
            self.assertIs(self.director.active_chant, blue)

        for _ in range(90):
            self.director.step(self.bridge, 0.04)
            if blue.released:
                break
        self.assertTrue(blue.released)
        self.assertGreater(blue.release_hold, 0.0)
        self.assertEqual(press(2)["reason"], "cast_busy")
        self.assertIs(self.director.active_chant, blue)

        for _ in range(30):
            self.director.step(self.bridge, 0.04)
            if self.director.active_chant is None:
                break
        self.assertIsNone(self.director.active_chant)
        self.assertTrue(any(orb["kind"] == "blue_persistent" for orb in self.director.limitless_orbs))
        self.assertTrue(press(2)["ok"])
        self.assertEqual(self.director.active_chant.spec.skill, "reversal_red")

    def test_a_real_red_stagger_recovers_for_a_dynamic_fighter(self):
        # A 180-HP warden is killed on contact by the existing tier rule;
        # a living peer exercises the real post-hit recovery timer instead.
        target = self.enemy
        target.anchor = (18.0, -40.0)
        target.ai_cooldown = 99.0
        self.assertTrue(self.bridge.apply_command({
            "type": "player_control", "actor_id": self.gojo.identifier,
            "skill_key": "2", "active": True,
        })["ok"])
        for _ in range(80):
            self.director.step(self.bridge, 0.04)
            if self.director.active_chant.released:
                break
        self.assertEqual(target.stagger_remaining, 0., "a chant is not a hit")
        for _ in range(40):
            self.bridge.game.combat_feel.step_projectiles(self.bridge.game, .035)
            if target.stagger_remaining > 0:
                break
        self.assertTrue(target.alive)
        self.assertLess(target.hp, target.max_hp)
        self.assertAlmostEqual(target.stagger_remaining, 0.9)
        self.assertEqual(self.bridge._actor_pose(target), "hit")
        self.assertAlmostEqual(target.hp_multiplier(), 1.5)
        for _ in range(24):
            self.bridge.game.roster.update(0.04, self.bridge.game.elapsed)
            combat_feel.step_actor_animations(self.bridge.game, .04, self.bridge.game.elapsed)
        self.assertEqual(target.stagger_remaining, 0.0)
        self.assertAlmostEqual(target.hp_multiplier(), 1.0)
        self.assertNotEqual(self.bridge._actor_pose(target), "hit")


    def test_real_red_only_kills_a_lower_tier_warden_on_arrival(self):
        self.enemy.dead, self.enemy.roster_visible = True, False
        target = self.bridge._spawn_rule_actor("warden", "sukuna")
        target.anchor = (18., -40.)
        self.assertTrue(self.bridge.apply_command({
            "type":"player_control","skill_key":"2","actor_id": self.gojo.identifier,
            "active":True})["ok"])
        for _ in range(80):
            self.director.step(self.bridge, .04)
            if self.director.active_chant.released:
                break
        self.assertTrue(target.alive)
        self.assertEqual(target.stagger_remaining,0.)
        for _ in range(40):
            self.bridge.game.combat_feel.step_projectiles(self.bridge.game,.035)
            if not target.alive:
                break
        self.assertFalse(target.alive)
        self.assertEqual(target.hp,0.)
