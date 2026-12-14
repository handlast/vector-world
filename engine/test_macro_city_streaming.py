import unittest

from scene_blueprint import MacroDistrictStreamer
from world_game import BoxCollider


def grid():
    return {"extent": 5000, "seed": 0, "landmarks": [], "parks": [], "corridors": [],
            "buildings": [[512*x+256, 512*z+256, 10, 10, 15, 0, 0]
                          for x in range(-10,11) for z in range(-10,11)]}


class MacroCityStreamingTest(unittest.TestCase):
    def test_delayed_first_snapshot_and_coalesced_round_trip(self):
        s = MacroDistrictStreamer(grid())
        s.initial_payload(500, 100, BoxCollider)
        s.update_focus(1500, 100, BoxCollider)
        msg = s.consume_visual()["macro_city"]
        self.assertEqual(msg["focus_chunk"], [2, 0])
        self.assertEqual(len(msg["chunks"]), 25)
        self.assertIn("4,0", msg["chunks"])
        self.assertNotIn("-2,0", msg["chunks"])
        s.update_focus(-2800, 100, BoxCollider)
        s.update_focus(1500, 100, BoxCollider)
        self.assertEqual(s.consume_visual(), {})

    def test_visual_hysteresis_bounded_and_immediate_add(self):
        s = MacroDistrictStreamer(grid())
        s.initial_payload(511, 511, BoxCollider)
        sent = s.consume_visual()["macro_city"]
        self.assertEqual(len(sent["chunks"]), 25)
        s.update_focus(513, 513, BoxCollider)
        delta = s.consume_visual()["macro_chunks"]
        self.assertEqual(len(delta["add"]), 9)
        self.assertEqual(delta["remove"], [])
        for x in (511, 513) * 20:
            s.update_focus(x,x,BoxCollider)
            delta = s.consume_visual().get("macro_chunks", {})
            self.assertFalse(delta.get("remove"))
            self.assertFalse(delta.get("add"))
            self.assertLessEqual(len(s.loaded_keys), 36)
        s.update_focus(570,570,BoxCollider)
        self.assertTrue(s.consume_visual()["macro_chunks"]["remove"])
        self.assertEqual(len(s.loaded_keys),25)

    def test_simulation_window_stays_3x3_and_shared_colliders_reused(self):
        s = MacroDistrictStreamer(grid())
        _, old = s.initial_payload(511, 100, BoxCollider)
        self.assertEqual(len(old), 9)
        self.assertIsNone(s.update_focus(501,101,BoxCollider)[1])
        _, new = s.update_focus(513, 100, BoxCollider)
        self.assertEqual(len(new), 9)
        self.assertEqual(len({id(c) for c in old} & {id(c) for c in new}), 6)
        _, multi = s.update_focus(513, 100, BoxCollider, extra_points=[(-2300, 100)])
        self.assertEqual(len(multi),18)
        self.assertEqual(len(s._active_colliders), 18)
        _, again = s.update_focus(513, 100, BoxCollider)
        self.assertEqual(len(again),9)
        self.assertEqual(len(s._active_colliders),9)

    def test_reset_reinitializes_client_snapshot(self):
        s = MacroDistrictStreamer(grid())
        s.initial_payload(0,0,BoxCollider)
        s.consume_visual()
        s.update_focus(1500,-1700,BoxCollider)
        s.consume_visual()
        s.initial_payload(0,0,BoxCollider)
        self.assertEqual(s.consume_visual()["macro_city"]["focus_chunk"],[0,0])
