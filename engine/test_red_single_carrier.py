"""Red's third-person visuals and real contacts agree with its one carrier."""

import math
import unittest

import blue_field
import scene_destruction
from web_bridge import ArenaBridge


class RedSingleCarrierTest(unittest.TestCase):
    def setUp(self):
        self.bridge = ArenaBridge("shibuya_scramble", materials1024=True)
        self.addCleanup(self.bridge.close)
        self.game = self.bridge.game
        self.feel = self.game.combat_feel
        self.gojo = self.bridge._duelist("gojo_satoru")
        self.sukuna = self.bridge._duelist("ryomen_sukuna")
        self.gojo.anchor, self.sukuna.anchor = (-12.6, -22.), (-12.6, -32.)
        self.gojo.base_y = self.sukuna.base_y = 0.

    def shoot(self, *, first_person):
        sight = {"view": "first_person", "yaw": 0., "pitch": 0.} if first_person else {}
        ack = self.bridge.apply_command(dict(type="player_control", skill_key="2",
                                             actor_id=self.gojo.identifier, active=True, **sight))
        self.assertTrue(ack["ok"], ack)
        director = self.bridge.director
        director._release_chant(self.bridge, director.active_chant)
        shot, = self.feel.projectiles
        packet = director.serialize()
        self.assertFalse(any(x["kind"].startswith("red_") for x in packet["limitless_orbs"]))
        self.assertFalse(any(x["kind"] == "red_blast" for x in packet["signature_beams"]))
        self.assertEqual(shot.fps_metric_height, self.bridge._metric_height())
        return shot

    def flight(self, *, tick_orbs=False):
        for _ in range(50):
            self.feel.step_projectiles(self.game, 1/60.)
            if tick_orbs:
                self.bridge.director._step_limitless_orbs(self.bridge, 1/60.)
            if not self.feel.projectiles:
                break
        self.assertFalse(self.feel.projectiles)
        return [(x["kind"], x["target_kind"]) for x in self.feel.projectile_events]

    def test_target_directed_red_has_no_fake_flight_after_body_impact(self):
        self.gojo.anchor, self.sukuna.anchor = (-12.6, -10.), (-12.6, -27.)
        shot = self.shoot(first_person=False)
        self.assertLess(shot.position[1], 2.)
        self.assertEqual(self.flight(tick_orbs=True), [("red_impact", "actor")])
        self.assertEqual(self.sukuna.max_hp - self.sukuna.hp, 44.)
        self.assertFalse(self.bridge.director.serialize()["limitless_orbs"])

    def test_red_opens_a_real_surviving_wall_before_body_impact(self):
        self.shoot(first_person=True)
        self.assertEqual(self.flight(), [("red_pierce", "terrain"), ("red_impact", "actor")])
        wall, body = list(self.feel.projectile_events)
        self.assertLess(body["point"][2], wall["point"][2])
        self.assertGreater(int(self.game._destruction_claimed.sum()), 0)

    def test_red_travels_through_an_existing_real_opening_without_a_fake_wall_impact(self):
        self.assertGreater(scene_destruction.destroy(self.game, "erase", (-12.6, 1.4, -29.4),
                                                    3., strength=2., deform_ground=False), 0)
        claims = self.game._destruction_claimed.copy()
        self.shoot(first_person=True)
        self.assertEqual(self.flight(), [("red_impact", "actor")])
        self.assertTrue((self.game._destruction_claimed == claims).all())

    def test_off_axis_blue_does_not_spawn_a_second_homing_trajectory(self):
        self.gojo.anchor, self.sukuna.anchor = (-12.6, -10.), (-12.6, -27.)
        director = self.bridge.director
        director._seq_id += 1
        blue = blue_field.create(director, self.bridge, self.gojo, (0., 1.5, -18.),
                                 placement=(0., 1.5, -18.))
        shot = self.shoot(first_person=False)
        link, = [o for o in director.limitless_orbs if o["kind"] == "red_homing"]
        self.assertEqual(link["_carrier_id"], shot.identifier)
        heading = tuple(shot.velocity)
        self.assertEqual(self.flight(tick_orbs=True), [("red_impact", "actor")])
        self.assertEqual(tuple(shot.velocity), heading)
        self.assertGreater(math.dist(shot.position, blue["pos"]), 2.35)
        self.assertEqual([o["kind"] for o in director.limitless_orbs], ["blue_persistent"])
