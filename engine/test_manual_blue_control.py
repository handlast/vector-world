import math
import unittest
from unittest.mock import patch

import web_bridge
import manual_blue_control as blue


class ManualBlueControlTest(unittest.TestCase):
    def setUp(self):
        self.b = web_bridge.ArenaBridge("shibuya_crossing")
        self.addCleanup(self.b.close)
        self.g = self.b._duelist("gojo_satoru")
        self.s = self.b._duelist("ryomen_sukuna")
        self.g.anchor, self.g.base_y = (-7., -4.), 0.
        self.s.anchor, self.s.base_y = (35., -4.), 0.
        self.b.apply_command(dict(type="player_control", actor_id=self.g.identifier, active=True))
        # Controlled geometry; production still queries the live wall index.
        p = patch("manual_blue_control.web_fps_aim._solid", return_value=None)
        self.solid = p.start()
        self.addCleanup(p.stop)

    def command(self, phase, *, token=1, yaw=-math.pi/2, distance=9):
        return self.b.apply_command(dict(type="blue_control", phase=phase, actor_id=self.g.identifier,
                                   token=token, view="first_person", yaw=yaw, pitch=0., distance=distance))

    def time(self, s, dt=.04):
        self.b.game.elapsed += s
        self.b._manual_blue.advance(self.b, dt)

    def anchor(self):
        return self.b._manual_blue._anchor(self.b,self.g.identifier)

    def test_hold_steers_same_anchor_and_replenishes_its_lifetime(self):
        self.assertTrue(self.command("start")["ok"])
        self.time(.26)
        orb = self.anchor()
        self.assertIsNotNone(orb)
        x, _, z = orb["pos"]
        self.assertGreater(x,self.g.anchor[0])
        self.assertTrue(self.command("aim",yaw=0,distance=17)["ok"])
        self.time(.35)
        self.assertLess(orb["pos"][2],z)
        self.assertEqual(self.b.public_state()["actors"][0]["blue_control"]["distance"],17)
        orb["remaining"] = .2
        self.assertTrue(self.command("aim",yaw=0,distance=17)["ok"])
        self.time(.45)
        self.assertIs(self.anchor(),orb)
        self.assertGreater(orb["remaining"],8.)
        self.assertEqual(self.b.public_state()["actors"][0]["blue_control"]["stage"],"sustain")
        self.assertEqual(self.command("release")["outcome"],"placed")
        self.time(.3)
        self.assertIs(self.anchor(),orb)  # no detonation on lifting long hold

    def test_tap_detonates_once_at_existing_anchor_not_current_aim(self):
        self.assertTrue(self.command("start")["ok"])
        self.time(.26)
        point=tuple(self.anchor()["pos"])
        self.command("release")
        self.assertTrue(self.command("start",token=2)["ok"])
        self.time(.08)
        with patch.object(self.b.game.combat_feel,"spawn_shock_ring") as fx:
            out=self.command("release",token=2,yaw=0)
            self.assertEqual(out["outcome"],"detonated")
            self.assertEqual(tuple(out["point"]),point)
            self.assertFalse(self.command("release",token=2)["ok"])
            fx.assert_called_once()
        self.assertIsNone(self.anchor())

    def test_new_anchor_clamps_to_first_wall_and_lost_release_does_not_detonate(self):
        self.solid.return_value=4.
        self.assertTrue(self.command("start",distance=100)["ok"])
        self.time(.26)
        orb=self.anchor()
        self.assertAlmostEqual(orb["pos"][0]-self.g.anchor[0],3.65)
        self.time(blue.WATCHDOG+.01)
        self.assertFalse(self.command("release")["ok"])
        self.assertIs(self.anchor(),orb)

    def test_held_blue_can_still_transition_to_existing_imbued_punch(self):
        self.assertTrue(self.command("start")["ok"])
        self.time(.28)
        self.assertIsNotNone(self.anchor())
        attack=self.b.apply_command(dict(type="player_attack",actor_id=self.g.identifier,view="first_person",
                                         yaw=-math.pi/2,pitch=0.))
        self.assertEqual(attack["imbued_consumed"],"lapse_blue")
        self.assertIsNone(self.anchor())
        self.assertFalse(self.command("release")["ok"])

    def test_without_an_anchor_a_tap_bursts_at_reachable_aim_without_leaving_one(self):
        self.solid.return_value=5.
        self.assertTrue(self.command("start",distance=30)["ok"])
        self.time(.10)
        out=self.command("release",distance=30)
        self.assertEqual(out["outcome"],"detonated")
        self.assertAlmostEqual(out["point"][0]-self.g.anchor[0],4.65)
        self.assertIsNone(self.anchor())
