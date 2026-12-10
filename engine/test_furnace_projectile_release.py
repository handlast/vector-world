"""Furnace's director confirms a launch, not a hit before it flies."""
import unittest
from unittest.mock import patch

import boss_ai
import web_bridge


class FurnaceReleaseTest(unittest.TestCase):
    def test_release_creates_one_real_projectile_and_no_premature_impact(self):
        bridge = web_bridge.ArenaBridge("shinjuku_ruins")
        self.addCleanup(bridge.close)
        caster = bridge._duelist("ryomen_sukuna")
        target = bridge._duelist("gojo_satoru")
        before = target.hp
        self.assertTrue(bridge.director.start_chant(bridge, caster, "fuga_flame", target))
        with patch.object(bridge.game, "destruct_environment") as destruction, patch.object(bridge.game.combat_feel, "spawn_shock_ring") as ring:
            bridge.director._release_chant(bridge, bridge.director.active_chant)
        shot, = [p for p in bridge.public_state()["projectiles"] if p["skill"] == "fuga_flame"]
        self.assertEqual(shot["owner_id"], caster.identifier)
        self.assertAlmostEqual(shot["pos"][1], boss_ai.furnace_cast_point(caster)[1], places=3)
        self.assertEqual(target.hp, before)
        self.assertFalse(bridge.director.signature_beams)
        destruction.assert_not_called()
        ring.assert_not_called()
        self.assertNotEqual(getattr(bridge.director.actor_actions.get(target.identifier), "action", None), "hit_heavy")

    def test_flame_arrow_above_a_fighter_does_not_damage_that_xz_column(self):
        bridge = web_bridge.ArenaBridge("shinjuku_ruins")
        self.addCleanup(bridge.close)
        caster = bridge._duelist("ryomen_sukuna")
        target = bridge._duelist("gojo_satoru")
        x, chest_y, z = boss_ai.furnace_cast_point(target)
        y = chest_y + 12.0
        before = target.hp
        shot = bridge.game.combat_feel.spawn_projectile(caster.identifier, caster.faction, "fuga_flame",
                                                        (x, y, z - 1.0), (x, y, z + 1.0), power=50.0,
                                                        dest_mode="blast", dest_radius=4.0, strength=1.0)
        with patch.object(bridge.game.collision.vector_buildings, "blocked", return_value=False):
            events = bridge.game.combat_feel.step_projectiles(bridge.game, 1.0 / 56.0)
        self.assertAlmostEqual(shot.position[2], z)
        self.assertEqual(target.hp, before)
        self.assertFalse([event for event in events if event.startswith("proj_hit:")])
