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
        field_id = self.anchor()["id"]
        self.command("release")
        self.assertTrue(self.command("start",token=2)["ok"])
        self.time(.08)
        with patch.object(self.b.game.combat_feel,"spawn_shock_ring") as fx:
            out=self.command("release",token=2,yaw=0)
            self.assertEqual(out["outcome"],"detonated")
            self.assertEqual(tuple(out["point"]),point)
            self.assertFalse(self.command("release",token=2)["ok"])
            fx.assert_not_called()  # distinct burst replaces the generic ring
        self.assertIsNone(self.anchor())
        self.b.director.step(self.b, .04)
        packet = self.b.public_state()["director"]
        self.assertFalse(packet["limitless_orbs"])
        event, = packet["blue_resolutions"]
        self.assertEqual(event["kind"], "detonated")
        self.assertEqual(event["field_id"], field_id)
        self.assertEqual(tuple(event["point"]), point)
        self.assertEqual(event["radius"], blue.BURST_RADIUS)
        self.assertEqual(self.b.public_state()["director"]["blue_resolutions"], [event])
        self.b.director.step(self.b, .8)
        self.assertFalse(self.b.public_state()["director"]["blue_resolutions"])

    def test_only_natural_expiry_emits_a_quiet_collapse(self):
        self.command("start")
        self.time(.32)
        self.assertEqual(self.command("release")["outcome"], "placed")
        field = self.anchor()
        field["remaining"] = .05
        self.b.director.step(self.b, .03)
        self.assertFalse(self.b.public_state()["director"]["blue_resolutions"])
        self.b.director.step(self.b, .03)
        event, = self.b.public_state()["director"]["blue_resolutions"]
        self.assertEqual((event["field_id"], event["kind"], event["radius"]),
                         (field["id"], "expired", 0.))
        self.assertEqual(event["field_radius"], field["radius"])
        self.assertEqual(event["point"], field["pos"])
        self.b.director.reset()
        self.assertFalse(self.b.public_state()["director"]["blue_resolutions"])

    def test_homing_red_fusion_does_not_create_a_blue_burst_or_expiry(self):
        self.command("start")
        self.time(.32)
        self.command("release")
        field = self.anchor()
        self.b.director.limitless_orbs.append(dict(
            id="red-test", kind="red_homing", target_orb_id=field["id"],
            remaining=1., pos=field["pos"][:], vel=[0., 0., 0.]))
        self.b.director.step(self.b, .02)
        packet = self.b.public_state()["director"]
        self.assertEqual([o["kind"] for o in packet["limitless_orbs"]], ["unlimited_purple"])
        self.assertFalse(packet["blue_resolutions"])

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
        self.b.director.step(self.b, .04)
        self.assertFalse(self.b.public_state()["director"]["blue_resolutions"])

    def test_without_an_anchor_a_tap_bursts_at_reachable_aim_without_leaving_one(self):
        self.solid.return_value=5.
        self.assertTrue(self.command("start",distance=30)["ok"])
        self.time(.10)
        out=self.command("release",distance=30)
        self.assertEqual(out["outcome"],"detonated")
        self.assertAlmostEqual(out["point"][0]-self.g.anchor[0],4.65)
        self.assertIsNone(self.anchor())
        event, = self.b.public_state()["director"]["blue_resolutions"]
        self.assertEqual((event["field_id"], event["kind"], event["point"]),
                         (None, "detonated", out["point"]))

    def test_standby_keeps_identity_and_spends_less_without_attraction(self):
        self.command("start")
        self.time(.30)
        orb = self.anchor()
        self.command("release")
        before = self.b._manual_blue.reserve[self.g.identifier]
        self.time(.50, dt=.50)
        self.assertAlmostEqual(before - self.b._manual_blue.reserve[self.g.identifier], .50)
        self.assertEqual(orb["output_mode"], "standby")
        with patch.object(self.b.game, "destruct_environment") as destroy, patch("blue_field.move_loose") as pull:
            self.b.director._step_limitless_orbs(self.b, .05)
            destroy.assert_not_called()
            pull.assert_not_called()
        self.assertTrue(self.command("start", token=2)["ok"])  # still on placement CD
        self.time(.31)
        self.assertEqual(orb["output_mode"], "standby")
        self.time(.71, dt=.10)
        self.assertEqual(orb["output_mode"], "active")
        self.assertIs(self.anchor(), orb)
        self.s.anchor = (orb["pos"][0] + 4., orb["pos"][2])
        with patch("blue_field.clear_segment", return_value=True), patch.object(self.b, "_move_player") as move:
            self.b.director._step_limitless_orbs(self.b, .05)
            self.assertLess(move.call_args.args[1], 0.)
        before = self.b._manual_blue.reserve[self.g.identifier]
        self.time(.20, dt=.20)
        self.assertAlmostEqual(before - self.b._manual_blue.reserve[self.g.identifier], 2.)
        self.command("release", token=2)
        self.assertEqual(orb["output_mode"], "standby")
        self.b._manual_blue.reserve[self.g.identifier] = .01
        self.time(.10, dt=.10)
        self.b.director._step_limitless_orbs(self.b, .10)
        self.assertIsNone(self.anchor())
        self.assertEqual(self.b.public_state()["director"]["blue_resolutions"][-1]["kind"], "expired")

    def test_independent_cast_cooldowns_and_no_direct_command_bypass(self):
        self.command("start")
        self.time(.10)
        self.assertEqual(self.command("release")["outcome"], "detonated")
        self.assertEqual(self.command("start", token=2)["reason"], "technique_cooldown")
        def cast(slot):
            return self.b.apply_command(dict(type="player_control", actor_id=self.g.identifier,
                                            active=True, view="first_person", yaw=-math.pi/2, pitch=0,
                                            skill_key=slot))
        self.assertTrue(cast("2")["ok"])
        direct = self.b.apply_command(dict(type="cast_skill", actor_id=self.g.identifier, skill="reversal_red"))
        self.assertEqual(direct["reason"], "technique_cooldown")
        self.assertEqual(cast("1")["reason"], "cast_busy")
        self.b.director.active_chant = None  # finished/interrupt does not reset CD
        self.assertEqual(cast("1")["reason"], "technique_cooldown")
        self.b.game.elapsed += blue.CAST_SECONDS["lapse_blue"]
        self.assertEqual(cast("2")["reason"], "technique_cooldown")
        self.assertTrue(self.command("start", token=3)["ok"])
        self.command("cancel", token=3)
        self.b.game.elapsed += blue.CAST_SECONDS["reversal_red"] - blue.CAST_SECONDS["lapse_blue"]
        self.assertTrue(cast("2")["ok"])


class ChaseBlueIntegrationTest(unittest.TestCase):
    @patch("boss_ai.step_all", return_value=[])
    def test_live_survey_sprint_steer_recall_burst_and_reset(self, _):
        # Isolate the rival decision only: real vectors, player movement,
        # clock and director, with no mocked sight or field collision.
        b = web_bridge.ArenaBridge("shibuya_scramble")
        self.addCleanup(b.close)
        g = b._duelist("gojo_satoru")
        s = b._duelist("ryomen_sukuna")
        g.anchor, s.anchor = (-12.6, -10.5), (-12.6, -32.)
        g.base_y = s.base_y = 0.
        sight = dict(actor_id=g.identifier, view="first_person", yaw=0., pitch=0.)
        def drive(phase, token=1, yaw=0., distance=9.):
            return b.apply_command({**sight, "type":"blue_control", "phase":phase, "token":token,
                                    "distance":distance, "yaw":yaw})
        def field():
            return b.public_state()["director"]["limitless_orbs"][0]
        player = dict(**sight, type="player_control", active=True)
        b.apply_command(player)
        self.assertTrue(drive("start")["ok"])
        for _ in range(8):
            b.advance(.04)
        start = field()
        self.assertAlmostEqual(start["pos"][2], -19.5)
        for _ in range(15):
            self.assertTrue(drive("aim", yaw=.4, distance=13.)["ok"])
            b.apply_command(dict(**player, forward=1., continuous_walk=True, shift_held=True))
            b.advance(.04)
        after = field()
        self.assertLess(g.anchor[1], -10.5)
        self.assertEqual(after["id"], start["id"])
        self.assertLess(after["pos"][0], start["pos"][0]-2.)
        self.assertLess(after["pos"][2], start["pos"][2])
        self.assertEqual(drive("release")["outcome"], "placed")
        b.advance(.04)
        self.assertEqual(field()["output_mode"], "standby")
        self.assertEqual(field()["pos"], after["pos"])
        focus = b.apply_command(dict(type="blue_focus", actor_id=g.identifier, field_id=start["id"], mode="stronger"))
        self.assertEqual(focus["reason"], "anchor_standby")
        self.assertTrue(drive("start", 2)["ok"])
        hit = drive("release", 2)
        self.assertEqual(hit["outcome"], "detonated")
        self.assertEqual([round(n,2) for n in hit["point"]], after["pos"])
        before = b._manual_blue.reserve[g.identifier]
        b.advance(.04)
        self.assertGreater(b._manual_blue.reserve[g.identifier], before)
        self.assertFalse(b.public_state()["director"]["limitless_orbs"])
        b.reset()
        self.assertFalse(b._manual_blue.reserve)
        self.assertFalse(b._manual_blue.holds)
        self.assertFalse(b.public_state()["director"]["limitless_orbs"])
