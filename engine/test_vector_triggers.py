import unittest

import boss_ai
from vector_loadout import Loadout, compile_slot
from web_bridge import ArenaBridge


class VectorTerminalTest(unittest.TestCase):
    def setUp(self):
        self.bridge = ArenaBridge("shinjuku_ruins")
        self.addCleanup(self.bridge.close)
        self.game = self.bridge.game
        self.feel = self.game.combat_feel
        self.gojo = self.bridge._duelist("gojo_satoru")
        self.sukuna = self.bridge._duelist("ryomen_sukuna")

    def cast(self, *mods):
        data = {"actor_id": self.sukuna.identifier, "slot": "1"}
        self.assertTrue(self.bridge.apply_command(
            {**data, "type": "set_loadout", "components": ["dismantle", *mods]})["ok"])
        self.assertTrue(self.bridge.apply_command(
            {**data, "type": "cast_loadout", "request_id": "test-terminal"})["ok"])
        shot, = self.feel.projectiles
        return shot

    def test_conflicting_edit_keeps_equipped_plan(self):
        loadout = Loadout()
        prior = loadout.set_slot("1", ["lapse_blue", "impact_push"])
        with self.assertRaisesRegex(ValueError, "terminal modules conflict"):
            loadout.set_slot("1", ["reversal_red", "impact_pull", "impact_push"])
        self.assertIs(loadout.get("1"), prior)
        self.assertEqual(compile_slot(["dismantle", "expiry_signal", "impact_push"]),
                         compile_slot(["impact_push", "dismantle", "expiry_signal"]))

    def test_hit_on_final_segment_is_not_also_expiry(self):
        shot = self.cast("impact_push", "expiry_signal")
        point = boss_ai._actor_pos(self.gojo)
        shot.position[:] = [point[0] + 5, point[1], point[2]]
        shot.velocity[:] = [-75, 0, 0]
        shot.remaining = .04
        before = self.gojo.hp
        self.feel.step_projectiles(self.game, .05)
        self.feel.step_projectiles(self.game, .05)
        report, = self.bridge.public_state()["loadout_terminals"]
        self.assertEqual((report["event"], report["action"]), ("on_hit", "impulse"))
        self.assertEqual(report["cast_id"], "test-terminal")
        self.assertLess(self.gojo.hp, before)
        self.assertLess(self.gojo.knockback_vel[0], 0)

    def test_wall_stops_before_actor_and_does_not_expire(self):
        self.bridge.reset("shibuya_crossing")
        self.game = self.bridge.game
        self.feel = self.game.combat_feel
        self.gojo = self.bridge._duelist("gojo_satoru")
        self.sukuna = self.bridge._duelist("ryomen_sukuna")
        self.gojo.anchor = (43.5, 24.0)
        self.gojo.base_y = 0.0
        shot = self.cast("block_chip", "expiry_signal")
        shot.position[:] = [32.0, 5.0, 24.0]
        shot.velocity[:] = [76.0, 0.0, 0.0]
        shot.remaining = .2
        before = self.gojo.hp
        for _ in range(8):
            self.feel.step_projectiles(self.game, .025)
        report, = self.bridge.public_state()["loadout_terminals"]
        self.assertEqual((report["event"], report["reason"], report["action"]),
                         ("on_block", "terrain", "surface_chip"))
        self.assertLess(report["point"][0], self.gojo.anchor[0])
        self.assertEqual(self.gojo.hp, before)
        self.assertFalse(self.feel.projectiles)

    def test_unobstructed_miss_expires_without_actor_damage(self):
        shot = self.cast("impact_push", "expiry_signal")
        shot.position[:] = [0, 300, 100]
        shot.remaining = .01
        before = self.gojo.hp
        self.feel.step_projectiles(self.game, .05)
        self.feel.step_projectiles(self.game, .05)
        report, = self.bridge.public_state()["loadout_terminals"]
        self.assertEqual((report["event"], report["action"]), ("on_expire", "signal"))
        self.assertEqual(self.gojo.hp, before)
        self.assertEqual(len(self.feel.shock_rings), 1)
