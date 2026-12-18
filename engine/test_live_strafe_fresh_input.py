"""Replay a real live walk receipt immediately after a slow server frame."""
import unittest

import vertical_traversal as walk
from web_bridge import ArenaBridge


class WalkAfterGap(unittest.TestCase):
    def setUp(self):
        self.bridge = ArenaBridge("shibuya_scramble", materials1024=True)
        self.addCleanup(self.bridge.close)
        self.actor = self.bridge._duelist("gojo_satoru")
        self.actor.anchor = (-7., -4.)
        self.actor.base_y = self.bridge.game.collision.support_height(-7., 0., -4.)
        rival = self.bridge._duelist("ryomen_sukuna")
        rival.anchor = (34., 34.)
        rival.freeze_remaining = 100.

    def command(self, kind, **kw):
        return self.bridge.apply_live_command(dict(type=kind, actor_id=self.actor.identifier,
                                                   active=True, view="first_person", yaw=0., pitch=0., **kw))

    def test_current_edge_does_not_expire_against_previous_gap(self):
        for gap in (.11, 1.15):
            for side in (-1, 1):
                with self.subTest(gap=gap, side=side):
                    start = self.actor.anchor
                    self.assertTrue(self.command("player_control", continuous_walk=True, strafe=side)["ok"])
                    self.bridge._fresh_walk_received = True
                    self.bridge.advance(gap)
                    self.assertAlmostEqual(self.actor.anchor[0] - start[0], side * walk.WALK_SPEED / 60.)
                    self.assertEqual(self.actor.anchor[1], start[1])
                    self.assertTrue(self.command("walk_stop")["ok"])
                    stop = self.actor.anchor
                    self.bridge.advance(1/60)
                    self.assertEqual(stop, self.actor.anchor)

    def test_cached_intent_still_expires_and_stun_still_blocks(self):
        self.command("player_control", continuous_walk=True, strafe=1)
        start = self.actor.anchor
        self.bridge.advance(.11)
        self.assertEqual(self.actor.anchor, start)
        self.assertIsNone(self.bridge._walk_intent)
        self.actor.time_lock_remaining = .9
        self.command("player_control", continuous_walk=True, strafe=-1)
        self.bridge._fresh_walk_received = True
        self.bridge.advance(.11)
        self.assertEqual(self.actor.anchor, start)
        self.assertIsNone(self.bridge._walk_intent)

    def test_control_handoff_revokes_previous_lease(self):
        self.command("player_control", continuous_walk=True, strafe=1)
        rival = self.bridge._duelist("ryomen_sukuna")
        ack = self.bridge.apply_live_command({"type":"player_control","actor_id":rival.identifier,"active":True})
        self.assertTrue(ack["ok"])
        self.actor.freeze_remaining = 1.  # freeze AI, not the lease check
        start = self.actor.anchor
        self.bridge.advance(.11)
        self.assertEqual(start, self.actor.anchor)
        self.assertFalse(self.actor._player_controlled)
        self.assertIsNone(self.bridge._walk_intent)
