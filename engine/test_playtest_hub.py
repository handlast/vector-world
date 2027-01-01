"""Unified playtest hub & clean mode-switch/reset isolation tests."""
from __future__ import annotations

import math
import unittest

from fastapi.testclient import TestClient

import web_bridge
from web_bridge import ArenaBridge, app

DT = 1.0 / 60.0


class PlaytestHubTest(unittest.TestCase):
    def test_01_http_serves_playtest_hub_and_preserves_root(self):
        client = TestClient(app)
        r_hub = client.get("/playtest")
        self.assertEqual(r_hub.status_code, 200)
        self.assertIn('id="match"', r_hub.text)
        self.assertIn('/playtest_modes.js', r_hub.text)
        self.assertEqual(client.get("/").content, r_hub.content)
        self.assertEqual(client.get("/playtest/lab").status_code, 200)
        self.assertIn('href="/previews/creative/"', r_hub.text)
        creative = client.get("/previews/creative/")
        self.assertEqual(creative.status_code, 200)
        self.assertIn("林间工坊 · 向量世界", creative.text)
        self.assertIn("/ws/hub", creative.text)
        self.assertNotIn('id="match"', creative.text)
        for query in ("?scene=shibuya_ward_2025&fighter=sukuna&play=1",
                      "?scene=shibuya_scramble&play=0", "?scene=tokyo_10km&play=1", "?scene=rift_7000&play=1"):
            self.assertIn('id="stage"', client.get("/" + query).text)

    def test_02_switch_scene_and_reset_clear_input_actors_domains_and_destruction(self):
        bridge = ArenaBridge("shibuya_ward_2025", materials1024=True)
        self.addCleanup(bridge.close)
        gojo = bridge._duelist("gojo_satoru")
        self.assertIsNotNone(gojo)

        # Dirty walk intent, damage a ward voxel, and trigger a domain
        bridge.apply_live_command({
            "type": "player_control",
            "actor_id": gojo.identifier,
            "active": True,
            "view": "first_person",
            "yaw": 0.0,
            "pitch": 0.0,
            "forward": 1,
            "continuous_walk": True,
        })
        self.assertIsNotNone(bridge._walk_intent)
        stream = bridge._ward_streamer
        self.assertIsNotNone(stream)
        part = stream.active_parts[0]
        bridge.game.rasterizer.active[part["start"]] = False
        stream.snapshot_active_destruction(bridge.game)
        self.assertGreater(len(stream.ledger), 0)

        # Switch to Yuta x Rika in shibuya_scramble
        ack_yuta = bridge.apply_live_command({
            "type": "switch_scene",
            "scene_id": "shibuya_scramble",
            "fighter": "yuta",
            "pilot": True,
        })
        self.assertTrue(ack_yuta.get("ok"), ack_yuta)
        self.assertIsNone(bridge._walk_intent)
        self.assertEqual(bridge.scene_id, "shibuya_scramble")
        self.assertEqual(bridge.game.duel_preset, "yuta")
        self.assertIsNone(bridge._duelist("gojo_satoru"))
        self.assertIsNotNone(bridge._duelist("yuta_okkotsu"))
        self.assertEqual(len(bridge.game.domain_manager.active), 0)

        # Switch to 10 km procedural city (Gojo vs Sukuna)
        ack_10k = bridge.apply_live_command({
            "type": "switch_scene",
            "scene_id": "tokyo_10km",
            "fighter": "gojo",
            "pilot": True,
        })
        self.assertTrue(ack_10k.get("ok"), ack_10k)
        self.assertIsNone(bridge._walk_intent)
        self.assertEqual(bridge.scene_id, "tokyo_10km")
        self.assertIsNone(bridge._duelist("yuta_okkotsu"))
        self.assertIsNotNone(bridge._duelist("gojo_satoru"))

        # Switch to 7 km dismantle stress course
        ack_7k = bridge.apply_live_command({
            "type": "switch_scene",
            "scene_id": "rift_7000",
            "fighter": "relay",
            "pilot": True,
        })
        self.assertTrue(ack_7k.get("ok"), ack_7k)
        self.assertEqual(bridge.scene_id, "rift_7000")
        self.assertIsNotNone(bridge.course)

        # Switch back to shibuya_ward_2025 and confirm fresh destruction ledger & clean reset
        ack_ward = bridge.apply_live_command({
            "type": "switch_scene",
            "scene_id": "shibuya_ward_2025",
            "fighter": "gojo",
            "pilot": True,
        })
        self.assertTrue(ack_ward.get("ok"), ack_ward)
        self.assertIsNone(bridge._walk_intent)
        self.assertEqual(len(bridge._ward_streamer.ledger), 0)
        self.assertEqual(len(bridge.game.domain_manager.active), 0)
        self.assertEqual(len(bridge._manual_cleave), 0)
        self.assertEqual(len(bridge._slash_holds), 0)

        # Damage again, then verify reset() clears everything
        part2 = bridge._ward_streamer.active_parts[0]
        bridge.game.rasterizer.active[part2["start"]] = False
        bridge._ward_streamer.snapshot_active_destruction(bridge.game)
        self.assertGreater(len(bridge._ward_streamer.ledger), 0)
        ack_reset = bridge.apply_live_command({"type": "reset"})
        self.assertTrue(ack_reset.get("ok"), ack_reset)
        self.assertEqual(len(bridge._ward_streamer.ledger), 0)
        self.assertIsNone(bridge._walk_intent)


if __name__ == "__main__":
    unittest.main()
