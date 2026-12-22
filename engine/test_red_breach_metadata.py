"""Authoritative read-only breach metadata on Reversal Red projectile events."""

import math
import unittest
from unittest.mock import patch

import boss_ai
import combat_feel
from web_bridge import ArenaBridge


def _fire_red(bridge, x, z=-22.0, yaw=0.0, pitch=0.0, target_pos=None):
    game = bridge.game
    player = bridge._duelist("gojo_satoru")
    target = bridge._duelist("ryomen_sukuna")
    player.anchor = (x, z)
    player.base_y = 0.0
    if target_pos is not None:
        target.anchor = target_pos
    else:
        target.anchor = (x + 200.0, z + 200.0)
    target.base_y = 0.0
    game.combat_feel.projectile_events.clear()
    with patch.object(boss_ai, "step_all", lambda g, dt: g.combat_feel.step_projectiles(g, dt)):
        ack = None
        for _ in range(300):
            player.anchor = (x, z)
            player.base_y = 0.0
            ack = bridge.apply_command(dict(
                type="player_control",
                skill_key="2",
                actor_id=player.identifier,
                active=True,
                view="first_person",
                yaw=yaw,
                pitch=pitch,
            ))
            if ack.get("ok"):
                break
            if ack.get("reason") not in ("cast_busy", "cooldown", "technique_cooldown"):
                break
            bridge.advance(1.0 / 30.0)
        assert ack and ack["ok"], ack
        if bridge.director.active_chant is not None:
            bridge.director._release_chant(bridge, bridge.director.active_chant)
        for _ in range(180):
            game.combat_feel.step_projectiles(game, 1.0 / 60.0)
            if not game.combat_feel.projectiles:
                break
    return list(game.combat_feel.projectile_events)


def _avg_luma(hex_int):
    r = (hex_int >> 16) & 0xFF
    g = (hex_int >> 8) & 0xFF
    b = hex_int & 0xFF
    return (r + g + b) / 3.0


class TestRedBreachMetadata(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = ArenaBridge("shibuya_ward_2025", materials1024=True)

    @classmethod
    def tearDownClass(cls):
        cls.bridge.close()

    def test_01_qfront_wall_breach_has_valid_pre_scorch_metadata(self):
        game = self.bridge.game
        events = _fire_red(self.bridge, -12.6, z=-22.0, yaw=0.0, pitch=0.0, target_pos=(-12.6, -32.0))
        terrain_events = [e for e in events if e.get("target_kind") == "terrain" and e["kind"] in ("red_impact", "red_pierce")]
        self.assertTrue(terrain_events, f"Expected a Reversal Red terrain event, got {events}")
        ev = terrain_events[0]
        self.assertIn("breach", ev)
        b = ev["breach"]
        self.assertGreater(b["total"], 0)
        self.assertGreater(b["glass"], 0)
        self.assertGreater(b["wall"], 0)
        self.assertEqual(b["total"], b["glass"] + b["wall"] + b["steel"] + b["neon"])
        self.assertGreater(len(b["glass_samples"]), 0)
        self.assertLessEqual(len(b["glass_samples"]), 10)
        self.assertGreater(len(b["wall_samples"]), 0)
        self.assertLessEqual(len(b["wall_samples"]), 12)
        for sample in b["glass_samples"] + b["wall_samples"]:
            self.assertEqual(len(sample), 4)
            x, y, z, col = sample
            self.assertTrue(all(math.isfinite(v) for v in (x, y, z)))
            self.assertIsInstance(col, int)
            self.assertGreaterEqual(col, 0)
            self.assertLessEqual(col, 0xFFFFFF)
        # Pre-scorch colors must be retained rather than crushed to ~14% soot.
        self.assertGreater(max(_avg_luma(s[3]) for s in b["wall_samples"]), 50.0)
        self.assertGreater(_avg_luma(b["color"]), 35.0)
        if getattr(game, "_scorched_colors", None) is not None:
            scorch_r = game._scorched_colors
            self.assertEqual(len(scorch_r), len(game.rasterizer.colors[:len(scorch_r)]))
        self.assertEqual(len(b["dir"]), 3)
        self.assertTrue(all(math.isfinite(v) for v in b["dir"]))
        self.assertAlmostEqual(math.sqrt(sum(v * v for v in b["dir"])), 1.0, places=3)
        self.assertTrue(math.isfinite(b["floor_y"]))
        self.assertGreater(b["radius"], 0.0)

    def test_02_empty_accounting_and_ground_or_miss_have_no_breach(self):
        game = self.bridge.game
        # Empty / zero accounting produces None
        dummy_proj = type("P", (), {"velocity": (0.0, 0.0, -10.0)})()
        game._last_destruction_accounting = None
        self.assertIsNone(combat_feel._summarize_red_breach(game, dummy_proj, (0.0, 2.0, 0.0), 4.0))
        game._last_destruction_accounting = {"direct_destroyed_count": 0, "direct_destroyed_ids": ()}
        self.assertIsNone(combat_feel._summarize_red_breach(game, dummy_proj, (0.0, 2.0, 0.0), 4.0))
        # Sky miss (red_expire) never carries breach
        miss_events = _fire_red(self.bridge, 0.0, z=10.0, yaw=0.0, pitch=1.25)
        self.assertTrue(miss_events)
        for ev in miss_events:
            self.assertNotIn("breach", ev)
        # Ground-only hit (aim straight down into open street far from buildings)
        ground_events = _fire_red(self.bridge, 0.0, z=10.0, yaw=0.0, pitch=-1.45)
        terrain_events = [e for e in ground_events if e.get("target_kind") == "terrain"]
        self.assertTrue(terrain_events, f"Expected ground hit event, got {ground_events}")
        for ev in terrain_events:
            self.assertNotIn("breach", ev)

    def test_03_consecutive_hits_do_not_leak_stale_accounting(self):
        game = self.bridge.game
        # Seed a stale accounting record and fire a ground-only shot.
        stale_ids = tuple(range(min(5, len(game.rasterizer.positions))))
        game._last_destruction_accounting = {
            "direct_destroyed_count": len(stale_ids),
            "direct_destroyed_ids": stale_ids,
        }
        ground_events = _fire_red(self.bridge, 0.0, z=10.0, yaw=0.0, pitch=-1.45)
        self.assertTrue(ground_events)
        for ev in ground_events:
            self.assertNotIn("breach", ev, "Stale accounting leaked into ground-only hit")
        # Now seed stale accounting again and fire into QFRONT's wall (offset X to intact facade).
        game._last_destruction_accounting = {
            "direct_destroyed_count": 3,
            "direct_destroyed_ids": (0, 1, 2),
        }
        events = _fire_red(self.bridge, -12.6, z=-22.0, yaw=0.0, pitch=0.0)
        # Either the breach already cleared QFRONT (no wall hit) or any new terrain hit uses fresh accounting.
        for ev in events:
            if "breach" in ev:
                b = ev["breach"]
                self.assertEqual(b["total"], b["glass"] + b["wall"] + b["steel"] + b["neon"])
                for s in b["wall_samples"]:
                    self.assertNotEqual(s, [0.0, 0.0, 0.0, 0])
        # Second explicit check: a guaranteed stale-leak test via step_projectiles
        game._last_destruction_accounting = {
            "direct_destroyed_count": len(stale_ids),
            "direct_destroyed_ids": stale_ids,
        }
        miss_events = _fire_red(self.bridge, 0.0, z=10.0, yaw=0.0, pitch=1.25)
        for ev in miss_events:
            self.assertNotIn("breach", ev)


if __name__ == "__main__":
    unittest.main()
